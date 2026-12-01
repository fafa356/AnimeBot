import aiosqlite

DB_PATH="anime_bot.db"
_db: aiosqlite.Connection | None = None

async def get_db() -> aiosqlite.Connection:
    global _db
    db = _db
    if db is None:
        db = await aiosqlite.connect(DB_PATH)
        await db.execute("PRAGMA foreign_keys = ON")
        await db.execute("PRAGMA journal_mode = WAL")
        db.row_factory = aiosqlite.Row
        _db = db
    return db

async def close_db() -> None:
    global _db
    if _db is not None:
        await _db.close()
        _db = None

async def init_db() -> None:
    db = await get_db()
    # Таблиця users
    await db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)

    # Таблиця titles
    await db.execute("""
        CREATE TABLE IF NOT EXISTS titles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            title_norm TEXT NOT NULL,
            kind TEXT NOT NULL CHECK (kind IN ('movie', 'tv'))
        )
    """)

    # Таблиця seasons
    await db.execute("""
        CREATE TABLE IF NOT EXISTS seasons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title_id INTEGER NOT NULL,
            number INTEGER NOT NULL DEFAULT 1,
            UNIQUE (title_id, number),
            FOREIGN KEY (title_id) REFERENCES titles (id) ON DELETE CASCADE
        )
    """)

    # Таблиця watch_list
    await db.execute("""
        CREATE TABLE IF NOT EXISTS watch_list (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            season_id INTEGER NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('watching', 'planned', 'completed', 'dropped')),
            score INTEGER CHECK (score IS NULL OR (score BETWEEN 1 AND 10)),
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (user_id, season_id),
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
            FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE
        )
    """)

    await db.execute("CREATE INDEX IF NOT EXISTS idx_watch_season ON watch_list(season_id)")

    await db.commit()
