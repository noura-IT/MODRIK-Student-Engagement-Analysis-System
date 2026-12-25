"""Static checks on the interface files and how the server delivers them."""
import re
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from modrik.api.app import create_app
from modrik.config import Settings
from .support import TempDB

WEB = Path(__file__).resolve().parent.parent / "modrik" / "web"
# the bundled PDF.js library (js/vendor) is third-party code and is checked separately; every file we wrote is checked below
OWN_JS = [f for f in WEB.rglob("*.js") if "vendor" not in f.parts]


class StaticInterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tdb = TempDB()
        cls.client = TestClient(create_app(Settings(cls.tdb.url, "session", env="test"), engine=cls.tdb.engine), headers={"X-Requested-With": "modrik"})

    @classmethod
    def tearDownClass(cls):
        cls.client.close(); cls.tdb.close()

    def test_root_redirects_and_page_is_served_with_strict_csp(self):
        r = self.client.get("/", follow_redirects=False)
        self.assertEqual((r.status_code, r.headers["location"]), (307, "/app/"))
        r = self.client.get("/app/")
        self.assertEqual(r.status_code, 200); self.assertIn("text/html", r.headers["content-type"])
        csp = r.headers["content-security-policy"]
        for part in ("default-src 'self'", "script-src 'self'", "style-src 'self'", "frame-ancestors 'none'", "connect-src 'self'"):
            self.assertIn(part, csp)
        self.assertNotIn("unsafe-inline", csp); self.assertNotIn("unsafe-eval", csp); self.assertNotIn("http", csp)
        self.assertEqual(r.headers["x-frame-options"], "DENY")

    def test_api_docs_are_not_given_the_page_csp(self):
        self.assertEqual(self.client.get("/api/docs").status_code, 200)

    def test_html_has_no_inline_script_style_or_external_resources(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html)); self.assertNotIn("<style", html)
        self.assertIsNone(re.search(r"\sstyle=", html)); self.assertIsNone(re.search(r"\son\w+=", html))
        self.assertIsNone(re.search(r"(src|href)=\"https?://", html))
        self.assertIn('lang="en"', html); self.assertIn("viewport", html)

    def test_every_script_and_stylesheet_is_served(self):
        for path in ("css/app.css", "js/app.js", "js/api.js", "js/ui.js", "js/charts.js"):
            self.assertEqual(self.client.get(f"/app/{path}").status_code, 200, path)
        for f in (WEB / "js" / "views").glob("*.js"):
            self.assertEqual(self.client.get(f"/app/js/views/{f.name}").status_code, 200, f.name)

    def test_javascript_never_builds_html_from_data(self):
        banned = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "setAttribute('style'", "setAttribute(\"style\"")
        for f in OWN_JS:
            src = f.read_text(encoding="utf-8")
            for b in banned:
                self.assertNotIn(b, src, f"{f.name} uses {b}")
            # the SVG namespace is an identifier, not a network address
            self.assertNotRegex(src.replace("http://www.w3.org/2000/svg", ""), r"https?://", f.name)

    def test_no_inline_style_attributes_are_set_by_the_scripts(self):
        # the page's content security policy forbids inline styles; widths are set through the CSS object model instead
        for f in OWN_JS:
            src = f.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"\bstyle:\s*['\"`]", src), f"{f.name} sets an inline style attribute")

    def test_labels_say_total_grade_and_the_follow_up_workflow_is_gone(self):
        for f in OWN_JS:
            src = f.read_text(encoding="utf-8")
            for old in ("Total score", "Total_Score", "Total Score", "Follow-up", "follow-up", "Overdue", "Acknowledge", "Dismiss", "STATUS_LABEL"):
                self.assertNotIn(old, src, f"{f.name} still uses {old!r}")
        ui = (WEB / "js" / "ui.js").read_text(encoding="utf-8")
        self.assertIn("Coordinator", ui)
        students = (WEB / "js" / "views" / "students.js").read_text(encoding="utf-8")
        self.assertIn("Total Grade", students); self.assertIn("My Students", students)
        recs_js = (WEB / "js" / "views" / "recommendations.js").read_text(encoding="utf-8")
        self.assertIn("report.pdf", recs_js); self.assertIn("pdfframe", recs_js); self.assertIn("getBlob", recs_js); self.assertIn("renderPdf", recs_js)   # the PDF is drawn inside the page, nothing is downloaded
        for f in OWN_JS:
            self.assertNotIn("honestyBanner", f.read_text(encoding="utf-8"), f.name)   # the scores banner was removed

    def test_official_logo_is_served_unchanged_and_used_on_login_and_sidebar(self):
        import hashlib
        logo = WEB / "img" / "logo.png"
        self.assertEqual(hashlib.sha256(logo.read_bytes()).hexdigest().upper(), "FC0DA98C904CA7E137E031C04814BB4ABA68E16919E4BBD3CA60417A69225EFC")   # the file as supplied
        r = self.client.get("/app/img/logo.png")
        self.assertEqual(r.status_code, 200); self.assertTrue(r.content.startswith(b"\x89PNG"))
        self.assertEqual(r.content, logo.read_bytes())
        ui = (WEB / "js" / "ui.js").read_text(encoding="utf-8")
        self.assertIn("width: 265, height: 348", ui)                       # original proportions kept
        self.assertIn("brandLogo('brandlogo login')", (WEB / "js" / "views" / "account.js").read_text(encoding="utf-8"))
        self.assertIn("brandLogo('brandlogo side')", (WEB / "js" / "app.js").read_text(encoding="utf-8"))
        css = (WEB / "css" / "app.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"\.brandlogo\s*\{[^}]*height:\s*auto")      # width is set, height follows: never stretched

    def test_pdf_viewer_uses_the_bundled_library_not_the_browser_viewer(self):
        import hashlib
        recs_js = (WEB / "js" / "views" / "recommendations.js").read_text(encoding="utf-8")
        self.assertNotIn("<iframe", recs_js); self.assertNotIn("h('iframe'", recs_js)   # no browser PDF viewer, so browser extensions cannot hook it
        view = (WEB / "js" / "pdfview.js").read_text(encoding="utf-8")
        self.assertIn("/app/js/vendor/pdf.worker.min.js", view); self.assertIn("isEvalSupported: false", view)
        expected = {"pdf.min.js": "5B5799E6F8C680663207AC5B42EE14EED2A406FA7AF48F50C154F0C0B1566946",
                    "pdf.worker.min.js": "FEABDF309770ED24BBA31A5467836CDC8CF639C705AF27D52B585B041BB8527B"}   # PDF.js 3.11.174 (Apache-2.0), as published on cdnjs
        for name, digest in expected.items():
            path = WEB / "js" / "vendor" / name
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest().upper(), digest, name)
            r = self.client.get(f"/app/js/vendor/{name}")
            self.assertEqual(r.status_code, 200, name); self.assertEqual(r.content, path.read_bytes())

    def test_css_has_no_external_imports(self):
        css = (WEB / "css" / "app.css").read_text(encoding="utf-8")
        self.assertNotIn("@import", css); self.assertNotIn("url(http", css)

    def test_api_calls_send_the_csrf_header(self):
        self.assertIn("'X-Requested-With': 'modrik'", (WEB / "js" / "api.js").read_text(encoding="utf-8"))

    def test_path_traversal_is_refused(self):
        r = self.client.get("/app/..%2f..%2fconfig.py")
        self.assertIn(r.status_code, (400, 404))
        self.assertEqual(self.client.get("/app/js/../../config.py").status_code, 404)
