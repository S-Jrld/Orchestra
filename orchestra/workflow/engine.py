"""Orchestra Workflow DAG execution engine with concurrent scheduling, checkpoints, and deterministic reconciliation."""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import re
import threading
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from orchestra.adapters.base import ClientAdapter
from orchestra.budget.manager import BudgetExceededError, BudgetManager
from orchestra.models import (
    ChoiceGate,
    RunRecord,
    RunStatus,
    StepStatus,
    StructuredResult,
    TaskContract,
    WorkflowDefinition,
    WorkflowStep,
)
from orchestra.reconciliation.engine import ReconciliationEngine
from orchestra.security.policy import SecurityPolicyEngine, SecurityViolationError
from orchestra.workflow.scheduler import StepScheduler
from orchestra.workflow.state import RunStateManager
from orchestra.workflow.verifier import WorkflowVerifier


class WorkflowStoppedError(RuntimeError):
    """User-requested stop at an interactive gate."""


class WorkflowEngine:
    """Executes declarative workflow DAGs with deterministic state management, concurrency, and verification."""

    def __init__(
        self,
        workflow: WorkflowDefinition,
        adapter: ClientAdapter,
        state_manager: RunStateManager,
        budget_manager: BudgetManager,
        security_engine: SecurityPolicyEngine,
        max_workers: int = 4,
        choice_provider: Optional[Callable[[ChoiceGate, WorkflowStep], Any]] = None,
        batch_choice_provider: Optional[
            Callable[[List[Tuple[WorkflowStep, ChoiceGate]]], Dict[str, Any]]
        ] = None,
    ):
        self.workflow = workflow
        self.adapter = adapter
        self.state_manager = state_manager
        self.budget_manager = budget_manager
        self.security_engine = security_engine
        self.max_workers = max(1, max_workers)
        self.choice_provider = choice_provider
        self.batch_choice_provider = batch_choice_provider
        self.scheduler = StepScheduler(workflow.steps, max_workers=self.max_workers)
        self.verifier = WorkflowVerifier()
        self.reconciliation_engine = ReconciliationEngine(getattr(state_manager, "root", Path(".")))
        self._lock = threading.Lock()

    def run(
        self,
        run_id: Optional[str] = None,
        task_description: Optional[str] = None,
        context_items: Optional[Dict[str, str]] = None,
    ) -> RunRecord:
        actual_run_id = run_id or f"run_{uuid.uuid4().hex[:12]}"
        step_meta = [
            {"id": s.id, "name": s.name, "agent_role": s.agent_role}
            for s in self.workflow.steps
        ]

        run_record = self.state_manager.create_run(
            run_id=actual_run_id,
            workflow_id=self.workflow.id,
            tier=self.workflow.tier.value,
            adapter_name=self.adapter.get_name(),
            step_ids=step_meta,
            task_description=task_description,
        )

        completed_steps: Set[str] = set()
        answered_gates: Dict[str, Tuple[Optional[str], Optional[str]]] = {}
        step_results: Dict[str, StructuredResult] = {}

        try:
            outcome = self._run_loop(actual_run_id, completed_steps, answered_gates, step_results, context_items)
            if outcome == "waiting":
                return self.state_manager.load_run(actual_run_id)
            self._finalize_run(actual_run_id, step_results)
        except WorkflowStoppedError:
            self.state_manager.complete_run(actual_run_id, RunStatus.CANCELLED)
            return self.state_manager.load_run(actual_run_id)
        except Exception:
            self.state_manager.complete_run(actual_run_id, RunStatus.FAILED)
            raise

        return self.state_manager.load_run(actual_run_id)

    def resume(
        self,
        run_id: str,
        choice_answers: Optional[Dict[str, Any]] = None,
        context_items: Optional[Dict[str, str]] = None,
    ) -> RunRecord:
        """Resume a run paused at a choice gate, applying the given answers."""
        record = self.state_manager.load_run(run_id)
        if not record:
            raise ValueError(f"Unknown run_id: {run_id}")
        if record.status in (RunStatus.SUCCEEDED, RunStatus.FAILED, RunStatus.CANCELLED):
            raise ValueError(f"Cannot resume run '{run_id}' in terminal status '{record.status.value}'")

        gates = {s.id: s.choice_gate for s in self.workflow.steps if s.choice_gate is not None}
        answered: Dict[str, Tuple[Optional[str], Optional[str]]] = {}
        for s in record.step_records:
            if s.step_id in gates and (s.selected_choice or s.custom_text):
                answered[s.step_id] = (s.selected_choice, s.custom_text)
        for step_id, raw in (choice_answers or {}).items():
            if step_id not in gates:
                raise ValueError(f"Step '{step_id}' has no choice gate in workflow '{self.workflow.id}'")
            resolution = self._validate_choice(gates[step_id], raw)
            self.state_manager.record_choice(run_id, step_id, resolution[0], resolution[1])
            answered[step_id] = resolution

        completed = {s.step_id for s in record.step_records if s.status == StepStatus.SUCCEEDED}
        step_results = self._load_checkpoint_results(run_id, completed)
        self.state_manager.mark_running(run_id)
        try:
            outcome = self._run_loop(run_id, completed, answered, step_results, context_items)
            if outcome == "waiting":
                return self.state_manager.load_run(run_id)
            self._finalize_run(run_id, step_results)
        except Exception:
            self.state_manager.complete_run(run_id, RunStatus.FAILED)
            raise
        return self.state_manager.load_run(run_id)

    def _finalize_run(self, run_id: str, step_results: Dict[str, StructuredResult]) -> None:
        deps_map = {s.id: s.dependencies for s in self.workflow.steps}
        self.reconciliation_engine.merge_results(list(step_results.values()), step_dependencies=deps_map)
        self._evaluate_final_acceptance(run_id, step_results)
        self.state_manager.complete_run(run_id, RunStatus.SUCCEEDED)

    def _blocked_dependents(self, roots: Set[str]) -> Set[str]:
        blocked = set(roots)
        changed = True
        while changed:
            changed = False
            for s in self.workflow.steps:
                if s.id not in blocked and any(d in blocked for d in s.dependencies):
                    blocked.add(s.id)
                    changed = True
        return blocked

    def _run_loop(
        self,
        run_id: str,
        completed_steps: Set[str],
        answered_gates: Dict[str, Tuple[Optional[str], Optional[str]]],
        step_results: Dict[str, StructuredResult],
        context_items: Optional[Dict[str, str]],
    ) -> str:
        active_step_ids: Set[str] = set()
        active_futures: Dict[concurrent.futures.Future, WorkflowStep] = {}
        waiting_gates: Dict[str, WorkflowStep] = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            while len(completed_steps) < len(self.workflow.steps):
                blocked_ids = self._blocked_dependents(set(waiting_gates))
                ready_steps = [
                    s
                    for s in self.scheduler.get_ready_steps(completed_steps, active_step_ids)
                    if s.id not in blocked_ids
                ]
                for step in ready_steps:
                    choice_answer = answered_gates.get(step.id)
                    if step.choice_gate is not None and step.id not in answered_gates:
                        if self.choice_provider is not None and self.batch_choice_provider is None:
                            resolution = self._resolve_choice_gate(run_id, step)
                            if resolution is None:
                                waiting_gates[step.id] = step
                                continue
                            answered_gates[step.id] = resolution
                            choice_answer = resolution
                        elif step.choice_gate.on_non_interactive in ("recommended", "first") and self.batch_choice_provider is None:
                            resolution = self._resolve_choice_gate(run_id, step)
                            answered_gates[step.id] = resolution
                            choice_answer = resolution
                        else:
                            waiting_gates[step.id] = step
                            continue
                    active_step_ids.add(step.id)
                    fut = executor.submit(
                        self._execute_step,
                        run_id,
                        step,
                        context_items,
                        step_results,
                        choice_answer,
                    )
                    active_futures[fut] = step

                if not active_futures:
                    if waiting_gates:
                        pending = list(waiting_gates.values())
                        if self.batch_choice_provider is not None:
                            batch_input = [(s, s.choice_gate) for s in pending if s.choice_gate is not None]
                            raw_answers = self.batch_choice_provider(batch_input)
                            for s, gate in batch_input:
                                if s.id not in raw_answers:
                                    raise ValueError(f"Missing batch answer for step '{s.id}'")
                                res = self._validate_choice(gate, raw_answers[s.id])
                                with self._lock:
                                    self.state_manager.record_choice(run_id, s.id, res[0], res[1])
                                answered_gates[s.id] = res
                            waiting_gates.clear()
                            continue
                        for s in pending:
                            self._save_choice_gate(run_id, s)
                            with self._lock:
                                self.state_manager.update_step(run_id, s.id, StepStatus.WAITING_APPROVAL)
                        with self._lock:
                            self.state_manager.mark_waiting(run_id)
                        return "waiting"
                    remaining = [s.id for s in self.workflow.steps if s.id not in completed_steps]
                    raise RuntimeError(f"Workflow deadlocked: unable to schedule remaining steps: {remaining}")

                done, _ = concurrent.futures.wait(
                    active_futures.keys(),
                    return_when=concurrent.futures.FIRST_COMPLETED,
                )

                for fut in done:
                    step = active_futures.pop(fut)
                    active_step_ids.discard(step.id)
                    exc = fut.exception()
                    if exc is not None:
                        self._cancel_remaining_steps(run_id, completed_steps, active_step_ids)
                        raise exc
                    completed_steps.add(step.id)
        return "done"

    def _validate_choice(
        self, gate: ChoiceGate, raw: Any
    ) -> Tuple[Optional[str], Optional[str]]:
        if not gate.options:
            raise ValueError("Choice gate has no options")
        option_ids = [o.id for o in gate.options]
        if isinstance(raw, dict):
            choice_id = raw.get("choice_id")
            custom_text = raw.get("custom_text")
            if choice_id is not None:
                if str(choice_id) not in option_ids:
                    raise ValueError(f"Invalid choice '{choice_id}' for gate '{gate.question}': expected one of {option_ids}")
                return (str(choice_id), custom_text)
            if custom_text and gate.allow_custom:
                return (None, str(custom_text))
            raise ValueError(f"Invalid choice answer for gate '{gate.question}': {raw!r}")
        answer = str(raw)
        if answer in option_ids:
            return (answer, None)
        if gate.allow_custom:
            return (None, answer)
        raise ValueError(f"Invalid choice '{answer}' for gate '{gate.question}': expected one of {option_ids}")

    def _resolve_choice_gate(
        self, run_id: str, step: WorkflowStep, gate_attr: str = "choice_gate"
    ) -> Optional[Tuple[Optional[str], Optional[str]]]:
        gate = getattr(step, gate_attr)
        assert gate is not None
        if self.choice_provider is not None:
            resolution = self._validate_choice(gate, self.choice_provider(gate, step))
        elif gate.on_non_interactive == "recommended":
            picked = next((o for o in gate.options if o.recommended), gate.options[0] if gate.options else None)
            if picked is None:
                raise ValueError("Choice gate has no options")
            resolution = (picked.id, None)
        elif gate.on_non_interactive == "first":
            if not gate.options:
                raise ValueError("Choice gate has no options")
            resolution = (gate.options[0].id, None)
        else:
            self._save_choice_gate(run_id, step, gate_attr=gate_attr)
            with self._lock:
                self.state_manager.update_step(run_id, step.id, StepStatus.WAITING_APPROVAL)
                self.state_manager.mark_waiting(run_id)
            return None
        with self._lock:
            self.state_manager.record_choice(run_id, step.id, resolution[0], resolution[1])
        return resolution

    def _save_choice_gate(self, run_id: str, step: WorkflowStep, gate_attr: str = "choice_gate") -> None:
        workspace_root = getattr(self.state_manager, "root", Path("."))
        checkpoint_dir = Path(workspace_root) / ".orchestra" / "runs" / run_id / "checkpoints"
        try:
            checkpoint_dir.mkdir(parents=True, exist_ok=True)
            gate = getattr(step, gate_attr)
            suffix = "choice_gate" if gate_attr == "choice_gate" else gate_attr
            data = {"run_id": run_id, "step_id": step.id, "gate": asdict(gate), "gate_attr": gate_attr}
            (checkpoint_dir / f"{step.id}_{suffix}.json").write_text(
                json.dumps(data, indent=2), encoding="utf-8"
            )
        except Exception:
            pass

    def _load_checkpoint_results(
        self, run_id: str, completed_steps: Set[str]
    ) -> Dict[str, StructuredResult]:
        results: Dict[str, StructuredResult] = {}
        workspace_root = getattr(self.state_manager, "root", Path("."))
        checkpoint_dir = Path(workspace_root) / ".orchestra" / "runs" / run_id / "checkpoints"
        for step_id in completed_steps:
            chk_file = checkpoint_dir / f"{step_id}.json"
            if chk_file.is_file():
                try:
                    results[step_id] = StructuredResult(**json.loads(chk_file.read_text(encoding="utf-8")))
                except Exception:
                    pass
        return results

    def _cancel_remaining_steps(
        self,
        run_id: str,
        completed_steps: Set[str],
        active_step_ids: Set[str],
    ) -> None:
        with self._lock:
            for s in self.workflow.steps:
                if s.id not in completed_steps and s.id not in active_step_ids:
                    try:
                        self.state_manager.update_step(run_id, s.id, StepStatus.CANCELLED)
                    except Exception:
                        pass

    def _execute_step(
        self,
        run_id: str,
        step: WorkflowStep,
        context_items: Optional[Dict[str, str]],
        step_results: Dict[str, StructuredResult],
        choice_answer: Optional[Tuple[Optional[str], Optional[str]]] = None,
    ) -> None:
        with self._lock:
            self.state_manager.update_step(run_id, step.id, StepStatus.RUNNING)

        # 1. Security checks on target files
        for target_file in step.target_files:
            self.security_engine.validate_file_access(target_file, action="write")

        # 2. Destructive-command guard (gstack parity): hard-block before any retry loop.
        if step.verification_command:
            guard_action, guard_reason = self.security_engine.guard_decision(step.verification_command)
            if guard_action == "block":
                message = f"Hard-blocked destructive verification command '{step.verification_command}': {guard_reason}"
                with self._lock:
                    self.state_manager.update_step(run_id, step.id, StepStatus.FAILED, error_message=message)
                raise SecurityViolationError(message)

        # 3. Create initial task contract
        contract = TaskContract(
            schema_version="1.0.0",
            task_id=f"{run_id}_{step.id}",
            parent_run_id=run_id,
            step_id=step.id,
            objective=step.name,
            agent_role=step.agent_role,
            scope={"allowed_paths": step.target_files or ["."]},
            acceptance_criteria=[step.name],
            verification_command=step.verification_command or "true",
            selected_skills=step.required_skills,
            input_artifacts={k: v for k, v in (context_items or {}).items()},
        )
        if choice_answer is not None:
            if choice_answer[0] is not None:
                contract.input_artifacts["selected_choice"] = choice_answer[0]
            if choice_answer[1] is not None:
                contract.input_artifacts["custom_text"] = choice_answer[1]

        # 4. Invoke step via adapter with closed-loop automated remediation
        retries = 0
        last_error = ""
        prev_err_hash: Optional[str] = None

        while retries <= step.retry_limit:
            with self._lock:
                self.budget_manager.check_can_dispatch(estimated_tokens=800)

            step_context = dict(context_items or {})

            if retries > 0:
                contract.input_artifacts["delegation_status"] = "remediation"
                contract.input_artifacts["last_failure_reason"] = last_error
                contract.input_artifacts["remediation_attempt"] = f"Attempt {retries + 1} of {step.retry_limit + 1}"
                contract.input_artifacts["remediation_guidance"] = (
                    f"Previous attempt failed verification: {last_error}. "
                    "Analyze failure output, identify root cause, and apply minimal fix within target scope."
                )
                step_context.update({
                    "last_failure_reason": last_error,
                    "remediation_attempt": str(retries + 1),
                })
                with self._lock:
                    self.state_manager.update_step(
                        run_id,
                        step.id,
                        StepStatus.RUNNING,
                        retry_count=retries,
                        error_message=f"Remediating retry {retries}: {last_error[:120]}",
                    )

            try:
                result = self.adapter.invoke_step(step, contract, step_context)

                # Validate result deterministically against contract
                validation = self.reconciliation_engine.validate_result(contract, result)
                if not validation.valid:
                    raise RuntimeError(f"Contract reconciliation validation failed: {validation.errors}")

                # Record actual usage thread-safely (never fabricate fake 400/200 defaults)
                in_tok = int(result.token_usage.get("input_tokens", 0))
                out_tok = int(result.token_usage.get("output_tokens", 0))
                with self._lock:
                    self.budget_manager.record_usage(in_tok, out_tok)

                # 5. On-disk verification if specified
                if step.verification_command:
                    ring = self.security_engine.classify_command(step.verification_command)
                    self.security_engine.validate_action(
                        ring=ring,
                        target_path=step.target_files[0] if step.target_files else None,
                        approved=False,
                    )
                    exit_code, output = self.verifier.run_command(
                        step.verification_command,
                        cwd=str(getattr(self.state_manager, "root", Path("."))),
                    )
                    if exit_code != 0:
                        raise RuntimeError(
                            f"Verification failed with exit code {exit_code}: {output[:200]}"
                        )

                # Mid-task post-step question gate (optional)
                if step.post_choice_gate is not None:
                    post_resolution = self._resolve_choice_gate(run_id, step, gate_attr="post_choice_gate")
                    if post_resolution is None:
                        raise RuntimeError(
                            f"Post-step question for '{step.id}' requires interactive provider or on_non_interactive policy"
                        )
                    selected = (post_resolution[0] or "").strip().lower()
                    if selected in {"stop", "abort", "cancel"}:
                        with self._lock:
                            step_results[step.id] = result
                            self.state_manager.update_step(
                                run_id, step.id, StepStatus.SUCCEEDED,
                                token_usage={"input_tokens": in_tok, "output_tokens": out_tok, "total_tokens": in_tok + out_tok},
                                retry_count=retries,
                            )
                        self._save_checkpoint(run_id, step, result)
                        raise WorkflowStoppedError(f"Workflow stopped by user at post-step question for '{step.id}'")
                    contract.input_artifacts["post_step_choice"] = post_resolution[0] or ""
                    if post_resolution[1]:
                        contract.input_artifacts["post_step_custom_text"] = post_resolution[1]

                # Step Succeeded
                with self._lock:
                    step_results[step.id] = result
                    self.state_manager.update_step(
                        run_id,
                        step.id,
                        StepStatus.SUCCEEDED,
                        token_usage={"input_tokens": in_tok, "output_tokens": out_tok, "total_tokens": in_tok + out_tok},
                        retry_count=retries,
                    )

                # Save step checkpoint
                self._save_checkpoint(run_id, step, result)
                return

            except (SecurityViolationError, BudgetExceededError, WorkflowStoppedError) as fatal:
                with self._lock:
                    status = StepStatus.SUCCEEDED if isinstance(fatal, WorkflowStoppedError) else StepStatus.FAILED
                    self.state_manager.update_step(
                        run_id,
                        step.id,
                        status,
                        error_message=str(fatal),
                        retry_count=retries,
                    )
                raise

            except Exception as e:
                retries += 1
                last_error = str(e)
                norm_err = re.sub(r"\d+", "#", last_error.strip().lower())
                err_hash = hashlib.sha256(norm_err.encode("utf-8")).hexdigest()[:12]
                is_plateau = prev_err_hash is not None and err_hash == prev_err_hash
                prev_err_hash = err_hash
                if is_plateau or retries > step.retry_limit:
                    reason = (
                        f"Plateau detected (identical failure repeated) — step '{step.id}' failed after {retries} attempts: {last_error}"
                        if is_plateau
                        else f"Delegation loop for step '{step.id}' failed after {retries} attempts: {last_error}"
                    )
                    with self._lock:
                        self.state_manager.update_step(
                            run_id,
                            step.id,
                            StepStatus.FAILED,
                            error_message=reason,
                            retry_count=retries,
                        )
                    self._record_escalation(run_id, step, reason, retries)
                    raise RuntimeError(reason)

    def _save_checkpoint(self, run_id: str, step: WorkflowStep, result: StructuredResult) -> None:
        """Persists step checkpoint to disk for crash recovery and inspection."""
        workspace_root = getattr(self.state_manager, "root", Path("."))
        checkpoint_dir = Path(workspace_root) / ".orchestra" / "runs" / run_id / "checkpoints"
        try:
            checkpoint_dir.mkdir(parents=True, exist_ok=True)
            chk_file = checkpoint_dir / f"{step.id}.json"
            data = asdict(result)
            chk_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _record_escalation(
        self,
        run_id: str,
        step: WorkflowStep,
        last_error: str,
        attempts: int,
    ) -> None:
        """Records an escalation notice when automated delegation retries are exhausted."""
        workspace_root = getattr(self.state_manager, "root", Path("."))
        escalation_dir = Path(workspace_root) / ".orchestra" / "escalations"
        try:
            escalation_dir.mkdir(parents=True, exist_ok=True)
            notice_file = escalation_dir / f"{run_id}_{step.id}_escalation.md"
            notice_content = f"""# ⚠️ DELEGATION ESCALATION NOTICE

- **Run ID**: `{run_id}`
- **Failed Step**: `{step.id}` ({step.name})
- **Agent Role**: `{step.agent_role}`
- **Attempts Exhausted**: {attempts}
- **Stop Reason**: Delegation loop automated remediation limit reached without passing verification.

## Failure Trace
```text
{last_error}
```

## Recommended Human Diligence Actions
1. Review target files: `{', '.join(step.target_files) if step.target_files else 'None'}`.
2. Check verification command: `{step.verification_command or 'None'}`.
3. If this requires architectural changes or new dependencies, escalate tier to **Complex** or **Architectural** and create an ADR in `DECISIONS.md`.
"""
            notice_file.write_text(notice_content, encoding="utf-8")
        except Exception:
            pass

    def _evaluate_final_acceptance(
        self,
        run_id: str,
        step_results: Dict[str, StructuredResult],
    ) -> None:
        if not self.workflow.acceptance_criteria:
            return

        evidence_combined = "\n".join(
            r.verification_evidence for r in step_results.values() if r.verification_evidence
        )
        passed, failures = self.verifier.evaluate_acceptance(
            criteria=self.workflow.acceptance_criteria,
            verification_evidence=evidence_combined,
            test_exit_code=0,
        )
        if not passed:
            raise RuntimeError(f"Acceptance criteria not met: {failures}")
