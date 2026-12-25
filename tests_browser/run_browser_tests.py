"""Browser tests for the MODRIK interface (optional: needs `pip install playwright` and Microsoft Edge or Chrome).

    python tests_browser\\run_browser_tests.py <demo database copy> <screenshot folder>

Starts the real server on a COPY of the database, then drives the interface as each of the four roles at desktop and
phone widths: sign-in, every screen, role boundaries in what is displayed, forced password change, settings preview,
console errors, horizontal overflow, labels on controls. Saves screenshots. Exit code 1 if any check fails."""
import os, re, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DB_COPY, SHOTS = Path(sys.argv[1]), Path(sys.argv[2])
PORT = 8770
BASE = f"http://127.0.0.1:{PORT}"
PASSWORD = "Demo-Passphrase-2026"
import atexit
SHOTS.mkdir(parents=True, exist_ok=True)
failures, checks = [], 0


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print("  FAIL:", msg)


env = dict(os.environ, MODRIK_DATABASE_URL="sqlite:///" + DB_COPY.as_posix(), MODRIK_ENV="production")
env.pop("MODRIK_AUTH_MODE", None)
server = subprocess.Popen([str(ROOT / ".venv" / "Scripts" / "python.exe"), "-m", "modrik.cli", "serve", "--port", str(PORT)], cwd=ROOT, env=env,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(lambda: server.poll() is None and server.kill())   # never leave the test server running
for _ in range(60):
    try:
        urllib.request.urlopen(BASE + "/api/v1/health", timeout=1)
        break
    except Exception:
        time.sleep(0.5)
else:
    server.kill(); raise SystemExit("server did not start")

UNLABELED_JS = """() => {
  const bad = [];
  document.querySelectorAll('input, select, textarea').forEach(el => {
    if (el.type === 'hidden') return;
    const id = el.id; const labelled = (id && document.querySelector('label[for="' + id + '"]')) || el.getAttribute('aria-label') || el.closest('label');
    if (!labelled) bad.push(el.tagName + ' ' + (el.name || el.type));
  });
  document.querySelectorAll('button').forEach(b => { if (!b.textContent.trim() && !b.getAttribute('aria-label')) bad.push('button without name'); });
  return bad;
}"""


def run_role(pw, role, user, expect_menu, screens, forbidden_words, mobile_screens):
    browser = pw.chromium.launch(channel="msedge")
    print(f"== {role}")
    for mobile in (False, True):
        ctx = browser.new_context(viewport={"width": 390, "height": 844} if mobile else {"width": 1366, "height": 860}, is_mobile=mobile, has_touch=mobile)
        page = ctx.new_page()
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        tag = "mobile" if mobile else "desktop"
        page.goto(BASE + "/app/")
        page.wait_for_selector("input[name=username]")
        if role == "administrator":
            page.screenshot(path=str(SHOTS / f"login_{tag}.png"))
        page.fill("input[name=username]", user); page.fill("input[name=password]", PASSWORD); page.click("button[type=submit]")
        page.wait_for_selector(".shell")
        errors.clear()   # the sign-in screen itself makes one expected 401 (no session yet)
        if mobile:
            page.click(".navtoggle")
        labels = [a.inner_text() for a in page.query_selector_all(".sidenav a")]
        if not mobile:
            check(labels == expect_menu, f"{role} menu {labels} != {expect_menu}")
        else:
            page.keyboard.press("Escape")
        for name, hash_, wait in (mobile_screens if mobile else screens):
            page.goto(BASE + "/app/#/" + hash_)
            page.wait_for_selector(wait, timeout=15000)
            page.wait_for_timeout(250)
            body = page.inner_text("main").lower()
            for w in forbidden_words.get(name, forbidden_words.get("*", [])):
                check(w not in body, f"{role}/{name}/{tag}: screen shows forbidden word '{w}'")
            check(page.query_selector("main h1") is not None, f"{role}/{name}: no h1")
            check(not page.evaluate(UNLABELED_JS), f"{role}/{name}/{tag}: unlabeled controls {page.evaluate(UNLABELED_JS)}")
            overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            check(overflow <= 1, f"{role}/{name}/{tag}: horizontal overflow {overflow}px")
            page.screenshot(path=str(SHOTS / f"{role}_{name}_{tag}.png"), full_page=True)
        check(not errors, f"{role}/{tag}: console errors {errors[:3]}")
        ctx.close()
    browser.close()


with sync_playwright() as pw:
    ADMIN = [("overview", "overview", ".stat"), ("students", "students", "table"), ("student_detail", "students/S1000", "#eng"), ("recommendations", "recommendations", "table"),
             ("users", "users", "table"), ("permissions", "permissions", "table select"), ("settings", "settings", "[aria-labelledby=ver] table"), ("audit", "audit", "table"),
             ("data", "data", ".card"), ("department", "department", ".stat"), ("about", "about", "#a7")]
    run_role(pw, "administrator", "demo_admin",
             ["Overview", "Department", "Students", "Recommendations", "Users and assignments", "Roles and permissions", "Engagement settings", "Audit log", "Login History", "Logout History", "Dataset Update", "About", "My account"],
             ADMIN, {}, [(n, h, w) for n, h, w in ADMIN if n in ("overview", "students", "student_detail", "settings", "users", "about")])
    INSTR = [("students", "students", "table"), ("student_detail", "students/S1000", "#aca"), ("recommendations", "recommendations", "table"), ("about", "about", "#a7")]
    run_role(pw, "instructor", "demo_instructor", ["My Students", "Recommendations", "About", "My account"], INSTR,
             {"*": ["follow-up", "overdue", "dismiss"], "about": []}, INSTR[:2])      # the old follow-up workflow is gone
    ADV = INSTR
    run_role(pw, "academic_advisor", "demo_advisor", ["My Students", "Recommendations", "About", "My account"], ADV,
             {"*": ["attendance", "study", "engagement", "level"], "about": []}, ADV[:2])
    COORD = [("overview", "overview", ".stat"), ("department", "department", ".stat"), ("about", "about", "#a7")]
    run_role(pw, "department_coordinator", "demo_coordinator", ["University dashboard", "Department", "About", "My account"], COORD,
             {"*": ["s1000", "first name", "e-mail"]}, COORD)

    # ---- role-specific behaviour
    browser = pw.chromium.launch(channel="msedge")
    print("== behaviour")
    # coordinator cannot reach student screens even by URL
    ctx = browser.new_context(viewport={"width": 1366, "height": 860}); page = ctx.new_page()
    page.goto(BASE + "/app/"); page.fill("input[name=username]", "demo_coordinator"); page.fill("input[name=password]", PASSWORD); page.click("button[type=submit]"); page.wait_for_selector(".shell")
    page.goto(BASE + "/app/#/students/S1000"); page.wait_for_selector(".stat")
    check("/students" not in page.url and "overview" in page.url, f"coordinator reached a student screen: {page.url}")
    for path in ("/api/v1/students", "/api/v1/students/S1000", "/api/v1/recommendations"):
        api = page.evaluate("(p) => fetch(p, {credentials: 'same-origin'}).then(r => r.status)", path)
        check(api == 403, f"coordinator API call to {path} returned {api}")
    for dept in (1, 2, 3, 4):     # the one coordinator sees every department (aggregates only)
        st = page.evaluate(f"fetch('/api/v1/departments/{dept}/statistics', {{credentials: 'same-origin'}}).then(r => r.status)")
        check(st == 200, f"coordinator could not read department {dept}: {st}")
    ctx.close()

    # instructor: My Students, and a PDF report can be generated from a recommendation (no follow-up workflow)
    ctx = browser.new_context(viewport={"width": 1366, "height": 860}, accept_downloads=True); page = ctx.new_page()
    page.goto(BASE + "/app/"); page.fill("input[name=username]", "demo_instructor"); page.fill("input[name=password]", PASSWORD); page.click("button[type=submit]"); page.wait_for_selector(".shell")
    page.goto(BASE + "/app/#/recommendations"); page.wait_for_selector("table")
    check(page.query_selector("button:has-text('Dismiss')") is None and page.query_selector("button:has-text('Acknowledge')") is None, "follow-up buttons are gone")
    page.click("button:has-text('Generate PDF') >> nth=0")
    page.wait_for_selector("dialog .pdfpages canvas.pdfpage", timeout=20000)
    check(page.query_selector("dialog iframe") is None, "the PDF report is drawn inside the page, without the browser's PDF viewer")
    page.click("dialog button:has-text('Close')")
    page.screenshot(path=str(SHOTS / "instructor_recommendations_desktop.png"))
    page.click("a:has-text('Open student') >> nth=0"); page.wait_for_selector(".profilehead")
    check(page.query_selector(".gradetable") is not None, "grade table is shown on the profile")
    ctx.close()
    # admin: create user -> temp password -> forced change -> login; settings preview; student edit
    ctx = browser.new_context(viewport={"width": 1366, "height": 860}); page = ctx.new_page()
    page.goto(BASE + "/app/"); page.fill("input[name=username]", "demo_admin"); page.fill("input[name=password]", PASSWORD); page.click("button[type=submit]"); page.wait_for_selector(".shell")
    page.goto(BASE + "/app/#/users"); page.wait_for_selector("table"); page.click("button:has-text('Create user')")
    page.fill("dialog input >> nth=0", "demo_newhire"); page.fill("dialog input >> nth=1", "Nia Newhire")
    page.click("dialog button:has-text('Create')"); page.wait_for_selector(".secret")
    temp = page.inner_text(".secret").strip()
    check(len(temp) >= 16, "temporary password shown once")
    page.screenshot(path=str(SHOTS / "administrator_temp_password_desktop.png"))
    page.click("dialog button:has-text('Done')")
    ctx2 = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True); p2 = ctx2.new_page()
    p2.goto(BASE + "/app/"); p2.fill("input[name=username]", "demo_newhire"); p2.fill("input[name=password]", temp); p2.click("button[type=submit]")
    p2.wait_for_selector("text=you must choose a new one")
    p2.screenshot(path=str(SHOTS / "forced_password_change_mobile.png"))
    pw_inputs = p2.query_selector_all("input[type=password]")
    pw_inputs[0].fill(temp); pw_inputs[1].fill("Weak1"); pw_inputs[2].fill("Weak1"); p2.click("button:has-text('Change password')"); p2.wait_for_selector(".notice.error")
    for i, v in enumerate([temp, "Fresh-Secret-Phrase-77", "Fresh-Secret-Phrase-77"]):
        pw_inputs[i].fill(v)
    p2.click("button:has-text('Change password')"); p2.wait_for_selector("text=Password changed")
    p2.fill("input[name=username]", "demo_newhire"); p2.fill("input[name=password]", "Fresh-Secret-Phrase-77"); p2.click("button[type=submit]"); p2.wait_for_selector(".shell")
    check("Students" in p2.inner_text(".sidenav"), "new hire signs in after the forced change")
    ctx2.close()

    page.goto(BASE + "/app/#/settings"); page.wait_for_selector("[aria-labelledby=ver] table")
    page.fill("text=Attendance weight >> xpath=following::input[1]", "0.5") if False else None
    inputs = page.query_selector_all("main form input[type=number]")
    inputs[0].fill("0.34"); inputs[1].fill("0.33"); inputs[2].fill("0.33")
    page.click("button:has-text('Preview effect')"); page.wait_for_selector("[aria-labelledby=pv]")
    check("would change level" in page.inner_text("[aria-labelledby=pv]").lower(), "settings preview shows level changes")
    page.screenshot(path=str(SHOTS / "administrator_settings_preview_desktop.png"), full_page=True)
    # stored markup in data must be shown as text and never run
    payload = "<img src=x onerror=alert(document.domain)>"
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    st = page.evaluate("(p) => fetch('/api/v1/students/S1000', {method: 'PATCH', credentials: 'same-origin', headers: {'Content-Type': 'application/json', 'X-Requested-With': 'modrik'}, body: JSON.stringify({first_name: p})}).then(r => r.status)", payload)
    check(st == 200, "could store a markup-like first name")
    for route, wait in (("students", "table"), ("students/S1000", "#eng"), ("recommendations", "table")):
        page.goto(BASE + "/app/#/" + route); page.wait_for_selector(wait); page.wait_for_timeout(400)
        check(page.query_selector("main img") is None, f"markup in data became an element on {route}")
        check(not dialogs, f"script ran on {route}: {dialogs}")
    page.goto(BASE + "/app/#/students"); page.wait_for_selector("table"); page.fill("input[type=search]", "S1000"); page.press("input[type=search]", "Enter"); page.wait_for_timeout(500)
    check(payload in page.inner_text("main"), "the stored text is displayed literally")
    page.screenshot(path=str(SHOTS / "administrator_markup_shown_as_text_desktop.png"))
    page.goto(BASE + "/app/#/audit"); page.wait_for_selector("table")
    check("user.create" in page.inner_text("main"), "audit log shows the account creation")
    ctx.close(); browser.close()

server.terminate()
print(f"\n{checks} checks, {len(failures)} failures")
for f in failures:
    print(" -", f)
sys.exit(1 if failures else 0)



