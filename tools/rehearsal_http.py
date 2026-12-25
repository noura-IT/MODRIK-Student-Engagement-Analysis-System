"""HTTP part of the fresh-install rehearsal: sign in with the first administrator's temporary password, change it, and
use the running server. Usage: python rehearsal_http.py <base url> <username> <temporary password>"""
import http.client, json, sys
from urllib.parse import urlparse

base, user, temp = sys.argv[1:4]
u = urlparse(base)
conn = http.client.HTTPConnection(u.hostname, u.port)
H = {"Content-Type": "application/json", "X-Requested-With": "modrik"}
results = []


def call(method, path, body=None, cookie=None):
    h = dict(H)
    if cookie:
        h["Cookie"] = cookie
    conn.request(method, "/api/v1" + path, body=None if body is None else json.dumps(body), headers=h)
    r = conn.getresponse(); data = r.read()
    return r.status, r.getheader("Set-Cookie"), (json.loads(data) if data else None)


def check(name, ok, detail=""):
    results.append(ok)
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {detail}")


conn.request("GET", "/app/"); r = conn.getresponse(); page = r.read().decode()
check("interface page served", r.status == 200 and "MODRIK" in page and "default-src 'self'" in (r.getheader("Content-Security-Policy") or ""))
st, _, _ = call("GET", "/students"); check("anonymous request refused", st == 401)
conn.request("GET", "/api/docs"); r = conn.getresponse(); r.read(); check("API documentation hidden in production", r.status == 404)
st, sc, me = call("POST", "/auth/login", {"username": user, "password": temp})
check("login with the temporary password", st == 200 and me["must_change_password"] is True)
cookie = sc.split(";")[0]
check("session cookie is HttpOnly and SameSite=Strict", "HttpOnly" in sc and "SameSite=strict" in sc, "(no Secure flag on plain http, as designed)")
st, _, _ = call("GET", "/students", cookie=cookie); check("blocked until the password is changed", st == 403)
st, _, _ = call("POST", "/auth/change-password", {"current_password": temp, "new_password": "Rehearsal-New-Pass-31"}, cookie)
check("password changed", st == 200)
st, _, _ = call("GET", "/me", cookie=cookie); check("old session ended", st == 401)
st, sc, me = call("POST", "/auth/login", {"username": user, "password": "Rehearsal-New-Pass-31"}); cookie = sc.split(";")[0]
check("login with the new password", st == 200 and not me["must_change_password"] and len(me["menu"]) >= 9)
st, _, stats = call("GET", "/statistics/university", cookie=cookie)
check("university statistics", st == 200 and stats["students"] == 5000 and stats["levels"] == {"Low": 502, "Medium": 3858, "High": 640}, f"{stats['levels']}")
st, _, page = call("GET", "/students?page_size=5&sort=engagement_score&order=desc", cookie=cookie)
check("student list", st == 200 and page["total"] == 5000 and len(page["items"]) == 5)
st, _, a = call("GET", "/about", cookie=cookie); check("How MODRIK works", st == 200 and a["scoring"]["weights"]["attendance"] == 0.4)
st, _, _ = call("POST", "/auth/logout", cookie=cookie); check("sign out", st == 200)
print("RESULT:", "ALL PASSED" if all(results) else "FAILURES")
sys.exit(0 if all(results) else 1)
