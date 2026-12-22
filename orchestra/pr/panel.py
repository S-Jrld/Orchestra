"""Review panel: multi-reviewer finding merge, consensus verdicts, and eval statistics.

Mechanism adapted from gstack's review panel (garrytan/gstack, MIT): independent
specialist reviewers report findings; only consensus bug/security findings block.
Eval harness uses planted-bug runs to measure catch rate (delete-if-loses skill
lifecycle lives in skills/review-panel/SKILL.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List


@dataclass
class PanelFinding:
    reviewer: str
    file: str
    line: int
    category: str
    message: str
    reviewers: List[str] = field(default_factory=list)
    consensus: bool = False


def merge_findings(findings: Iterable[PanelFinding]) -> List[PanelFinding]:
    groups: Dict[tuple, PanelFinding] = {}
    order: List[tuple] = []
    for finding in findings:
        key = (finding.file, finding.line, finding.category)
        if key not in groups:
            merged = PanelFinding(
                reviewer=finding.reviewer,
                file=finding.file,
                line=finding.line,
                category=finding.category,
                message=finding.message,
                reviewers=[finding.reviewer],
            )
            groups[key] = merged
            order.append(key)
        elif finding.reviewer not in groups[key].reviewers:
            groups[key].reviewers.append(finding.reviewer)
    merged_list = [groups[k] for k in order]
    for merged in merged_list:
        merged.reviewers = sorted(merged.reviewers)
        merged.consensus = len(merged.reviewers) >= 2
    return merged_list


def panel_verdict(findings: List[PanelFinding]) -> str:
    blockers = [f for f in findings if f.consensus and f.category in ("bug", "security")]
    return "block" if blockers else "pass"


def evaluate_panel_runs(runs: List[Dict]) -> Dict[str, float]:
    total_planted = sum(len(r.get("planted", set())) for r in runs)
    total_caught = sum(len(r.get("caught", set())) for r in runs)
    total_fp = sum(int(r.get("false_positives", 0)) for r in runs)
    return {
        "total_planted": total_planted,
        "total_caught": total_caught,
        "catch_rate": (total_caught / total_planted) if total_planted else 0.0,
        "total_false_positives": total_fp,
    }


def build_evidence_report(
    findings: List[PanelFinding],
    verification_evidence: str = "",
    guard_decisions: Iterable[str] = (),
) -> str:
    verdict = panel_verdict(findings)
    lines = [
        "# Review Panel Evidence Report",
        "",
        f"**Verdict:** {verdict.upper()}",
        "",
        "## Findings",
    ]
    if findings:
        for f in findings:
            tag = "CONFIRMED" if f.consensus else "single-reviewer"
            lines.append(f"- [{tag}] `{f.file}:{f.line}` ({f.category}, {', '.join(f.reviewers)}): {f.message}")
    else:
        lines.append("- No findings.")
    lines += ["", "## Verification Evidence", "", verification_evidence or "No verification evidence supplied."]
    decisions = list(guard_decisions)
    if decisions:
        lines += ["", "## Guard Decisions", ""]
        lines += [f"- {d}" for d in decisions]
    return "\n".join(lines) + "\n"
