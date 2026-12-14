"""
Keeps the written answer honest: every number in the model's answer must
appear in the query result. If one doesn't, the answer is replaced with a
plain description built directly from the result.
"""

import re

NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def _numbers_in(text):
    out = []
    for raw in NUMBER.findall(text):
        try:
            out.append(float(raw.replace(",", "")))
        except ValueError:
            pass
    return out


def _result_numbers(columns, rows):
    found = set()
    for row in rows:
        for v in row:
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                found.update({round(v, 2), round(v, 1), round(v), round(v * 100, 1)})
            elif isinstance(v, str):
                # dates like 2025-12-06 yield 2025, 12 and 6
                found.update(round(abs(n), 2) for n in _numbers_in(v))
    for c in columns:
        found.update(round(n, 2) for n in _numbers_in(c))
    found.add(float(len(rows)))
    return found


def is_grounded(answer, question, columns, rows):
    allowed = _result_numbers(columns, rows) | {round(n, 2) for n in _numbers_in(question)}
    for n in _numbers_in(answer):
        if n == 2025:  # the data year may always be mentioned
            continue
        # A whole number may be the model rounding to the nearest unit;
        # anything with decimals must match the result to the penny.
        tolerance = 0.5 if n == int(n) else 0.011
        if not any(abs(n - a) <= tolerance for a in allowed):
            return False
    return True


def _fmt(v):
    if isinstance(v, float):
        return f"{v:,.2f}"
    if isinstance(v, int) and not isinstance(v, bool):
        return f"{v:,}"
    return str(v)


def fallback(columns, rows):
    if not rows:
        return "No matching data was found."
    if len(rows) == 1:
        parts = [f"{c.replace('_', ' ')}: {_fmt(v)}" for c, v in zip(columns, rows[0])]
        return "Result: " + "; ".join(parts) + "."
    return f"Found {len(rows)} rows; see the table below."


def empty(rows):
    return not rows or all(all(v is None for v in r) for r in rows)
