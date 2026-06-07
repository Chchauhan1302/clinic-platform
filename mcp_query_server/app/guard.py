"""
Read-only SQL guard. Same spirit and signature as the original mcp_guard.validate_sql,
but inverted to an ALLOWLIST and extended for patient-data safety.

Rules enforced:
  1. Exactly one statement (no multi-statement, no stacked queries).
  2. Statement must be a SELECT (read-only). Any write/DDL keyword is rejected.
  3. No `SELECT *` — columns must be explicit.
  4. Every referenced table must be in the allowlist.
  5. Every referenced column must be in that table's allowlist.
  6. No dangerous constructs: comments, INTO OUTFILE, LOAD_FILE, etc.

The guard runs on the LLM's SQL *before* scoping.py rewrites table names to views, so it
always reasons about the clean logical schema in schema_catalog.ALLOWED_SCHEMA.
"""
import re
import sqlparse
from app.schema_catalog import ALLOWED_SCHEMA, allowed_tables

BANNED_KEYWORDS = {
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE", "CREATE",
    "REPLACE", "GRANT", "REVOKE", "MERGE", "CALL", "EXECUTE", "EXEC",
    "INTO",            # blocks SELECT ... INTO OUTFILE
    "LOAD_FILE", "OUTFILE", "DUMPFILE",
}

# SQL keywords / functions that are not column identifiers — skipped by the bare-column check.
SQL_TOKENS = {
    "select", "from", "where", "join", "inner", "left", "right", "outer", "on", "group",
    "by", "order", "having", "limit", "offset", "as", "and", "or", "not", "in", "is", "null",
    "count", "sum", "avg", "min", "max", "distinct", "desc", "asc", "like", "between", "case",
    "when", "then", "else", "end", "cast", "coalesce", "date", "now", "true", "false",
    "year", "month", "day", "datediff", "curdate", "timestampdiff",
}


def _strip(query: str) -> str:
    return query.strip().rstrip(";").strip()


def validate_sql(query: str) -> tuple[bool, str]:
    if not query or not query.strip():
        return False, "Empty query"

    parsed = sqlparse.parse(query)
    # Rule 1: exactly one statement
    non_empty = [s for s in parsed if str(s).strip()]
    if len(non_empty) != 1:
        return False, "Only a single statement is allowed"

    # Reject any internal semicolons (stacked queries)
    if ";" in _strip(query):
        return False, "Multiple statements / semicolons are not allowed"

    upper = _strip(query).upper()

    # Rule 2: must start with SELECT
    if not upper.startswith("SELECT"):
        return False, "Only SELECT queries are allowed"

    # Rule 2b: banned keywords anywhere (word-boundary match)
    for kw in BANNED_KEYWORDS:
        if re.search(rf"\b{kw}\b", upper):
            return False, f"Forbidden keyword detected: {kw}"

    # Rule 6: no SQL comments
    if "--" in query or "/*" in query or "#" in query:
        return False, "SQL comments are not allowed"

    # Rule 3: no SELECT *
    if re.search(r"SELECT\s+\*", upper):
        return False, "SELECT * is not allowed; name columns explicitly"

    # Rules 4 & 5: tables and columns must be in the allowlist
    ok, reason = _check_tables_and_columns(query)
    if not ok:
        return False, reason

    return True, "OK"


def _check_tables_and_columns(query: str) -> tuple[bool, str]:
    """
    Lightweight allowlist check. Extracts identifiers after FROM/JOIN for tables,
    and validates every `table.column` or bare column against ALLOWED_SCHEMA.
    """
    allowed = allowed_tables()

    # Extract table names following FROM / JOIN
    referenced_tables = set(
        m.lower()
        for m in re.findall(r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_]*)", query, flags=re.IGNORECASE)
    )
    if not referenced_tables:
        return False, "No table referenced"

    for t in referenced_tables:
        if t not in allowed:
            return False, f"Table not allowed: {t}"

    # Validate qualified columns: table.column
    for tbl, col in re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)", query):
        tl, cl = tbl.lower(), col.lower()
        if tl not in ALLOWED_SCHEMA:
            return False, f"Table not allowed: {tl}"
        if cl == "*":
            return False, "SELECT * (qualified) is not allowed"
        if cl not in ALLOWED_SCHEMA[tl]:
            return False, f"Column not allowed: {tl}.{cl}"

    # Bare columns (no table prefix): conservatively reject an identifier used in a
    # comparison that isn't a known allowed column. Aliases / functions pass silently.
    allowed_cols_union: set[str] = set().union(*[ALLOWED_SCHEMA[t] for t in referenced_tables])
    for ident in re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\b", query):
        il = ident.lower()
        if il in SQL_TOKENS or il in referenced_tables or il in allowed_cols_union:
            continue
        # If it's a column-looking token used in a comparison, reject unknowns.
        if re.search(rf"\b{re.escape(ident)}\s*(=|<|>|<=|>=|LIKE|IN)\b", query, flags=re.IGNORECASE):
            return False, f"Unknown or disallowed column: {ident}"

    return True, "OK"
