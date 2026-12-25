"""Generates docs/API_REFERENCE.md and docs/PERMISSION_MATRIX.md directly from the code, so they cannot drift.

    python tools\\generate_reference_docs.py
"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from modrik.api.app import create_app
from modrik.config import Settings, ROLES
from modrik.db.session import make_engine
from modrik.security.permissions import DEFAULT_MATRIX, PERMISSIONS, CONFIGURABLE_ROLES, is_forbidden
from modrik.services.configuration import APPROVED_SETTINGS, RESPONSIBILITY
from modrik.services.recommendations import CONCERN_RULES, CONCERN_LABEL, REQUIRED_PERMISSION

DOCS = ROOT / "docs"
DOCS.mkdir(exist_ok=True)
app = create_app(Settings("sqlite://", "session", env="test"), engine=make_engine("sqlite://"))
spec = app.openapi()

GROUPS = [("Authentication", "/auth", "/me"), ("About", "/about"), ("Students", "/students"), ("Recommendations", "/recommendations"),
          ("Statistics", "/statistics", "/departments"), ("Configuration", "/configurations", "/recompute"), ("Users and assignments", "/users"),
          ("Permissions", "/permissions"), ("Audit", "/audit"), ("Data", "/import", "/export"), ("Health", "/health")]


def group_of(path):
    p = path.replace("/api/v1", "")
    if p.startswith("/users") and "reset-password" in p:
        return "Authentication"
    if p.startswith("/students/") and p.endswith("/recommendations"):
        return "Recommendations"
    if p.startswith("/departments") or p.startswith("/statistics"):
        return "Statistics"
    for name, *prefixes in GROUPS:
        if any(p.startswith(x) for x in prefixes):
            return name
    return "Other"


rows = {}
for path, ops in spec["paths"].items():
    for method, op in ops.items():
        rows.setdefault(group_of(path), []).append((path.replace("/api/v1", ""), method.upper(), op.get("summary", ""), op))

lines = ["# MODRIK API reference", "",
         "Generated from the code by `tools/generate_reference_docs.py`. Base path `/api/v1`. All endpoints except `/health` and `/auth/login` need a signed-in session (cookie `modrik_session`). Every state-changing request must carry the header `X-Requested-With: modrik`. Which role may call what is enforced by the backend; see PERMISSION_MATRIX.md. Errors are JSON: `{\"error\", \"detail\", \"request_id\"}`; common codes: 401 not signed in, 403 not allowed, 404 not found (also used for records outside your scope), 409 conflict, 413 body too large, 422 invalid input, 429 too many login attempts.",
         "", "The interactive documentation (`/api/docs`) is available only when `MODRIK_ENV` is `development` or `test`.", ""]
for name, *_ in GROUPS:
    if name not in rows:
        continue
    lines += [f"## {name}", "", "| Method | Path | Parameters | Notes |", "|---|---|---|---|"]
    for path, method, summary, op in sorted(rows[name], key=lambda r: (r[0], r[1])):
        params = ", ".join(p["name"] for p in op.get("parameters", []) if p["in"] == "query")
        body = "JSON body" if "requestBody" in op else ""
        lines.append(f"| {method} | `{path}` | {params or '–'} | {body} |")
    lines.append("")
(DOCS / "API_REFERENCE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

label = {"all": "all", "assigned": "assigned students", "department": "own department", "none": "–"}
roles = CONFIGURABLE_ROLES
m = ["# MODRIK permission matrix (default policy)", "",
     "Generated from `modrik/security/permissions.py` by `tools/generate_reference_docs.py`. A dash means denied. Anything not listed is denied.", "",
     "**The Administrator is not in the matrix.** Administrator access is fixed in code: `effective_scope` returns full access for every permission to an Administrator *before* it looks at any table row or per-user grant, so it cannot be removed, restricted or misconfigured from the Roles and permissions screen. The last active administrator also cannot be demoted or deactivated.", "",
     "Only three roles are configurable: **Instructor, Academic Advisor, Coordinator** (one Coordinator for the whole university). The Administrator edits their cells in the application and can give one person an extra permission (an *individual grant*), but never beyond the fixed role limits.", "",
     "| Permission | " + " | ".join(r.replace("_", " ").title() for r in roles) + " |", "|---|" + "---|" * len(roles)]
for p in PERMISSIONS:
    m.append(f"| `{p}` | " + " | ".join("**never**" if is_forbidden(r, p) else label[DEFAULT_MATRIX[r].get(p, "none")] for r in roles) + " |")
m += ["", "**never** = a fixed role limit (`FORBIDDEN` in `permissions.py`): the matrix and individual grants cannot lift it, the Roles and permissions screen shows it as \"Not allowed\", and the API refuses attempts to set it. \"Assigned students\" means the staff member only sees the students the Administrator assigned to them (their \"My Students\"); nobody is assigned automatically.", "",
      "## Who receives which recommendation", "", "| Concern | Rule | Goes to | Needs |", "|---|---|---|---|"]
for rid in CONCERN_RULES:
    m.append(f"| {CONCERN_LABEL[rid]} | `{rid}` | {', '.join(r.replace('_', ' ').title() for r in RESPONSIBILITY[rid])} | `{REQUIRED_PERMISSION[rid]}` |")
m += ["", "Routing is fixed by the role responsibilities (a configuration that tries to change it is rejected). A staff member sees a recommendation only for a student assigned to them, only when it is routed to their role, and only when they may view the data behind it. The Administrator sees all. `MULTI`, `WATCH` and `POSITIVE` are outputs of the Phase 3 rule engine that are not concerns of their own, so they are not stored.", "",
      "## Default engagement configuration (version 1)", "", "```", __import__("json").dumps(APPROVED_SETTINGS, indent=2), "```", ""]
(DOCS / "PERMISSION_MATRIX.md").write_text("\n".join(m) + "\n", encoding="utf-8")
print("written:", [str(p.name) for p in DOCS.iterdir()])