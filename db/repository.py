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
async def find_user_entries_by_title(
    user_id: int,
    query: str,
    *,
    page: int = 0,
    limit: int = 10,
) -> list[aiosqlite.Row]:
  cleaned = query.strip()
  if not cleaned:
    return []

  needle = f"%{cleaned.casefold()}%"
  safe_page = max(0, page)
  safe_limit = max(1, min(limit, 30))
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
            w.score
        FROM watch_list AS w
        JOIN seasons AS s ON s.id = w.season_id
        JOIN titles AS t ON t.id = s.title_id
        WHERE w.user_id = ?
          AND t.title_norm LIKE ?
        ORDER BY t.title ASC, s.number ASC
        LIMIT ? OFFSET ?
        """,
      (user_id, needle, safe_limit, offset),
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


# Підрахунок за статусом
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

# Підрахунок за назвою
async def count_user_entries_by_title(user_id: int, query: str) -> int:
  cleaned = query.strip()
  if not cleaned:
    return 0

  needle = f"%{cleaned.casefold()}%"
  db = await get_db()
  cur = await db.execute(
      """
        SELECT COUNT(*)
        FROM watch_list AS w
        JOIN seasons AS s ON s.id = w.season_id
        JOIN titles AS t ON t.id = s.title_id
        WHERE w.user_id = ?
          AND t.title_norm LIKE ?
        """,
      (user_id, needle),
  )
  try:
    row = await cur.fetchone()
    return int(row[0]) if row else 0
  finally:
    await cur.close()

async def update_watchlist_status(
    user_id: int, watch_id: int, new_status: str
) -> bool:
    db = await get_db()
    cur = await db.execute(
        """
        UPDATE watch_list
        SET status = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ? AND user_id = ?
        """,
        (new_status, watch_id, user_id),
    )
    try:
        await db.commit()
        return cur.rowcount > 0
    finally:
        await cur.close()


async def update_watchlist_score(
    user_id: int, watch_id: int, new_score: int
) -> bool:
    db = await get_db()
    cur = await db.execute(
        """
        UPDATE watch_list
        SET score = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ? AND user_id = ?
        """,
        (new_score, watch_id, user_id),
    )
    try:
        await db.commit()
        return cur.rowcount > 0
    finally:
        await cur.close()

async def delete_watchlist_entry(user_id: int, watch_id: int) -> bool:
  db = await get_db()
  cur = await db.execute(
      """
        DELETE FROM watch_list
        WHERE id = ? AND user_id = ?
        """,
      (watch_id, user_id),
  )
  try:
    await db.commit()
    return cur.rowcount > 0
  finally:
    await cur.close()

async def get_user_stats(user_id: int) -> dict:
  db = await get_db()

  # Загальна кількість записів, кількість оцінених, середня оцінка та оцінки 10/10
  cur = await db.execute(
      """
        SELECT
            COUNT(*) AS total_entries,
            COUNT(score) AS rated_count,
            AVG(score) AS avg_score,
            SUM(CASE WHEN score = 10 THEN 1 ELSE 0 END) AS max_score_count
        FROM watch_list
        WHERE user_id = ?
        """,
      (user_id,),
  )
  try:
    summary_row = await cur.fetchone()
  finally:
    await cur.close()

  # Кількість унікальних тайтлів у списку користувача
  cur = await db.execute(
      """
        SELECT COUNT(DISTINCT t.id) AS unique_titles
        FROM watch_list AS w
        JOIN seasons AS s ON s.id = w.season_id
        JOIN titles AS t ON t.id = s.title_id
        WHERE w.user_id = ?
        """,
      (user_id,),
  )
  try:
    unique_row = await cur.fetchone()
  finally:
    await cur.close()

  # Кількість за статусами
  cur = await db.execute(
      """
        SELECT status, COUNT(*) AS cnt
        FROM watch_list
        WHERE user_id = ?
        GROUP BY status
        """,
      (user_id,),
  )
  try:
    status_rows = await cur.fetchall()
  finally:
    await cur.close()

  # Кількість за типом тайтлу (сезони/серіали vs фільми)
  cur = await db.execute(
      """
        SELECT t.kind, COUNT(*) AS cnt
        FROM watch_list AS w
        JOIN seasons AS s ON s.id = w.season_id
        JOIN titles AS t ON t.id = s.title_id
        WHERE w.user_id = ?
        GROUP BY t.kind
        """,
      (user_id,),
  )
  try:
    kind_rows = await cur.fetchall()
  finally:
    await cur.close()

  statuses = {row["status"]: int(row["cnt"]) for row in status_rows}
  kinds = {row["kind"]: int(row["cnt"]) for row in kind_rows}

  avg_raw = summary_row["avg_score"] if summary_row else None
  avg_score = round(float(avg_raw), 2) if avg_raw is not None else None

  return {
      "total": int(summary_row["total_entries"]) if summary_row else 0,
      "unique_titles": (
          int(unique_row["unique_titles"]) if unique_row else 0
      ),
      "rated": int(summary_row["rated_count"]) if summary_row else 0,
      "avg_score": avg_score,
      "max_score_count": (
          int(summary_row["max_score_count"]) if summary_row else 0
      ),
      "watching": statuses.get("watching", 0),
      "planned": statuses.get("planned", 0),
      "completed": statuses.get("completed", 0),
      "dropped": statuses.get("dropped", 0),
      "tv": kinds.get("tv", 0),
      "movies": kinds.get("movie", 0),
  }

