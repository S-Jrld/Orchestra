# PROTOCOL: SUBAGENT DISPATCH & DELEGATION

> High-density, bounded delegation between orchestrator and specialist subagents (`invoke_subagent`, `run_workflow`, `swarm`).

## 1. Specialist Roles & Token Discipline

Send only an isolated Execution Brief (`< 800` tokens), exact file paths, and a verifiable stop condition—never full parent chat history.

| Specialist | Role | Permissions | Expected Output |
|---|---|---|---|
| **Researcher** | Maps call graphs, reads codebase | Read-Only | Concise summary of target symbols, paths, constraints |
| **Advisor** | Designs architecture, contracts | Text-Only | Typed interface spec, schema, edge-case list |
| **Tester** | Writes and runs automated tests | Test Files Only | Failing test (RED) then green run log |
| **Worker** | Implements minimal solution | Target Source Only | Unified diff passing tests |
| **Reviewer** | Audits diff for bugs, secrets, scope | Read-Only | PASS / FAIL verdict with exact `file:line` findings |

## 2. Execution Brief & Fresh-Subagent Rules

Every delegation brief (`invoke_subagent` / `run_workflow` / `swarm`) MUST include all fields; missing fields block dispatch:

```markdown
### TASK EXECUTION BRIEF
- **Objective**: [1 sentence, single goal]
- **Target Files**: [Exact paths to inspect or modify]
- **Contract / Interface**: [Signature, schema, or expected behavior]
- **Verification Command**: [Exact command to prove correctness]
- **Constraints**: [Standing rules verbatim + forbidden paths/scope]
- **Stop Condition**: [When to halt and return]
```

- **Fresh Subagents by Default**: Route fix rounds, retries, and next queue items to a fresh subagent with consolidated context (original brief + deltas + prior branch/output). Resume an existing subagent only when live uncommitted state or browser/process state is costly to move.
- **Verbatim Standing Constraints**: Paste non-negotiable constraints verbatim into every spawn or resume; slash-command/session rules do not propagate automatically.

## 3. Pilot-First Fan-Out & Synthesis

1. **Pilot Gate (`N >= 3`)**: Before spawning a parallel fan-out, run `1` pilot unit end-to-end (`Dispatch -> Exec -> Verify`) to falsify the brief and verification command first.
2. **Rolling Window**: Prefer bounded rolling windows over blocking all-wait batches; probe status read-only instead of resuming idle agents to check liveness.
3. **Orchestrator Authority & Reviewer Veto**: Orchestrator verifies outputs against the brief; any `Reviewer` security or scope veto requires remediation before delivery.

## 4. Closed-Loop Verification & Failure-Mode Retries

```mermaid
flowchart LR
    D["1. Dispatch<br/>(Brief)"] --> E["2. Leaf Exec<br/>(No Child Spawning)"]
    E --> V{"3. Verifier<br/>(Cmd / Test)"}
    V -->|"Pass"| S["4a. Deliver"]
    V -->|"Fail"| R["4b. Mode-Matched Retry"]
    R --> E
    V -->|"Exhausted"| H["4c. Escalate"]
```

- **Leaf Guard**: Leaf subagents cannot spawn child subagents (zero infinite delegation loops).
- **Deterministic Gate**: `WorkflowVerifier` / verification command runs on disk; self-certification is invalid.
- **Failure-Mode Retry Matrix**:
  - `Context / OOM cap` -> respawn fresh subagent with smaller scope.
  - `Network / transient` -> retry as-is.
  - `Tool / model error` -> switch model (if permitted) or report block cleanly.
  - `Unknown failure` -> max `1` retry with `last_failure_reason` injected, then write escalation/checkpoint and stop.
