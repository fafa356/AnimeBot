import aiosqlite

from db.init_db import get_db

# Додання користувачів
async def insert_user(user_id: int, user_name: str | None) -> None:
    db = await get_db()
    await db.execute(
        """
        INSERT INTO users (id, username) VALUES (?, ?)
        ON CONFLICT (id) DO UPDATE SET username = excluded.username
        """,
        (user_id, user_name)
    )
    await db.commit()

# Пошук тайтла
async def find_titles(query: str) -> list[aiosqlite.Row]:
  cleaned = query.strip()
  if not cleaned:
    return []

  needle = f"%{cleaned.casefold()}%"
  db = await get_db()
  cur = await db.execute(
      "SELECT id, title FROM titles WHERE title_norm LIKE ?",
      (needle,),
  )
  try:
    return await cur.fetchall()
  finally:
    await cur.close()

# Додання тайтла

async def add_anime_entry(*, user_id: int, title: str, kind: str, season_number: int | None, status: str, score: int | None) -> dict[str, int]:
    # Нормалізуємо і перевіряємо змінні
    clean_title = title.strip()
    if not clean_title:
        raise ValueError("Title не може бути пустим")
    title_norm = clean_title.casefold()

    if kind not in {"movie", "tv"}:
        raise ValueError(f"Неправильний kind {kind}")
    resolved_season = 1 if kind == "movie" else (season_number or 1 )
    if resolved_season < 1:
        raise ValueError("Кількість сезонів не може бути менше 1")
    if score is not None and not (1 <= score <= 10):
        raise ValueError("Оцінка має бути між 1 і 10")

    # Створюємо з'єднання
    db = await get_db()

    # Шукаємо або створюємо запис
    cur = await db.execute("""
        SELECT id FROM titles
        WHERE title_norm = ? AND kind = ?
        """,
        (title_norm, kind),
    )
    try:
        row = await cur.fetchone()
    finally:
        await cur.close()

    if row is not None:
        title_id = int(row["id"])
    else:
        cur = await db.execute(
            """
                INSERT INTO  titles (title, title_norm, kind)
                VALUES (?, ?, ?)
            """,
            (clean_title, title_norm, kind),
        )
        try:
            title_id = int(cur.lastrowid)
        finally:
            await cur.close()

    # Знаходимо або створюємо потрібний сезон в seasons
    cur = await db.execute(
        """
            INSERT OR IGNORE INTO seasons (title_id, number)
            VALUES (?, ?)        
        """,
        (title_id, resolved_season),
    )
    await cur.close()

    cur = await db.execute(
        """
            SELECT id FROM seasons
            WHERE title_id =? AND number = ?
        """,
        (title_id, resolved_season),
    )
    try:
        season_row = await cur.fetchone()
    finally:
        await cur.close()

    if season_row is None:
        raise ValueError("Не вдалось отримати season_id")

    season_id = int(season_row["id"])

# Запис даних в watch_list
    await db.execute(
        """
            INSERT INTO watch_list (user_id, season_id, status, score, updated_at)
            VALUES (?, ?, ?, ?, datetime('now'))
            ON CONFLICT(user_id, season_id) DO UPDATE SET
                status = excluded.status,
                score = excluded.score,
                updated_at = datetime('now')
        """,
        (user_id, season_id, status, score)
    )

    await db.commit()

    return {
        "title_id": title_id,
        "season_id": season_id,
        "season_number": resolved_season,
    }

# Взяти аніме по статусу
async def get_watchlist_by_status(user_id: int, status: str, page: int = 0, limit: int = 10) -> list[aiosqlite.Row]:

    safe_page = max(0, page)
    safe_limit = max(1, min(limit, 50))
    offset = safe_page * safe_limit

    db = await get_db()
    cur = await db.execute(
        """
            SELECT
                w.id AS watch_id,
                t.id AS title_id,
                t.title,
                t.kind,
                s.id AS season_id,
                s.number AS season_number,
                w.status,
                w.score,
                w.updated_at
            FROM watch_list AS w
            JOIN seasons AS s ON s.id = w.season_id
            JOIN titles AS t ON t.id = s.title_id
            WHERE w.user_id = ?
            AND w.status = ?
            ORDER BY w.updated_at DESC, t.title ASC, s.number ASC
            LIMIT ? OFFSET ?
        """,
        (user_id, status, safe_limit, offset),
    )
    try:
        return await cur.fetchall()
    finally:
        await cur.close()



async def count_watch_list_by_status(user_id: id, status: str) -> int:
    db = await get_db()
    cur = await  db.execute(
        """
            SELECT COUNT(*)
            FROM watch_list
            WHERE user_id =? AND status = ?
        """,
        (user_id, status),
    )
    try:
        row = await cur.fetchone()
        return int(row[0]) if row else 0
    finally:
        await cur.close()