"""Small, sequential requests to known publisher hosts and Crossref. Never follow untrusted links."""
from __future__ import annotations

import asyncio
import json
import re
import time
from collections import defaultdict
from urllib.parse import quote, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from .abstract_feeds import DAILY, OPENALEX, PORTALS, PauseSource, find_portal
from .abstracts import doi, valid_abstract
from .importer import _norm_title_for_dedup, _split_keywords, sanitize_keywords
from .sync import (
    _clean_html_text, _extract_magtech_v4_json_list, _extract_magtech_v4_json_string,
    _extract_meta_tags, _is_blocked_or_captcha, _split_cn_authors,
    parse_founder_article, parse_founder_issue,
)

PRINT = "出版与印刷"
JOURNALS = "中国科技期刊研究"
CROSSREF = "Crossref"
TECH = "科技与出版"
SCIENCE = "出版科学"
EDITOR = "编辑学报"
HOSTS = {**PORTALS, **DAILY, PRINT: "https://cbyys.sppc.edu.cn", JOURNALS: "https://www.cjstp.cn",
         TECH: "http://kjycb.tsinghuajournals.com", SCIENCE: "https://cbkx.whu.edu.cn",
         EDITOR: "http://bjxb.cessp.org.cn",
         CROSSREF: "https://api.crossref.org"}
AGENT = "JournalIntelMetadata/1.0 (+https://qikanpublishing.bond/)"
ISSNS = {PRINT: "1007-1938", JOURNALS: "1001-7143", TECH: "1005-0590",
         SCIENCE: "1009-5853", EDITOR: "1001-4314"}
MAGTECH = {JOURNALS: ("", 1989), TECH: ("", 1981), SCIENCE: ("/jwk3/cbkx", 1992)}


def _license(value):
    match = re.fullmatch(r"https?://creativecommons\.org/(licenses/by/[34]\.0|publicdomain/zero/1\.0)/?",
                         value.strip().lower())
    return "https://creativecommons.org/" + match[1] + "/" if match else ""


def parse_print_issue(text):
    articles = defaultdict(set)
    for link in re.finditer(r"""<a\b[^>]*\bhref=['"]/(?:cn/)?article/doi/(10\.19619/[-._a-z0-9]+)['"][^>]*>(.*?)</a>""",
                            text, re.I | re.S):
        title = _norm_title_for_dedup(_clean_html_text(link[2]))
        if len(title) >= 5 and re.search(r"[\u4e00-\u9fff]", title):
            articles[title].add(link[1])
    return {title: next(iter(ids)) for title, ids in articles.items() if len(ids) == 1}


def _editor_print_year(text, title, issue, volume, pages):
    # Some historical records use a common 2017 migration date in citation_date.
    # Only the citation for this paper can confirm its original print year.
    ref = re.search(r"""<span\b[^>]*\bid=['"]ReferenceText['"][^>]*>(.*?)</span>""", text, re.I | re.S)
    if not ref or not title or not volume or not pages:
        return None
    match = re.fullmatch(r"(.+?)\.编辑学报,\s*(20\d{2}),\s*(\d+)\s*\((\d+)\)\s*:\s*(\d+-\d+)\.?",
                         _clean_html_text(ref[1]))
    if not (match and match[3] == volume and match[4].lstrip("0") == issue.lstrip("0")
            and match[5] == pages and _norm_title_for_dedup(match[1]).endswith(_norm_title_for_dedup(title))):
        return None
    return int(match[2])


def _tech_archive(text):
    """Keep the publisher's spelling of each issue, including mixed I3 and I03 paths."""
    result = defaultdict(set)
    groups = re.split(r"<th\b[^>]*>\s*(20\d\d)\s+Vol\.(\d+)\s*</th>", text, flags=re.I)
    for year, volume, block in zip(groups[1::3], groups[2::3], groups[3::3]):
        if int(year) - MAGTECH[TECH][1] != int(volume):
            continue
        for number, issue in re.findall(
                r"""<a\s+href=['"]\.\./volumn/volumn_(\d+)\.shtml['"]>\s*No\.(\d{1,2})\s*</a>""", block, re.I):
            result[int(year), int(issue)].add((number, issue))
    if not result:
        raise PauseSource("unrecognized_issue")
    return {key: next(iter(ids)) for key, ids in result.items() if len(ids) == 1}


async def _tech_path(reader, year, issue, page):
    if "archive" not in reader.cache:
        reader.cache["archive"] = _tech_archive(await reader.get("/CN/article/showOldVolumn.do"))
    key = (year, int(issue))
    if key not in reader.cache["archive"]:
        return "", "no_issue"
    number, printed = reader.cache["archive"][key]
    prefix = f"/CN/Y{year}/V{year - MAGTECH[TECH][1]}/I{printed}/"
    if key not in reader.cache:
        raw = await reader.get(f"/CN/volumn/volumn_{number}.shtml")
        # Historical tables sometimes list only a few articles. Don't manufacture
        # missing detail links, which return HTML error pages with status 200.
        pattern = r"""href=['"]""" + re.escape(reader.origin + prefix) + r"""(\d{1,5})['"]"""
        pages = set(re.findall(pattern, raw, re.I))
        if not pages and re.search(r"<title>\s*HTTP(?:404|500)", raw, re.I):
            reader.cache[key] = None
            return "", "unavailable_issue"
        if not pages:
            raise PauseSource("unrecognized_issue")
        reader.cache[key] = pages
    if reader.cache[key] is None:
        return "", "unavailable_issue"
    if page not in reader.cache[key]:
        return "", "not_in_issue"
    return prefix + page, ""


def parse_article(text, journal, expected_year, expected_issue):
    """Only article-level fields. The generic HTML description often describes the journal."""
    fields = defaultdict(list)
    for name, lang, value in _extract_meta_tags(text):
        if lang.startswith("en"):
            continue
        fields[name].append(_clean_html_text(value))

    def first(*keys):
        return next((v for k in keys for v in fields[k] if v), "")

    issn = first("citation_issn")
    jname = first("citation_journal_title")
    if (issn and issn != ISSNS[journal]) or (jname and re.search(r"[\u4e00-\u9fff]", jname)
                                            and journal not in jname):
        return {}
    title = next((v for v in fields["citation_title"] + fields["dc.title"]
                  if re.search(r"[\u4e00-\u9fff]", v)), "")
    authors = [name for key in ("citation_author", "citation_authors", "dc.creator", "dc.contributor")
               for raw in fields[key] for name in _split_cn_authors(raw) if re.search(r"[\u4e00-\u9fff]", name)]
    year = re.search(r"\b(20\d\d)", first("citation_year", "citation_date", "dc.date"))
    year = int(year[1]) if year else expected_year
    issue = first("citation_issue") or str(expected_issue)
    abstract = next((v for k in ("citation_abstract", "dc.description") for v in fields[k]
                     if valid_abstract(v)), "")
    if journal in MAGTECH:
        structured = _extract_magtech_v4_json_string(text, "zhaiyao_cn")
        if valid_abstract(structured):
            abstract = structured
        if not abstract:
            # The same CSS class also appears on bibliography entries. Require an abstract label.
            for pattern in (
                r"<strong[^>]*>\s*摘\s*要\s*[:：]?\s*</strong>(.{1,15000}?)</p>",
                r"<b[^>]*>\s*摘\s*要\s*[:：]?\s*</b>(.{1,15000}?)</td>",
                r"""(?:id|class)=['"](?:abstract_cn|zhaiyao_cn)['"][^>]*>(.{1,15000}?)</(?:div|td|dd)>""",
            ):
                match = re.search(pattern, text, re.I | re.S)
                if match:
                    section = re.split(r"""J_zhaiyao_en|<b>\s*关键词|<strong>\s*关键词""", match[1])[0]
                    section = re.sub(r"</div>\s*<div[^>]*>\s*", "", section, flags=re.I)
                    candidate = _clean_html_text(section).lstrip(":： ")
                    if valid_abstract(candidate) and "参考文献" not in candidate[-10:]:
                        abstract = candidate
                        break
    keywords = _split_keywords(first("dc.keywords", "citation_keywords")) or fields["dc.subject"]
    if journal == EDITOR:
        rec = parse_founder_article(text, {})
        abstract = rec.get("abstract", "")
        keywords = rec.get("keywords") or keywords
    if not keywords and journal in MAGTECH:
        keywords = _extract_magtech_v4_json_list(text, "keywordList_cn")
    if journal == SCIENCE and len(keywords) == 1 and " " in keywords[0]:
        keywords = keywords[0].split()
    pages = first("citation_firstpage")
    if pages and first("citation_lastpage"):
        pages += "-" + first("citation_lastpage")
    if journal == EDITOR and jname == EDITOR and first("citation_issue"):
        printed = _editor_print_year(text, title, issue, first("citation_volume"), pages)
        if printed and printed != year:
            if year != 2017 or printed >= 2017 or first("citation_year") or printed != expected_year:
                return {}
            year = printed
    return dict(title=title, journal_name=journal, pub_year=year, issue=issue, authors=list(dict.fromkeys(authors)),
                pages=pages, keywords=sanitize_keywords(keywords),
                verified_print_issue=bool(issn and jname and year and first("citation_issue")
                                          and first("citation_year", "citation_date", "dc.date")),
                doi=doi(first("citation_doi", "dc.identifier", "doi")),
                abstract=re.sub(r"^摘要\s*[:：]\s*", "", abstract), license_url=_license(first("dc.rights")))


def parse_crossref(text, row):
    try:
        record = json.loads(text)["message"]
        if doi(record.get("DOI")) != doi(row["doi"]) or not doi(row["doi"]):
            return {}
        if row["issn"] not in record.get("ISSN", []) and row["journal_name"] not in record.get("container-title", []):
            return {}
        license_url = next((link for lic in record.get("license", [])
                            if lic.get("content-version") in ("vor", "unspecified")
                            and (link := _license(lic.get("URL", "")))), "")
        if not license_url:
            return {}
        date = record.get("published-print") or record["published"]
        author = (record.get("author") or [{}])[0]
        name = (author.get("family", "") + author.get("given", "")).strip()
        return dict(title=_clean_html_text(record["title"][0]), journal_name=row["journal_name"],
                    pub_year=date["date-parts"][0][0], issue=record.get("issue"), pages=record.get("page"),
                    authors=[name] if name else [], doi=doi(record["DOI"]), license_url=license_url,
                    abstract=_clean_html_text(record.get("abstract", "")))
    except (IndexError, TypeError, ValueError, AttributeError, KeyError):
        return {}


class Reader:
    def __init__(self, client, source):
        self.client = client
        self.source = source
        self.origin = HOSTS[source]
        self.cache = {}
        self.rules = None
        self.delay = 3
        self.ready = 0

    async def get(self, path, *, robots=False):
        url = self.origin + path
        for _ in range(3):
            if not url.startswith(self.origin + "/") or urlsplit(url).netloc != urlsplit(self.origin).netloc:
                raise PauseSource("external_redirect")
            if re.search(r"/(captcha|login|verify|waf)(?:/|$|\?)", url, re.I):
                raise PauseSource("verification")
            if self.rules and not self.rules.can_fetch(AGENT, url):
                raise PauseSource("robots_denied")
            await asyncio.sleep(max(0, self.ready - time.monotonic()))
            async with self.client.stream("GET", url, headers={"User-Agent": AGENT}) as res:
                self.ready = time.monotonic() + self.delay
                if res.is_redirect and res.headers.get("location"):
                    url = urljoin(url, res.headers["location"])
                    continue
                if res.status_code in (404, 410):
                    return ""
                if res.status_code != 200:
                    raise PauseSource("http_" + str(res.status_code))
                body = bytearray()
                async for chunk in res.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > 3_000_000:
                        raise PauseSource("too_large")
                text = body.decode("utf-8-sig", "replace")
                if _is_blocked_or_captcha(httpx.Response(200, text=text, request=res.request)):
                    raise PauseSource("verification")
                if robots and re.search(r"<title>\s*HTTP404 无法找到页面\s*</title>", text, re.I):
                    # Both legacy Magtech portals serve their own 404 page with HTTP status 200.
                    return "" if "user-agent:" not in text.lower() else text
                if robots and "<html" in text.lower():
                    raise PauseSource("robots_invalid")
                return text
        raise PauseSource("redirect_limit")

    async def start(self):
        if self.source in (CROSSREF, OPENALEX):
            return
        raw = await self.get("/robots.txt", robots=True)
        self.rules = RobotFileParser()
        self.rules.parse(raw.splitlines())
        rate = self.rules.request_rate(AGENT)
        self.delay = max(self.delay, self.rules.crawl_delay(AGENT) or 0,
                         rate.seconds / max(1, rate.requests) if rate else 0)
        self.ready = time.monotonic() + self.delay

    async def find(self, row):
        year, issue = row["pub_year"], str(row["issue"]).strip().lstrip("0")
        if self.source == CROSSREF:
            key = doi(row["doi"])
            if not key:
                return {}, "", "no_doi"
            raw = await self.get("/works/" + quote(key, safe="/"))
            paper = parse_crossref(raw, row)
            return paper, "https://doi.org/" + key, "" if paper else "no_open_record"
        if not re.fullmatch(r"[1-9]|1[0-2]", issue):
            return {}, "", "no_issue"
        if self.source in PORTALS:
            return await find_portal(self, row)
        if self.source == PRINT:
            index = f"/article/{year}/{issue}"
            if index not in self.cache:
                raw = await self.get(index)
                self.cache[index] = parse_print_issue(raw)
                if raw and not self.cache[index]:
                    raise PauseSource("unrecognized_issue")
            expected_doi = self.cache[index].get(_norm_title_for_dedup(row["title"]))
            if not expected_doi:
                return {}, "", "not_in_issue"
            path = "/cn/article/doi/" + expected_doi + "?viewType=HTML"
        elif self.source == EDITOR:
            index = f"/ch/reader/issue_list.aspx?year_id={year}&quarter_id={issue}"
            if index not in self.cache:
                raw = await self.get(index)
                stubs = parse_founder_issue(raw, self.origin + index, EDITOR, year)
                links = defaultdict(set)
                for stub in stubs:
                    url = stub["_detail_url"]
                    if re.fullmatch(re.escape(self.origin) + r"/ch/reader/view_abstract\.aspx\?file_no=[A-Za-z0-9_-]+(?:&flag=1)?", url):
                        links[_norm_title_for_dedup(stub["title"])].add(url[len(self.origin):])
                self.cache[index] = {k: next(iter(v)) for k, v in links.items() if len(v) == 1}
                if raw and not self.cache[index]:
                    raise PauseSource("unrecognized_issue")
            path = self.cache[index].get(_norm_title_for_dedup(row["title"]))
            if not path:
                return {}, "", "not_in_issue"
        else:
            page = re.match(r"^0*([1-9]\d{0,4})(?:[-—–,，+\s]|$)", row["pages"].strip())
            if not page:
                return {}, "", "no_page"
            if self.source == TECH and year <= 2020:
                path, reason = await _tech_path(self, year, issue, page[1])
                if reason:
                    return {}, "", reason
            else:
                prefix, offset = MAGTECH[self.source]
                path = f"{prefix}/CN/Y{year}/V{year-offset}/I{issue}/{page[1]}"
        text = await self.get(path)
        if not text or re.search(r"<title>\s*HTTP404\b", text, re.I):
            return {}, "", "not_found"
        if re.search(r"<title>\s*HTTP500\b", text, re.I):
            return {}, "", "article_error"
        paper = parse_article(text, self.source, year, issue)
        if not paper.get("title"):
            return {}, "", "no_title"
        if self.source == PRINT and paper["doi"] != expected_doi.lower():
            return {}, "", "mismatch"
        if self.source in (TECH, EDITOR):
            # The configured legacy portals serve these pages over plain HTTP.
            # Use only corroborated bibliographic matches for indexing, never a licence assertion.
            paper["license_url"] = ""
        return paper, self.origin + path, ""
