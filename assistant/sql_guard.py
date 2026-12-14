"""
First line of defence for model-written SQL. The real guarantees come from
the database: the assistant connects as a read-only role with a statement
timeout, inside a READ ONLY transaction. This check rejects anything that
is not a single SELECT before it reaches the database.
"""

import re

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|merge|drop|alter|create|truncate|grant|revoke|"
    r"copy|call|do|execute|prepare|vacuum|analyze|cluster|reindex|listen|notify|"
    r"lock|reset|set|comment|security|pg_sleep|pg_read_file|pg_ls_dir|"
    r"lo_import|lo_export|dblink|pg_terminate_backend|pg_cancel_backend)\b",
    re.IGNORECASE,
)
CODE_BLOCK = re.compile(r"```(?:sql)?\s*(.*?)```", re.IGNORECASE | re.DOTALL)
MAX_ROWS = 200


class UnsafeSQL(ValueError):
    pass


def extract_sql(text):
    """Pull the SQL out of a model reply (a ```sql block, or the raw text)."""
    match = CODE_BLOCK.search(text)
    sql = (match.group(1) if match else text).strip()
    return sql.rstrip(";").strip()


def _strip_literals_and_comments(sql):
    sql = re.sub(r"--[^\n]*", " ", sql)
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    return re.sub(r"'(?:[^']|'')*'", "''", sql)


def check(sql):
    """Return a row-limited version of sql, or raise UnsafeSQL."""
    if not sql:
        raise UnsafeSQL("The model did not return a query.")
    bare = _strip_literals_and_comments(sql)
    if ";" in bare:
        raise UnsafeSQL("Only one statement is allowed.")
    if not re.match(r"^\s*(select|with)\b", bare, re.IGNORECASE):
        raise UnsafeSQL("Only SELECT queries are allowed.")
    found = FORBIDDEN.search(bare)
    if found:
        raise UnsafeSQL(f"Keyword not allowed: {found.group(0).upper()}")
    return f"SELECT * FROM (\n{sql}\n) AS q LIMIT {MAX_ROWS}"
