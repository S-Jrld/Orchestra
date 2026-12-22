"""Generate per-host harness trees from canonical Orchestra sources.

Pattern adopted from pstack (cursor/plugins): canonical `skills/`, `agents/`,
`AGENTS.md`, `ORCHESTRATOR.md` are the source of truth; `harness/<host>/` trees
are generated copies committed to the repo. CI sync is enforced by
`--check` (see tests/regression/test_harness_sync.py).

Usage:
    python scripts/generate_harness_trees.py          # (re)generate harness/
    python scripts/generate_harness_trees.py --check  # fail if committed harness/ drifted
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from orchestra.adapters.antigravity import AntigravityAdapter  # noqa: E402
from orchestra.adapters.claude import ClaudeCodeAdapter  # noqa: E402
from orchestra.adapters.codex import CodexAdapter  # noqa: E402
from orchestra.adapters.cursor import CursorAdapter  # noqa: E402
from orchestra.adapters.opencode import OpenCodeAdapter  # noqa: E402
from orchestra.registry import SkillDiscovery  # noqa: E402

MARKER = "GENERATED.md"
MARKER_TEXT = "# Generated harness trees\n\nDo not edit by hand. Regenerate with `python scripts/generate_harness_trees.py`.\nCanonical sources: `skills/`, `agents/`, `AGENTS.md`, `ORCHESTRATOR.md`, `protocols/`, `templates/`.\n"


def _normalize_lf(tree: Path) -> None:
    for path in tree.rglob("*"):
        if not path.is_file():
            continue
        data = path.read_bytes()
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        if normalized != text:
            path.write_bytes(normalized.encode("utf-8"))


def _copy_tree(src: Path, dst: Path) -> None:
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)


def generate_harness_trees(repo_root: Path, out_root: Path | None = None) -> Path:
    root = Path(repo_root).resolve()
    out = Path(out_root).resolve() if out_root else root / "harness"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    skills = list(SkillDiscovery().discover_workspace(root).values())
    agents_md = root / "AGENTS.md"
    orchestrator_md = root / "ORCHESTRATOR.md"

    # OpenCode: skills + agents + constitution/protocols/templates at config root
    oc = OpenCodeAdapter(config_dir=str(out / "opencode"))
    oc.install_skills(skills)
    oc.configure_agents(root / "agents")
    for name in ("AGENTS.md", "ORCHESTRATOR.md"):
        shutil.copy2(root / name, out / "opencode" / name)
    _copy_tree(root / "protocols", out / "opencode" / "protocols")
    _copy_tree(root / "templates", out / "opencode" / "templates")

    # Claude Code: .claude/skills + CLAUDE.md memory
    claude = ClaudeCodeAdapter(workspace_root=str(out / "claude"))
    claude.install_skills(skills)
    claude.generate_memory(agents_md, orchestrator_md)

    # Cursor: .cursor/skills + .cursor/rules/orchestra.mdc
    cursor = CursorAdapter(workspace_root=str(out / "cursor"))
    cursor.install_skills(skills)
    cursor.generate_rules(agents_md, orchestrator_md)

    # Antigravity: .agents/skills
    antigravity = AntigravityAdapter(workspace_root=str(out / "antigravity"))
    antigravity.install_skills(skills)

    # Codex: .codex/skills (+ agents/openai.yaml gating) + AGENTS.md memory block
    codex = CodexAdapter(workspace_root=str(out / "codex"))
    codex.install_skills(skills)
    codex.generate_memory(agents_md, orchestrator_md)

    # Self-contained canonical copies at each host root so relative links in
    # CLAUDE.md / AGENTS.md / rules / SKILL.md resolve inside the tree.
    for host in ("claude", "cursor", "antigravity", "codex"):
        host_root = out / host
        # Codex host-root AGENTS.md is the generated memory file; do not overwrite it.
        names = ("ORCHESTRATOR.md",) if host == "codex" else ("AGENTS.md", "ORCHESTRATOR.md")
        for name in names:
            shutil.copy2(root / name, host_root / name)
        _copy_tree(root / "protocols", host_root / "protocols")
        _copy_tree(root / "templates", host_root / "templates")
        _copy_tree(root / "skills", host_root / "skills")
    # Native skill copies sit at <host>/.<hostcfg>/skills/<id>/, so their
    # ../../AGENTS.md links land in the config dir: mirror canonical files there.
    for name in ("AGENTS.md", "ORCHESTRATOR.md"):
        shutil.copy2(root / name, out / "claude" / ".claude" / name)
        shutil.copy2(root / name, out / "cursor" / ".cursor" / name)
        shutil.copy2(root / name, out / "codex" / ".codex" / name)
    for cfg in ("claude/.claude", "cursor/.cursor", "codex/.codex"):
        _copy_tree(root / "protocols", out / cfg / "protocols")
        _copy_tree(root / "templates", out / cfg / "templates")

    (out / MARKER).write_bytes(MARKER_TEXT.encode("utf-8"))
    _normalize_lf(out)
    return out


def _snapshot(tree: Path) -> dict[str, bytes]:
    snap: dict[str, bytes] = {}
    if not tree.is_dir():
        return snap
    for path in tree.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            try:
                data = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
            except UnicodeDecodeError:
                pass
            snap[path.relative_to(tree).as_posix()] = data
    return snap


def check_harness_trees(repo_root: Path) -> list[str]:
    root = Path(repo_root).resolve()
    committed = root / "harness"
    if not committed.is_dir():
        return ["harness/ is missing; run scripts/generate_harness_trees.py"]
    with tempfile.TemporaryDirectory() as tmp:
        fresh = generate_harness_trees(root, Path(tmp) / "harness")
        want = _snapshot(committed)
        got = _snapshot(fresh)
    drift: list[str] = []
    for rel in sorted(set(want) | set(got)):
        if rel not in want:
            drift.append(f"missing in committed harness/: {rel}")
        elif rel not in got:
            drift.append(f"extra in committed harness/: {rel}")
        elif want[rel] != got[rel]:
            drift.append(f"differs: {rel}")
    return drift


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate per-host harness trees from canonical Orchestra sources")
    parser.add_argument("--check", action="store_true", help="Fail if committed harness/ differs from generated output")
    parser.add_argument("--root", default=str(ROOT), help="Repository root")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if args.check:
        drift = check_harness_trees(root)
        if drift:
            print("Harness drift detected:")
            for line in drift[:50]:
                print(f"  - {line}")
            print("Regenerate with: python scripts/generate_harness_trees.py")
            return 1
        print("✓ Harness trees in sync with canonical sources.")
        return 0
    out = generate_harness_trees(root)
    print(f"✓ Generated harness trees in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
