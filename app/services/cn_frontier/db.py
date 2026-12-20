"""SQLite storage, schema migrations, and built-in 4-layer journal seeding for the CN Frontier workspace."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from .config import CN_JOURNALS, CN_WORKSPACE_VERSION, canonical_institution

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(os.getenv("GPI_DATA_DIR", str(BASE_DIR / "data")))
CN_FRONTIER_DB_PATH = DATA_DIR / "cn_frontier.db"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def ensure_cn_frontier_dirs() -> None:
    CN_FRONTIER_DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def get_cn_frontier_connection() -> sqlite3.Connection:
    ensure_cn_frontier_dirs()
    conn = sqlite3.connect(CN_FRONTIER_DB_PATH, timeout=25.0)
    conn.row_factory = sqlite3.Row
    conn.create_function("cn_inst", 1, canonical_institution, deterministic=True)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA busy_timeout = 15000;")
    return conn


@contextmanager
def get_cn_frontier_db() -> Iterator[sqlite3.Connection]:
    conn = get_cn_frontier_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_cn_frontier_db() -> None:
    ensure_cn_frontier_dirs()
    with get_cn_frontier_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS cn_journals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                issn TEXT DEFAULT '',
                layer TEXT NOT NULL DEFAULT 'cn_l2_general',
                core_tier TEXT DEFAULT '普刊',
                publisher TEXT DEFAULT '',
                enabled INTEGER NOT NULL DEFAULT 1,
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cn_import_batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                source_format TEXT DEFAULT '',
                total_parsed INTEGER NOT NULL DEFAULT 0,
                inserted_count INTEGER NOT NULL DEFAULT 0,
                updated_count INTEGER NOT NULL DEFAULT 0,
                skipped_count INTEGER NOT NULL DEFAULT 0,
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cn_works (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dedup_key TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                journal_id INTEGER REFERENCES cn_journals(id) ON DELETE SET NULL,
                journal_name TEXT NOT NULL,
                layer TEXT NOT NULL DEFAULT 'cn_l2_general',
                core_tier TEXT DEFAULT '',
                pub_year INTEGER NOT NULL DEFAULT 0,
                pub_date TEXT DEFAULT '',
                authors_json TEXT NOT NULL DEFAULT '[]',
                institutions_json TEXT NOT NULL DEFAULT '[]',
                first_institution TEXT DEFAULT '',
                province TEXT DEFAULT '',
                inst_type TEXT DEFAULT 'other',
                keywords_json TEXT NOT NULL DEFAULT '[]',
                abstract TEXT DEFAULT '',
                fund_raw TEXT DEFAULT '',
                fund_level TEXT NOT NULL DEFAULT 'unfunded',
                citations INTEGER NOT NULL DEFAULT 0,
                downloads INTEGER NOT NULL DEFAULT 0,
                doi TEXT DEFAULT '',
                cnki_url TEXT DEFAULT '',
                doc_type TEXT NOT NULL DEFAULT 'article',
                scope_class TEXT NOT NULL DEFAULT 'core_publishing',
                scope_reason TEXT DEFAULT '',
                human_final_scope TEXT DEFAULT '',
                import_batch_id INTEGER REFERENCES cn_import_batches(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_cn_works_year ON cn_works(pub_year);
            CREATE INDEX IF NOT EXISTS idx_cn_works_layer ON cn_works(layer);
            CREATE INDEX IF NOT EXISTS idx_cn_works_scope ON cn_works(scope_class);
            CREATE INDEX IF NOT EXISTS idx_cn_works_journal ON cn_works(journal_id);
            CREATE INDEX IF NOT EXISTS idx_cn_works_province ON cn_works(province);
            CREATE INDEX IF NOT EXISTS idx_cn_works_fund ON cn_works(fund_level);
            CREATE INDEX IF NOT EXISTS idx_cn_works_batch ON cn_works(import_batch_id);

            CREATE TABLE IF NOT EXISTS cn_abstract_fills (
                work_id INTEGER PRIMARY KEY REFERENCES cn_works(id) ON DELETE CASCADE,
                batch TEXT NOT NULL, source TEXT NOT NULL, source_url TEXT NOT NULL,
                license_url TEXT NOT NULL DEFAULT '', display_ok INTEGER NOT NULL DEFAULT 0,
                filled_at TEXT NOT NULL, before_json TEXT NOT NULL, after_hash TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_cn_abs_batch ON cn_abstract_fills(batch);
            CREATE TABLE IF NOT EXISTS cn_abstract_attempts (
                work_id INTEGER NOT NULL REFERENCES cn_works(id) ON DELETE CASCADE,
                source TEXT NOT NULL, reason TEXT NOT NULL, retry_at INTEGER NOT NULL,
                PRIMARY KEY(work_id, source)
            );

            CREATE TABLE IF NOT EXISTS cn_work_authors (
                work_id INTEGER NOT NULL REFERENCES cn_works(id) ON DELETE CASCADE,
                author_name TEXT NOT NULL,
                author_order INTEGER NOT NULL DEFAULT 1,
                PRIMARY KEY (work_id, author_name)
            );
            CREATE INDEX IF NOT EXISTS idx_cn_wa_name ON cn_work_authors(author_name);

            CREATE TABLE IF NOT EXISTS cn_work_institutions (
                work_id INTEGER NOT NULL REFERENCES cn_works(id) ON DELETE CASCADE,
                institution_name TEXT NOT NULL,
                province TEXT DEFAULT '',
                inst_type TEXT DEFAULT 'other',
                inst_order INTEGER NOT NULL DEFAULT 1,
                PRIMARY KEY (work_id, institution_name)
            );
            CREATE INDEX IF NOT EXISTS idx_cn_wi_name ON cn_work_institutions(institution_name);
            CREATE INDEX IF NOT EXISTS idx_cn_wi_prov ON cn_work_institutions(province);

            CREATE TABLE IF NOT EXISTS cn_work_keywords (
                work_id INTEGER NOT NULL REFERENCES cn_works(id) ON DELETE CASCADE,
                keyword TEXT NOT NULL,
                PRIMARY KEY (work_id, keyword)
            );
            CREATE INDEX IF NOT EXISTS idx_cn_wk_kw ON cn_work_keywords(keyword);

            CREATE TABLE IF NOT EXISTS cn_work_domains (
                work_id INTEGER NOT NULL REFERENCES cn_works(id) ON DELETE CASCADE,
                domain_code TEXT NOT NULL,
                PRIMARY KEY (work_id, domain_code)
            );

            CREATE INDEX IF NOT EXISTS idx_cn_wd_code ON cn_work_domains(domain_code);

            CREATE TABLE IF NOT EXISTS cn_work_topics (
                work_id INTEGER NOT NULL REFERENCES cn_works(id) ON DELETE CASCADE,
                topic_code TEXT NOT NULL,
                PRIMARY KEY (work_id, topic_code)
            );
            CREATE INDEX IF NOT EXISTS idx_cn_wt_code ON cn_work_topics(topic_code);

            CREATE TABLE IF NOT EXISTS cn_work_methods (
                work_id INTEGER NOT NULL REFERENCES cn_works(id) ON DELETE CASCADE,
                method_code TEXT NOT NULL,
                PRIMARY KEY (work_id, method_code)
            );
            CREATE INDEX IF NOT EXISTS idx_cn_wm_code ON cn_work_methods(method_code);

            CREATE TABLE IF NOT EXISTS cn_work_disciplines (
                work_id INTEGER NOT NULL REFERENCES cn_works(id) ON DELETE CASCADE,
                discipline_code TEXT NOT NULL,
                PRIMARY KEY (work_id, discipline_code)
            );
            CREATE INDEX IF NOT EXISTS idx_cn_wdisc_code ON cn_work_disciplines(discipline_code);

            CREATE TABLE IF NOT EXISTS cn_work_theories (
                work_id INTEGER NOT NULL REFERENCES cn_works(id) ON DELETE CASCADE,
                theory_code TEXT NOT NULL,
                PRIMARY KEY (work_id, theory_code)
            );
            CREATE INDEX IF NOT EXISTS idx_cn_wth_code ON cn_work_theories(theory_code);

            CREATE TABLE IF NOT EXISTS cn_citation_edges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                citing_work_id INTEGER NOT NULL REFERENCES cn_works(id) ON DELETE CASCADE,
                citing_journal_name TEXT NOT NULL,
                citing_layer TEXT NOT NULL,
                citing_year INTEGER NOT NULL DEFAULT 0,
                cited_work_id INTEGER DEFAULT NULL,
                cited_raw TEXT NOT NULL,
                cited_title TEXT DEFAULT '',
                cited_norm_title TEXT NOT NULL DEFAULT '',
                cited_authors TEXT DEFAULT '',
                cited_journal_name TEXT DEFAULT '',
                cited_journal_norm TEXT NOT NULL DEFAULT '',
                cited_layer TEXT DEFAULT '',
                cited_year INTEGER NOT NULL DEFAULT 0,
                cited_doi TEXT DEFAULT '',
                ref_type TEXT NOT NULL DEFAULT 'journal',
                external_discipline TEXT DEFAULT '',
                UNIQUE(citing_work_id, cited_norm_title, cited_journal_norm, cited_year)
            );
            CREATE INDEX IF NOT EXISTS idx_cn_ce_citing ON cn_citation_edges(citing_work_id);
            CREATE INDEX IF NOT EXISTS idx_cn_ce_cited ON cn_citation_edges(cited_work_id);
            CREATE INDEX IF NOT EXISTS idx_cn_ce_citing_j ON cn_citation_edges(citing_journal_name, citing_year);
            CREATE INDEX IF NOT EXISTS idx_cn_ce_cited_j ON cn_citation_edges(cited_journal_norm);
            CREATE INDEX IF NOT EXISTS idx_cn_ce_layers ON cn_citation_edges(citing_layer, cited_layer);
            CREATE INDEX IF NOT EXISTS idx_cn_ce_disc ON cn_citation_edges(external_discipline);

            CREATE TABLE IF NOT EXISTS cn_analysis_cache (
                cache_key TEXT PRIMARY KEY,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cn_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )

        # Safe idempotent schema migrations for paper-level disciplinary positioning & TOC backfill fields (v2.1.0)
        existing_cols = {r[1] for r in conn.execute("PRAGMA table_info(cn_works)").fetchall()}
        migrations = [
            ("pub_relevance", "TEXT NOT NULL DEFAULT 'direct'"),
            ("article_type", "TEXT NOT NULL DEFAULT 'industry'"),
            ("research_object", "TEXT NOT NULL DEFAULT 'other_comm'"),
            ("research_orientation", "TEXT NOT NULL DEFAULT 'practice_workflow'"),
            ("disciplines_json", "TEXT NOT NULL DEFAULT '[]'"),
            ("theories_json", "TEXT NOT NULL DEFAULT '[]'"),
            ("issue", "TEXT DEFAULT ''"),
            ("pages", "TEXT DEFAULT ''"),
            ("column_name", "TEXT DEFAULT ''"),
            ("data_tier", "TEXT NOT NULL DEFAULT 'full_meta'"),
            ("fund_checked", "INTEGER NOT NULL DEFAULT 0"),
            ("references_count", "INTEGER NOT NULL DEFAULT 0"),
            ("references_parsed", "INTEGER NOT NULL DEFAULT 0"),
        ]
        for col, ddl in migrations:
            if col not in existing_cols:
                conn.execute(f"ALTER TABLE cn_works ADD COLUMN {col} {ddl}")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cn_works_rel ON cn_works(pub_relevance)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cn_works_atype ON cn_works(article_type)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cn_works_obj ON cn_works(research_object)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cn_works_orient ON cn_works(research_orientation)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cn_works_tier ON cn_works(data_tier)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cn_works_yr_scope_tier ON cn_works(pub_year, scope_class, data_tier)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cn_works_jname_yr ON cn_works(journal_name, pub_year)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cn_wd_code ON cn_work_domains(domain_code)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cn_wt_code ON cn_work_topics(topic_code)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cn_wm_code ON cn_work_methods(method_code)")

        # Safe idempotent schema migrations for split journal org roles & metadata (v2.5.0)
        j_cols = {r[1] for r in conn.execute("PRAGMA table_info(cn_journals)").fetchall()}
        for col, ddl in [
            ("supervisor", "TEXT DEFAULT ''"),
            ("sponsor", "TEXT DEFAULT ''"),
            ("host_organization", "TEXT DEFAULT ''"),
            ("cn_number", "TEXT DEFAULT ''"),
            ("founded_year", "INTEGER DEFAULT 0"),
        ]:
            if col not in j_cols:
                conn.execute(f"ALTER TABLE cn_journals ADD COLUMN {col} {ddl}")

        now = _now()
        for j in CN_JOURNALS:
            conn.execute(
                """
                INSERT INTO cn_journals (
                    name, issn, cn_number, layer, core_tier, supervisor, sponsor, publisher, host_organization,
                    founded_year, enabled, note, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    issn = CASE WHEN excluded.issn != '' THEN excluded.issn ELSE cn_journals.issn END,
                    cn_number = CASE WHEN excluded.cn_number != '' THEN excluded.cn_number ELSE cn_journals.cn_number END,
                    core_tier = excluded.core_tier,
                    supervisor = excluded.supervisor,
                    sponsor = CASE WHEN excluded.sponsor != '' THEN excluded.sponsor ELSE cn_journals.sponsor END,
                    publisher = CASE WHEN excluded.publisher != '' THEN excluded.publisher ELSE cn_journals.publisher END,
                    host_organization = excluded.host_organization,
                    founded_year = CASE WHEN excluded.founded_year > 0 THEN excluded.founded_year ELSE cn_journals.founded_year END,
                    note = excluded.note,
                    updated_at = excluded.updated_at
                """,
                (
                    j["name"],
                    j.get("issn", ""),
                    j.get("cn_number", ""),
                    j["layer"],
                    j.get("core_tier", "专业刊"),
                    j.get("supervisor", ""),
                    j.get("sponsor", ""),
                    j.get("publisher", ""),
                    j.get("host_organization", ""),
                    int(j.get("founded_year") or 0),
                    j.get("note", ""),
                    now,
                    now,
                ),
            )

        # 《大学出版》 was renamed to 《现代出版》 (CN-L1); disable standalone entry so 49 active journals remain accurate
        conn.execute(
            """
            UPDATE cn_journals
            SET enabled = 0,
                note = '《现代出版》曾用名（已合并至《现代出版》，禁用独立同名项以防日文同名刊混入）',
                updated_at = ?
            WHERE name = '大学出版'
            """,
            (now,),
        )

        # Purge confirmed misattributions: Zenodo preprints misattributed to 《中国编辑》 and Japanese homonym 《大学出版》 records
        conn.execute("DELETE FROM cn_works WHERE journal_name = '中国编辑' AND lower(doi) LIKE '10.5281/zenodo.%'")
        jp_rows = conn.execute("SELECT id, title FROM cn_works WHERE journal_name = '大学出版'").fetchall()
        for jr in jp_rows:
            t_jp = jr["title"] or ""
            if any("\u3040" <= ch <= "\u30ff" for ch in t_jp):
                conn.execute("DELETE FROM cn_works WHERE id = ?", (jr["id"],))

        # Preserve both source records. Suppress a verified wrong-year duplicate only
        # when its matching issue record exists, even after a batch rollback.
        conn.execute("""
            CREATE VIEW IF NOT EXISTS cn_visible_works AS
            SELECT w.* FROM cn_works w
            WHERE CASE WHEN w.pub_year = 2005
                AND w.journal_name = '情报理论与实践'
                AND w.title = '数智赋能的创新生态系统构成及运行机制研究'
                AND w.cnki_url LIKE '%/10.16353/j.cnki.1000-7490.2023.03.001'
                THEN NOT EXISTS (
                    SELECT 1 FROM cn_works verified
                    WHERE verified.journal_name = w.journal_name AND verified.title = w.title
                      AND verified.authors_json = w.authors_json AND verified.pub_year = 2023
                      AND verified.issue = '3' AND verified.pages = '1-8'
                ) ELSE 1 END
        """)

        prev_ver_row = conn.execute("SELECT value FROM cn_meta WHERE key = 'workspace_version'").fetchone()
        prev_ver = prev_ver_row[0] if prev_ver_row else ""
        if prev_ver != CN_WORKSPACE_VERSION:
            # Compare numeric versions so 2.12 does not re-run the 2.6 migration.
            version = tuple(int(n) for n in prev_ver.split(".") if n.isdigit())
            conn.execute("""
                UPDATE cn_works SET pub_relevance='noise', scope_class='exclude_noise',
                       scope_reason='非研究条目（征文启事或编委会会议通知）', article_type='editorial_misc'
                WHERE (title LIKE '%征文启事' OR title LIKE '%编委会会议通知')
                  AND COALESCE(human_final_scope, '') = ''
            """)
            if version < (2, 1, 0):
                conn.execute(
                    "INSERT INTO cn_meta (key, value) VALUES ('needs_reclassify_v2', '1') ON CONFLICT(key) DO UPDATE SET value = '1'"
                )
            # Keep denormalized cn_works.core_tier synchronized with audited cn_journals.core_tier
            conn.execute(
                """
                UPDATE cn_works
                SET core_tier = (SELECT core_tier FROM cn_journals WHERE cn_journals.id = cn_works.journal_id)
                WHERE journal_id IS NOT NULL AND core_tier IS NOT
                    (SELECT core_tier FROM cn_journals WHERE cn_journals.id = cn_works.journal_id)
                """
            )
            # v2.6.0: separate unidentifiable (missing abstract / TOC / unparsed foreign source) from verified unfunded
            if version < (2, 6, 0):
                conn.execute(
                    """
                    UPDATE cn_works
                    SET fund_checked = 1
                    WHERE TRIM(fund_raw) != ''
                       OR (
                           data_tier = 'full_meta'
                           AND length(TRIM(abstract)) >= 15
                           AND import_batch_id IN (
                               SELECT id FROM cn_import_batches
                               WHERE source_format IN (
                                   'xlsx', 'csv', 'delimited_txt', 'cnki_refworks', 'cssci_txt',
                                   'cnki_custom_txt', 'ris', 'bibtex', 'zip_bundle', 'official_oa', 'official_oa_v23_seed'
                               )
                           )
                           AND lower(cnki_url) NOT LIKE '%ajcass.com%'
                       )
                    """
                )
                conn.execute(
                    """
                    UPDATE cn_works
                    SET fund_level = 'unknown'
                    WHERE fund_checked = 0 AND TRIM(fund_raw) = ''
                    """
                )
                conn.execute(
                    """
                    UPDATE cn_works
                    SET fund_level = 'unfunded'
                    WHERE fund_checked = 1 AND TRIM(fund_raw) = ''
                    """
                )
            conn.execute("DELETE FROM cn_analysis_cache")
        conn.execute(
            "INSERT INTO cn_meta (key, value) VALUES ('workspace_version', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (CN_WORKSPACE_VERSION,),
        )
