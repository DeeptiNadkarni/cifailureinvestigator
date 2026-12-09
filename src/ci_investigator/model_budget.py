import json

import tiktoken

from .config import Settings
from .excerpts import FAILURE_DETAIL, failure_anchors
from .schemas import InvestigationError


class ModelBudget:
    def __init__(self, settings: Settings):
        self.input_remaining = settings.model_max_input_tokens
        self.output_remaining = settings.model_max_output_tokens
        self.round_output = settings.model_max_round_output_tokens
        self.encoding = tiktoken.get_encoding("o200k_base")

    def excerpt(self, text: str, limit: int, focus_errors: bool = False) -> str:
        tokens = self.encoding.encode(text, disallowed_special=())
        if len(tokens) <= limit:
            return text
        lines = text.splitlines(keepends=True)
        anchors = failure_anchors(lines)[:8] if focus_errors else []
        if anchors:
            offsets = [0]
            for line in lines:
                offsets.append(offsets[-1] + len(line))
            selected = []
            for anchor in anchors:
                detail = FAILURE_DETAIL.search(lines[anchor])
                selected.append(offsets[anchor] + (detail.start() if detail else 0))
            group_starts = set()
            for position in selected:
                group = text.rfind("##[group]", 0, position)
                if group >= 0:
                    group_starts.add(group)
            selected = sorted(set(selected) | group_starts)
            edge = limit // 4
            window = (limit - edge * 2) // len(selected)
            ranges = [(0, edge), (len(tokens) - edge, len(tokens))]
            for position in selected:
                center = len(self.encoding.encode(text[:position], disallowed_special=()))
                start = max(0, center - window // 4)
                ranges.append((start, min(len(tokens), start + window)))
        else:
            ranges = [(0, limit // 4), (len(tokens) - (limit - limit // 4), len(tokens))]
        merged: list[tuple[int, int]] = []
        for start, end in sorted(ranges):
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
            else:
                merged.append((start, end))
        return "\n[... token-bounded excerpt; middle omitted ...]\n".join(
            self.encoding.decode(tokens[start:end]) for start, end in merged
        )

    def input_cost(self, messages: list[dict], tools: list[dict]) -> int:
        serialized = json.dumps({"messages": messages, "tools": tools}, ensure_ascii=False)
        # Include conservative framing/tool overhead; never refund unused reservations.
        return len(self.encoding.encode(serialized, disallowed_special=())) + 256 * (len(messages) + len(tools) + 1)

    def reserve(self, messages: list[dict], tools: list[dict]) -> int:
        input_tokens = self.input_cost(messages, tools)
        output_tokens = min(self.round_output, self.output_remaining)
        if input_tokens > self.input_remaining or output_tokens < 1:
            raise InvestigationError("model_budget", "The investigation reached its model-token budget. No further model calls were made.", 429)
        self.input_remaining -= input_tokens
        self.output_remaining -= output_tokens
        return output_tokens
