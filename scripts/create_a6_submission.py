"""Build the A6 submission PDF and vector interface previews using stdlib only."""
from pathlib import Path
import textwrap


ROOT = Path(__file__).resolve().parents[1]
SCREENSHOTS = ROOT / "docs" / "screenshots"
PDF_PATH = ROOT / "docs" / "submission" / "InfraRisk-Analyzer-A6.pdf"


def escape_xml(value):
    return (value.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def svg_text(x, y, value, size=16, color="#eaf6ff", weight=400):
    return (f'<text x="{x}" y="{y}" fill="{color}" font-family="Arial, sans-serif" '
            f'font-size="{size}" font-weight="{weight}">{escape_xml(value)}</text>')


def svg_lines(x, y, value, chars=86, size=15, color="#c7d9e6", line_height=24):
    pieces = textwrap.wrap(value, chars) or [""]
    return "\n".join(svg_text(x, y + i * line_height, part, size, color) for i, part in enumerate(pieces))


def svg_card(x, y, width, height, title, label=None):
    result = [f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="14" fill="#122639" stroke="#365875"/>']
    if label:
        result.append(svg_text(x + 22, y + 32, label.upper(), 12, "#82e8ed", 700))
        result.append(svg_text(x + 22, y + 64, title, 20, "#effaff", 700))
    else:
        result.append(svg_text(x + 22, y + 38, title, 19, "#effaff", 700))
    return result


def svg_frame(title, content):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="1080" viewBox="0 0 1440 1080">
<rect width="1440" height="1080" fill="#091522"/>
<rect x="0" y="0" width="1440" height="42" fill="#07111c"/>
<circle cx="24" cy="21" r="6" fill="#e87873"/><circle cx="45" cy="21" r="6" fill="#e6b754"/><circle cx="66" cy="21" r="6" fill="#68bd89"/>
<rect x="220" y="9" width="1000" height="24" rx="12" fill="#122639"/>
{svg_text(565, 26, "localhost · InfraRisk Analyzer A6 demonstration", 12, "#9db6c9")}
<rect x="0" y="42" width="1440" height="1038" fill="#0d2032"/>
<rect x="0" y="42" width="1440" height="5" fill="#36c5d4"/>
{svg_text(78, 98, "INFRA RISK ANALYZER", 15, "#82e8ed", 700)}
{svg_text(78, 148, title, 34, "#effaff", 700)}
{svg_text(78, 183, "Completed Investigation Brief · DEMO-A6-01 · Educational demonstration data", 15, "#a9c0cf")}
{content}
</svg>'''


def make_recommendation_svg():
    c = []
    c += svg_card(78, 220, 1284, 265, "AI-generated Evidence Summary", "Current saved summary")
    c.append(svg_lines(102, 328, "The Incident Case describes a deleted volume and a deletion policy that could have protected it.", 110, 17))
    c.append(svg_text(102, 387, "Evidence gaps · The public case does not establish whether the local Affected System has the same condition.", 14, "#ffd477"))
    c += svg_card(78, 515, 1284, 390, "Choose a next review step", "Human decision support")
    c.append(svg_text(104, 630, "PRIMARY NEXT STEP", 13, "#82e8ed", 700))
    c.append(svg_text(104, 668, "Investigation Brief next check", 24, "#effaff", 700))
    c.append(svg_lines(104, 705, "Compare the proposed change with the documented deletion policy and recovery procedure.", 105, 17))
    c.append(svg_text(104, 782, "Why this is first: the completed Brief records it as the next check.", 16, "#d5e5ef"))
    c.append('<rect x="104" y="817" width="104" height="34" rx="17" fill="#7e5e1c" stroke="#ffd477"/>')
    c.append(svg_text(130, 840, "MEDIUM", 14, "#ffe09a", 700))
    c.append(svg_text(226, 840, "Cited evidence is available; scope and local applicability remain limited.", 15, "#c7d9e6"))
    return svg_frame("Evidence Summary with a primary next step", "\n".join(c))


def make_comparison_svg():
    c = [svg_text(78, 238, "COMPARE REVIEW OPTIONS", 13, "#82e8ed", 700)]
    cards = [
        (78, "PRIMARY", "Investigation Brief next check", "Compare the proposed change with the documented deletion policy and recovery procedure."),
        (512, "ALTERNATIVE 1", "Remaining uncertainty", "The public Incident Case does not establish whether the local Affected System has the same configuration."),
        (946, "ALTERNATIVE 2", "Missing-control question", "Confirm whether deletion protection and recovery steps are documented for the proposed change."),
    ]
    for x, label, title, detail in cards:
        c += svg_card(x, 270, 416, 510, title, label)
        c.append(svg_lines(x + 22, 375, detail, 40, 15, "#d2e1eb", 23))
        c.append(svg_text(x + 22, 504, "BRIEF BASIS", 12, "#82e8ed", 700))
        basis = "next_checks" if label == "PRIMARY" else ("uncertainty" if label == "ALTERNATIVE 1" else "missing_control")
        c.append(svg_text(x + 22, 529, f"Investigation Brief · {basis}", 14, "#c7d9e6"))
        c.append(svg_text(x + 22, 589, "EVIDENCE SUPPORT", 12, "#82e8ed", 700))
        c.append('<rect x="%d" y="610" width="105" height="34" rx="17" fill="#7e5e1c" stroke="#ffd477"/>' % (x + 22))
        c.append(svg_text(x + 48, 633, "MEDIUM", 14, "#ffe09a", 700))
        c.append(svg_lines(x + 22, 690, "One retained Incident Case supports the context; the summary states an evidence or scope limitation.", 42, 13, "#a9c0cf", 20))
    c.append('<rect x="78" y="823" width="1284" height="94" rx="12" fill="#302817" stroke="#b88e3c"/>')
    c.append(svg_text(104, 860, "Confidence explains evidence support, not probability of correctness or local exposure.", 17, "#ffe09a", 600))
    c.append(svg_text(104, 890, "Retained excerpts support the historical incident pattern; inspect source scope before acting.", 15, "#d9c79e"))
    return svg_frame("Alternatives, comparison, and confidence", "\n".join(c))


def make_feedback_svg():
    c = []
    c += svg_card(78, 220, 1284, 730, "Record your decision", "Operator feedback")
    c.append(svg_text(104, 325, "How did you respond to the primary recommendation?", 19, "#effaff", 700))
    choices = ["Accept the primary step", "Choose an alternative", "Reject the recommendation"]
    for i, label in enumerate(choices):
        y = 366 + i * 65
        c.append(f'<rect x="104" y="{y}" width="1200" height="50" rx="8" fill="#0b1e2e" stroke="#365875"/>')
        c.append(f'<circle cx="128" cy="{y + 25}" r="8" fill="#0b1e2e" stroke="#70e8f2" stroke-width="2"/>')
        c.append(svg_text(153, y + 31, label, 15, "#d9e8f2", 600))
    c.append(svg_text(104, 585, "Which alternative did you choose?  (only if selected above)", 14, "#effaff", 700))
    c.append('<rect x="104" y="600" width="1200" height="42" rx="8" fill="#0b1e2e" stroke="#54758a"/>')
    c.append(svg_text(120, 627, "Choose an alternative", 14, "#d9e8f2"))
    c.append(svg_text(104, 678, "HOW USEFUL WAS THIS COMPARISON?  (required)", 14, "#effaff", 700))
    for i in range(5):
        x = 111 + i * 57
        c.append(f'<circle cx="{x}" cy="718" r="18" fill="{"#165263" if i == 3 else "#0d2032"}" stroke="#70e8f2"/>')
        c.append(svg_text(x - 4, 724, str(i + 1), 14, "#effaff", 700))
    c.append(svg_text(420, 724, "1 = Not useful", 14, "#a9c0cf"))
    c.append(svg_text(1080, 724, "5 = Very useful", 14, "#a9c0cf"))
    c.append(svg_text(104, 778, "Optional comment", 14, "#effaff", 700))
    c.append('<rect x="104" y="794" width="1200" height="68" rx="8" fill="#071522" stroke="#54758a"/>')
    c.append(svg_text(120, 834, "What helped or was missing? Avoid sensitive or production details.", 14, "#8199aa"))
    c.append('<rect x="104" y="884" width="270" height="46" rx="8" fill="#155363" stroke="#70e8f2"/>')
    c.append(svg_text(124, 913, "Save decision and rating", 15, "#effaff", 700))
    c.append(svg_text(80, 986, "Saved telemetry: response · selected step · confidence · rating · comment · UTC timestamp", 15, "#a9c0cf"))
    return svg_frame("Feedback and persisted decision telemetry", "\n".join(c))


def pdf_escape(value):
    value = (value.replace("—", "-").replace("–", "-").replace("·", " | ")
             .replace("→", "->").replace("’", "'").replace("“", '"').replace("”", '"'))
    value = value.encode("latin-1", "replace").decode("latin-1")
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class Page:
    def __init__(self, number, title, eyebrow="A6 DECISION SUPPORT"):
        self.commands = []
        self.number = number
        self.rect(0, 0, 612, 792, "#091522")
        self.rect(0, 782, 612, 10, "#36c5d4")
        self.text(46, 754, eyebrow, 9, "#82e8ed", True)
        self.text(46, 724, title, 23, "#effaff", True)
        self.line(46, 708, 566, 708, "#365875", 1)
        self.text(46, 25, "Isaac Lares | IT 401 | InfraRisk Analyzer | 24 November 2026", 8, "#8fa7b7")
        self.text(542, 25, str(number), 8, "#8fa7b7")

    @staticmethod
    def color(value):
        return tuple(int(value[i:i + 2], 16) / 255 for i in (1, 3, 5))

    def rect(self, x, y, w, h, fill, stroke=None, radius=0):
        r, g, b = self.color(fill)
        self.commands.append(f"{r:.3f} {g:.3f} {b:.3f} rg")
        if stroke:
            sr, sg, sb = self.color(stroke)
            self.commands.append(f"{sr:.3f} {sg:.3f} {sb:.3f} RG 1 w")
        self.commands.append(f"{x} {y} {w} {h} re {'B' if stroke else 'f'}")

    def line(self, x1, y1, x2, y2, color="#365875", width=1):
        r, g, b = self.color(color)
        self.commands.append(f"{r:.3f} {g:.3f} {b:.3f} RG {width} w {x1} {y1} m {x2} {y2} l S")

    def text(self, x, y, value, size=11, color="#d3e3ed", bold=False):
        r, g, b = self.color(color)
        font = "F2" if bold else "F1"
        self.commands.append(f"BT /{font} {size} Tf {r:.3f} {g:.3f} {b:.3f} rg 1 0 0 1 {x} {y} Tm ({pdf_escape(value)}) Tj ET")

    def paragraph(self, x, y, value, chars=86, size=10, color="#c7d9e6", line=14):
        for i, part in enumerate(textwrap.wrap(value, chars) or [""]):
            self.text(x, y - i * line, part, size, color)
        return y - len(textwrap.wrap(value, chars) or [""]) * line


def pdf_interface_card(page, x, y, width, title, label, body, confidence="MEDIUM"):
    page.rect(x, y - 135, width, 135, "#122639", "#365875")
    page.text(x + 12, y - 18, label.upper(), 7, "#82e8ed", True)
    page.text(x + 12, y - 39, title, 11, "#effaff", True)
    page.paragraph(x + 12, y - 59, body, chars=max(24, int(width / 5.3)), size=8, line=11)
    concept = {
        "Primary": "incident_mechanism",
        "Alternative 1": "evidence_gaps",
        "Alternative 2": "supporting_guidance",
    }.get(label, "matching A5 concept")
    page.text(x + 12, y - 101, f"Matched A5 concept: {concept}", 7, "#9db6c9")
    page.text(x + 12, y - 119, f"Evidence Support: {confidence}", 8, "#ffd477", True)


def build_pdf():
    pages = []

    p = Page(1, "From AI summary to a human decision")
    p.text(46, 680, "A6 release evidence", 13, "#effaff", True)
    p.paragraph(46, 654, "InfraRisk Analyzer helps an Operator choose a useful next review step after an A5 source-backed Evidence Summary. It explains the basis, compares alternatives, communicates evidence support, and records the Operator's response.", 92)
    p.text(46, 580, "Decision workflow", 14, "#effaff", True)
    steps = [
        "1  Operator request and completed Investigation Brief",
        "2  Retrieve retained Incident Case, Industry Guidance, and Research",
        "3  Generate and save the A5 Evidence Summary with citations",
        "4  Match summary to current inputs; explain Brief-based review steps",
        "5  Compare evidence support and select, accept, or reject",
        "6  Persist shown options, confidence, response, rating, comment, and time",
    ]
    y = 548
    for i, step in enumerate(steps):
        p.rect(62, y - 21, 490, 31, "#122639", "#365875")
        p.text(75, y - 10, step, 9, "#d9e8f2", i in (0, 5))
        if i < len(steps) - 1:
            p.line(306, y - 22, 306, y - 36, "#70e8f2", 1.5)
        y -= 47
    p.text(46, 220, "Decision problem", 12, "#effaff", True)
    p.paragraph(46, 201, "The Operator must decide which bounded review step to take without treating a public Incident Case as proof of local exposure or as production approval.", 91)
    p.text(46, 150, "Target user", 12, "#effaff", True)
    p.paragraph(46, 131, "Junior sysadmin, network-ops practitioner, or DevOps learner preparing or reviewing an IT Change.", 91)
    pages.append(p)

    p = Page(2, "Recommendation and supporting evidence", "A6 INTERFACE PREVIEW 1")
    p.text(46, 686, "Representative screen view generated from the A6 local demonstration data.", 9, "#a9c0cf")
    p.rect(46, 536, 520, 130, "#122639", "#365875")
    p.text(62, 645, "AI-generated Evidence Summary", 14, "#effaff", True)
    p.text(62, 622, "Current saved summary | Gemini output retained from A5", 8, "#9db6c9")
    p.paragraph(62, 594, "The Incident Case describes a deleted volume and a deletion policy that could have protected it.", 82, 9)
    p.text(62, 553, "Evidence gap: local applicability is unknown.", 8, "#ffd477", True)
    p.rect(46, 294, 520, 220, "#102a3c", "#57bdc9")
    p.text(62, 489, "HUMAN DECISION SUPPORT", 8, "#82e8ed", True)
    p.text(62, 463, "Choose a next review step", 19, "#effaff", True)
    p.text(62, 426, "PRIMARY NEXT STEP", 8, "#82e8ed", True)
    p.text(62, 403, "Investigation Brief next check", 12, "#effaff", True)
    p.paragraph(62, 383, "Compare the proposed change with the documented deletion policy and recovery procedure.", 81, 9)
    p.text(62, 340, "Why first: this is the completed Brief's authored next check.", 8)
    p.rect(62, 305, 70, 22, "#7e5e1c", "#ffd477")
    p.text(75, 312, "MEDIUM", 8, "#ffe09a", True)
    p.text(143, 312, "Cited evidence with scope limitations", 8, "#c7d9e6")
    p.text(46, 260, "Relevant retained excerpt", 11, "#effaff", True)
    p.rect(46, 145, 520, 96, "#0d2032", "#365875")
    p.text(62, 220, "S1 | AWS EBS volume incident | cause", 8, "#82e8ed", True)
    p.paragraph(62, 197, "The operator error deleted the volume, but the volume should have been protected by a deletion policy.", 82, 9)
    p.paragraph(46, 115, "The excerpt supports the reported incident pattern. It does not establish that the proposed IT Change or local Affected System shares the same condition.", 90, 8, "#ffd477")
    pages.append(p)

    p = Page(3, "Alternatives, comparison, and confidence", "A6 INTERFACE PREVIEW 2")
    p.text(46, 686, "The primary step comes from next_checks; alternatives come from Brief uncertainty and missing_control.", 8, "#a9c0cf")
    pdf_interface_card(p, 46, 655, 165, "Investigation Brief next check", "Primary", "Compare the proposed change with the deletion policy and recovery procedure.")
    pdf_interface_card(p, 223, 655, 165, "Remaining uncertainty", "Alternative 1", "The public case does not establish whether the local system has the same configuration.")
    pdf_interface_card(p, 400, 655, 166, "Missing-control question", "Alternative 2", "Confirm deletion protection and recovery steps are documented for this change.")
    p.text(46, 486, "Comparison criteria", 12, "#effaff", True)
    p.rect(46, 334, 520, 128, "#122639", "#365875")
    p.text(62, 438, "Option", 9, "#82e8ed", True)
    p.text(235, 438, "Brief basis", 9, "#82e8ed", True)
    p.text(405, 438, "Evidence Support", 9, "#82e8ed", True)
    rows = [
        ("Primary", "next_checks", "Medium"),
        ("Alternative 1", "uncertainty", "Medium"),
        ("Alternative 2", "missing_control", "Medium"),
    ]
    y = 408
    for name, basis, support in rows:
        p.line(60, y + 13, 552, y + 13, "#365875", .6)
        p.text(62, y, name, 8)
        p.text(235, y, basis, 8)
        p.text(405, y, support, 8, "#ffd477", True)
        y -= 31
    p.text(46, 302, "Confidence rule", 12, "#effaff", True)
    p.paragraph(46, 282, "Confidence is calculated for each option from claims matching that option's A5 concepts. High requires two or more retained sources and no limitation in those matching sections. Medium means a concept-matched claim with one source or a relevant limitation. Low means only general overview context. No usable citations means no comparison. Local applicability remains unknown at every level.", 92, 9)
    p.rect(46, 130, 520, 66, "#302817", "#b88e3c")
    p.paragraph(61, 174, "Evidence Support is not probability of correctness or local exposure. Citation matching does not establish entailment; inspect sources and limitations.", 80, 9, "#ffe09a")
    pages.append(p)

    p = Page(4, "Decision feedback and persisted telemetry", "A6 INTERFACE PREVIEW 3")
    p.text(46, 686, "One submission captures the Operator's response to the exact options displayed.", 9, "#a9c0cf")
    p.rect(46, 347, 520, 315, "#122639", "#365875")
    p.text(62, 637, "How did you respond to the primary recommendation?", 11, "#effaff", True)
    choices = ["Accept the primary step", "Choose an alternative", "Reject the recommendation"]
    y = 606
    for i, choice in enumerate(choices):
        p.rect(62, y - 12, 486, 26, "#0b1e2e", "#365875")
        p.text(76, y - 3, "( ) " + choice, 8)
        y -= 37
    p.text(62, 492, "Which alternative did you choose?  (only if selected above)", 8, "#effaff", True)
    p.rect(62, 465, 486, 22, "#0b1e2e", "#54758a")
    p.text(74, 472, "Choose an alternative", 7, "#c7d9e6")
    p.text(62, 447, "How useful was this comparison?  (required)", 8, "#effaff", True)
    for i in range(5):
        p.rect(62 + i * 38, 412, 26, 25, "#0d2032", "#70e8f2")
        p.text(72 + i * 38, 420, str(i + 1), 8, "#effaff", True)
    p.text(62, 397, "1 = Not useful", 7, "#9db6c9")
    p.text(470, 397, "5 = Very useful", 7, "#9db6c9")
    p.rect(62, 358, 190, 26, "#155363", "#70e8f2")
    p.text(75, 367, "Save decision and rating", 8, "#effaff", True)
    p.text(46, 325, "Persisted Decision Support Record", 12, "#effaff", True)
    fields = [
        "Shown recommendation and alternatives, evidence, and displayed confidence",
        "Decision: accept, reject, or select alternative; selected option where applicable",
        "Usefulness rating (1-5), optional comment, summary and Brief IDs, UTC timestamp",
        "Snapshot of the options shown so later review is independent of mutable evidence",
    ]
    y = 301
    for item in fields:
        p.text(60, y, "• " + item, 9)
        y -= 24
    p.paragraph(46, 193, "Recent records are visible on the summary page. Ratings are subjective feedback; they do not prove a step was performed or improved an outcome.", 90, 9)
    p.text(46, 141, "Future evaluation", 12, "#effaff", True)
    p.paragraph(46, 120, "Use Operator studies to assess clarity and usefulness. Collect follow-up outcomes only when Operators verify them; do not treat user ratings as an accuracy benchmark.", 90, 9)
    pages.append(p)

    p = Page(5, "Reliability, organization, and evaluation")
    sections = [
        ("Decision support", "Target: the Operator. Decision: choose a bounded next review step after a completed Brief and current A5 summary."),
        ("Explainability", "The deterministic selection uses next_checks first, then uncertainty and missing_control. Source excerpts support incident context; limits remain visible."),
        ("Reliability", "No summary prompts generation. Historical or stale summaries stay readable but have no current comparison. Missing citations, a missing next check, or fewer than two usable Brief questions show a no-recommendation state. Gemini failure creates no fabricated result."),
        ("Feedback persistence", "DecisionSupportRecord stores shown options, confidence, response, rating, comment, summary/Brief IDs, and timestamp in MySQL. On November 30, the student reported a successful disposable MySQL persistence smoke check."),
        ("Evaluation", "The UI makes evidence and alternatives comparable and captures usefulness feedback. Limits include Brief quality, citation entailment, a small set of options, and no verified outcome data."),
        ("Application organization", "services/decision_support.py separates DSS rules from A5 retrieval and Gemini generation; routes/incident_evidence.py owns the workflow; models/__init__.py stores telemetry."),
        ("Future work", "Study Operator usefulness, refine Brief-to-evidence mapping, and add options only when their source and decision boundary are clear."),
    ]
    y = 680
    for title, body in sections:
        p.text(46, y, title, 11, "#effaff", True)
        y = p.paragraph(46, y - 18, body, 89, 8, "#c7d9e6", 11) - 11
    p.text(46, 108, "Representative interface previews", 10, "#82e8ed", True)
    p.paragraph(46, 90, "Three vector previews accompany this PDF: recommendation and evidence, alternative comparison and confidence, and feedback controls. They are design views based on the delivered template and local educational demonstration data.", 89, 8)
    pages.append(p)

    objects = []
    def add(data):
        objects.append(data if isinstance(data, bytes) else data.encode("latin-1", "replace"))
        return len(objects)

    catalog_id = add(b"")
    pages_id = add(b"")
    font_regular = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font_bold = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
    page_ids = []
    for page in pages:
        stream = "\n".join(page.commands).encode("latin-1", "replace")
        content_id = add(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
        page_id = add(f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 {font_regular} 0 R /F2 {font_bold} 0 R >> >> /Contents {content_id} 0 R >>".encode())
        page_ids.append(page_id)
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode()
    objects[pages_id - 1] = (f"<< /Type /Pages /Kids [{' '.join(f'{n} 0 R' for n in page_ids)}] /Count {len(page_ids)} >>".encode())
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode())
        output.extend(obj)
        output.extend(b"\nendobj\n")
    xref = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    PDF_PATH.write_bytes(output)


def main():
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    (SCREENSHOTS / "a6-decision-support-desktop.svg").write_text(make_recommendation_svg(), encoding="utf-8")
    (SCREENSHOTS / "a6-decision-support-comparison.svg").write_text(make_comparison_svg(), encoding="utf-8")
    (SCREENSHOTS / "a6-decision-support-feedback.svg").write_text(make_feedback_svg(), encoding="utf-8")
    build_pdf()
    print(f"Wrote {PDF_PATH}")


if __name__ == "__main__":
    main()
