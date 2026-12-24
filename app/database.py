import gzip
import os
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("GPI_DATA_DIR", BASE_DIR / "data"))
PDF_DIR = DATA_DIR / "pdfs"
BACKUP_DIR = DATA_DIR / "backups"
DB_PATH = DATA_DIR / "intel.db"


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)


@contextmanager
def get_db():
    ensure_dirs()
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 15000;")
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS publishers (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                name_zh TEXT NOT NULL,
                parent_group TEXT DEFAULT '',
                sector TEXT NOT NULL, -- STM, TRADE, EDUCATION
                hq_country TEXT DEFAULT '',
                currency TEXT DEFAULT 'USD',
                fiscal_year_end TEXT DEFAULT '12-31',
                ir_url TEXT DEFAULT '',
                rss_url TEXT DEFAULT '',
                description TEXT DEFAULT '',
                keywords TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS segments (
                id TEXT PRIMARY KEY,
                publisher_id TEXT NOT NULL,
                raw_name TEXT NOT NULL,
                standard_category TEXT NOT NULL,
                core_products TEXT DEFAULT '',
                revenue_note TEXT DEFAULT '',
                strategic_focus TEXT DEFAULT '',
                status TEXT DEFAULT 'active',
                FOREIGN KEY (publisher_id) REFERENCES publishers(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS rss_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                url TEXT NOT NULL UNIQUE,
                publisher_id TEXT DEFAULT '',
                default_sector TEXT DEFAULT 'STM',
                enabled INTEGER DEFAULT 1,
                last_fetched_at TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                publisher_id TEXT NOT NULL,
                title TEXT NOT NULL,
                fiscal_year TEXT DEFAULT '',
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                page_count INTEGER DEFAULT 0,
                uploaded_at TEXT NOT NULL,
                notes TEXT DEFAULT '',
                FOREIGN KEY (publisher_id) REFERENCES publishers(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS document_pages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL,
                page_number INTEGER NOT NULL,
                cleaned_text TEXT NOT NULL,
                detected_topics TEXT DEFAULT '',
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS economics_revisions (
                event_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                payload TEXT NOT NULL,
                withdrawn INTEGER NOT NULL DEFAULT 0,
                updated TEXT NOT NULL,
                PRIMARY KEY (event_id, version)
            );

            CREATE TABLE IF NOT EXISTS intelligence_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                publisher_id TEXT NOT NULL,
                segment_id TEXT DEFAULT '',
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                category TEXT NOT NULL, -- RESEARCH_EVAL, OA, AI, INTEGRITY, MA_REORG, FINANCIAL
                event_date TEXT NOT NULL,
                tags TEXT DEFAULT '',
                source_type TEXT DEFAULT 'RSS', -- RSS, ANNUAL_REPORT, MANUAL
                source_title TEXT DEFAULT '',
                source_url TEXT DEFAULT '',
                document_id INTEGER,
                page_number INTEGER,
                evidence_quote TEXT DEFAULT '',
                verified INTEGER DEFAULT 0,
                starred INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (publisher_id) REFERENCES publishers(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS fetch_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_at TEXT NOT NULL,
                trigger_type TEXT DEFAULT 'MANUAL',
                sources_checked INTEGER DEFAULT 0,
                new_items INTEGER DEFAULT 0,
                status TEXT DEFAULT 'OK',
                message TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS lifecycle_matrix (
                publisher_id TEXT PRIMARY KEY,
                discovery TEXT DEFAULT '',
                writing_preprint TEXT DEFAULT '',
                submission_review TEXT DEFAULT '',
                publishing_platform TEXT DEFAULT '',
                research_evaluation TEXT DEFAULT '',
                cris_ai_workflow TEXT DEFAULT '',
                FOREIGN KEY (publisher_id) REFERENCES publishers(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS governance_profiles (
                publisher_id TEXT PRIMARY KEY,
                ai_licensing_stance TEXT DEFAULT '',
                ai_author_policy TEXT DEFAULT '',
                oa_ta_strategy TEXT DEFAULT '',
                eval_reform_stance TEXT DEFAULT '',
                integrity_measures TEXT DEFAULT '',
                FOREIGN KEY (publisher_id) REFERENCES publishers(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS short_drama_profiles (
                publisher_id TEXT PRIMARY KEY,
                group_type TEXT NOT NULL DEFAULT 'STATE_GROUP', -- STATE_GROUP, TRAD_PRESS, PRIVATE_BOOK, DIGITAL_BENCHMARK
                entry_mode TEXT DEFAULT '',
                stage TEXT NOT NULL DEFAULT 'EXPLORING', -- SCALED, PILOT, EXPLORING, WATCHING
                representative_works TEXT DEFAULT '',
                platforms TEXT DEFAULT '',
                monetization TEXT DEFAULT '',
                ai_usage TEXT DEFAULT '',
                financial_note TEXT DEFAULT '',
                source_note TEXT DEFAULT '',
                updated_at TEXT DEFAULT '',
                FOREIGN KEY (publisher_id) REFERENCES publishers(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS vertical_profiles (
                track TEXT NOT NULL DEFAULT 'SHORT_DRAMA', -- SHORT_DRAMA, WEB_FICTION, GAMING
                publisher_id TEXT NOT NULL,
                group_type TEXT NOT NULL DEFAULT 'STATE_GROUP', -- STATE_GROUP, TRAD_PRESS, PRIVATE_BOOK, DIGITAL_BENCHMARK, GAME_BENCHMARK
                entry_mode TEXT DEFAULT '',
                stage TEXT NOT NULL DEFAULT 'EXPLORING', -- SCALED, PILOT, EXPLORING, WATCHING
                representative_works TEXT DEFAULT '',
                platforms TEXT DEFAULT '',
                monetization TEXT DEFAULT '',
                ai_usage TEXT DEFAULT '',
                financial_note TEXT DEFAULT '',
                source_note TEXT DEFAULT '',
                updated_at TEXT DEFAULT '',
                PRIMARY KEY (track, publisher_id),
                FOREIGN KEY (publisher_id) REFERENCES publishers(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_vertical_profiles_track ON vertical_profiles(track);

            CREATE TABLE IF NOT EXISTS segment_financials (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                publisher_id TEXT NOT NULL,
                fiscal_year TEXT NOT NULL,
                segment_name TEXT NOT NULL,
                revenue_usd_m REAL DEFAULT 0,
                share_pct REAL DEFAULT 0,
                margin_pct REAL,
                is_estimate INTEGER DEFAULT 1,
                note TEXT DEFAULT '',
                FOREIGN KEY (publisher_id) REFERENCES publishers(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS saved_journals (
                user_id INTEGER NOT NULL DEFAULT 0,
                id TEXT NOT NULL,
                issn_l TEXT DEFAULT '',
                name TEXT NOT NULL,
                publisher TEXT DEFAULT '',
                country_code TEXT DEFAULT '',
                is_oa INTEGER DEFAULT 0,
                is_in_doaj INTEGER DEFAULT 0,
                apc_usd INTEGER,
                works_count INTEGER DEFAULT 0,
                cited_by_count INTEGER DEFAULT 0,
                two_yr_mean_citedness REAL DEFAULT 0,
                h_index INTEGER DEFAULT 0,
                homepage_url TEXT DEFAULT '',
                saved_at TEXT NOT NULL,
                PRIMARY KEY (user_id, id)
            );

            CREATE TABLE IF NOT EXISTS saved_papers (
                user_id INTEGER NOT NULL DEFAULT 0,
                id TEXT NOT NULL,
                doi TEXT DEFAULT '',
                title TEXT NOT NULL,
                publication_year INTEGER,
                publication_date TEXT DEFAULT '',
                journal_name TEXT DEFAULT '',
                publisher_name TEXT DEFAULT '',
                authors TEXT DEFAULT '',
                cited_by_count INTEGER DEFAULT 0,
                is_oa INTEGER DEFAULT 0,
                oa_status TEXT DEFAULT '',
                oa_url TEXT DEFAULT '',
                abstract TEXT DEFAULT '',
                saved_at TEXT NOT NULL,
                folder_id INTEGER DEFAULT NULL,
                user_tags TEXT DEFAULT '',
                user_note TEXT DEFAULT '',
                referenced_works TEXT DEFAULT '',
                refs_synced INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, id)
            );

            CREATE TABLE IF NOT EXISTS analysis_cache (
                item_key TEXT PRIMARY KEY,
                title_zh TEXT DEFAULT '',
                abstract_zh TEXT DEFAULT '',
                research_topic TEXT DEFAULT '',
                main_content TEXT DEFAULT '',
                methodology TEXT DEFAULT '',
                engine_mode TEXT DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS curated_journals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                name_zh TEXT DEFAULT '',
                issn TEXT DEFAULT '',
                index_type TEXT NOT NULL, -- ESCI, SSCI, AHCI, DOAJ
                discipline TEXT NOT NULL, -- PUBLISHING, COMM, LIS, POLICY_ED, HSS
                publisher TEXT DEFAULT '',
                note TEXT DEFAULT '',
                columns_info TEXT DEFAULT '',
                impact_factor TEXT DEFAULT '',
                h_index INTEGER DEFAULT 0,
                jcr_if TEXT DEFAULT '',
                jcr_year TEXT DEFAULT '',
                jcr_quartile TEXT DEFAULT '',
                verification_status TEXT DEFAULT 'openalex_verified',
                verified_at TEXT DEFAULT '',
                mjl_url TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                nickname TEXT DEFAULT '',
                role TEXT DEFAULT 'user',
                is_active INTEGER DEFAULT 1,
                is_vip INTEGER DEFAULT 0,
                vip_expires_at TEXT DEFAULT '',
                vip_note TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                last_login_at TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS vip_email_grants (
                email TEXT PRIMARY KEY,
                expires_at TEXT DEFAULT '',
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS email_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL,
                code TEXT NOT NULL,
                purpose TEXT DEFAULT 'register',
                expires_at INTEGER NOT NULL,
                used INTEGER DEFAULT 0,
                attempts INTEGER DEFAULT 0,
                created_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS user_starred_intel (
                user_id INTEGER NOT NULL,
                intel_id INTEGER NOT NULL,
                starred_at TEXT NOT NULL,
                PRIMARY KEY (user_id, intel_id),
                FOREIGN KEY (intel_id) REFERENCES intelligence_items(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_user_starred_intel_user ON user_starred_intel(user_id);

            CREATE TABLE IF NOT EXISTS article_cache (
                intel_id INTEGER PRIMARY KEY,
                resolved_url TEXT DEFAULT '',
                title TEXT DEFAULT '',
                title_zh TEXT DEFAULT '',
                paragraphs_json TEXT DEFAULT '[]',
                paragraphs_zh_json TEXT DEFAULT '{}',
                translate_engine TEXT DEFAULT '',
                word_count INTEGER DEFAULT 0,
                fetch_status TEXT DEFAULT 'ok',
                fetched_at TEXT NOT NULL,
                FOREIGN KEY (intel_id) REFERENCES intelligence_items(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS user_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                user_id INTEGER,
                visitor_hash TEXT DEFAULT '',
                detail TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_user_events_created_at ON user_events(created_at);
            CREATE INDEX IF NOT EXISTS idx_user_events_type ON user_events(event_type);

            CREATE TABLE IF NOT EXISTS paper_folders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL DEFAULT 0,
                name TEXT NOT NULL,
                color TEXT DEFAULT '#bf462b',
                created_at TEXT NOT NULL,
                UNIQUE(user_id, name)
            );
            """
        )
        # Safe migration for existing production SQLite databases
        cols = [r[1] for r in conn.execute("PRAGMA table_info(curated_journals)").fetchall()]
        migrations = [
            ("columns_info", "TEXT DEFAULT ''"),
            ("impact_factor", "TEXT DEFAULT ''"),
            ("h_index", "INTEGER DEFAULT 0"),
            ("jcr_if", "TEXT DEFAULT ''"),
            ("jcr_year", "TEXT DEFAULT ''"),
            ("jcr_quartile", "TEXT DEFAULT ''"),
            ("verification_status", "TEXT DEFAULT 'openalex_verified'"),
            ("verified_at", "TEXT DEFAULT ''"),
            ("mjl_url", "TEXT DEFAULT ''"),
        ]
        for col_name, col_def in migrations:
            if col_name not in cols:
                conn.execute(f"ALTER TABLE curated_journals ADD COLUMN {col_name} {col_def}")

        sp_cols = [r[1] for r in conn.execute("PRAGMA table_info(saved_papers)").fetchall()]
        sp_migrations = [
            ("folder_id", "INTEGER DEFAULT NULL"),
            ("user_tags", "TEXT DEFAULT ''"),
            ("user_note", "TEXT DEFAULT ''"),
            ("referenced_works", "TEXT DEFAULT ''"),
            ("refs_synced", "INTEGER DEFAULT 0"),
        ]
        for col_name, col_def in sp_migrations:
            if col_name not in sp_cols:
                conn.execute(f"ALTER TABLE saved_papers ADD COLUMN {col_name} {col_def}")

        # Multi-user isolation migration: rebuild legacy shared tables with composite (user_id, id) PK
        # Existing production items are migrated cleanly to owner account (nickname/email '842156', else earliest user).
        _migrate_user_scoped_library_tables(conn)

        # Email code attempts column migration
        ec_cols = [r[1] for r in conn.execute("PRAGMA table_info(email_codes)").fetchall()]
        if "attempts" not in ec_cols:
            conn.execute("ALTER TABLE email_codes ADD COLUMN attempts INTEGER DEFAULT 0")

        # Users VIP columns migration
        u_cols = [r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
        for col_name, col_def in [
            ("is_vip", "INTEGER DEFAULT 0"),
            ("vip_expires_at", "TEXT DEFAULT ''"),
            ("vip_note", "TEXT DEFAULT ''"),
        ]:
            if col_name not in u_cols:
                conn.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")

        # Article cache bilingual translation columns migration
        ac_cols = [r[1] for r in conn.execute("PRAGMA table_info(article_cache)").fetchall()]
        for col_name, col_def in [
            ("title_zh", "TEXT DEFAULT ''"),
            ("paragraphs_zh_json", "TEXT DEFAULT '{}'"),
            ("translate_engine", "TEXT DEFAULT ''"),
        ]:
            if col_name not in ac_cols:
                conn.execute(f"ALTER TABLE article_cache ADD COLUMN {col_name} {col_def}")

        # One-time migration of legacy short_drama_profiles into unified vertical_profiles
        vp_migrated = conn.execute(
            "SELECT value FROM app_settings WHERE key = 'migrated_vertical_profiles_v1'"
        ).fetchone()
        if not vp_migrated:
            conn.execute(
                """
                INSERT OR IGNORE INTO vertical_profiles (
                    track, publisher_id, group_type, entry_mode, stage, representative_works,
                    platforms, monetization, ai_usage, financial_note, source_note, updated_at
                )
                SELECT 'SHORT_DRAMA', publisher_id, group_type, entry_mode, stage, representative_works,
                       platforms, monetization, ai_usage, financial_note, source_note, updated_at
                FROM short_drama_profiles
                """
            )
            conn.execute(
                "INSERT OR REPLACE INTO app_settings (key, value) VALUES ('migrated_vertical_profiles_v1', '1')"
            )

        # One-time migration of legacy global intelligence_items.starred=1 to owner account
        starred_migrated = conn.execute(
            "SELECT value FROM app_settings WHERE key = 'migrated_user_starred_intel'"
        ).fetchone()
        if not starred_migrated:
            legacy_uid = _resolve_legacy_owner_uid(conn)
            if legacy_uid > 0:
                now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
                conn.execute(
                    """
                    INSERT OR IGNORE INTO user_starred_intel (user_id, intel_id, starred_at)
                    SELECT ?, id, ? FROM intelligence_items WHERE starred = 1
                    """,
                    (legacy_uid, now_str),
                )
            conn.execute(
                "INSERT INTO app_settings (key, value) VALUES ('migrated_user_starred_intel', '1') "
                "ON CONFLICT(key) DO UPDATE SET value = '1'"
            )


def create_sqlite_backup(keep_count: int = 14) -> Dict[str, Any]:
    """Create an online hot SQLite snapshot (WAL-safe via sqlite3.backup) compressed with gzip."""
    ensure_dirs()
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    raw_tmp = BACKUP_DIR / f"intel_{ts}.db"
    gz_path = BACKUP_DIR / f"intel_{ts}.db.gz"
    src = sqlite3.connect(DB_PATH, timeout=20.0)
    dst = sqlite3.connect(raw_tmp)
    try:
        src.backup(dst)
        # Sanitize backup copy: strip any legacy session_secret and expired/used email OTP codes
        now_ts = int(datetime.now(timezone.utc).timestamp())
        dst.execute("DELETE FROM app_settings WHERE key = 'session_secret'")
        dst.execute("DELETE FROM email_codes WHERE used = 1 OR expires_at < ?", (now_ts,))
        dst.commit()
    finally:
        dst.close()
        src.close()
    # Also prune stale OTP records in live DB
    try:
        with get_db() as conn:
            conn.execute("DELETE FROM email_codes WHERE used = 1 OR expires_at < ?", (int(datetime.now(timezone.utc).timestamp()),))
    except Exception:
        pass
    try:
        with open(raw_tmp, "rb") as f_in, gzip.open(gz_path, "wb", compresslevel=6) as f_out:
            shutil.copyfileobj(f_in, f_out)
        try:
            os.chmod(gz_path, 0o600)
        except OSError:
            pass
    finally:
        raw_tmp.unlink(missing_ok=True)

    # Retain the newest `keep_count` backups
    all_backups = sorted(BACKUP_DIR.glob("intel_*.db.gz"), key=lambda p: p.stat().st_mtime, reverse=True)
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


def list_sqlite_backups() -> List[Dict[str, Any]]:
    ensure_dirs()
    out: List[Dict[str, Any]] = []
    for p in sorted(BACKUP_DIR.glob("intel_*.db.gz"), key=lambda x: x.stat().st_mtime, reverse=True):
        st = p.stat()
        out.append(
            {
                "filename": p.name,
                "size_kb": round(st.st_size / 1024.0, 1),
                "created_at": datetime.fromtimestamp(st.st_mtime, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            }
        )
    return out


def _resolve_legacy_owner_uid(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        """
        SELECT id FROM users
        WHERE nickname = '842156'
           OR LOWER(email) LIKE '842156@%'
        ORDER BY id ASC
        LIMIT 1
        """
    ).fetchone()
    if row:
        return int(row[0])
    row = conn.execute("SELECT id FROM users ORDER BY id ASC LIMIT 1").fetchone()
    return int(row[0]) if row else 0


def _migrate_user_scoped_library_tables(conn: sqlite3.Connection) -> None:
    sj_cols = [r[1] for r in conn.execute("PRAGMA table_info(saved_journals)").fetchall()]
    pf_cols = [r[1] for r in conn.execute("PRAGMA table_info(paper_folders)").fetchall()]
    sp_cols = [r[1] for r in conn.execute("PRAGMA table_info(saved_papers)").fetchall()]

    if "user_id" not in sj_cols or "user_id" not in pf_cols or "user_id" not in sp_cols:
        legacy_uid = _resolve_legacy_owner_uid(conn)

        if "user_id" not in sj_cols:
            conn.execute(
                """
                CREATE TABLE saved_journals_v2 (
                    user_id INTEGER NOT NULL DEFAULT 0,
                    id TEXT NOT NULL,
                    issn_l TEXT DEFAULT '',
                    name TEXT NOT NULL,
                    publisher TEXT DEFAULT '',
                    country_code TEXT DEFAULT '',
                    is_oa INTEGER DEFAULT 0,
                    is_in_doaj INTEGER DEFAULT 0,
                    apc_usd INTEGER,
                    works_count INTEGER DEFAULT 0,
                    cited_by_count INTEGER DEFAULT 0,
                    two_yr_mean_citedness REAL DEFAULT 0,
                    h_index INTEGER DEFAULT 0,
                    homepage_url TEXT DEFAULT '',
                    saved_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, id)
                )
                """
            )
            conn.execute(
                """
                INSERT INTO saved_journals_v2
                (user_id, id, issn_l, name, publisher, country_code, is_oa, is_in_doaj, apc_usd,
                 works_count, cited_by_count, two_yr_mean_citedness, h_index, homepage_url, saved_at)
                SELECT ?, id, issn_l, name, publisher, country_code, is_oa, is_in_doaj, apc_usd,
                       works_count, cited_by_count, two_yr_mean_citedness, h_index, homepage_url, saved_at
                FROM saved_journals
                """,
                (legacy_uid,),
            )
            conn.execute("DROP TABLE saved_journals")
            conn.execute("ALTER TABLE saved_journals_v2 RENAME TO saved_journals")

        if "user_id" not in pf_cols:
            conn.execute(
                """
                CREATE TABLE paper_folders_v2 (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT 0,
                    name TEXT NOT NULL,
                    color TEXT DEFAULT '#bf462b',
                    created_at TEXT NOT NULL,
                    UNIQUE(user_id, name)
                )
                """
            )
            conn.execute(
                """
                INSERT INTO paper_folders_v2 (id, user_id, name, color, created_at)
                SELECT id, ?, name, color, created_at
                FROM paper_folders
                """,
                (legacy_uid,),
            )
            conn.execute("DROP TABLE paper_folders")
            conn.execute("ALTER TABLE paper_folders_v2 RENAME TO paper_folders")

        if "user_id" not in sp_cols:
            conn.execute(
                """
                CREATE TABLE saved_papers_v2 (
                    user_id INTEGER NOT NULL DEFAULT 0,
                    id TEXT NOT NULL,
                    doi TEXT DEFAULT '',
                    title TEXT NOT NULL,
                    publication_year INTEGER,
                    publication_date TEXT DEFAULT '',
                    journal_name TEXT DEFAULT '',
                    publisher_name TEXT DEFAULT '',
                    authors TEXT DEFAULT '',
                    cited_by_count INTEGER DEFAULT 0,
                    is_oa INTEGER DEFAULT 0,
                    oa_status TEXT DEFAULT '',
                    oa_url TEXT DEFAULT '',
                    abstract TEXT DEFAULT '',
                    saved_at TEXT NOT NULL,
                    folder_id INTEGER DEFAULT NULL,
                    user_tags TEXT DEFAULT '',
                    user_note TEXT DEFAULT '',
                    referenced_works TEXT DEFAULT '',
                    refs_synced INTEGER DEFAULT 0,
                    PRIMARY KEY (user_id, id)
                )
                """
            )
            conn.execute(
                """
                INSERT INTO saved_papers_v2
                (user_id, id, doi, title, publication_year, publication_date, journal_name,
                 publisher_name, authors, cited_by_count, is_oa, oa_status, oa_url, abstract,
                 saved_at, folder_id, user_tags, user_note, referenced_works, refs_synced)
                SELECT ?, id, doi, title, publication_year, publication_date, journal_name,
                       publisher_name, authors, cited_by_count, is_oa, oa_status, oa_url, abstract,
                       saved_at, folder_id, user_tags, user_note, referenced_works, refs_synced
                FROM saved_papers
                """,
                (legacy_uid,),
            )
            conn.execute("DROP TABLE saved_papers")
            conn.execute("ALTER TABLE saved_papers_v2 RENAME TO saved_papers")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_saved_journals_user ON saved_journals(user_id, saved_at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_paper_folders_user ON paper_folders(user_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_saved_papers_user ON saved_papers(user_id, saved_at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_saved_papers_user_folder ON saved_papers(user_id, folder_id)")
