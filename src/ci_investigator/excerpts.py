import re
from bisect import bisect_right

from .schemas import InvestigationError


FAILURE = re.compile(
    r"(?i)##\[error\]|Traceback \(most recent call last\)|\b\w*(?:Error|Exception)\b"
    r"|\berror (?:CS|NU|MSB)\d+|\[ERROR\]|\bFAIL(?:ED|URES)?\b(?!:\s*0+\b)"
    r"|\bnpm (?:ERR!|error)\b|\bHTTP(?: response)?:?\s+[45]\d\d"
)
PRIORITY_FAILURE = re.compile(
    r"(?i)##\[error\]|\[ERROR\]\s+\S|\berror (?:CS|NU|MSB)\d+"
    r"|\bnpm (?:ERR!|error)\b|\bFAIL(?:ED|URES)?\b(?!:\s*0+\b)"
)
FAILURE_DETAIL = re.compile(r"(?i)\b(?:expected|received|actual)\s*:|\bAssert\.\w+|\berror:\s+\S")
FAILURE_SUMMARY = re.compile(r"(?i)process completed with exit code|build fail(?:ed|ure)|tests?\s+(?:run|failed):")


def failure_anchors(lines: list[str]) -> list[int]:
    priority, details, summaries, other = [], [], [], []
    seen = set()
    for i, line in enumerate(lines):
        if not (FAILURE.search(line) or FAILURE_DETAIL.search(line)):
            continue
        signature = re.sub(r"^(?:L\d+:\s*)?\d{4}-\d\d-\d\d[T ][^\s]+\s*", "", line)
        if signature in seen:
            continue
        seen.add(signature)
        target = (
            summaries if FAILURE_SUMMARY.search(line) else
            details if FAILURE_DETAIL.search(line) else
            priority if PRIORITY_FAILURE.search(line) else other
        )
        target.append(i)
    return list(dict.fromkeys(
        priority[-2:] + priority[:4] + details[-4:] + details[:2]
        + summaries[-2:] + other[:2] + other[-2:]
    ))


def source_excerpt(text: str, max_chars: int, *, focus_errors: bool = False,
                   start_line: int | None = None, line_count: int = 60, query: str = "") -> str:
    if (
        (start_line is not None and (type(start_line) is not int or start_line < 1))
        or type(line_count) is not int or not 1 <= line_count <= 120
        or not isinstance(query, str) or len(query) > 120
        or (start_line is not None and query)
    ):
        raise InvestigationError("invalid_range", "Choose a positive start_line or a literal query, and 1 to 120 lines.")
    lines = text.splitlines() or [""]
    groups = [i for i, line in enumerate(lines) if "##[group]" in line]

    def render(selected: set[int]) -> str:
        parts = [f"Source has {len(lines)} lines. Original line numbers are shown."]
        previous = -1
        for i in sorted(selected):
            if i > previous + 1:
                parts.append(f"[... lines {previous + 2}-{i} omitted ...]")
            line = lines[i]
            if len(line) > 1000:
                match = (FAILURE_DETAIL.search(line) or FAILURE.search(line)) if focus_errors else None
                position = line.casefold().find(query.casefold()) if query else match.start() if match else 0
                start = max(0, position - 200)
                line = (
                    ("[... line start omitted ...] " if start else "")
                    + line[start:start + 900] + " [... line shortened ...]"
                )
            parts.append(f"L{i + 1}: {line}")
            previous = i
        if previous < len(lines) - 1:
            parts.append(f"[... lines {previous + 2}-{len(lines)} omitted ...]")
        return "\n".join(parts)

    if start_line is not None:
        if start_line > len(lines):
            raise InvestigationError("invalid_range", f"The source has only {len(lines)} lines.")
        anchor = start_line - 1
        blocks = [range(anchor, min(len(lines), anchor + line_count))]
    elif query:
        hits = [i for i, line in enumerate(lines) if query.casefold() in line.casefold()]
        if not hits:
            raise InvestigationError("context_not_found", "The requested text was not found in this source. Try a line range or another literal query.")
        blocks = []
        for anchor in hits[:3]:
            group = bisect_right(groups, anchor) - 1
            if group >= 0:
                blocks.append(range(groups[group], min(len(lines), groups[group] + 3)))
            start = max(0, anchor - line_count // 3)
            blocks.append(range(start, min(len(lines), start + line_count)))
    else:
        if len(text) <= max_chars:
            whole = render(set(range(len(lines))))
            if len(whole) <= max_chars:
                return whole
        blocks = []
        for anchor in failure_anchors(lines) if focus_errors else []:
            group = bisect_right(groups, anchor) - 1
            if group >= 0:
                blocks.append(range(groups[group], min(len(lines), groups[group] + 3)))
            if FAILURE_SUMMARY.search(lines[anchor]):
                start = max(groups[group] if group >= 0 else 0, anchor - 40)
                blocks.append(range(start, anchor + 1))
            blocks.append(range(anchor, min(len(lines), anchor + 8)))
            blocks.append(range(max(0, anchor - 5), min(len(lines), anchor + 14)))
        blocks.extend([range(min(5, len(lines))), range(max(0, len(lines) - 8), len(lines))])

    selected: set[int] = set()
    for block in blocks:
        for i in block:
            candidate = selected | {i}
            if len(render(candidate)) <= max_chars:
                selected = candidate
    result = render(selected)
    if not selected or len(result) > max_chars:
        raise InvestigationError("evidence_limit", "There is no room for more evidence. Request a smaller section.")
    return result
