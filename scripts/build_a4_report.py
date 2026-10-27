"""Build the self-contained A4 HTML report from the versioned README.

Supports the small Markdown subset used by this repository's submission README;
uses only the Python standard library. Chrome renders the resulting PDF.
"""
from html import escape
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
BRANCH = "https://github.com/light-piece/isaaclares-it401-final-project-example/blob/isaaclares-it401-a4/"


def inline(text):
    text = escape(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", text)
    def link(match):
        label, target = match.groups()
        if not target.startswith(("http:", "https:", "#")):
            target = BRANCH + target
        return f'<a href="{target}">{label}</a>'
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, text)


def render(markdown):
    lines = markdown.splitlines()
    output, paragraph = [], []
    def flush():
        if paragraph:
            output.append("<p>" + inline(" ".join(paragraph)) + "</p>")
            paragraph.clear()
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("```"):
            flush(); code = []; index += 1
            while index < len(lines) and not lines[index].startswith("```"):
                code.append(lines[index]); index += 1
            output.append("<pre><code>" + escape("\n".join(code)) + "</code></pre>")
        elif line.startswith("|"):
            flush(); rows = []
            while index < len(lines) and lines[index].startswith("|"):
                cells = [cell.strip() for cell in lines[index].strip().strip("|").split("|")]
                if not all(re.fullmatch(r"[-: ]+", cell) for cell in cells):
                    rows.append(cells)
                index += 1
            output.append('<table><thead><tr>' + ''.join('<th>' + inline(cell) + '</th>' for cell in rows[0]) + '</tr></thead><tbody>')
            output.extend('<tr>' + ''.join('<td>' + inline(cell) + '</td>' for cell in row) + '</tr>' for row in rows[1:])
            output.append('</tbody></table>'); continue
        elif line.startswith("!["):
            flush()
            match = re.fullmatch(r"!\[([^\]]+)\]\(([^)]+)\)", line)
            if not match:
                raise ValueError(f"Unsupported image syntax: {line}")
            caption, target = match.groups()
            image = ROOT / target
            if not image.is_file():
                raise FileNotFoundError(image)
            relative = "../screenshots/" + image.name
            mobile = ' class="mobile"' if "mobile" in image.name else ""
            output.append(f'<figure><img{mobile} src="{relative}" alt="{escape(caption)}"><figcaption>{escape(caption)}</figcaption></figure>')
        elif re.match(r"^#{1,6} ", line):
            flush(); level = len(line) - len(line.lstrip("#"))
            title = line[level + 1:]
            anchor = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            output.append(f'<h{level} id="{anchor}">{inline(title)}</h{level}>')
        elif line.startswith("- "):
            flush(); output.append('<ul>')
            while index < len(lines) and lines[index].startswith('- '):
                output.append('<li>' + inline(lines[index][2:]) + '</li>'); index += 1
            output.append('</ul>'); continue
        elif not line.strip():
            flush()
        else:
            paragraph.append(line)
        index += 1
    flush()
    return "\n".join(output)


def main():
    measured = json.loads((ROOT / "docs/a4/verification.json").read_text())
    tests = (ROOT / "docs/a4/test-results.txt").read_text().strip()
    rubric = (
        ("Search interface and query processing", 15, "GET interface, normalization, preserved input, Manning discussion"),
        ("Multi-field retrieval and Boolean filtering", 20, "Searchable Information; parameterized OR fields / AND filters"),
        ("Sorting and relevance ranking", 15, "SQL CASE weights, four orderings, ranking screenshot"),
        ("Pagination and results presentation", 10, "SQL LIMIT/OFFSET, Previous/Next, result range and screenshots"),
        ("Search telemetry", 10, "Persisted MySQL rows and telemetry screenshot"),
        ("Reliability and error handling", 10, "Error-state table, MySQL checks and regression coverage"),
        ("Search evaluation", 10, "Seven judged queries; intent-based precision, recall and refinement"),
        ("Application organization", 5, "Routes, retrieval service, models, templates and directory tree"),
        ("Documentation and PDF evidence", 5, "README, schema, installation, environment, screenshots and this PDF"),
    )
    rows = ''.join(f'<tr><td>{escape(name)}</td><td>{points}</td><td>{escape(evidence)}</td></tr>' for name, points, evidence in rubric)
    cover = f'''<section class="cover"><p class="kicker">IT 401 · Assignment 4</p><h1>InfraRisk<br>Analyzer</h1>
    <p class="subtitle">Expanding the Web Intelligence Application with Search</p>
    <p><strong>Isaac Lares</strong><br>Submission evidence · {escape(measured['checked_at_utc'][:10])} UTC</p>
    <div class="metrics"><div><b>MySQL</b><span>Verified persistence</span></div><div><b>{len(measured['queries'])} queries</b><span>Measured retrieval evaluation</span></div><div><b>10 captures</b><span>Desktop and mobile evidence</span></div></div>
    <p class="branch">Branch: <a href="{BRANCH.replace('/blob/', '/tree/')}">isaaclares-it401-a4</a></p>
    <p class="disclosure">Educational source-backed investigations and fictional proposed IT Changes. Search matches inform human review; the application grants no production approval.</p></section>
    <section class="rubric"><h1>Submission guide</h1><p>This report contains the complete A4 README and its screenshots. The table maps the supplied grading rubric to the evidence; it does not assign a predicted grade.</p>
    <table><thead><tr><th>Rubric category</th><th>Points</th><th>Evidence in this report</th></tr></thead><tbody>{rows}</tbody></table>
    <h2>Verification record</h2><p>Configured MySQL database: {measured['source_records']} curated source records and {measured['saved_reviews']} labeled demonstration reviews. Existing records were preserved. CRUD was verified across separate application instances with a disposable review.</p>
    <pre>{escape(tests)}</pre><p>Raw verification: docs/a4/verification.json. Browser checks: docs/a4/browser-verification.json.</p></section>'''
    css = '''@page { size: Letter; margin: .55in .55in .65in; }
    * { box-sizing: border-box; } body { color: #182c3d; font: 10pt/1.48 Arial, sans-serif; margin: 0; }
    h1,h2,h3 { color: #0b3447; line-height: 1.16; break-after: avoid; } h1 { font-size: 26pt; margin: 24pt 0 12pt; }
    h2 { border-bottom: 1px solid #a8c9d3; font-size: 16pt; margin: 24pt 0 10pt; padding-bottom: 6pt; }
    h3 { font-size: 12pt; margin: 18pt 0 8pt; } p { margin: 8pt 0; orphans: 3; widows: 3; }
    a { color: #006b80; text-decoration: underline; overflow-wrap: anywhere; } li { margin-bottom: 5pt; }
    code { background: #eef3f6; font: 8.4pt/1.45 Menlo, monospace; overflow-wrap: anywhere; }
    pre { background: #eef3f6; border-left: 3px solid #118b98; font: 8pt/1.5 Menlo, monospace; padding: 12pt; white-space: pre-wrap; overflow-wrap: anywhere; break-inside: avoid; }
    table { border-collapse: collapse; font-size: 8.2pt; line-height: 1.4; margin: 12pt 0; width: 100%; }
    thead { display: table-header-group; } th { background: #123b50; color: #fff; text-align: left; }
    th,td { border: 1px solid #c9d7df; padding: 7pt; vertical-align: top; overflow-wrap: anywhere; } tr { break-inside: avoid; }
    tbody tr:nth-child(even) { background: #f2f7f9; } figure { margin: 14pt 0 24pt; break-inside: avoid; }
    figure img { display: block; margin: 0 auto; max-height: 6.7in; object-fit: contain; width: 100%; }
    figure img.mobile { max-height: 6.4in; width: auto; max-width: 100%; } figcaption { color: #536b7d; font-size: 8.7pt; margin-top: 8pt; }
    .cover { break-after: page; min-height: 8.6in; padding: 26pt 16pt 0; border-top: 7px solid #12a7ac; }
    .kicker { color: #007983; font-size: 11pt; font-weight: 700; letter-spacing: 2pt; text-transform: uppercase; }
    .cover h1 { font-size: 54pt; letter-spacing: -2pt; margin: 44pt 0 18pt; } .subtitle { font-size: 20pt; max-width: 400pt; line-height: 1.3; }
    .metrics { display: flex; gap: 10pt; margin: 38pt 0; } .metrics div { background: #edf5f7; border-top: 3px solid #1b9baa; flex: 1; padding: 12pt; }
    .metrics b,.metrics span { display: block; } .metrics b { font-size: 16pt; } .metrics span { font-size: 8pt; margin-top: 5pt; }
    .branch { margin-top: 35pt; } .disclosure { color: #536b7d; font-size: 9pt; margin-top: 26pt; max-width: 420pt; }
    .rubric { break-after: page; } .report > h1:first-child { margin-top: 0; }
    '''
    html = '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>InfraRisk Analyzer — Isaac Lares — IT 401 A4</title><style>' + css + '</style></head><body>' + cover + '<main class="report">' + render((ROOT / 'README.md').read_text()) + '</main></body></html>\n'
    target = ROOT / 'docs/submission/a4-submission.html'
    target.write_text(html)
    print(f'Built {target.relative_to(ROOT)}; {html.count("<img")} embedded screenshot references.')


if __name__ == '__main__':
    main()
