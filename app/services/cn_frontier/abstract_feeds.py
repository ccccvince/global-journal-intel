"""Read issue-level journal metadata and published works from fixed public sources."""
from __future__ import annotations

import html
import json
import re
from collections import defaultdict
from datetime import date
from urllib.parse import urlencode

from .abstracts import valid_abstract
from .config import CN_JOURNALS
from .importer import _norm_title_for_dedup
from .sync import _clean_html_text, _split_cn_authors, map_openalex_work_to_cn_record

PORTALS = {
    "中国编辑": "https://bjzg.cbpt.cnki.net",
    "出版发行研究": "https://cbfx.cbpt.cnki.net",
    "编辑学刊": "https://bjxz.cbpt.cnki.net",
    "出版参考": "https://cbck.cbpt.cnki.net",
    "中国数字出版": "https://shcb.cbpt.cnki.net",
    "新闻与写作": "https://xwxz.cbpt.cnki.net",
}
ARCHIVE = "/portal/journal/portal/client"
FRIEND = "编辑之友"
OPENALEX = "OpenAlex"
DAILY = {FRIEND: "https://zsyyb.cn", OPENALEX: "https://api.openalex.org"}
TARGETS = ("中国编辑", "出版发行研究", FRIEND, "中国出版", "出版广角", "现代出版")
OA_JOURNALS = {j["openalex_source_id"]: j for j in CN_JOURNALS if j["name"] in TARGETS}


class PauseSource(Exception):
    """A network issue or access restriction affects the entire source."""


def _check_title(raw, journal):
    if not re.search(r"<title>\s*" + re.escape(journal) + r"\s*</title>", raw, re.I):
        raise PauseSource("unrecognized_issue")


def portal_index(raw, journal):
    _check_title(raw, journal)
    index = defaultdict(set)
    for year, issue, yid, iid in re.findall(
            r"guokanTurnPageList\('(\d{4})',\s*'(\d{1,2})',\s*'([a-f0-9-]{36})',\s*'([a-f0-9-]{36})'\)",
            raw, re.I):
        index[int(year), int(issue)].add((issue, yid, iid))
    if not index:
        raise PauseSource("unrecognized_issue")
    return {key: next(iter(items)) for key, items in index.items() if len(items) == 1}


def portal_page(raw, journal, year, issue):
    _check_title(raw, journal)
    records = []
    for block in raw.split('<div class="paperBox">')[1:]:
        body, _, info = block.partition('<div class="paperInfo">')
        printed = re.search(r'class="publish-info">\s*(\d{4})\s*年\s*(\d+)\s*期', info)
        link = re.search(r'<h3>\s*<a href="([^"]+)"[^>]*>(.*?)</a>\s*</h3>', body, re.S)
        if not (printed and (int(printed[1]), int(printed[2])) == (year, issue)
                and link and re.fullmatch(re.escape(PORTALS[journal] + ARCHIVE) + r"/paper/[a-f0-9]{32}", link[1])):
            continue
        fields = re.match(r"\s*<span>(.*?)</span>\s*<p>(.*?)</p>", body[link.end():], re.S)
        authors, abstract = [], ""
        if fields:
            authors = _split_cn_authors(_clean_html_text(fields[1]))
            # Some editorials and announcements contain an excerpt of the body marked <正>.
            if not re.search(r"<\s*正\s*>", html.unescape(fields[2])):
                abstract = _clean_html_text(fields[2])
        records.append(dict(title=_clean_html_text(link[2]), journal_name=journal, pub_year=year,
                            issue=str(issue), authors=authors, abstract=abstract, cnki_url=link[1]))
    if not records:
        raise PauseSource("unrecognized_issue")
    return records


async def find_portal(reader, row):
    """Read each issue once. Only follow an advertised, sequential, same-issue page."""
    year, issue = row["pub_year"], int(row["issue"])
    key = (year, issue)
    if "index" not in reader.cache:
        reader.cache["index"] = portal_index(await reader.get(ARCHIVE + "/index"), reader.source)
    if key not in reader.cache["index"]:
        return {}, "", "no_issue"
    if key not in reader.cache:
        number, yid, iid = reader.cache["index"][key]
        ids = f"yearId={yid}&issueId={iid}"
        period = f"year={year}&issue={number}"
        path = f"{ARCHIVE}/guokan_list?{period}&{ids}"
        by_title = defaultdict(dict)
        for page in range(1, 9):
            raw = await reader.get(path)
            for paper in portal_page(raw, reader.source, year, issue):
                by_title[_norm_title_for_dedup(paper["title"])][paper["cnki_url"]] = paper
            nxt = re.search(r'<a href="([^"]+)" class="nextBtn tabpage"', raw)
            if not nxt or nxt[1].startswith("javascript:"):
                break
            path = f"{ARCHIVE}/paperPage_list?pageNum={page+1}&{ids}&{period}"
            if html.unescape(nxt[1]) != reader.origin + path or page == 8:
                raise PauseSource("unrecognized_issue")
        reader.cache[key] = by_title
    hits = reader.cache[key].get(_norm_title_for_dedup(row["title"]), {})
    if len(hits) != 1:
        return {}, "", "mismatch" if hits else "not_in_issue"
    url, paper = next(iter(hits.items()))
    return paper, url, ""


def published_records(raw):
    """Only journal-published versions, never infer issue/year from a deposit date."""
    if "1003-6687" not in raw or "编辑之友" not in raw:
        raise PauseSource("unrecognized_issue")
    records = []
    for block in re.findall(r'<li style="width:100%;">(.*?)</li>', raw, re.S):
        title = re.search(r'<h3>\s*<a href="(/abs/\d{6}\.\d+)">(.*?)</a>', block, re.S)
        doi = re.search(r"DOI：(10\.13786/j\.cnki\.cn14-1066/g2\.(20\d{2})\.(\d{1,2})\.\d{3})</em>", block)
        abstract = re.search(r"摘要：</a>(.*?)</p>", block, re.S)
        if not (doi and title and abstract and re.search(r"状态</span>\s*：已在期刊出版\s*<", block)):
            continue
        authors = re.findall(r'<a href="/user/search.htm\?field=author&value=[^"]*"[^>]*>(.*?)</a>', block, re.S)
        keywords = re.findall(r'<a href="/user/search.htm\?field=keywords&value=[^"]*"[^>]*>(.*?)</a>', block, re.S)
        records.append(dict(journal_name=FRIEND, title=_clean_html_text(title[2]), doi=doi[1],
                            pub_year=int(doi[2]), issue=str(int(doi[3])), cnki_url=DAILY[FRIEND] + title[1],
                            authors=list(map(_clean_html_text, authors)), keywords=list(map(_clean_html_text, keywords)),
                            abstract=_clean_html_text(abstract[1])))
    return records


def openalex_record(item):
    source = (item.get("primary_location") or {}).get("source") or {}
    journal = OA_JOURNALS.get((source.get("id") or "").rsplit("/", 1)[-1])
    if (not journal or (source.get("issn") and journal["issn"] not in source["issn"])
            or not re.fullmatch(r"https://openalex\.org/W\d+", item.get("id") or "")):
        return None
    rec = map_openalex_work_to_cn_record(item, journal["name"])
    if not rec or len(rec["abstract"]) >= 3000 or not valid_abstract(rec["abstract"]):
        return None
    biblio = item.get("biblio") or {}
    rec.update(issue=str(biblio.get("issue") or ""), pages=str(biblio.get("first_page") or ""),
               cnki_url=item["id"], keywords=[])
    return rec


async def daily_pages(reader):
    if reader.source == FRIEND:
        yield published_records(await reader.get("/journal/browseissue.htm?journalid=10359"))
        return
    ids = "|".join(OA_JOURNALS)
    for page in range(1, 11):
        params = dict(filter=f"primary_location.source.id:{ids},publication_year:2016-{date.today().year},has_abstract:true",
                      select="id,publication_year,display_name,primary_location,authorships,abstract_inverted_index,biblio,doi",
                      per_page=50, page=page, sort="publication_year:desc")
        raw = await reader.get("/works?" + urlencode(params))
        try:
            data = json.loads(raw)
            yield [rec for item in data["results"] if (rec := openalex_record(item))]
            if page * 50 >= data["meta"]["count"]:
                break
        except (TypeError, ValueError, AttributeError, KeyError) as exc:
            raise PauseSource("invalid_feed") from exc
