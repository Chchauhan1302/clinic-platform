import mysql.connector
from concurrent.futures import ThreadPoolExecutor
from app.config import settings

executor = ThreadPoolExecutor(max_workers=4)


def _run_select_sync(sql: str, params: tuple | None):
    """Blocking read-only query. Connects as the SELECT-only DB user."""
    conn = mysql.connector.connect(
        host=settings.MCP_DB_HOST, port=settings.MCP_DB_PORT,
        user=settings.MCP_DB_USER, password=settings.MCP_DB_PASSWORD,
        database=settings.MCP_DB_NAME, autocommit=True,
    )
    try:
        cur = conn.cursor(dictionary=True)  # rows as dicts
        cur.execute(sql, params or ())
        rows = cur.fetchmany(settings.MAX_ROWS)
        cols = cur.column_names
        cur.close()
        return {"columns": list(cols), "rows": rows, "row_count": len(rows)}
    finally:
        conn.close()


async def run_select(sql: str, params: tuple | None = None):
    import asyncio
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(executor, _run_select_sync, sql, params)
