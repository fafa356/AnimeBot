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
    db = await get_db()
    cur = await db.execute(
        "SELECT id, title FROM titles WHERE title LIKE ?",
        (f"%{query.strip()}%",),
    )
    try:
        rows = await cur.fetchall()
        print("DEBUG ROWS:", rows)
        return rows

    finally:
        await cur.close()