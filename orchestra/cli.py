"""Orchestra CLI entrypoint and subcommand dispatcher."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import orchestra
from orchestra.adapters.antigravity import AntigravityAdapter
from orchestra.adapters.claude import ClaudeCodeAdapter
from orchestra.adapters.codex import CodexAdapter, BEGIN_MARKER, END_MARKER
from orchestra.adapters.cursor import CursorAdapter
from orchestra.adapters.mock import MockAdapter
from orchestra.adapters.opencode import OpenCodeAdapter
from orchestra.budget.manager import BudgetManager
from orchestra.budget.profiles import BudgetProfileManager
from orchestra.models import ChoiceGate, RunStatus, Tier, WorkflowDefinition, WorkflowStep
from orchestra.registry import ManifestLoader, RoutingExplainer, SkillDiscovery, SkillResolver
from orchestra.security.policy import SecurityPolicyEngine
from orchestra.spec import SpecCompiler, SpecParser, SpecScaffold
from orchestra.validator import SchemaValidator
from orchestra.workflow.choice import OpenCodeChoiceProvider, TerminalChoiceProvider, format_choice_prompt
from orchestra.workflow.engine import WorkflowEngine
from orchestra.workflow.state import RunStateManager


class OrchestraCLI:
    def __init__(self, workspace_root: Optional[Path] = None):
        cwd = Path.cwd().resolve()
        repo_root = Path(__file__).parent.parent.resolve()
        if workspace_root:
            self.workspace_root = Path(workspace_root).resolve()
        elif (cwd / "schemas").is_dir() or (cwd / "skills").is_dir() or (cwd / ".agents" / "skills").is_dir():
            self.workspace_root = cwd
        else:
            self.workspace_root = repo_root
        self.discovery = SkillDiscovery()
        self.state_manager = RunStateManager(self.workspace_root)

    def run(self, argv: Optional[List[str]] = None) -> int:
        base_parser = argparse.ArgumentParser(add_help=False)
        base_parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")

        parser = argparse.ArgumentParser(
            prog="orch",
            description="🎻 Orchestra: Model-Agnostic AI Orchestration Framework",
            parents=[base_parser],
        )
        subparsers = parser.add_subparsers(dest="subcommand", help="Available commands")

        # version
        subparsers.add_parser("version", parents=[base_parser], help="Print version information")

        # doctor
        subparsers.add_parser("doctor", parents=[base_parser], help="Check system prerequisites and adapter health")

        # validate
        subparsers.add_parser("validate", parents=[base_parser], help="Validate repository structure, schemas, and links")

        # skills
        skills_parser = subparsers.add_parser("skills", parents=[base_parser], help="Skill management")
        skills_subs = skills_parser.add_subparsers(dest="skills_action")

        skills_subs.add_parser("list", parents=[base_parser], help="List discovered skills")

        inspect_p = skills_subs.add_parser("inspect", parents=[base_parser], help="Inspect skill details")
        inspect_p.add_argument("skill_id", help="Skill ID")

        search_p = skills_subs.add_parser("search", parents=[base_parser], help="Search skills by keyword")
        search_p.add_argument("query", help="Search query")

        skills_subs.add_parser("validate", parents=[base_parser], help="Validate all skill manifests against schema")

        # route
        route_p = subparsers.add_parser("route", parents=[base_parser], help="Deterministically route a task to skills")
        route_p.add_argument("--task", "-t", required=True, help="Task description")
        route_p.add_argument("--explain", "-e", action="store_true", help="Explain routing decision")
        route_p.add_argument("--budget", "-b", type=int, default=4000, help="Context token budget")
        route_p.add_argument("--file", "-f", action="append", help="Target file paths")

        # workflow
        wf_parser = subparsers.add_parser("workflow", parents=[base_parser], help="Workflow operations")
        wf_subs = wf_parser.add_subparsers(dest="wf_action")

        wf_subs.add_parser("list", parents=[base_parser], help="List available declarative workflows")

        wf_val = wf_subs.add_parser("validate", parents=[base_parser], help="Validate workflow JSON file")
        wf_val.add_argument("file", help="Workflow JSON path")

        wf_run = wf_subs.add_parser("run", parents=[base_parser], help="Run workflow file")
        wf_run.add_argument("file", help="Workflow JSON path")
        wf_run.add_argument("--adapter", default="mock", choices=["mock", "opencode", "antigravity", "cursor", "claude", "codex"])
        wf_run.add_argument("--choice-mode", default="auto", choices=["auto", "terminal", "opencode", "none"],
                            help="How to answer mid-task choice gates (auto: terminal on a TTY, else gate policy)")
        wf_run.add_argument("--interactive", action="store_true",
                            help="Batch pending choice gates in-run instead of exiting early")
        wf_run.add_argument("--max-tokens", type=int, default=None,
                            help="Override hard total token ceiling for this run")

        # spec
        spec_parser = subparsers.add_parser("spec", parents=[base_parser], help="Spec-Driven Development (Spec Kit) operations")
        spec_subs = spec_parser.add_subparsers(dest="spec_action")

        spec_init = spec_subs.add_parser("init", parents=[base_parser], help="Scaffold a new feature specification")
        spec_init.add_argument("feature_id", help="Feature ID (e.g. 001-auth or user-profile)")

        spec_val = spec_subs.add_parser("validate", parents=[base_parser], help="Validate feature specification artifacts")
        spec_val.add_argument("feature_id", help="Feature ID or path to feature directory")

        spec_comp = spec_subs.add_parser("compile", parents=[base_parser], help="Compile tasks.md to an Orchestra DAG workflow")
        spec_comp.add_argument("feature_id", help="Feature ID or path to feature directory")
        spec_comp.add_argument("--output", "-o", help="Custom output JSON path")

        spec_run = spec_subs.add_parser("run", parents=[base_parser], help="Compile and execute a feature specification DAG")
        spec_run.add_argument("feature_id", help="Feature ID or path to feature directory")
        spec_run.add_argument("--adapter", default="mock", choices=["mock", "opencode", "antigravity", "cursor", "claude", "codex"])

        # run
        run_parser = subparsers.add_parser("run", parents=[base_parser], help="Run inspection and recovery")
        run_subs = run_parser.add_subparsers(dest="run_action")

        run_subs.add_parser("list", parents=[base_parser], help="List execution runs")

        run_stat = run_subs.add_parser("status", parents=[base_parser], help="Get run status")
        run_stat.add_argument("run_id", help="Run ID")

        run_insp = run_subs.add_parser("inspect", parents=[base_parser], help="Inspect full run details")
        run_insp.add_argument("run_id", help="Run ID")

        run_canc = run_subs.add_parser("cancel", parents=[base_parser], help="Cancel an active run")
        run_canc.add_argument("run_id", help="Run ID")

        run_ans = run_subs.add_parser("answer", parents=[base_parser], help="Answer a pending choice gate and resume the run")
        run_ans.add_argument("run_id", help="Run ID waiting at a choice gate")
        run_ans.add_argument("--step", required=True, help="Step ID with the pending choice gate")
        ans_group = run_ans.add_mutually_exclusive_group(required=True)
        ans_group.add_argument("--choice", help="Option ID to select (e.g. 1, 2, or a slug)")
        ans_group.add_argument("--custom", help="Custom answer text (requires allow_custom on the gate)")
        run_ans.add_argument("--workflow", help="Workflow JSON path (default: find by workflow_id under workflows/)")
        run_ans.add_argument("--adapter", default="mock", choices=["mock", "opencode", "antigravity", "cursor", "claude", "codex"])
        run_ans.add_argument("--choice-mode", default="auto", choices=["auto", "terminal", "opencode", "none"],
                             help="How to answer further choice gates encountered on resume")

        run_query = run_subs.add_parser("query", parents=[base_parser], help="Query runs in SQLite analytics database")
        run_query.add_argument("--status", help="Filter by status (succeeded, failed, cancelled)")
        run_query.add_argument("--tier", help="Filter by tier (Tiny, Normal, Complex, Architectural)")
        run_query.add_argument("--workflow", help="Filter by workflow ID")
        run_query.add_argument("--adapter", help="Filter by adapter")
        run_query.add_argument("--limit", type=int, default=20, help="Max results")

        run_subs.add_parser("stats", parents=[base_parser], help="Display aggregate execution analytics from SQLite")

        run_subs.add_parser("reindex", parents=[base_parser], help="Rebuild SQLite analytics index from on-disk runs")

        # adapters
        # context handoff (Phase 2: write + verified resume)
        ho_p = subparsers.add_parser("handoff", parents=[base_parser], help="Write a context handoff from ACTIVE_TASK.md state")
        ho_p.add_argument("--slug", help="Task slug override")
        ho_p.add_argument("--task", help="Task goal override")
        res_p = subparsers.add_parser("resume", parents=[base_parser], help="Verify and resume from a handoff file")
        res_p.add_argument("path", help="Path to handoff .md file")
        res_p.add_argument("--context", action="store_true", help="Print assembled resume context prompt")

        adap_parser = subparsers.add_parser("adapters", parents=[base_parser], help="Adapter operations")
        adap_subs = adap_parser.add_subparsers(dest="adap_action")

        adap_subs.add_parser("list", parents=[base_parser], help="List available client adapters")
        adap_subs.add_parser("doctor", parents=[base_parser], help="Check adapter health and environments")

        # install / uninstall
        inst_p = subparsers.add_parser("install", parents=[base_parser], help="Deploy Orchestra to a target environment")
        inst_p.add_argument("target", choices=["opencode", "antigravity", "cursor", "claude", "codex", "project"])
        inst_p.add_argument("path", nargs="?", help="Project path (for project target)")
        inst_p.add_argument("--dry-run", action="store_true", help="Simulate installation without changes")

        uninst_p = subparsers.add_parser("uninstall", parents=[base_parser], help="Uninstall Orchestra from target")
        uninst_p.add_argument("target", choices=["opencode", "antigravity", "cursor", "claude", "codex"])

        # benchmark
        subparsers.add_parser("benchmark", parents=[base_parser], help="Run token-efficiency benchmarks")

        # learn
        learn_p = subparsers.add_parser(
            "learn",
            parents=[base_parser],
            help="Analyze delegation loop patterns and suggest protocol/rule refinements",
        )
        learn_p.add_argument(
            "--min-occurrences",
            type=int,
            default=1,
            help="Minimum occurrences to generate rule suggestion",
        )

        # pr
        pr_p = subparsers.add_parser(
            "pr",
            parents=[base_parser],
            help="Pull Request orchestration, pre-flight safety, verification, and evaluation",
        )
        pr_sub = pr_p.add_subparsers(dest="pr_action", help="PR action")
        pr_rev = pr_sub.add_parser("review", parents=[base_parser], help="Ingest, verify, evaluate, and review a PR")
        pr_rev.add_argument("pr_identifier", help="PR number, branch name, or GitHub PR URL")
        pr_rev.add_argument("--no-checkout", action="store_true", help="Evaluate diff without local branch checkout")
        pr_rev.add_argument("--skip-tests", action="store_true", help="Skip terminal test suite execution")
        pr_rev.add_argument("--dry-run", action="store_true", help="Simulate execution without modifying workspace")
        pr_rev.add_argument("--publish", action="store_true", help="Prompt to publish review via gh pr review")
        pr_rev.add_argument("--output", help="Save markdown review artifact to specific path")
        pr_rev.add_argument("--repo-dir", help="Target git repository directory (defaults to current working directory)")

        # status
        stat_p = subparsers.add_parser("status", parents=[base_parser], help="Display orchestration execution status and metrics")
        stat_p.add_argument("--tokens", action="store_true", help="Display token breakdown across runs and layers")
        stat_p.add_argument("--agents", action="store_true", help="Display specialist agent execution summary")
        stat_p.add_argument("--execution", "-e", help="Specific execution/run ID to inspect")

        # context
        ctx_p = subparsers.add_parser("context", parents=[base_parser], help="Knowledge indexer and context retrieval")
        ctx_subs = ctx_p.add_subparsers(dest="ctx_action")
        ctx_idx = ctx_subs.add_parser("index", parents=[base_parser], help="Index workspace documents and Obsidian vault")
        ctx_idx.add_argument("--vault", help="External Obsidian vault directory path")
        ctx_ret = ctx_subs.add_parser("retrieve", parents=[base_parser], help="Retrieve relevant knowledge slices for a query")
        ctx_ret.add_argument("query", help="Search or task query")
        ctx_ret.add_argument("--vault", help="External Obsidian vault directory path")
        ctx_ret.add_argument("--limit", type=int, default=3, help="Max slices to retrieve")

        args = parser.parse_args(argv)
        if not args.subcommand:
            parser.print_help()
            return 0

        # Command Dispatch
        handler = getattr(self, f"cmd_{args.subcommand}", None)
        if handler:
            return handler(args)

        parser.print_help()
        return 1

    def _output(self, data: Any, args: argparse.Namespace) -> None:
        if getattr(args, "json", False):
            print(json.dumps(data, indent=2))
        else:
            if isinstance(data, str):
                print(data)
            else:
                print(json.dumps(data, indent=2))

    # --- Commands ---

    def cmd_version(self, args: argparse.Namespace) -> int:
        info = {
            "orchestra_version": orchestra.__version__,
            "author": orchestra.__author__,
            "license": orchestra.__license__,
            "python_version": sys.version.split()[0],
        }
        if args.json:
            self._output(info, args)
        else:
            print(f"🎻 Orchestra v{info['orchestra_version']} (Python {info['python_version']})")
        return 0

    def cmd_doctor(self, args: argparse.Namespace) -> int:
        results = {
            "schemas": (self.workspace_root / "schemas").is_dir(),
            "skills": (self.workspace_root / "skills").is_dir() or (self.workspace_root / ".agents" / "skills").is_dir(),
            "opencode_adapter": OpenCodeAdapter().validate_environment()[0],
            "antigravity_adapter": AntigravityAdapter(str(self.workspace_root)).validate_environment()[0],
            "cursor_adapter": CursorAdapter(str(self.workspace_root)).validate_environment()[0],
            "claude_adapter": ClaudeCodeAdapter(str(self.workspace_root)).validate_environment()[0],
            "codex_adapter": CodexAdapter(str(self.workspace_root)).validate_environment()[0],
        }
        if args.json:
            self._output(results, args)
        else:
            print("=== Orchestra Health Check ===")
            print(f"✓ Schemas directory: {'OK' if results['schemas'] else 'MISSING'}")
            print(f"✓ Skills directory:  {'OK' if results['skills'] else 'MISSING'}")
            print(f"{'✓' if results['opencode_adapter'] else '⚠'} OpenCode environment: {'READY' if results['opencode_adapter'] else 'INCOMPLETE'}")
            print(f"{'✓' if results['antigravity_adapter'] else '⚠'} Antigravity environment: {'READY' if results['antigravity_adapter'] else 'INCOMPLETE'}")
            print(f"{'✓' if results['cursor_adapter'] else '⚠'} Cursor environment: {'READY' if results['cursor_adapter'] else 'INCOMPLETE'}")
            print(f"{'✓' if results['claude_adapter'] else '⚠'} Claude Code environment: {'READY' if results['claude_adapter'] else 'INCOMPLETE'}")
            print(f"{'✓' if results['codex_adapter'] else '⚠'} Codex environment: {'READY' if results['codex_adapter'] else 'INCOMPLETE'}")
        return 0

    def cmd_skills(self, args: argparse.Namespace) -> int:
        skills = self.discovery.discover_workspace(self.workspace_root)
        action = getattr(args, "skills_action", "list") or "list"

        if action == "list":
            if args.json:
                data = [{
                    "id": s.id,
                    "name": s.name,
                    "version": s.version,
                    "kind": s.kind,
                    "summary": s.summary,
                    "tier": s.execution.get("tier", "Normal"),
                } for s in skills.values()]
                self._output(data, args)
            else:
                print(f"Discovered {len(skills)} skills in workspace:")
                for s in skills.values():
                    print(f"  • {s.id:<20} [v{s.version}] ({s.kind}) - {s.summary[:60]}...")
            return 0

        elif action == "inspect":
            s_id = args.skill_id
            skill = self.discovery.get_skill(s_id)
            if not skill:
                print(f"Error: Skill '{s_id}' not found.", file=sys.stderr)
                return 1
            if args.json:
                self._output(skill.__dict__, args)
            else:
                print(f"Skill: {skill.name} ({skill.id})")
                print(f"Version: {skill.version} | Kind: {skill.kind}")
                print(f"Summary: {skill.summary}")
                print(f"Capabilities: {', '.join(skill.capabilities)}")
                print(f"Triggers: {skill.triggers}")
            return 0

        elif action == "search":
            q = args.query.lower()
            matches = [
                s for s in skills.values()
                if q in s.id.lower() or q in s.name.lower() or q in s.summary.lower()
                or any(q in k.lower() for k in s.triggers.get("keywords", []))
            ]
            if args.json:
                self._output([{"id": s.id, "name": s.name, "summary": s.summary} for s in matches], args)
            else:
                print(f"Search results for '{q}' ({len(matches)} matches):")
                for s in matches:
                    print(f"  • {s.id}: {s.summary}")
            return 0

        elif action == "validate":
            schema_file = self.workspace_root / "schemas" / "skill-manifest.json"
            errors_found = 0
            for s_id, s in skills.items():
                m_file = Path(s.path) / "manifest.json"
                with open(m_file, "r") as f:
                    data = json.load(f)
                errs = SchemaValidator.validate(data, schema_file)
                if errs:
                    errors_found += 1
                    print(f"❌ {s_id}: {errs}")
                else:
                    print(f"✓ {s_id} valid")
            return 1 if errors_found else 0

        return 0

    def cmd_route(self, args: argparse.Namespace) -> int:
        skills = self.discovery.discover_workspace(self.workspace_root)
        resolver = SkillResolver(skills)
        res = resolver.resolve(
            args.task,
            context_budget_tokens=args.budget,
            target_files=args.file,
        )

        if args.json:
            self._output(RoutingExplainer.to_dict(res), args)
        elif args.explain:
            print(RoutingExplainer.format_text(res))
        else:
            selected = [s.id for s in res.selected_skills]
            print(f"Task Tier: {res.inferred_tier.value}")
            print(f"Selected Skills: {selected or '(Default Protocols)'}")
            print(f"Estimated Context: ~{res.estimated_context_tokens} tokens")
        return 0

    def _load_workflow_file(self, w_file: Path) -> WorkflowDefinition:
        with open(w_file) as f:
            data = json.load(f)
        steps = [
            WorkflowStep(
                id=s["id"],
                name=s["name"],
                agent_role=s["agent_role"],
                dependencies=s.get("dependencies", []),
                target_files=s.get("target_files", []),
                verification_command=s.get("verification_command"),
                choice_gate=ChoiceGate.from_dict(s["choice_gate"]) if s.get("choice_gate") else None,
                post_choice_gate=ChoiceGate.from_dict(s["post_choice_gate"]) if s.get("post_choice_gate") else None,
            )
            for s in data["steps"]
        ]
        return WorkflowDefinition(
            schema_version=data["schema_version"],
            id=data["id"],
            version=data["version"],
            name=data["name"],
            description=data["description"],
            tier=Tier(data["tier"]),
            steps=steps,
            acceptance_criteria=data.get("acceptance_criteria", []),
        )

    def _build_adapter(self, name: str):
        if name == "opencode":
            return OpenCodeAdapter(workspace_root=str(self.workspace_root))
        if name == "antigravity":
            return AntigravityAdapter(str(self.workspace_root))
        if name == "cursor":
            return CursorAdapter()
        if name == "claude":
            return ClaudeCodeAdapter()
        if name == "codex":
            return CodexAdapter()
        return MockAdapter()

    def _make_choice_provider(self, mode: str, adapter_name: str):
        if mode == "none":
            return None
        if mode == "terminal":
            return TerminalChoiceProvider()
        if mode == "opencode" or (mode == "auto" and adapter_name == "opencode"):
            return OpenCodeChoiceProvider()
        if mode == "auto":
            return TerminalChoiceProvider() if sys.stdin.isatty() else None
        return None

    def cmd_workflow(self, args: argparse.Namespace) -> int:
        action = getattr(args, "wf_action", "list") or "list"

        if action == "list":
            wf_dir = self.workspace_root / "workflows"
            wfs = list(wf_dir.glob("*.json")) if wf_dir.is_dir() else []
            if args.json:
                self._output([f.name for f in wfs], args)
            else:
                print(f"Available workflows ({len(wfs)}):")
                for w in wfs:
                    print(f"  • {w.name}")
            return 0

        elif action == "validate":
            w_file = Path(args.file)
            schema = self.workspace_root / "schemas" / "workflow-definition.json"
            with open(w_file) as f:
                data = json.load(f)
            errs = SchemaValidator.validate(data, schema)
            if errs:
                print(f"❌ Validation failed:\n- " + "\n- ".join(errs), file=sys.stderr)
                return 1
            print("✓ Workflow definition is valid.")
            return 0

        elif action == "run":
            wf = self._load_workflow_file(Path(args.file))
            adapter = self._build_adapter(args.adapter)

            profile = BudgetProfileManager.get_profile(wf.tier.value)
            max_tok_override = getattr(args, "max_tokens", None)
            if max_tok_override is not None:
                profile.max_total_tokens = max_tok_override
            b_mgr = BudgetManager(profile)
            sec = SecurityPolicyEngine(self.workspace_root)
            choice_mode = getattr(args, "choice_mode", "auto")
            provider = self._make_choice_provider(choice_mode, args.adapter)
            batch_provider = None
            if getattr(args, "interactive", False) and provider is not None:
                def _batch(pending, _p=provider):
                    return {s.id: _p(g, s) for s, g in pending}
                batch_provider = _batch
            engine = WorkflowEngine(
                wf, adapter, self.state_manager, b_mgr, sec,
                choice_provider=provider, batch_choice_provider=batch_provider,
            )

            record = engine.run(task_description=wf.name)
            if args.json:
                self._output(record.__dict__, args)
            else:
                print(f"✓ Workflow '{wf.name}' executed with status: {record.status.value}")
                print(f"Run ID: {record.run_id}")
            return 0

        return 0

    def cmd_spec(self, args: argparse.Namespace) -> int:
        action = getattr(args, "spec_action", "validate") or "validate"
        specs_dir = self.workspace_root / "specs"

        def _resolve_feature_dir(target: str) -> Path:
            p = Path(target)
            if p.is_dir():
                return p.resolve()
            candidate = specs_dir / target
            if candidate.is_dir():
                return candidate.resolve()
            return candidate

        if action == "init":
            feat_dir = SpecScaffold.init_feature(specs_dir, args.feature_id)
            if args.json:
                self._output({"status": "created", "path": str(feat_dir)}, args)
            else:
                print(f"✓ Initialized feature specification in specs/{feat_dir.name}/")
                print("  • spec.md      (Requirements & Boundaries)")
                print("  • plan.md      (Technical Architecture & Contracts)")
                print("  • tasks.md     (Dependency-Ordered Tasks)")
                print("  • checklist.md (Readiness Checklist)")
            return 0

        elif action == "validate":
            feat_dir = _resolve_feature_dir(args.feature_id)
            issues = SpecScaffold.validate_feature(feat_dir)
            if issues:
                if args.json:
                    self._output({"status": "invalid", "issues": issues}, args)
                else:
                    print(f"❌ Feature specification '{feat_dir.name}' has issues:\n- " + "\n- ".join(issues), file=sys.stderr)
                return 1
            if args.json:
                self._output({"status": "valid", "feature": feat_dir.name}, args)
            else:
                print(f"✓ Feature specification '{feat_dir.name}' is complete and consistent.")
            return 0

        elif action == "compile":
            feat_dir = _resolve_feature_dir(args.feature_id)
            schema_path = self.workspace_root / "schemas" / "workflow-definition.json"
            out_file = Path(args.output).resolve() if getattr(args, "output", None) else None
            try:
                wf, path = SpecCompiler.compile_feature(feat_dir, output_file=out_file, schema_path=schema_path)
                if args.json:
                    self._output({"status": "compiled", "workflow_id": wf.id, "path": str(path), "steps": len(wf.steps)}, args)
                else:
                    try:
                        rel_path = path.relative_to(self.workspace_root)
                    except ValueError:
                        rel_path = path
                    print(f"✓ Compiled {feat_dir.name}/tasks.md to {rel_path}")
                    print(f"  • Workflow ID: {wf.id}")
                    print(f"  • Steps: {len(wf.steps)}")
                    print("  • DAG validation: cycle-free & schema compliant")
                return 0
            except Exception as e:
                print(f"❌ Compilation failed: {e}", file=sys.stderr)
                return 1

        elif action == "run":
            feat_dir = _resolve_feature_dir(args.feature_id)
            schema_path = self.workspace_root / "schemas" / "workflow-definition.json"
            try:
                wf, path = SpecCompiler.compile_feature(feat_dir, schema_path=schema_path)
            except Exception as e:
                print(f"❌ Compilation failed before execution: {e}", file=sys.stderr)
                return 1

            adapter = self._build_adapter(args.adapter)

            profile = BudgetProfileManager.get_profile(wf.tier.value)
            b_mgr = BudgetManager(profile)
            sec = SecurityPolicyEngine(self.workspace_root)
            engine = WorkflowEngine(wf, adapter, self.state_manager, b_mgr, sec)

            record = engine.run(task_description=wf.name)
            if args.json:
                self._output(record.__dict__, args)
            else:
                print(f"✓ Spec workflow '{wf.name}' executed with status: {record.status.value}")
                print(f"Run ID: {record.run_id}")
            return 0 if record.status == RunStatus.SUCCEEDED else 1

        return 0

    def cmd_run(self, args: argparse.Namespace) -> int:
        action = getattr(args, "run_action", "list") or "list"

        if action == "list":
            runs = self.state_manager.list_runs()
            if args.json:
                self._output(runs, args)
            else:
                print(f"Recorded runs ({len(runs)}):")
                for r in runs:
                    print(f"  • [{r.get('status')}] {r.get('run_id')} ({r.get('workflow_id')}) at {r.get('created_at')}")
            return 0

        elif action == "status" or action == "inspect":
            run = self.state_manager.load_run(args.run_id)
            if not run:
                print(f"Error: Run '{args.run_id}' not found.", file=sys.stderr)
                return 1
            if args.json:
                self._output(run.__dict__, args)
            else:
                print(f"Run ID: {run.run_id}")
                print(f"Workflow: {run.workflow_id} (Tier: {run.tier})")
                print(f"Status: {run.status.value}")
                print(f"Tokens: {run.total_token_usage}")
                print("Steps:")
                for s in run.step_records:
                    print(f"  - [{s.status.value}] {s.name} ({s.agent_role})")
                    if s.status.value == "waiting_approval":
                        print(f"    awaiting choice: orch run answer {run.run_id} --step {s.step_id} --choice <option_id> --workflow <workflow.json>")
            return 0

        elif action == "answer":
            run = self.state_manager.load_run(args.run_id)
            if not run:
                print(f"Error: Run '{args.run_id}' not found.", file=sys.stderr)
                return 1
            w_file = Path(args.workflow) if getattr(args, "workflow", None) else None
            if w_file is None:
                for candidate in sorted((self.workspace_root / "workflows").glob("*.json")):
                    try:
                        with open(candidate) as f:
                            if json.load(f).get("id") == run.workflow_id:
                                w_file = candidate
                                break
                    except Exception:
                        continue
            if w_file is None or not w_file.is_file():
                print("Error: pass --workflow <workflow.json> to resume this run.", file=sys.stderr)
                return 1
            wf = self._load_workflow_file(w_file)
            adapter = self._build_adapter(args.adapter)
            profile = BudgetProfileManager.get_profile(wf.tier.value)
            provider = self._make_choice_provider(getattr(args, "choice_mode", "auto"), args.adapter)
            engine = WorkflowEngine(
                wf, adapter, self.state_manager, BudgetManager(profile),
                SecurityPolicyEngine(self.workspace_root), choice_provider=provider,
            )
            answer = {"custom_text": args.custom} if getattr(args, "custom", None) else args.choice
            try:
                record = engine.resume(args.run_id, choice_answers={args.step: answer})
            except ValueError as e:
                print(f"Error: {e}", file=sys.stderr)
                return 1
            if args.json:
                self._output(record.__dict__, args)
            else:
                print(f"✓ Run '{args.run_id}' resumed with status: {record.status.value}")
                if record.status.value == "waiting_approval":
                    for s in record.step_records:
                        if s.status.value == "waiting_approval":
                            gate_file = (
                                self.workspace_root / ".orchestra" / "runs" / args.run_id
                                / "checkpoints" / f"{s.step_id}_choice_gate.json"
                            )
                            if gate_file.is_file():
                                gate = ChoiceGate.from_dict(json.loads(gate_file.read_text(encoding="utf-8"))["gate"])
                                print(format_choice_prompt(gate))
                            print(f"Next: orch run answer {args.run_id} --step {s.step_id} --choice <option_id>")
            return 0

        elif action == "cancel":
            run = self.state_manager.load_run(args.run_id)
            if not run:
                print(f"Error: Run '{args.run_id}' not found.", file=sys.stderr)
                return 1
            self.state_manager.complete_run(args.run_id, RunStatus.CANCELLED)
            if args.json:
                self._output({"run_id": args.run_id, "status": "cancelled"}, args)
            else:
                print(f"✓ Run '{args.run_id}' has been cancelled.")
            return 0

        elif action == "query":
            if not self.state_manager.analytics_db:
                print("Error: Analytics database not initialized.", file=sys.stderr)
                return 1
            results = self.state_manager.analytics_db.query_runs(
                status=getattr(args, "status", None),
                tier=getattr(args, "tier", None),
                workflow_id=getattr(args, "workflow", None),
                adapter=getattr(args, "adapter", None),
                limit=getattr(args, "limit", 20),
            )
            if args.json:
                self._output(results, args)
            else:
                print(f"Queried runs ({len(results)} matching):")
                for r in results:
                    print(f"  • [{r['status']}] {r['run_id']} (WF: {r['workflow_id']}, Tier: {r['tier']}, Adapter: {r['adapter']}) - {r['total_tokens']} tokens")
            return 0

        elif action == "stats":
            if not self.state_manager.analytics_db:
                print("Error: Analytics database not initialized.", file=sys.stderr)
                return 1
            stats = self.state_manager.analytics_db.get_summary_stats()
            if args.json:
                self._output(stats, args)
            else:
                print("=== Orchestra Execution Analytics (SQLite) ===")
                print(f"Total Runs:       {stats['total_runs']} ({stats['succeeded_runs']} succeeded, {stats['failed_runs']} failed, {stats['cancelled_runs']} cancelled)")
                print(f"Success Rate:     {stats['success_rate_percent']}%")
                print(f"Tokens Consumed:  {stats['total_tokens_consumed']} (Cost: ${stats['total_cost_usd']:.4f})")
                print(f"Avg Run Duration: {stats['avg_duration_seconds']}s")
                print("\nRuns by Tier:")
                for t, info in stats["tiers"].items():
                    print(f"  • {t:<14}: {info['count']} runs (avg {info['avg_tokens']} tokens)")
                print("\nSteps by Role:")
                for r, r_info in stats["agent_roles"].items():
                    print(f"  • {r:<14}: {r_info['total_steps']} total steps ({r_info['failed_steps']} failed)")
            return 0

        elif action == "reindex":
            if not self.state_manager.analytics_db:
                print("Error: Analytics database not initialized.", file=sys.stderr)
                return 1
            count = self.state_manager.analytics_db.index_all_existing_runs(self.state_manager.runs_dir)
            print(f"✓ Reindexed {count} runs into SQLite database at {self.state_manager.analytics_db.db_path}.")
            return 0

        return 0

    def cmd_adapters(self, args: argparse.Namespace) -> int:
        action = getattr(args, "adap_action", "list") or "list"
        adapters = [MockAdapter(), OpenCodeAdapter(), AntigravityAdapter(), CursorAdapter(), ClaudeCodeAdapter(), CodexAdapter()]

        if action == "list":
            data = [{
                "name": a.get_name(),
                "capabilities": a.get_capabilities(),
            } for a in adapters]
            if args.json:
                self._output(data, args)
            else:
                print("Available Adapters:")
                for a in adapters:
                    print(f"  • {a.get_name():<12} Capabilities: {len(a.get_capabilities())} registered")
            return 0

        elif action == "doctor":
            results = {}
            for a in adapters:
                ok, issues = a.validate_environment()
                results[a.get_name()] = {"ready": ok, "issues": issues}
            if args.json:
                self._output(results, args)
            else:
                print("Adapter Diagnostics:")
                for name, res in results.items():
                    stat = "✓ READY" if res["ready"] else "⚠ ISSUES"
                    print(f"  {stat} {name}")
                    for iss in res["issues"]:
                        print(f"      - {iss}")
            return 0

        return 0

    def cmd_install(self, args: argparse.Namespace) -> int:
        skills = self.discovery.discover_workspace(self.workspace_root)
        target = args.target

        if args.dry_run:
            print(f"[DRY-RUN] Would install Orchestra ({len(skills)} skills) to {target}")
            return 0

        if target == "opencode":
            adapter = OpenCodeAdapter()
            installed = adapter.install_skills(list(skills.values()))
            # Configure agents
            adapter.configure_agents(self.workspace_root / "agents")
            print(f"✓ Installed {len(installed)} skills and configured Orchestra agents in OpenCode.")
        elif target == "antigravity":
            adapter = AntigravityAdapter(str(self.workspace_root))
            installed = adapter.install_skills(list(skills.values()))
            print(f"✓ Installed {len(installed)} skills in .agents/skills/ for Antigravity.")
        elif target == "cursor":
            adapter = CursorAdapter(str(self.workspace_root))
            installed = adapter.install_skills(list(skills.values()))
            rule_path = adapter.generate_rules()
            print(f"✓ Installed {len(installed)} skills and generated {rule_path} for Cursor.")
        elif target == "claude":
            adapter = ClaudeCodeAdapter(str(self.workspace_root))
            installed = adapter.install_skills(list(skills.values()))
            mem_path = adapter.generate_memory()
            print(f"✓ Installed {len(installed)} skills and generated {mem_path} for Claude Code.")
        elif target == "codex":
            adapter = CodexAdapter(str(self.workspace_root))
            installed = adapter.install_skills(list(skills.values()))
            mem_path = adapter.generate_memory()
            print(f"✓ Installed {len(installed)} skills and updated {mem_path} for Codex.")
        elif target == "project":
            if not args.path:
                print("Error: Target path required for project install.", file=sys.stderr)
                return 1
            p = Path(args.path).resolve()
            adapter = AntigravityAdapter(str(p))
            installed = adapter.install_skills(list(skills.values()))
            print(f"✓ Installed Orchestra into project at {p}")

        return 0

    def cmd_uninstall(self, args: argparse.Namespace) -> int:
        target = args.target
        home = Path.home()
        if target == "opencode":
            dest_dir = home / ".config" / "opencode"
            orch_md = dest_dir / "ORCHESTRATOR.md"
            if orch_md.exists():
                orch_md.unlink()
                print(f"✓ Removed {orch_md}")
            backups = sorted(dest_dir.glob("AGENTS.md.bak.*"))
            if backups:
                latest = backups[-1]
                shutil.copy2(latest, dest_dir / "AGENTS.md")
                print(f"✓ Restored original AGENTS.md from {latest.name}")
            print(f"✅ Uninstalled Orchestra configuration from OpenCode.")
            return 0
        elif target == "antigravity":
            # Official standalone global rules path: ~/.gemini/AGENTS.md
            # (antigravity.google/docs/rules). Legacy antigravity-cli/rules path ignored.
            rule_file = home / ".gemini" / "AGENTS.md"
            if rule_file.exists() and "ORCHESTRA KERNEL" in rule_file.read_text(encoding="utf-8", errors="ignore"):
                rule_file.unlink()
                print(f"✓ Removed {rule_file}")
                backups = sorted((home / ".gemini").glob("AGENTS.md.bak.*"))
                if backups:
                    shutil.copy2(backups[-1], rule_file)
                    print(f"✓ Restored original AGENTS.md from {backups[-1].name}")
            elif rule_file.exists():
                print(f"✓ Left {rule_file} untouched (not Orchestra-owned)")
            orch_stub = home / ".gemini" / "ORCHESTRATOR.md"
            if orch_stub.exists():
                orch_stub.unlink()
                print(f"✓ Removed {orch_stub}")
            repo_root = Path(__file__).parent.parent
            for sub in ("protocols", "templates"):
                dst_dir = home / ".gemini" / sub
                src_dir = repo_root / sub
                if dst_dir.is_dir() and src_dir.is_dir():
                    for src_file in src_dir.glob("*.md"):
                        dst_file = dst_dir / src_file.name
                        if dst_file.is_file():
                            dst_file.unlink()
                            print(f"✓ Removed {dst_file}")
                    if not any(dst_dir.iterdir()):
                        dst_dir.rmdir()
                        print(f"✓ Removed empty {dst_dir}")
            agy_skills_dir = home / ".gemini" / "config" / "skills"
            repo_skills_dir = repo_root / "skills"
            if agy_skills_dir.is_dir() and repo_skills_dir.is_dir():
                for s_dir in repo_skills_dir.iterdir():
                    if s_dir.is_dir() and (s_dir / "SKILL.md").is_file():
                        dst = agy_skills_dir / s_dir.name
                        if dst.is_dir():
                            shutil.rmtree(dst)
                            print(f"✓ Removed Orchestra skill {s_dir.name} from {agy_skills_dir}")
            legacy = home / ".gemini" / "antigravity-cli" / "rules" / "ORCHESTRA_AGENTS.md"
            if legacy.exists():
                legacy.unlink()
                print(f"✓ Removed legacy {legacy}")
            print(f"✅ Uninstalled Orchestra configuration from Antigravity.")
            return 0
        elif target == "cursor":
            rule_file = self.workspace_root / ".cursor" / "rules" / "orchestra.mdc"
            if rule_file.exists():
                rule_file.unlink()
                print(f"✓ Removed {rule_file}")
            print(f"✅ Uninstalled Orchestra configuration from Cursor.")
            return 0
        elif target == "claude":
            claude_file = self.workspace_root / "CLAUDE.md"
            if claude_file.exists():
                claude_file.unlink()
                print(f"✓ Removed {claude_file}")
            print(f"✅ Uninstalled Orchestra configuration from Claude Code.")
            return 0
        elif target == "codex":
            import re as _re
            agents_file = self.workspace_root / "AGENTS.md"
            if agents_file.exists():
                text = agents_file.read_text(encoding="utf-8")
                pattern = _re.compile(_re.escape(BEGIN_MARKER) + r".*?" + _re.escape(END_MARKER) + r"\n?", _re.DOTALL)
                updated = pattern.sub("", text, count=1).strip()
                agents_file.write_text(updated + ("\n" if updated else ""), encoding="utf-8")
                print(f"✓ Removed Orchestra block from {agents_file}")
            print(f"✅ Uninstalled Orchestra configuration from Codex.")
            return 0
        print(f"Error: Unsupported uninstall target '{target}'.", file=sys.stderr)
        return 1

    def cmd_learn(self, args: argparse.Namespace) -> int:
        if not self.state_manager.analytics_db:
            print("Error: Analytics database is not configured.", file=sys.stderr)
            return 1

        min_occ = getattr(args, "min_occurrences", 1)
        metrics = self.state_manager.analytics_db.get_delegation_metrics()
        suggestions = self.state_manager.analytics_db.suggest_rule_improvements(min_occurrences=min_occ)

        payload = {
            "delegation_metrics": metrics,
            "rule_suggestions": suggestions,
        }

        if args.json:
            self._output(payload, args)
            return 0

        print("=== 🎻 Orchestra AI Delegation Loop Insights ===")
        print(f"Total Dispatched Steps:    {metrics['total_dispatched_steps']}")
        print(f"First-Pass Success:        {metrics['first_pass_success']} ({metrics['first_pass_rate_percent']}%)")
        print(f"Remediated by Loop:        {metrics['remediated_success']}")
        print(f"Failed / Escalated:        {metrics['failed_steps']}")
        print(f"Total Retries Performed:   {metrics['total_retries']}")
        print(f"Loop Repair Efficiency:    {metrics['remediation_efficiency_percent']}%")

        if metrics["roles"]:
            print("\n--- Role-Level Delegation Performance ---")
            for role, data in metrics["roles"].items():
                print(
                    f"  @{role:<12} Steps: {data['total_steps']:<3} | "
                    f"First-Pass: {data['first_pass']:<3} | "
                    f"Remediated: {data['remediated']:<3} | "
                    f"Failed: {data['failed']:<3} | "
                    f"Retries: {data['total_retries']}"
                )

        print("\n=== 💡 Compounding Feedback & Rule Suggestions ===")
        if not suggestions:
            print("  ✓ Zero recurring failure patterns detected. Delegation loops are running cleanly.")
        else:
            for idx, sugg in enumerate(suggestions, 1):
                print(f"\n[{idx}] @{sugg['role']} - {sugg['category']}")
                print(f"    Impact:         {sugg['impact']}")
                print(f"    Recommendation: {sugg['recommendation']}")

        return 0

    def cmd_pr(self, args: argparse.Namespace) -> int:
        action = getattr(args, "pr_action", "review") or "review"
        if action != "review":
            print(f"Unknown PR action '{action}'. Supported actions: review")
            return 1

        from orchestra.pr import (
            DependencyGraphTracer,
            GitConflictBlockerError,
            MissingEnvironmentBlockerError,
            MultiDimensionalEvaluator,
            PRIngestionPipeline,
            ReviewSynthesizer,
            TerminalVerificationRunner,
            WorkspaceSafetyWrapper,
        )

        pr_id = getattr(args, "pr_identifier", None)
        if not pr_id:
            print("Error: PR identifier (number, branch, or URL) required.")
            return 1

        repo_dir = getattr(args, "repo_dir", None)
        target_root = Path(repo_dir).resolve() if repo_dir else self.workspace_root

        safety = WorkspaceSafetyWrapper(target_root)
        ingestion = PRIngestionPipeline(target_root)
        dep_tracer = DependencyGraphTracer(target_root)
        runner = TerminalVerificationRunner(target_root)
        evaluator = MultiDimensionalEvaluator(target_root)
        synthesizer = ReviewSynthesizer(target_root)

        print(f"🎻 Orchestra PR Orchestration: Reviewing PR #{pr_id}...")

        no_checkout = getattr(args, "no_checkout", False)
        dry_run = getattr(args, "dry_run", False)

        # 1. Pre-flight safety snapshot
        if not no_checkout and not dry_run:
            print("→ [Safety] Capturing workspace snapshot and dirty stashing...")
            try:
                safety.capture_snapshot()
            except Exception as e:
                print(f"Pre-flight safety check failed: {e}")
                return 1

        try:
            # 2. Fetch metadata & checkout
            print(f"→ [Ingestion] Fetching PR #{pr_id} metadata and diff...")
            metadata = ingestion.fetch_metadata(pr_id)
            if not no_checkout and not dry_run:
                print(f"→ [Ingestion] Checking out PR branch '{metadata.head_ref}'...")
                ingestion.checkout_pr(pr_id)

            changed_files = ingestion.fetch_diff(pr_id, metadata)
            active_files = [f for f in changed_files if not f.is_filtered]
            print(f"→ [Triage] {len(changed_files)} files changed ({len(active_files)} evaluated, {len(changed_files) - len(active_files)} noise filtered).")

            # 3. Dependency Impact Tracing
            print("→ [Dependencies] Tracing upstream and downstream module impacts...")
            impacted = dep_tracer.trace_impact(changed_files)

            # 4. Terminal Verification
            outcomes = []
            if not getattr(args, "skip_tests", False) and not no_checkout and not dry_run:
                print("→ [Verification] Executing deterministic static analysis and tests...")
                outcomes = runner.run_all(changed_files, skip_tests=getattr(args, "skip_tests", False))
                for out in outcomes:
                    status_str = "PASSED" if out.passed else "FAILED"
                    print(f"   • {out.step_name}: {status_str} (exit {out.exit_code}) in {out.duration_seconds}s")
            else:
                print("→ [Verification] Test execution skipped.")

            # 5. Multi-Dimensional Evaluation
            print("→ [Evaluation] Auditing diff against 7 software engineering standards...")
            findings = evaluator.evaluate(metadata, changed_files, outcomes)
            print(f"→ [Findings] Generated {len(findings)} review findings.")

            # 6. Synthesis & Report Generation
            report = synthesizer.build_report(metadata, outcomes, findings, impacted)
            out_dir = Path(args.output).parent if getattr(args, "output", None) else (self.workspace_root / ".orchestra" / "reports")
            report_path = synthesizer.save_report(report, output_dir=out_dir)
            print(f"✓ Review report generated: {report_path}")

            if getattr(args, "json", False):
                import dataclasses

                def to_dict(obj):
                    if dataclasses.is_dataclass(obj):
                        return {k: to_dict(v) for k, v in dataclasses.asdict(obj).items()}
                    elif isinstance(obj, list):
                        return [to_dict(i) for i in obj]
                    elif isinstance(obj, dict):
                        return {k: to_dict(v) for k, v in obj.items()}
                    return str(obj.value) if hasattr(obj, "value") else obj

                self._output(to_dict(report), args)
            else:
                md = synthesizer.render_markdown(report)
                print("\n" + "=" * 60 + "\n" + md + "\n" + "=" * 60 + "\n")

            # 7. Publishing Gate
            if getattr(args, "publish", False):
                print(f"Recommendation: {report.verdict.value}")
                confirm = input("Publish this review to GitHub via 'gh pr review'? [y/N]: ").strip().lower()
                if confirm == "y":
                    ok = synthesizer.publish_review(report)
                    print(f"Review published: {'SUCCESS' if ok else 'FAILED'}")
                else:
                    print("Publishing cancelled by user.")

            return 0
        except (GitConflictBlockerError, MissingEnvironmentBlockerError) as e:
            print(f"\n🚨 [TIER 1 BLOCKER ESCALATION]: {e}")
            print("Local workflow halted to prevent workspace corruption or false evaluation.")
            return 1
        finally:
            if not no_checkout and not dry_run:
                print("→ [Cleanup] Restoring workspace to pre-flight snapshot...")
                try:
                    safety.restore()
                    print("✓ Workspace cleanly restored.")
                except Exception as e:
                    print(f"Warning: Restoration error: {e}")

    def cmd_validate(self, args: argparse.Namespace) -> int:
        # Run repository validation; native fallback when bash is unavailable (e.g. Windows).
        if shutil.which("bash"):
            res = subprocess.run(["bash", "scripts/validate.sh"], cwd=str(self.workspace_root))
            return res.returncode
        return self._validate_native()

    def _validate_native(self) -> int:
        """Python port of scripts/validate.sh sections 1-3 plus harness sync (section 4 is warning-only)."""
        import re as _re

        root = self.workspace_root
        errors = 0
        script = (root / "scripts" / "validate.sh").read_text(encoding="utf-8")
        m = _re.search(r"REQUIRED_FILES=\((.*?)\)", script, _re.DOTALL)
        required = _re.findall(r'"([^"]+)"', m.group(1)) if m else []
        for rel in required:
            if not (root / rel).is_file():
                print(f"❌ Missing required file: {rel}")
                errors += 1
        if (root / "agents" / "orchestra.md").is_file():
            if not _re.search(r"^mode: primary", (root / "agents" / "orchestra.md").read_text(encoding="utf-8"), _re.M):
                print("❌ agents/orchestra.md must be mode: primary")
                errors += 1
        for sub in ("researcher", "advisor", "tester", "reviewer"):
            f = root / "agents" / f"{sub}.md"
            if f.is_file() and not _re.search(r"^mode: subagent", f.read_text(encoding="utf-8"), _re.M):
                print(f"❌ agents/{sub}.md must be mode: subagent")
                errors += 1
        link_re = _re.compile(r"\]\(([^)#]+)(?:#[^)]*)?\)")
        for md in root.rglob("*.md"):
            if ".git" in md.parts or ".agents" in md.parts or "harness" in md.relative_to(root).parts:
                continue
            for link in link_re.findall(md.read_text(encoding="utf-8", errors="ignore")):
                if link.startswith(("http://", "https://", "mailto:")):
                    continue
                if not (md.parent / link).exists():
                    print(f"❌ Broken link in {md.relative_to(root)} -> {link}")
                    errors += 1
        try:
            from scripts.generate_harness_trees import check_harness_trees

            for line in check_harness_trees(root):
                print(f"❌ Harness: {line}")
                errors += 1
        except Exception as e:
            print(f"⚠ Harness sync check skipped: {e}")
        if (root / "wiki").is_dir():
            try:
                import importlib.util as _ilu

                _spec = _ilu.spec_from_file_location("wiki_ops", root / ".agents" / "scripts" / "wiki_ops.py")
                _wiki = _ilu.module_from_spec(_spec)
                _spec.loader.exec_module(_wiki)
                for line in _wiki.lint_wiki(root):
                    print(f"❌ Wiki lint: {line}")
                    errors += 1
            except Exception as e:
                print(f"⚠ Wiki lint skipped: {e}")
        if errors:
            print(f"❌ VALIDATION FAILED: {errors} errors found.")
            return 1
        print("✅ ALL CHECKS PASSED (native validation, bash unavailable).")
        return 0

    def cmd_benchmark(self, args: argparse.Namespace) -> int:
        from orchestra.benchmark.runner import BenchmarkRunner
        runner = BenchmarkRunner(self.workspace_root)
        results = runner.run_benchmarks()
        if args.json:
            self._output(results, args)
        else:
            runner.print_summary(results)
        return 0

    def cmd_status(self, args: argparse.Namespace) -> int:
        if args.execution:
            run = self.state_manager.load_run(args.execution)
            if not run:
                print(f"Error: Run '{args.execution}' not found.", file=sys.stderr)
                return 1
            if args.json:
                self._output(run.__dict__, args)
            else:
                print(f"Execution: {run.run_id}")
                print(f"Workflow: {run.workflow_id} (Tier: {run.tier})")
                print(f"Status: {run.status.value}")
                print(f"Tokens: {run.total_token_usage}")
                print("Step Progress:")
                for s in run.step_records:
                    print(f"  - [{s.status.value}] {s.name} ({s.agent_role}) - retries: {s.retry_count}")
            return 0

        if args.tokens:
            if not self.state_manager.analytics_db:
                print("Analytics DB not available.")
                return 1
            stats = self.state_manager.analytics_db.get_summary_stats()
            if args.json:
                self._output(stats, args)
            else:
                print("=" * 60)
                print("🎻 ORCHESTRA TOKEN ECONOMY & USAGE ANALYTICS")
                print("=" * 60)
                print(f"Total Runs:          {stats.get('total_runs', 0)}")
                print(f"Total Tokens:        {stats.get('total_tokens', 0):,}")
                print(f"  • Input Tokens:    {stats.get('total_input_tokens', 0):,}")
                print(f"  • Output Tokens:   {stats.get('total_output_tokens', 0):,}")
                print(f"Estimated Cost:      ${stats.get('total_cost_usd', 0.0):.4f}")
                print("=" * 60)
            return 0

        if args.agents:
            if not self.state_manager.analytics_db:
                print("Analytics DB not available.")
                return 1
            rows = self.state_manager.analytics_db.get_agent_metrics()
            if args.json:
                self._output(rows, args)
            else:
                print(f"{'Agent Role':<20} | {'Dispatches':<12} | {'Tokens'}")
                print("-" * 50)
                for r in rows:
                    print(f"{r['agent_role']:<20} | {r['calls']:<12} | {r.get('tokens', 0):,}")
            return 0

        # Default: list recent runs
        runs = self.state_manager.list_runs()
        if args.json:
            self._output(runs, args)
        else:
            print(f"Orchestra Runs ({len(runs)}):")
            for r in runs[:15]:
                status_icon = "✓" if r.get("status") == "succeeded" else "✗"
                print(f"  {status_icon} [{r.get('status')}] {r.get('run_id')} ({r.get('workflow_id')}) - tokens: {r.get('total_tokens', 0)}")
        return 0

    def cmd_handoff(self, args: argparse.Namespace) -> int:
        from orchestra.context.handoff import write_handoff

        try:
            path = write_handoff(
                self.workspace_root,
                slug=getattr(args, "slug", None),
                task_goal=getattr(args, "task", None),
            )
        except Exception as exc:
            print(f"Handoff failed: {exc}")
            return 1
        sidecar = path.with_suffix(".json")
        if getattr(args, "json", False):
            self._output({"handoff": str(path), "sidecar": str(sidecar)}, args)
        else:
            print(f"✓ Handoff written: {path}")
            print(f"✓ Sidecar: {sidecar}")
            print(f"Resume with: orchestra resume {path}")
        return 0

    def cmd_resume(self, args: argparse.Namespace) -> int:
        from orchestra.context.handoff import (
            HandoffError,
            build_resume_context,
            load_handoff,
            resolve_chain,
            validate_handoff,
            verify_against_disk,
        )

        target = Path(args.path)
        if not target.is_absolute():
            target = self.workspace_root / target
        try:
            handoff = load_handoff(target)
        except (OSError, HandoffError) as exc:
            print(f"Resume failed (invalid handoff): {exc}")
            return 2
        errors = validate_handoff(handoff)
        if errors:
            for e in errors:
                print(f"✗ {e}")
            return 2
        try:
            chain = resolve_chain(handoff)
        except HandoffError as exc:
            print(f"Resume failed (broken chain): {exc}")
            return 2
        report = verify_against_disk(handoff, self.workspace_root)
        payload = {
            "handoff": str(handoff.path),
            "task": handoff.meta.get("task"),
            "chain_depth": len(chain) - 1,
            "branch": report.branch,
            "head": report.head,
            "verified": report.ok,
            "issues": report.issues,
        }
        if getattr(args, "json", False):
            self._output(payload, args)
        else:
            print(f"Handoff: {handoff.path}")
            print(f"Task: {payload['task']} (chain depth {payload['chain_depth']})")
            print(f"Branch: {report.branch}  HEAD: {report.head}")
            if report.ok:
                print("✓ Disk verification passed — safe to resume from Next Step")
            else:
                for issue in report.issues:
                    print(f"✗ {issue}")
        if not report.ok:
            return 1
        if getattr(args, "context", False):
            print(build_resume_context(handoff, self.workspace_root).assemble_prompt())
        return 0

    def cmd_context(self, args: argparse.Namespace) -> int:
        action = getattr(args, "ctx_action", "index") or "index"
        from orchestra.context.builder import ContextBuilder

        vault_path = getattr(args, "vault", None)
        builder = ContextBuilder(self.workspace_root, vault_dir=vault_path)

        if action == "index":
            sections = []
            for rel_dir in ["docs", "protocols", "specs", "spec"]:
                d = self.workspace_root / rel_dir
                if d.is_dir():
                    sections.extend(builder.indexer.index_directory(d))
            if vault_path and Path(vault_path).is_dir():
                sections.extend(builder.indexer.index_directory(vault_path))

            total_tokens = sum(s.token_count for s in sections)
            if args.json:
                self._output({
                    "sections_indexed": len(sections),
                    "total_tokens": total_tokens,
                    "vault_path": str(vault_path) if vault_path else None,
                }, args)
            else:
                print(f"✓ Indexed {len(sections)} knowledge sections (~{total_tokens:,} tokens).")
                if vault_path:
                    print(f"  • External Vault: {vault_path}")
            return 0

        elif action == "retrieve":
            query = args.query
            retriever = builder._get_knowledge_retriever()
            results = retriever.retrieve(query, max_results=args.limit)
            if args.json:
                out = [
                    {
                        "heading": r.section.heading,
                        "doc_path": r.section.doc_path,
                        "score": r.score,
                        "reason": r.reason,
                        "snippet": r.section.content[:200],
                    }
                    for r in results
                ]
                self._output(out, args)
            else:
                print(f"Retrieved {len(results)} slices for query: '{query}'")
                for r in results:
                    print(f"\n• [{r.score:.2f}] {r.section.heading} ({r.section.doc_path})")
                    print(f"  Reason: {r.reason}")
                    print(f"  Snippet: {r.section.content[:150]}...")
            return 0
        return 0


def main():
    cli = OrchestraCLI()
    sys.exit(cli.run(sys.argv[1:]))


if __name__ == "__main__":
    main()
