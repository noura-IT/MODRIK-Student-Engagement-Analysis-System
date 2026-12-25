"""Small shared helpers."""

LIKE_ESCAPE = "\\"


def like_prefix(term: str) -> str:
    """Pattern for 'starts with term' in which the term's own % and _ are literal characters, so a search for '%'
    matches only text that really contains a percent sign instead of every row."""
    t = term.strip()
    t = t.replace(LIKE_ESCAPE, LIKE_ESCAPE * 2).replace("%", LIKE_ESCAPE + "%").replace("_", LIKE_ESCAPE + "_")
    return t + "%"
