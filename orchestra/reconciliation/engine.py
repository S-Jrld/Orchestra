"""Deterministic output reconciliation and contract validation engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Union

from orchestra.models import StructuredResult, TaskContract
from orchestra.validator import SchemaValidator


class ReconciliationConflictError(Exception):
    pass


@dataclass
class ResultValidation:
    valid: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class MergedResult:
    status: str
    changed_files: List[str]
    verification_evidence: str
    total_token_usage: Dict[str, int]
    step_summaries: List[Dict[str, Any]] = field(default_factory=list)


class ReconciliationEngine:
    """Validates step results against task contracts and deterministically reconciles parallel outputs."""

    def __init__(self, workspace_root: Union[str, Path]):
        self.workspace_root = Path(workspace_root).resolve()

    def validate_result(self, contract: TaskContract, result: StructuredResult) -> ResultValidation:
        errors: List[str] = []
        warnings: List[str] = []

        # 1. Identity match
        if result.task_id != contract.task_id:
            errors.append(f"Task ID mismatch: result task_id '{result.task_id}' != contract task_id '{contract.task_id}'")

        # 2. Scope & Target File Ownership Verification
        allowed_paths = contract.scope.get("allowed_paths", [])
        norm_allowed = [str(Path(p)) for p in allowed_paths]

        for changed_file in result.changed_files:
            norm_changed = str(Path(changed_file))
            # Verify if changed file is allowed
            is_allowed = False
            for allowed in norm_allowed:
                if norm_changed == allowed or norm_changed.startswith(allowed.rstrip("/") + "/"):
                    is_allowed = True
                    break

            if not is_allowed and allowed_paths != ["."]:
                errors.append(
                    f"Unauthorized file modification: '{changed_file}' is outside allowed paths {allowed_paths}"
                )

            # Check if file exists on disk
            full_path = self.workspace_root / changed_file
            if not full_path.exists():
                warnings.append(f"Declared changed file does not exist on disk: '{changed_file}'")

        # 3. Verification evidence presence
        if result.status == "succeeded" and (not result.verification_evidence or len(result.verification_evidence.strip()) < 5):
            errors.append("Succeeded status requires non-empty verification evidence")

        return ResultValidation(valid=len(errors) == 0, errors=errors, warnings=warnings)

    def _is_dependent(self, step_a: str, step_b: str, deps_map: Optional[Dict[str, List[str]]]) -> bool:
        if not deps_map:
            return False
        visited: Set[str] = set()
        stack = list(deps_map.get(step_a, []))
        while stack:
            cur = stack.pop()
            if cur == step_b:
                return True
            if cur not in visited:
                visited.add(cur)
                stack.extend(deps_map.get(cur, []))
        return False

    def merge_results(
        self,
        results: List[StructuredResult],
        step_dependencies: Optional[Dict[str, List[str]]] = None,
    ) -> MergedResult:
        if not results:
            return MergedResult(
                status="succeeded",
                changed_files=[],
                verification_evidence="",
                total_token_usage={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
            )

        changed_files_set: Set[str] = set()
        file_to_step: Dict[str, str] = {}
        total_input = 0
        total_output = 0
        total_cached = 0
        evidence_parts: List[str] = []
        step_summaries: List[Dict[str, Any]] = []

        overall_status = "succeeded"

        # Deterministically order results topologically if step dependencies are provided
        sorted_results = list(results)
        if step_dependencies:
            try:
                import graphlib
                present_ids = {r.step_id for r in results}
                dag = {
                    s: set(deps) & present_ids
                    for s, deps in step_dependencies.items()
                    if s in present_ids
                }
                sorter = graphlib.TopologicalSorter(dag)
                order = {s_id: idx for idx, s_id in enumerate(sorter.static_order())}
                sorted_results.sort(key=lambda r: order.get(r.step_id, 9999))
            except Exception:
                pass

        for res in sorted_results:
            if res.status == "failed":
                overall_status = "failed"
            elif res.status == "escalate" and overall_status != "failed":
                overall_status = "escalate"

            # Conflict detection on shared target files
            for f in res.changed_files:
                norm_f = str(Path(f))
                if norm_f in file_to_step and file_to_step[norm_f] != res.step_id:
                    prev_step = file_to_step[norm_f]
                    # If steps are dependent in either order, it's a valid sequential pipeline update
                    is_ordered = (
                        self._is_dependent(res.step_id, prev_step, step_dependencies)
                        or self._is_dependent(prev_step, res.step_id, step_dependencies)
                    )
                    if not is_ordered:
                        raise ReconciliationConflictError(
                            f"Uncoordinated write collision on file '{f}' between step '{prev_step}' and '{res.step_id}'"
                        )
                file_to_step[norm_f] = res.step_id
                changed_files_set.add(norm_f)

            # Accumulate token metrics
            t_usage = res.token_usage or {}
            in_tok = t_usage.get("input_tokens", 0)
            out_tok = t_usage.get("output_tokens", 0)
            cached_tok = t_usage.get("cached_tokens", 0)

            total_input += in_tok
            total_output += out_tok
            total_cached += cached_tok

            evidence_parts.append(
                f"### Step `{res.step_id}` ({res.agent_role}): {res.summary}\n{res.verification_evidence}"
            )
            step_summaries.append({
                "step_id": res.step_id,
                "agent_role": res.agent_role,
                "status": res.status,
                "changed_files": res.changed_files,
            })

        return MergedResult(
            status=overall_status,
            changed_files=sorted(list(changed_files_set)),
            verification_evidence="\n\n".join(evidence_parts),
            total_token_usage={
                "input_tokens": total_input,
                "output_tokens": total_output,
                "cached_tokens": total_cached,
                "total_tokens": total_input + total_output,
            },
            step_summaries=step_summaries,
        )
