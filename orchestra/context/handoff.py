"""Context handoff loader/writer and verified-resume support.

Implements Phase 2 of docs/context-handoff-plan.md (tasks T7/T8):
parse + validate handoff artifacts (templates/HANDOFF.md +
schemas/handoff-record.json), resolve parent chains, snapshot the dirty
tree, verify a handoff against disk truth, and build resume context via
ContextBuilder (handoff injected as L3 artifact).

Stdlib only (project runtime dependencies are empty).
shortcut: validation is required-field/enum/range checks, not full JSON
Schema; upgrade to jsonschema if/when it becomes a project dependency.
shortcut: dirty snapshot excludes ACTIVE_TASK.md (pointer churns by design
on every handoff write) and .orchestra/handoffs/ (runtime state); upgrade
to per-line pointer diffing if checklist drift must be caught here.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from orchestra.context.builder import ContextBuilder

SCHEMA_VERSION = "1.0.0"
HANDOFF_DIR = ".orchestra/handoffs"
SNAPSHOT_EXCLUDED_PREFIXES = (".orchestra/handoffs/",)
SNAPSHOT_EXCLUDED_PATHS = {"ACTIVE_TASK.md"}
TRIGGER_TIERS = {"advisory", "soft", "hard", "emergency", "manual"}
SIDECAR_KEYS = {
    "schema_version",
    "task",
    "parent_handoff",
    "chain_depth",
    "branch",
    "head",
    "trigger_tier",
    "model",
    "occupancy_pct",
    "dirty_snapshot_sha",
    "created_at",
    "supersedes",
    "exit_predicate",
    "next_step",
    "files_touched",
}
REQUIRED_KEYS = [
    "schema_version",
    "task",
    "branch",
    "head",
    "trigger_tier",
    "model",
    "occupancy_pct",
    "chain_depth",
    "created_at",
    "exit_predicate",
    "next_step",
]


class HandoffError(Exception):
    """Malformed handoff, broken chain, or cycle."""


@dataclass
class Handoff:
    path: Path
    meta: Dict[str, object]
    body: str
    raw_text: str
    sidecar: Optional[Dict[str, object]] = None


@dataclass
class VerifyReport:
    ok: bool
    issues: List[str] = field(default_factory=list)
    branch: str = ""
    head: str = ""
    dirty_snapshot_sha: str = ""


def _git(root: Path, *args: str) -> str:
    try:
        r = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def git_branch(root: Path) -> str:
    return _git(root, "branch", "--show-current")


def git_head(root: Path) -> str:
    return _git(root, "rev-parse", "--short", "HEAD")


def _porcelain_lines(root: Path) -> List[str]:
    # Raw stdout (no strip): porcelain's leading status space is significant.
    try:
        r = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain", "-uall"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        out = r.stdout if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        out = ""
    lines = []
    for line in out.splitlines():
        if len(line) < 4:
            continue
        path = line[3:].strip()
        if " -> " in path:  # rename: key on destination
            path = path.rsplit(" -> ", 1)[-1]
        if path in SNAPSHOT_EXCLUDED_PATHS:
            continue
        if any(path.startswith(p) for p in SNAPSHOT_EXCLUDED_PREFIXES):
            continue
        lines.append(line)
    return lines


def dirty_snapshot_sha(root: Path) -> str:
    """SHA-256 of filtered `git status --porcelain -uall` output."""
    payload = "\n".join(_porcelain_lines(Path(root)))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def changed_paths(root: Path) -> List[str]:
    paths = []
    for line in _porcelain_lines(Path(root)):
        p = line[3:].strip()
        if " -> " in p:
            p = p.rsplit(" -> ", 1)[-1]
        paths.append(p)
    return paths


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:40].strip("-") or "session"


def _coerce(value: str):
    v = value.strip().strip('"').strip("'")
    if v in ("", "null", "~", "None"):
        return None
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if re.fullmatch(r"-?\d+\.\d+", v):
        return float(v)
    return v


_STRING_FIELDS = frozenset(
    {"head", "dirty_snapshot_sha", "task", "branch", "created_at"}
)


def parse_frontmatter(text: str) -> Dict[str, object]:
    if not text.startswith("---"):
        raise HandoffError("handoff missing YAML frontmatter")
    end = text.find("\n---", 3)
    if end == -1:
        raise HandoffError("handoff frontmatter not terminated")
    meta: Dict[str, object] = {}
    for line in text[3:end].splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, _, val = line.partition(":")
        k = key.strip()
        if k in _STRING_FIELDS:
            v = val.strip().strip('"').strip("'")
            meta[k] = None if v in ("", "null", "~", "None") else v
        else:
            meta[k] = _coerce(val)
    return meta


def load_handoff(path) -> Handoff:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    meta = parse_frontmatter(text)
    parts = text.split("\n---", 1)
    body = parts[1] if len(parts) > 1 else ""
    sidecar = None
    sidecar_path = p.with_suffix(".json")
    if sidecar_path.is_file():
        import json

        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
    return Handoff(path=p, meta=meta, body=body, raw_text=text, sidecar=sidecar)


MD_REQUIRED_KEYS = [
    "task",
    "branch",
    "head",
    "trigger_tier",
    "model",
    "occupancy_pct",
    "chain_depth",
    "created_at",
]


def validate_handoff(h: Handoff) -> List[str]:
    errors: List[str] = []
    if h.sidecar is None:
        errors.append(f"missing sidecar JSON: {h.path.with_suffix('.json')}")
    # Frontmatter is validated on its own (a corrupted .md must fail even
    # when the sidecar is intact); sidecar is validated on its own too.
    for key in MD_REQUIRED_KEYS:
        if key not in h.meta or h.meta[key] in (None, ""):
            errors.append(f"missing required field: {key}")
    merged: Dict[str, object] = dict(h.meta)
    if h.sidecar:
        for key in h.sidecar:
            if key not in SIDECAR_KEYS:
                errors.append(f"sidecar has unknown key: {key}")
        for key in ("schema_version", "exit_predicate", "next_step"):
            if key not in h.sidecar or h.sidecar[key] in (None, ""):
                errors.append(f"missing required field: {key}")
        for key in MD_REQUIRED_KEYS + ["parent_handoff", "dirty_snapshot_sha"]:
            if key in h.meta and key in h.sidecar and str(h.meta[key]) != str(h.sidecar[key]):
                errors.append(f"meta/sidecar mismatch: {key}")
        merged.update(h.sidecar)
    tier = merged.get("trigger_tier")
    if tier is not None and tier not in TRIGGER_TIERS:
        errors.append(f"trigger_tier must be one of {sorted(TRIGGER_TIERS)}, got {tier!r}")
    occ = merged.get("occupancy_pct")
    if occ is not None and not (isinstance(occ, (int, float)) and 0 <= occ <= 100):
        errors.append(f"occupancy_pct must be a number in [0,100], got {occ!r}")
    depth = merged.get("chain_depth")
    if depth is not None and not (isinstance(depth, int) and depth >= 0):
        errors.append(f"chain_depth must be an integer >= 0, got {depth!r}")
    ver = merged.get("schema_version")
    if ver is not None and not re.fullmatch(r"1\.\d+\.\d+", str(ver)):
        errors.append(f"schema_version must match 1.x.y, got {ver!r}")
    return errors


def _resolve_parent(h: Handoff) -> Path:
    ref = str(h.meta.get("parent_handoff") or "")
    if not ref or ref == "None":
        raise HandoffError("no parent_handoff")
    candidates = [Path(ref), h.path.parent / ref, h.path.parents[2] / ref]
    for cand in candidates:
        if cand.is_file():
            return cand.resolve()
    raise HandoffError(f"parent handoff not found: {ref}")


def resolve_chain(h: Handoff) -> List[Handoff]:
    """[handoff, parent, grandparent, ...]; raises on cycle/missing."""
    chain: List[Handoff] = []
    seen = set()
    current = h
    while True:
        resolved = current.path.resolve()
        if resolved in seen:
            raise HandoffError(f"handoff chain cycle at {current.path}")
        seen.add(resolved)
        chain.append(current)
        if not current.meta.get("parent_handoff"):
            return chain
        current = load_handoff(_resolve_parent(current))


def verify_against_disk(h: Handoff, root) -> VerifyReport:
    root = Path(root)
    issues: List[str] = []
    branch = git_branch(root)
    head = git_head(root)
    sha = dirty_snapshot_sha(root)
    want_branch = str(h.meta.get("branch") or "")
    if want_branch and branch and want_branch != branch:
        issues.append(f"branch drift: handoff={want_branch} disk={branch}")
    want_head = str(h.meta.get("head") or "")
    if want_head and head and not (head.startswith(want_head) or want_head.startswith(head)):
        issues.append(f"head drift: handoff={want_head} disk={head}")
    want_sha = str(h.meta.get("dirty_snapshot_sha") or "")
    if want_sha and want_sha != sha:
        issues.append("dirty-tree drift: snapshot mismatch (files changed since handoff)")
    return VerifyReport(ok=not issues, issues=issues, branch=branch, head=head, dirty_snapshot_sha=sha)


def build_resume_context(h: Handoff, root):
    builder = ContextBuilder(Path(root))
    return builder.build_context(
        task=str(h.meta.get("task") or h.path.stem),
        selected_skills=[],
        task_artifacts={h.path.name: h.raw_text},
        include_l1=True,
    )


def append_ledger_row(root: Path, row: Dict[str, object]) -> Path:
    """Append one JSONL calibration row to .orchestra/handoffs/ledger.jsonl."""
    import json

    d = Path(root) / HANDOFF_DIR
    d.mkdir(parents=True, exist_ok=True)
    path = d / "ledger.jsonl"
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
    return path


def ledger_summary(root: Path) -> Dict[str, object]:
    """Aggregate ledger.jsonl per model (Phase 3 T10 calibration evidence)."""
    import json

    path = Path(root) / HANDOFF_DIR / "ledger.jsonl"
    by_model: Dict[str, Dict[str, object]] = {}
    rows = 0
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            rows += 1
            model = str(row.get("model") or "unknown")
            agg = by_model.setdefault(
                model, {"rows": 0, "crossings": 0, "handoffs": 0, "max_occupancy_pct": 0}
            )
            agg["rows"] += 1
            if row.get("kind") == "tier_crossing":
                agg["crossings"] += 1
            if row.get("kind") in ("handoff_written", "manual_handoff"):
                agg["handoffs"] += 1
            pct = row.get("occupancy_pct")
            if isinstance(pct, (int, float)):
                agg["max_occupancy_pct"] = max(agg["max_occupancy_pct"], pct)
    return {"rows": rows, "by_model": by_model}


def _parse_active_task(root: Path):
    goal = ""
    done: List[str] = []
    pending: List[str] = []
    active = root / "ACTIVE_TASK.md"
    if active.is_file():
        section = ""
        for raw in active.read_text(encoding="utf-8").splitlines():
            s = raw.strip()
            if s.startswith("## "):
                section = s[3:].strip().lower()
                continue
            if section.startswith("goal") and s and not goal:
                goal = s
            m = re.match(r"- \[(x|X| )\]\s*(.*)", s)
            if m:
                (done if m.group(1).lower() == "x" else pending).append(m.group(2).strip())
    return goal, done, pending


def _latest_handoff(root: Path) -> Optional[Path]:
    d = root / HANDOFF_DIR
    if not d.is_dir():
        return None
    files = sorted(d.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def _update_pointer(root: Path, handoff_path: Path) -> None:
    active = root / "ACTIVE_TASK.md"
    if not active.is_file():
        return
    try:
        rel = handoff_path.relative_to(root)
    except ValueError:
        rel = handoff_path
    line = f"Latest handoff: {rel.as_posix()}"
    text = active.read_text(encoding="utf-8")
    lines = text.splitlines()
    for i, l in enumerate(lines):
        if l.startswith("Latest handoff:"):
            lines[i] = line
            break
    else:
        for i, l in enumerate(lines):
            if l.startswith("# "):
                lines.insert(i + 1, "")
                lines.insert(i + 2, line)
                break
        else:
            lines.insert(0, line)
    active.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_handoff(root, slug: Optional[str] = None, task_goal: Optional[str] = None) -> Path:
    """Write handoff .md + sidecar from ACTIVE_TASK.md state. Returns md path."""
    import json

    root = Path(root)
    goal, done, pending = _parse_active_task(root)
    goal = task_goal or goal or "session task"
    task_slug = slugify(slug or goal)

    parent_path = _latest_handoff(root)
    chain_depth = 0
    parent_ref = None
    if parent_path is not None:
        parent_ref = parent_path.relative_to(root).as_posix() if parent_path.is_relative_to(root) else str(parent_path)
        try:
            chain_depth = int(load_handoff(parent_path).meta.get("chain_depth") or 0) + 1
        except Exception:
            chain_depth = 1

    files = changed_paths(root)
    next_step = pending[0] if pending else f"Continue goal: {goal}"
    exit_predicate = f"done means goal complete with verification green: {goal}"

    out_dir = root / HANDOFF_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    def render(stamp: str, sha: str, created: str, fname: str) -> str:
        fm = [
            "---",
            f"task: {task_slug}",
            f"parent_handoff: {parent_ref if parent_ref else 'null'}",
            f"chain_depth: {chain_depth}",
            f"branch: {git_branch(root)}",
            f"head: {git_head(root)}",
            "trigger_tier: manual",
            "model: unknown (cli)",
            "occupancy_pct: 0",
            f"dirty_snapshot_sha: {sha}",
            f"created_at: {created}",
            f"supersedes: {parent_ref if parent_ref else 'null'}",
            "---",
            "",
            f"# HANDOFF: {goal}",
            "",
            "> Written by `orchestra handoff`. Disk is truth; this file is cache.",
            "> Procedure: protocols/CONTEXT_HANDOFF.md (section 6 verified resume).",
            "",
            "## Goal & Exit Predicate",
            exit_predicate,
            "",
            "## Done (evidence, not claims)",
        ]
        fm += [f"- [x] {d}" for d in done] or ["- None recorded"]
        fm += ["", "## In Flight", next_step if not done else "Between steps; next step below.", ""]
        fm += ["## Next Step", next_step, ""]
        fm += ["## Decisions & Rejected Alternatives", "- Recorded in decisions.tsv / ACTIVE_TASK.md (see Evidence Links).", ""]
        fm += ["## Files Touched"]
        fm += [f"- `{f}`" for f in files] or ["- None (clean tree at snapshot)"]
        fm += [
            "",
            "## Blockers & Open Questions",
            "- None recorded",
            "",
            "## Do Not Redo",
        ]
        fm += [f"- [x] {d}" for d in done] or ["- Nothing recorded yet"]
        fm += ["", "## Evidence Links", "- ACTIVE_TASK.md (pointer updated)", ""]
        return "\n".join(fm)

    created = datetime.now(timezone.utc).isoformat()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    fname = f"{stamp}-{task_slug}.md"
    target = out_dir / fname
    n = 2
    while target.exists():
        fname = f"{stamp}-{task_slug}-{n}.md"
        target = out_dir / fname
        n += 1

    # Pointer first, snapshot second (snapshot excludes ACTIVE_TASK.md and
    # the handoffs dir, so write order cannot self-invalidate the hash).
    _update_pointer(root, target)
    sha = dirty_snapshot_sha(root)
    text = render(stamp, sha, created, fname)
    target.write_text(text, encoding="utf-8")

    sidecar = {
        "schema_version": SCHEMA_VERSION,
        "task": task_slug,
        "parent_handoff": parent_ref,
        "chain_depth": chain_depth,
        "branch": git_branch(root),
        "head": git_head(root),
        "trigger_tier": "manual",
        "model": "unknown (cli)",
        "occupancy_pct": 0,
        "dirty_snapshot_sha": sha,
        "created_at": created,
        "supersedes": parent_ref,
        "exit_predicate": exit_predicate,
        "next_step": next_step,
        "files_touched": files,
    }
    target.with_suffix(".json").write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
    append_ledger_row(
        root,
        {
            "ts": created,
            "kind": "handoff_written",
            "tier": "manual",
            "model": "unknown (cli)",
            "occupancy_tokens": 0,
            "occupancy_pct": 0,
            "window_tokens": None,
            "window_known": False,
            "chain_depth": chain_depth,
            "handoff_tokens": len(text) // 4,
        },
    )
    return target
