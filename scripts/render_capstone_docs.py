"""Render the concise submission documents and reject unexpected page counts."""
import argparse
import html
import re
import textwrap
from pathlib import Path

from pypdf import PdfReader
from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def inline(text):
    text = html.escape(text)
    text = re.sub(r"`([^`]+)`", r'<font name="Courier">\1</font>', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    return re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        lambda m: f'<link href="{m[2]}" color="#2563eb">{m[1]}</link>' if m[2].startswith("https://") else m[1],
        text,
    )


def architecture(lines, width):
    """Render the documents' acyclic Mermaid subset as selectable PDF vectors."""
    nodes, edges = {}, []
    if not lines or lines[0].strip() != "flowchart TB":
        raise ValueError("PDF diagrams require flowchart TB.")
    for line in lines[1:]:
        if not line.strip():
            continue
        node = re.fullmatch(r'\s*(\w+)\["([^"]+)"\]\s*', line)
        edge = re.fullmatch(r"\s*(\w+)\s*-->\s*(\w+)\s*", line)
        if node:
            if node[1] in nodes:
                raise ValueError("Diagram node IDs must be unique.")
            nodes[node[1]] = node[2]
        elif edge:
            edges.append((edge[1], edge[2]))
        else:
            raise ValueError(f"Unsupported PDF diagram syntax: {line.strip()}")
    if not nodes or any(a not in nodes or b not in nodes for a, b in edges):
        raise ValueError("Diagram edges must reference declared nodes.")
    levels, remaining = {}, set(nodes)
    while remaining:
        ready = [key for key in nodes if key in remaining
                 and all(a in levels for a, b in edges if b == key)]
        if not ready:
            raise ValueError("PDF architecture diagrams must not contain cycles.")
        for key in ready:
            levels[key] = max((levels[a] + 1 for a, b in edges if b == key), default=0)
            remaining.remove(key)
    layers = [[key for key in nodes if levels[key] == level] for level in range(max(levels.values()) + 1)]
    if max(map(len, layers)) > 3:
        raise ValueError("PDF diagrams support at most three nodes per layer.")
    node_height, gap = 25, 10
    height = len(layers) * (node_height + gap) + 8
    drawing = Drawing(width, height)
    positions = {}
    for level, layer in enumerate(layers):
        box_width = min(290, width / len(layer) - 16)
        for index, key in enumerate(layer):
            x = width * (index + 0.5) / len(layer)
            y = height - 6 - node_height - level * (node_height + gap)
            positions[key] = x, y, box_width
    for a, b in edges:
        x1, y1, _ = positions[a]
        x2, y2, _ = positions[b]
        end = y2 + node_height
        drawing.add(Line(x1, y1, x2, end, strokeColor=colors.HexColor("#64748b"), strokeWidth=0.8))
        drawing.add(Polygon([x2, end, x2 - 2.5, end + 4, x2 + 2.5, end + 4],
                            fillColor=colors.HexColor("#64748b"), strokeColor=None))
    for key, (x, y, box_width) in positions.items():
        label = textwrap.wrap(nodes[key], width=int((box_width - 12) / 4.1))
        if len(label) > 2:
            raise ValueError(f"Diagram label is too long: {nodes[key]}")
        drawing.add(Rect(x - box_width / 2, y, box_width, node_height, rx=4,
                         fillColor=colors.HexColor("#eff6ff"), strokeColor=colors.HexColor("#93c5fd")))
        for index, text in enumerate(label):
            drawing.add(String(x, y + node_height / 2 + (len(label) - 1) * 4.5 - index * 9 - 2.5,
                               text, textAnchor="middle", fontName="Helvetica", fontSize=8,
                               fillColor=colors.HexColor("#0f172a")))
    return drawing


def render(source, output, expected_pages):
    styles = getSampleStyleSheet()
    styles["Normal"].fontSize = 9.5
    styles["Normal"].leading = 13
    styles["Normal"].spaceAfter = 7
    styles["Heading1"].fontSize = 17
    styles["Heading1"].leading = 20
    styles["Heading1"].spaceAfter = 10
    styles["Heading2"].fontSize = 11.5
    styles["Heading2"].leading = 15
    styles["Heading2"].spaceBefore = 8
    styles["Heading2"].spaceAfter = 6
    styles["Heading3"].fontSize = 10
    styles["Heading3"].leading = 13
    styles["Heading3"].spaceBefore = 6
    styles["Heading3"].spaceAfter = 4
    styles.add(ParagraphStyle("Cell", parent=styles["Normal"], fontSize=8.5, leading=11, spaceAfter=0, alignment=TA_LEFT))
    story, table_lines = [], []
    width = A4[0] - 84

    def flush_table():
        if not table_lines:
            return
        rows = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in table_lines]
        rows = [row for row in rows if not all(re.fullmatch(r":?-+:?", cell) for cell in row)]
        if len({len(row) for row in rows}) != 1:
            raise ValueError("Every table row must have the same number of columns.")
        cells = [[Paragraph(inline(cell), styles["Cell"]) for cell in row] for row in rows]
        table = Table(cells, colWidths=[width / len(rows[0])] * len(rows[0]), repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.extend([table, Spacer(1, 7)])
        table_lines.clear()

    diagram = None
    for line in source.read_text(encoding="utf-8").splitlines():
        if diagram is not None:
            if line.strip() == "```":
                story.extend([architecture(diagram, width), Spacer(1, 5)])
                diagram = None
            else:
                diagram.append(line)
            continue
        if line.strip() == "```mermaid":
            flush_table()
            diagram = []
            continue
        if line.startswith("```"):
            raise ValueError("Only Mermaid diagram fences are supported in concise PDFs.")
        if line.startswith("|"):
            table_lines.append(line)
            continue
        flush_table()
        if line == "<!-- pagebreak -->":
            story.append(PageBreak())
        elif line.strip():
            heading = re.match(r"^(#{1,3}) (.+)$", line)
            style = f"Heading{len(heading[1])}" if heading else "Normal"
            text = heading[2] if heading else line
            story.append(Paragraph(inline(text), styles[style]))
    if diagram is not None:
        raise ValueError("Unclosed Mermaid diagram fence.")
    flush_table()
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp.pdf")

    def footer(canvas, document):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#475569"))
        canvas.drawString(42, 24, "Trace | AI Engineering capstone")
        canvas.drawRightString(A4[0] - 42, 24, str(document.page))

    try:
        SimpleDocTemplate(str(temporary), pagesize=A4, rightMargin=42, leftMargin=42,
                          topMargin=38, bottomMargin=40, title=source.stem).build(
                              story, onFirstPage=footer, onLaterPages=footer)
        pdf = PdfReader(temporary)
        if len(pdf.pages) != expected_pages:
            raise ValueError(f"Expected {expected_pages} pages, rendered {len(pdf.pages)}; shorten overflowing content.")
        if any(len((page.extract_text() or "").strip()) < 80 for page in pdf.pages):
            raise ValueError("A rendered page is unexpectedly empty.")
        temporary.replace(output)
    finally:
        if temporary.exists():
            temporary.unlink()
    print(f"{output.name}: verified {expected_pages} pages")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected-pages", type=int, required=True)
    args = parser.parse_args()
    render(args.input, args.output, args.expected_pages)
