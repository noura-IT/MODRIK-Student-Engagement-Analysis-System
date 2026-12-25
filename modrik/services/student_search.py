"""Smart student search.

Finds students from a partial, loosely typed query and ranks the best matches first. Only students the caller may see
are searched (the same row scope as the student list), and names and e-mail are searched only when the caller may view
identity data. Matching is case-insensitive and understands:

* a full or partial student ID, with or without the leading "S" ("S1004", "s100", "1004", "004");
* part of a first or last name, in any order ("wil", "omar will", "williams omar");
* a name fragment anywhere inside a name ("liam" finds "Williams");
* small spelling mistakes ("jhon" finds "John", "willams" finds "Williams");
* the local part of an e-mail address, for identity-permitted roles.

Results are ranked by how good the match is (exact ID, ID prefix, name prefix, contains, approximate) and then by ID.
Nothing here changes data."""
import re
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db.models import Student
from ..security.principal import Actor
from ..security.permissions import require, visible_fields

MAX_QUERY = 60
ID_LIKE = re.compile(r"^s?\d+$")


def _distance(a: str, b: str, limit: int) -> int:
    """Edit distance (insert, delete, replace, swap of two neighbouring letters) between a and b; gives up and returns
    limit + 1 as soon as it must exceed limit."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2, prev = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            v = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            if prev2 is not None and i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                v = min(v, prev2[j - 2] + 1)                # two neighbouring letters swapped ("jhon" -> "john")
            cur.append(v)
        if min(cur) > limit and (prev2 is None or min(prev) > limit):
            return limit + 1
        prev2, prev = prev, cur
    return prev[-1]


def _token_distance(qt: str, tokens: list) -> int:
    """Smallest edit distance of a query token to any name token (or to the same-length start of a longer name token)."""
    allowed = 1 if len(qt) <= 5 else 2
    best = allowed + 1
    for t in tokens:
        best = min(best, _distance(qt, t, allowed), _distance(qt, t[:len(qt)], allowed) if len(t) > len(qt) else allowed + 1)
    return best


def normalize(q: str) -> str:
    return re.sub(r"\s+", " ", (q or "").strip().lower())[:MAX_QUERY]


def _strict_score(q: str, qid: str, qtokens: list, sid: str, full: str, tokens: list, email_local: str) -> int:
    """0 means no strict match. Higher is better."""
    digits = sid[1:]
    if ID_LIKE.match(qid):
        num = qid.lstrip("s")
        if sid == "s" + num:
            return 100
        if num and digits.startswith(num):
            return 90
        if num and num in digits and len(num) >= 2:
            return 60
    if not full:
        return 0
    if full == q:
        return 85
    if qtokens and all(any(t == qt for t in tokens) for qt in qtokens):
        return 80
    if qtokens and all(any(t.startswith(qt) for t in tokens) for qt in qtokens):
        return 75
    if q in full:
        return 55
    if qtokens and all(qt in full for qt in qtokens):
        return 50
    if len(q) >= 3 and email_local and q in email_local:
        return 45
    return 0


def rank(db: Session, actor: Actor, query: str, limit=None, department_id=None, include_inactive=False) -> list:
    """Ranked matches for a query: a list of dicts {student_id, name, department, department_id, score, approximate}."""
    from .students import _scoped          # local import: students imports this module
    q = normalize(query)
    if not q:
        return []
    scope = require(db, actor, "student.access")
    fields = visible_fields(db, actor)
    identity = "first_name" in fields
    stmt = _scoped(select(Student.student_id, Student.first_name, Student.last_name, Student.email, Student.department_id), actor, scope)
    if not include_inactive:
        stmt = stmt.where(Student.is_active.is_(True))
    if department_id is not None:
        stmt = stmt.where(Student.department_id == department_id)
    rows = db.execute(stmt).all()
    qid = q.replace(" ", "")
    qtokens = q.split(" ")
    strict, pool = [], []
    for sid_raw, first, last, email, dept in rows:
        sid = sid_raw.lower()
        full = f"{first or ''} {last or ''}".strip().lower() if identity else ""
        tokens = full.split(" ") if full else []
        email_local = (email or "").split("@")[0].lower() if identity else ""
        s = _strict_score(q, qid, qtokens, sid, full, tokens, email_local)
        if s:
            strict.append((s, sid_raw, first, last, dept, False))
        elif tokens:
            pool.append((sid_raw, first, last, dept, tokens))
    out = strict
    want = limit if limit else 10
    if len(strict) < max(want, 5) and identity and not ID_LIKE.match(qid):      # approximate matches only when needed
        fuzzy = []
        # every word must be letters only (names have no digits); at least one must be long enough to be worth correcting
        if all(qt.isalpha() for qt in qtokens) and any(len(qt) >= 3 for qt in qtokens):
            for sid_raw, first, last, dept, tokens in pool:
                dist, ok = 0, True
                for qt in qtokens:
                    if len(qt) < 3:                                   # a short word must simply start a name ("sm" -> "smith")
                        if not any(t.startswith(qt) for t in tokens):
                            ok = False
                            break
                        continue
                    d = _token_distance(qt, tokens)
                    if d > (1 if len(qt) <= 5 else 2):
                        ok = False
                        break
                    dist += d
                if ok:
                    fuzzy.append((40 - dist * 5, sid_raw, first, last, dept, True))
        out = strict + fuzzy
    out.sort(key=lambda r: (-r[0], r[1]))
    if limit:
        out = out[:limit]
    return [{"student_id": sid, "name": (f"{first or ''} {last or ''}".strip() or None) if identity else None, "department_id": dept,
             "score": score, "approximate": approx} for score, sid, first, last, dept, approx in out]
