"""SQLite storage (independent data/frontier.db) for the publishing-studies frontier workspace."""

from __future__ import annotations

import gzip
import json
import os
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List

from .config import BOUNDARY_RULES_VERSION, JOURNALS, QUERY_PACK_VERSION, WORKSPACE_VERSION


def _sql_casefold(value: str | None) -> str:
    return (value or "").strip().casefold()


BASE_DIR = Path(__file__).resolve().parents[2]


def _get_data_dir() -> Path:
    return Path(os.getenv("GPI_DATA_DIR", str(BASE_DIR / "data")))


# Dynamic helpers so tests setting GPI_DATA_DIR before import (or across runs) always isolate cleanly.
DATA_DIR = _get_data_dir()
FRONTIER_DB_PATH = DATA_DIR / "frontier.db"
FRONTIER_BACKUP_DIR = DATA_DIR / "backups"
FRONTIER_RAW_DIR = DATA_DIR / "frontier_raw"


def ensure_frontier_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    FRONTIER_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    FRONTIER_RAW_DIR.mkdir(parents=True, exist_ok=True)


@contextmanager
def get_frontier_db() -> Iterator[sqlite3.Connection]:
    ensure_frontier_dirs()
    conn = sqlite3.connect(FRONTIER_DB_PATH, timeout=25.0)
    conn.row_factory = sqlite3.Row
    conn.create_function("CASEFOLD", 1, _sql_casefold, deterministic=True)
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 25000;")
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_frontier_db() -> None:
    ensure_frontier_dirs()
    with get_frontier_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS frontier_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS frontier_journals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                openalex_source_id TEXT NOT NULL UNIQUE,
                issn TEXT NOT NULL,
                name TEXT NOT NULL,
                name_zh TEXT NOT NULL DEFAULT '',
                layer TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS frontier_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                version TEXT NOT NULL,
                query_pack_version TEXT NOT NULL,
                taxonomy_version TEXT NOT NULL,
                boundary_rules_version TEXT NOT NULL,
                record_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS frontier_works (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                openalex_id TEXT NOT NULL UNIQUE,
                doi TEXT DEFAULT '',
                title TEXT NOT NULL,
                title_zh TEXT DEFAULT '',
                abstract TEXT DEFAULT '',
                abstract_zh TEXT DEFAULT '',
                publication_year INTEGER,
                publication_date TEXT,
                type TEXT NOT NULL DEFAULT 'article',
                source_id TEXT DEFAULT '',
                journal_id INTEGER,
                journal_name TEXT DEFAULT '',
                publisher_name TEXT DEFAULT '',
                publisher_group TEXT DEFAULT 'other',
                journal_country_code TEXT DEFAULT '',
                primary_topic_name TEXT DEFAULT '',
                primary_subfield TEXT DEFAULT '',
                primary_field TEXT DEFAULT '',
                primary_domain TEXT DEFAULT '',
                language TEXT DEFAULT '',
                is_oa INTEGER NOT NULL DEFAULT 0,
                oa_status TEXT DEFAULT '',
                oa_url TEXT DEFAULT '',
                apc_usd REAL,
                cited_by_count INTEGER NOT NULL DEFAULT 0,
                local_citation_count INTEGER NOT NULL DEFAULT 0,
                citation_snapshot_at TEXT,
                raw_metadata_path TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (journal_id) REFERENCES frontier_journals(id) ON DELETE SET NULL
            );

            CREATE INDEX IF NOT EXISTS idx_frontier_works_source
                ON frontier_works(source_id, publication_year);
            CREATE INDEX IF NOT EXISTS idx_frontier_works_year
                ON frontier_works(publication_year);
            CREATE INDEX IF NOT EXISTS idx_frontier_works_citations
                ON frontier_works(cited_by_count DESC);
            CREATE INDEX IF NOT EXISTS idx_frontier_works_local_cites
                ON frontier_works(local_citation_count DESC);

            CREATE TABLE IF NOT EXISTS frontier_authors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                openalex_author_id TEXT NOT NULL UNIQUE,
                orcid TEXT DEFAULT '',
                display_name TEXT NOT NULL,
                works_count INTEGER NOT NULL DEFAULT 0,
                cited_by_count INTEGER NOT NULL DEFAULT 0,
                last_synced_at TEXT
            );

            CREATE TABLE IF NOT EXISTS frontier_work_authors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                work_id INTEGER NOT NULL,
                author_id INTEGER NOT NULL,
                raw_author_name TEXT NOT NULL DEFAULT '',
                author_position TEXT DEFAULT '',
                is_corresponding INTEGER NOT NULL DEFAULT 0,
                raw_affiliation TEXT DEFAULT '',
                institution_name TEXT DEFAULT '',
                institution_country_code TEXT DEFAULT '',
                match_confidence REAL,
                FOREIGN KEY (work_id) REFERENCES frontier_works(id) ON DELETE CASCADE,
                FOREIGN KEY (author_id) REFERENCES frontier_authors(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_frontier_work_authors_work
                ON frontier_work_authors(work_id);
            CREATE INDEX IF NOT EXISTS idx_frontier_work_authors_author
                ON frontier_work_authors(author_id);
            CREATE INDEX IF NOT EXISTS idx_frontier_work_authors_country
                ON frontier_work_authors(institution_country_code);

            CREATE TABLE IF NOT EXISTS frontier_scope_classifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                work_id INTEGER NOT NULL UNIQUE,
                scope_class TEXT NOT NULL DEFAULT 'borderline',
                primary_object TEXT NOT NULL DEFAULT 'other',
                practice_problem TEXT NOT NULL DEFAULT '',
                evaluation_target TEXT NOT NULL DEFAULT 'none',
                evaluation_use TEXT NOT NULL DEFAULT 'other',
                practical_contribution TEXT NOT NULL DEFAULT '',
                evidence_quote TEXT NOT NULL DEFAULT '',
                confidence REAL NOT NULL DEFAULT 0.0,
                coder TEXT NOT NULL DEFAULT 'rule',
                review_status TEXT NOT NULL DEFAULT 'pending',
                rules_version TEXT NOT NULL,
                rule_a_hits_json TEXT NOT NULL DEFAULT '[]',
                rule_b_hits_json TEXT NOT NULL DEFAULT '[]',
                rule_c_hits_json TEXT NOT NULL DEFAULT '[]',
                rule_suggested_scope TEXT NOT NULL DEFAULT 'borderline',
                human_final_scope TEXT,
                human_override_reason TEXT DEFAULT '',
                human_reviewed_by TEXT DEFAULT '',
                human_reviewed_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (work_id) REFERENCES frontier_works(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_frontier_scope_effective
                ON frontier_scope_classifications(scope_class, rule_suggested_scope, human_final_scope);

            CREATE TABLE IF NOT EXISTS frontier_work_topics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                work_id INTEGER NOT NULL,
                topic_code TEXT NOT NULL,
                topic_name TEXT NOT NULL,
                confidence REAL NOT NULL DEFAULT 0.0,
                method TEXT NOT NULL DEFAULT 'phrase_rule',
                created_at TEXT NOT NULL,
                UNIQUE (work_id, topic_code),
                FOREIGN KEY (work_id) REFERENCES frontier_works(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_frontier_work_topics_code
                ON frontier_work_topics(topic_code, work_id);

            CREATE TABLE IF NOT EXISTS frontier_work_domains (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                work_id INTEGER NOT NULL,
                domain_code TEXT NOT NULL,
                domain_name TEXT NOT NULL,
                confidence REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL,
                UNIQUE (work_id, domain_code),
                FOREIGN KEY (work_id) REFERENCES frontier_works(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_frontier_work_domains_code
                ON frontier_work_domains(domain_code, work_id);

            CREATE TABLE IF NOT EXISTS frontier_work_methods (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                work_id INTEGER NOT NULL,
                method_code TEXT NOT NULL,
                method_name TEXT NOT NULL,
                confidence REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL,
                UNIQUE (work_id, method_code),
                FOREIGN KEY (work_id) REFERENCES frontier_works(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_frontier_work_methods_code
                ON frontier_work_methods(method_code, work_id);

            CREATE TABLE IF NOT EXISTS frontier_research_orientations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                work_id INTEGER NOT NULL,
                orientation TEXT NOT NULL,
                is_primary INTEGER NOT NULL DEFAULT 1,
                confidence REAL NOT NULL DEFAULT 0.0,
                evidence_quote TEXT DEFAULT '',
                coder TEXT NOT NULL DEFAULT 'rule',
                review_status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                UNIQUE (work_id, orientation),
                FOREIGN KEY (work_id) REFERENCES frontier_works(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS frontier_work_study_countries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                work_id INTEGER NOT NULL,
                country_code TEXT NOT NULL,
                region_code TEXT NOT NULL DEFAULT 'other',
                analytical_group TEXT NOT NULL DEFAULT 'other_or_unspecified',
                evidence_term TEXT NOT NULL DEFAULT '',
                confidence REAL NOT NULL DEFAULT 0.7,
                method TEXT NOT NULL DEFAULT 'gazetteer',
                created_at TEXT NOT NULL,
                UNIQUE (work_id, country_code),
                FOREIGN KEY (work_id) REFERENCES frontier_works(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_frontier_study_countries_code
                ON frontier_work_study_countries(country_code, work_id);

            CREATE TABLE IF NOT EXISTS frontier_work_theories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                work_id INTEGER NOT NULL,
                theory_code TEXT NOT NULL,
                theory_name TEXT NOT NULL,
                source_discipline TEXT NOT NULL DEFAULT '',
                matched_terms_json TEXT NOT NULL DEFAULT '[]',
                confidence REAL NOT NULL DEFAULT 0.7,
                created_at TEXT NOT NULL,
                UNIQUE (work_id, theory_code),
                FOREIGN KEY (work_id) REFERENCES frontier_works(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_frontier_work_theories_code
                ON frontier_work_theories(theory_code, work_id);

            CREATE TABLE IF NOT EXISTS frontier_citation_edges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                citing_work_id INTEGER NOT NULL,
                cited_openalex_id TEXT NOT NULL,
                cited_work_id INTEGER,
                citation_snapshot_at TEXT,
                created_at TEXT NOT NULL,
                UNIQUE (citing_work_id, cited_openalex_id),
                FOREIGN KEY (citing_work_id) REFERENCES frontier_works(id) ON DELETE CASCADE,
                FOREIGN KEY (cited_work_id) REFERENCES frontier_works(id) ON DELETE SET NULL
            );

            CREATE INDEX IF NOT EXISTS idx_frontier_citation_cited
                ON frontier_citation_edges(cited_openalex_id);
            CREATE INDEX IF NOT EXISTS idx_frontier_citation_local
                ON frontier_citation_edges(cited_work_id);

            CREATE TABLE IF NOT EXISTS frontier_external_works (
                openalex_id TEXT PRIMARY KEY,
                doi TEXT DEFAULT '',
                title TEXT NOT NULL DEFAULT '',
                publication_year INTEGER,
                source_name TEXT DEFAULT '',
                primary_topic_name TEXT DEFAULT '',
                primary_subfield TEXT DEFAULT '',
                primary_field TEXT DEFAULT '',
                primary_domain TEXT DEFAULT '',
                cited_by_count INTEGER NOT NULL DEFAULT 0,
                authors_short TEXT DEFAULT '',
                enriched_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_frontier_ext_field
                ON frontier_external_works(primary_field);
            CREATE INDEX IF NOT EXISTS idx_frontier_ext_field_sub
                ON frontier_external_works(primary_field, primary_subfield);

            CREATE TABLE IF NOT EXISTS frontier_outflow_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                snapshot_id INTEGER,
                target_field TEXT NOT NULL,
                target_domain TEXT DEFAULT '',
                granularity TEXT NOT NULL DEFAULT 'field',
                parent_field TEXT NOT NULL DEFAULT '',
                citing_works_count INTEGER NOT NULL DEFAULT 0,
                sampled_source_works INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS frontier_screening_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                work_id INTEGER NOT NULL,
                from_stage TEXT NOT NULL,
                to_stage TEXT NOT NULL,
                decision TEXT NOT NULL,
                reason TEXT NOT NULL DEFAULT '',
                decider_type TEXT NOT NULL DEFAULT 'rule',
                decider_id TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (work_id) REFERENCES frontier_works(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS frontier_prisma_flows (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                snapshot_id INTEGER,
                stage_order INTEGER NOT NULL,
                stage_name TEXT NOT NULL,
                input_count INTEGER NOT NULL DEFAULT 0,
                excluded_count INTEGER NOT NULL DEFAULT 0,
                output_count INTEGER NOT NULL DEFAULT 0,
                exclusion_reasons_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS frontier_sync_checkpoints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL,
                query_key TEXT NOT NULL,
                cursor TEXT DEFAULT '',
                fetched INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'pending',
                last_run_at TEXT,
                error TEXT DEFAULT '',
                UNIQUE (source_id, query_key)
            );

            CREATE TABLE IF NOT EXISTS frontier_analysis_cache (
                cache_key TEXT PRIMARY KEY,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

        # Safe forward migrations for existing Phase 1 DBs
        _ensure_column(conn, "frontier_works", "publisher_name", "TEXT DEFAULT ''")
        _ensure_column(conn, "frontier_works", "publisher_group", "TEXT DEFAULT 'other'")
        _ensure_column(conn, "frontier_works", "journal_country_code", "TEXT DEFAULT ''")
        _ensure_column(conn, "frontier_works", "primary_topic_name", "TEXT DEFAULT ''")
        _ensure_column(conn, "frontier_works", "primary_subfield", "TEXT DEFAULT ''")
        _ensure_column(conn, "frontier_works", "primary_field", "TEXT DEFAULT ''")
        _ensure_column(conn, "frontier_works", "primary_domain", "TEXT DEFAULT ''")
        _ensure_column(conn, "frontier_outflow_stats", "granularity", "TEXT NOT NULL DEFAULT 'field'")
        _ensure_column(conn, "frontier_outflow_stats", "parent_field", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "frontier_journals", "eissn", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "frontier_journals", "legacy_issns_json", "TEXT NOT NULL DEFAULT '[]'")
        _ensure_column(conn, "frontier_journals", "owner", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "frontier_journals", "publisher", "TEXT NOT NULL DEFAULT ''")

        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        for journal in JOURNALS:
            conn.execute(
                """
                INSERT INTO frontier_journals
                    (openalex_source_id, issn, eissn, legacy_issns_json, name, name_zh, owner, publisher, layer, enabled, note, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(openalex_source_id) DO UPDATE SET
                    issn = excluded.issn,
                    eissn = excluded.eissn,
                    legacy_issns_json = excluded.legacy_issns_json,
                    name = excluded.name,
                    name_zh = excluded.name_zh,
                    owner = excluded.owner,
                    publisher = excluded.publisher,
                    layer = excluded.layer,
                    enabled = excluded.enabled,
                    note = excluded.note,
                    updated_at = excluded.updated_at
                """,
                (
                    journal["openalex_source_id"],
                    journal["issn"],
                    journal.get("eissn", ""),
                    json.dumps(journal.get("legacy_issns") or [], ensure_ascii=False),
                    journal["name"],
                    journal.get("name_zh", ""),
                    journal.get("owner", ""),
                    journal.get("publisher", ""),
                    journal["layer"],
                    int(journal.get("enabled", 1)),
                    journal.get("note", ""),
                    now,
                    now,
                ),
            )
        # Keep official title casing synchronized on existing Insights records
        conn.execute(
            "UPDATE frontier_works SET journal_name = 'Insights: the UKSG journal' WHERE source_id = 'S2738164666' AND journal_name = 'Insights: The UKSG Journal'"
        )

        meta = {
            "workspace_version": WORKSPACE_VERSION,
            "boundary_rules_version": BOUNDARY_RULES_VERSION,
            "query_pack_version": QUERY_PACK_VERSION,
            "default_scope_mode": "filtered",
            "default_from_year": "2016",
            "default_to_year": "2026",
            "default_geography_scheme": "china_separate",
        }
        for key, value in meta.items():
            conn.execute(
                "INSERT INTO frontier_meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

        # Initialize J-STAGE Japan tables & seed the 10 verified Japanese journals inside frontier.db
        from .jstage import init_jstage_schema_and_seed

        init_jstage_schema_and_seed(conn)


def create_frontier_snapshot(record_count: int = 0) -> int:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with get_frontier_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO frontier_snapshots
                (version, query_pack_version, taxonomy_version, boundary_rules_version, record_count, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (WORKSPACE_VERSION, QUERY_PACK_VERSION, WORKSPACE_VERSION, BOUNDARY_RULES_VERSION, record_count, now),
        )
        return int(cur.lastrowid)


def create_frontier_backup(keep_count: int = 14) -> Dict[str, Any]:
    ensure_frontier_dirs()
    if not FRONTIER_DB_PATH.exists():
        return {"filename": "", "size_kb": 0, "created_at": "", "pruned": 0, "total_backups": 0}
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    raw_tmp = FRONTIER_BACKUP_DIR / f"frontier_{ts}.db"
    gz_path = FRONTIER_BACKUP_DIR / f"frontier_{ts}.db.gz"
    src = sqlite3.connect(FRONTIER_DB_PATH, timeout=25.0)
    dst = sqlite3.connect(raw_tmp)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    try:
        with open(raw_tmp, "rb") as f_in, gzip.open(gz_path, "wb", compresslevel=6) as f_out:
            shutil.copyfileobj(f_in, f_out)
        try:
            os.chmod(gz_path, 0o600)
        except OSError:
            pass
    finally:
        raw_tmp.unlink(missing_ok=True)

    all_backups = sorted(
        FRONTIER_BACKUP_DIR.glob("frontier_*.db.gz"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    pruned = 0
    for old in all_backups[keep_count:]:
        try:
            old.unlink(missing_ok=True)
            pruned += 1
        except Exception:
            pass
    stat = gz_path.stat()
    return {
        "filename": gz_path.name,
        "size_kb": round(stat.st_size / 1024.0, 1),
        "created_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "pruned": pruned,
        "total_backups": min(len(all_backups), keep_count),
    }


def list_frontier_backups() -> List[Dict[str, Any]]:
    ensure_frontier_dirs()
    out: List[Dict[str, Any]] = []
    for p in sorted(FRONTIER_BACKUP_DIR.glob("frontier_*.db.gz"), key=lambda x: x.stat().st_mtime, reverse=True):
        st = p.stat()
        out.append(
            {
                "filename": p.name,
                "size_kb": round(st.st_size / 1024.0, 1),
                "created_at": datetime.fromtimestamp(st.st_mtime, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            }
        )
    return out


def get_frontier_meta() -> Dict[str, str]:
    with get_frontier_db() as conn:
        rows = conn.execute("SELECT key, value FROM frontier_meta").fetchall()
    return {r["key"]: r["value"] for r in rows}
