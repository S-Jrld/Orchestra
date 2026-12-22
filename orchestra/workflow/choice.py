"""Choice-gate providers: terminal numbered prompts and OpenCode native questions."""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from orchestra.models import ChoiceGate, WorkflowStep


def format_choice_prompt(gate: ChoiceGate) -> str:
    lines = [gate.question]
    for idx, option in enumerate(gate.options, start=1):
        suffix = " (recommended)" if option.recommended else ""
        detail = f" — {option.description}" if option.description else ""
        lines.append(f"  {idx}. {option.label}{detail}{suffix}")
    if gate.allow_custom:
        lines.append("  Or type your own answer.")
    return "\n".join(lines)


def _match_answer(gate: ChoiceGate, raw: str) -> Optional[str]:
    """Return option id or raw custom text, or None if invalid (no custom allowed)."""
    text = raw.strip()
    if text.isdigit():
        idx = int(text)
        if 1 <= idx <= len(gate.options):
            return gate.options[idx - 1].id
    for option in gate.options:
        if text in (option.id, option.label):
            return option.id
    if gate.allow_custom and text:
        return text
    return None


class TerminalChoiceProvider:
    """Interactive numbered-list prompt over stdin/stdout."""

    def __init__(
        self,
        input_fn: Optional[Callable[[str], str]] = None,
        output_fn: Callable[[str], Any] = print,
    ):
        self.input_fn = input_fn if input_fn is not None else input
        self.output_fn = output_fn

    def __call__(self, gate: ChoiceGate, step: WorkflowStep) -> str:
        prompt_text = format_choice_prompt(gate)
        self.output_fn(prompt_text)
        while True:
            raw = self.input_fn("Choice number, id, or answer: ")
            matched = _match_answer(gate, raw or "")
            if matched is not None:
                return matched
            self.output_fn("Invalid choice. Pick a numbered option or id.")


class OpenCodeChoiceProvider:
    """OpenCode native question provider with terminal fallback.

    The native question UI is an agent-runtime tool, so a standalone Python
    process cannot invoke it directly. When a host bridge supplies
    ``prompt_fn`` the provider emits the native question request shape and
    maps the host's answer back to an option id; otherwise it falls back to
    the terminal numbered prompt.
    """

    def __init__(
        self,
        prompt_fn: Optional[Callable[[Dict[str, Any]], Any]] = None,
        input_fn: Optional[Callable[[str], str]] = None,
        output_fn: Callable[[str], Any] = print,
    ):
        self.prompt_fn = prompt_fn
        self._terminal = TerminalChoiceProvider(input_fn=input_fn, output_fn=output_fn)

    def build_question_request(self, gate: ChoiceGate, step: WorkflowStep) -> Dict[str, Any]:
        return {
            "header": step.name[:30],
            "question": gate.question,
            "options": [
                {"label": o.label, "description": o.description} for o in gate.options
            ],
            "multiple": False,
            "custom": gate.allow_custom,
        }

    def __call__(self, gate: ChoiceGate, step: WorkflowStep) -> str:
        if self.prompt_fn is None:
            return self._terminal(gate, step)
        answer = self.prompt_fn(self.build_question_request(gate, step))
        if isinstance(answer, (list, tuple)):
            answer = answer[0] if answer else ""
        text = str(answer).strip()
        matched = _match_answer(gate, text)
        return matched if matched is not None else text
