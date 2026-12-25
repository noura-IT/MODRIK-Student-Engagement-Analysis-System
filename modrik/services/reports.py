"""PDF reports generated from a recommendation.

A report is built ONLY from what the requesting role may see: the recommendation must be visible to the role
(routed to it, for an assigned student, backed by data it may view), and every figure in the report is included only
when the role holds the permission for that field group. Each concern produces its own focused report (an attendance
concern gives an attendance report, an academic concern an academic report, and so on). Reports are generated on
demand, not stored, and each one is written to the audit log."""
import io
from datetime import datetime, timezone
from xml.sax.saxutils import escape
from sqlalchemy.orm import Session
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.graphics.shapes import Drawing, Rect, String, Line
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
from ..db.models import Student
from ..security.principal import Actor
from ..security.permissions import effective_scope
from . import recommendations as recs, audit
from .configuration import active
from .errors import PermissionDenied
from .students import peer_means

NAVY, TEAL, AMBER, RED, GREY, LIGHT = "#1B3A5C", "#0E8A7D", "#B7791F", "#B42318", "#5B6B7B", "#EEF2F6"
TITLE = {"ATT_LOW": "Attendance report", "ACA_LOW": "Academic report", "STUDY_LOW": "Study commitment report",
         "LEVEL_LOW": "Engagement Percentage report"}
PRIORITY = {1: "urgent", 2: "standard", 3: "low", 4: "informational"}
COMPONENTS = (("midterm_score", "Midterm"), ("final_score", "Final"), ("assignments_avg", "Assignments"), ("quizzes_avg", "Quizzes"),
              ("participation_score", "Participation"), ("projects_score", "Projects"))


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontName="Helvetica-Bold", fontSize=20, textColor=colors.HexColor(NAVY), alignment=0, spaceAfter=2),
        "sub": ParagraphStyle("s", parent=base["Normal"], fontSize=9.5, textColor=colors.HexColor(GREY), spaceAfter=10),
        "h": ParagraphStyle("h", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=12.5, textColor=colors.HexColor(NAVY), spaceBefore=12, spaceAfter=5),
        "p": ParagraphStyle("p", parent=base["Normal"], fontSize=10, leading=14),
        "small": ParagraphStyle("sm", parent=base["Normal"], fontSize=8, leading=11, textColor=colors.HexColor(GREY)),
    }


def _table(rows, widths, header=True):
    t = Table(rows, colWidths=widths, hAlign="LEFT")
    style = [("FONTSIZE", (0, 0), (-1, -1), 9.5), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("ROWBACKGROUNDS", (0, 1 if header else 0), (-1, -1), [colors.white, colors.HexColor(LIGHT)]),
             ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#D5DDE5")), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY)), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]
    else:
        style += [("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"), ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor(NAVY))]
    t.setStyle(TableStyle(style))
    return t


def _bars(items, threshold=None, width=170 * mm, label_w=38 * mm):
    """Horizontal bar chart on a 0-100 scale. items: [(label, value, hex colour)]. threshold draws a labelled line."""
    row_h, top = 16, 14
    h = top + row_h * len(items) + 14
    d = Drawing(width, h)
    plot_w = width - label_w - 28
    for i, (label, value, colour) in enumerate(items):
        y = h - top - row_h * (i + 1) + 3
        d.add(String(0, y + 2, label, fontName="Helvetica", fontSize=8.5, fillColor=colors.HexColor(NAVY)))
        d.add(Rect(label_w, y, plot_w, 10, fillColor=colors.HexColor(LIGHT), strokeColor=None))
        d.add(Rect(label_w, y, max(0.0, min(100.0, value)) / 100.0 * plot_w, 10, fillColor=colors.HexColor(colour), strokeColor=None))
        d.add(String(label_w + plot_w + 4, y + 2, f"{value:.1f}", fontName="Helvetica-Bold", fontSize=8.5, fillColor=colors.HexColor(NAVY)))
    if threshold is not None:
        x = label_w + threshold / 100.0 * plot_w
        d.add(Line(x, 10, x, h - top + 4, strokeColor=colors.HexColor(RED), strokeWidth=1, strokeDashArray=[3, 2]))
        d.add(String(x, 1, f"threshold {threshold:g}", fontName="Helvetica", fontSize=7.5, fillColor=colors.HexColor(RED), textAnchor="middle"))
    return d


def _f(v, d=1):
    return "–" if v is None else f"{float(v):.{d}f}"


def _colour(value, threshold):
    return RED if value < threshold else TEAL


def recommendation_report(db: Session, actor: Actor, rec_id: int, request_id=None):
    rec = recs.get(db, actor, rec_id)            # enforces assignment scope and role visibility
    s = db.get(Student, rec.student_id)
    cfg = active(db).settings
    can = lambda perm: effective_scope(db, actor, perm) != "none"
    try:
        peers = peer_means(db, actor, rec.student_id)["means"]
    except PermissionDenied:                      # a role without student access simply gets no department averages
        peers = {}
    detail = recs.serialize(db, actor, rec, s)
    st = _styles()
    story = []

    title = TITLE.get(rec.rule_id, "Student report")
    story += [Paragraph(escape(title), st["title"]),
              Paragraph(escape(f"{detail['concern']} · prepared for the {detail['responsible_role'] or actor.role.replace('_', ' ').title()}"), st["sub"])]

    info = [["Student ID", s.student_id], ["Department", s.department.name if s.department else "–"]]
    if can("student.view_identity"):
        info.insert(1, ["Name", f"{s.first_name or ''} {s.last_name or ''}".strip() or "–"])
        info.append(["E-mail", s.email or "–"])
    story += [Paragraph("Student", st["h"]), _table(info, [38 * mm, 120 * mm], header=False)]

    story += [Paragraph("Concern", st["h"]), Paragraph(f"<b>{escape(detail['concern'])}</b> · priority: {PRIORITY.get(rec.priority, rec.priority)}", st["p"])]
    th = cfg["rules"]["thresholds"]

    if rec.rule_id == "ATT_LOW":
        story += [Paragraph("Supporting evidence: attendance", st["h"]),
                  _table([["Measure", "Value"], ["Attendance", f"{_f(s.attendance, 2)} %"], ["Concern threshold", f"below {th['attendance']:g} %"],
                          ["Gap below threshold", f"{_f(max(0.0, th['attendance'] - s.attendance), 2)} points"],
                          ["Department average", f"{_f(peers.get('attendance'), 2)} %"]], [70 * mm, 88 * mm]),
                  Spacer(1, 6), _bars([("This student", s.attendance, _colour(s.attendance, th["attendance"])),
                                       ("Department average", peers.get("attendance") or 0, NAVY)], threshold=th["attendance"])]
    elif rec.rule_id == "ACA_LOW":
        rows = [["Component", "Student", "Dept. average"]]
        items = []
        for key, label in COMPONENTS:
            v = getattr(s, key)
            rows.append([label, _f(v, 1), _f(peers.get(key), 1)])
            items.append((label, v, _colour(v, th["academic"])))
        rows.append(["Total Grade", _f(s.total_score, 2), _f(peers.get("total_score"), 2)])
        rows.append(["Letter grade", s.grade, ""])
        story += [Paragraph("Supporting evidence: grades", st["h"]), _table(rows, [70 * mm, 44 * mm, 44 * mm]), Spacer(1, 6),
                  _bars(items + [("Total Grade", s.total_score, _colour(s.total_score, th["academic"]))], threshold=th["academic"])]
    elif rec.rule_id == "STUDY_LOW":
        ref = cfg["scoring"]["study_reference_hours"]
        commit = min(s.study_hours / ref * 100.0, 100.0)
        story += [Paragraph("Supporting evidence: study commitment", st["h"]),
                  _table([["Measure", "Value"], ["Reported study hours per week", _f(s.study_hours, 1)], ["Reference hours per week", f"{ref:g}"],
                          ["Study Commitment (0-100)", _f(commit, 2)], ["Concern threshold", f"below {th['study']:g}"],
                          ["Department average hours", _f(peers.get("study_hours"), 1)]], [70 * mm, 88 * mm]),
                  Spacer(1, 6), _bars([("Study Commitment", commit, _colour(commit, th["study"]))], threshold=th["study"]),
                  Paragraph("Study hours are self-reported and have not been verified.", st["small"])]
    else:  # LEVEL_LOW
        sc = s.score
        low = cfg["scoring"]["level_low_below"]
        w = cfg["scoring"]["weights"]
        rows = [["Measure", "Score (0-100)"], ["Engagement Percentage", _f(sc.engagement_score, 2)], ["Engagement level", sc.level]]
        items = [("Engagement Percentage", sc.engagement_score, _colour(sc.engagement_score, low))]
        for perm, label, val, wt in (("student.view_attendance", "Attendance", sc.attendance_score, w["attendance"]),
                                     ("student.view_academic", "Academic performance", sc.academic_score, w["academic"]),
                                     ("student.view_study", "Study Commitment", sc.study_commitment_score, w["study"])):
            if can(perm):
                rows.append([f"{label} (weight {wt:g})", _f(val, 2)])
                items.append((label, val, _colour(val, 60)))
        story += [Paragraph("Supporting evidence: Engagement Percentage", st["h"]), _table(rows, [70 * mm, 88 * mm]), Spacer(1, 6),
                  _bars(items, threshold=low),
                  Paragraph("The Engagement Percentage is MODRIK's own index; it is not a validated measurement of real-world engagement.", st["small"])]

    story += [Paragraph("Why this concern was raised", st["h"]),
              Paragraph(escape(detail["reason"]), st["p"]),
              Paragraph("MODRIK checks every student against fixed thresholds set by an administrator and raises a concern when a figure falls below its threshold.", st["small"]),
              Paragraph("Suggested action", st["h"]), Paragraph(escape(rec.action), st["p"]), Spacer(1, 14),
              Paragraph(escape(f"Generated by MODRIK for {actor.label} ({actor.role.replace('_', ' ')}) on "
                               f"{datetime.now(timezone.utc).strftime('%d %b %Y %H:%M UTC')}. Confidential: contains student information."), st["small"])]

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
                      title=f"{title} {s.student_id}", author="MODRIK", subject=detail["concern"]).build(story)
    audit.log(db, actor, "report.generate", "recommendation", rec.id, {"student_id": s.student_id, "rule_id": rec.rule_id}, request_id)
    return buf.getvalue(), f"MODRIK_{rec.rule_id}_{s.student_id}.pdf"
