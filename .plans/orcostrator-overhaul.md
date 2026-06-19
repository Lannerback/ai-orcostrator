# Orcostrator Overhaul — From Token-Starved Pipeline to Production Coding Assistant

## Context

The orchestrator was born for **local LLMs (Ollama)** under a **minimize-tokens** mandate. Every design choice optimized for small context and short outputs — exactly the choices that cripple output quality with capable models. The Ollama path is gone (`llm/ollama.py` deleted), the refiner now runs on Claude CLI, but the *assumptions* baked into the rest of the system remain. Today only the **prompt refiner** is live; `graphs/plan.py` and `graphs/workflow_gen.py` are deleted and the downstream pipeline is commented out (`graphs/prompt_refine.py:53-59`). Execution still shells to **Codex** (`execution/codex_executor.py`), so the planner (Claude) and executor (Codex) are split, and the `agents/*.yaml` configs are never loaded.

Goal: rebuild the pipeline around **capable models, rich context, and a reviewable-but-high-altitude execution manifest**, then layer specialized refactorer and tester agents with structured per-agent logging.

---

## Part A — Diagnosis (why it's weak in real-world use)

### A1. Legacy of local-LLM + token minimization
- **Default model is `haiku`** (`config.py:31`) for planning/refining — the single largest quality lever, set to the weakest setting.
- Granular `workflow.json` task-splitting exists partly to keep each *local* model call small. With frontier models this optimization **inverts**: you now want fewer, richer calls with full context, not many thin ones.
- Heavy JSON-repair machinery (`workflow/json_clean.py`, refiner repair nudges) is overhead spent fighting a format that was chosen for weak models.

### A2. Flaws of the `workflow.json` micro-task approach vs an instructed plan
Current schema (`workflow/schema.py`) splits work into `agent_task | codex_task | shell_task | file_task | validation_task`. Problems:

1. **Wrong altitude.** `file_task` (mkdir/create_file) and `validation_task` (`file_exists`) encode operations a capable agent performs trivially. Encoding them as discrete graph nodes multiplies failure points and JSON the model must emit correctly.
2. **Shallow validation.** `validation.type == "file_exists"` proves a file *exists*, not that it compiles, is correct, or passes tests — a false safety signal.
3. **Loss of intent.** Decomposing into atomic JSON strips the narrative reasoning. Each `codex_task` gets a thin `prompt` + `paths` with no global context, so agents act **locally** and miss cross-cutting concerns (shared types, error contracts, auth wiring).
4. **No shared memory.** Every `codex exec` is a cold subprocess. Later tasks only see files on disk, not the decisions earlier tasks made. An instructed plan handed to one capable agent keeps continuity.
5. **Brittle and rigid.** A static DAG can't adapt when execution reveals the plan was wrong; a capable agent with an instructed plan replans on the spot.

**What the manifest gets right (worth keeping):** *pre-execution reviewability* — discrete units you inspect and approve before anything runs.

**Resolution (your choice): keep the manifest, raise the altitude.** Each task becomes a meaningful agent unit carrying full instructions + acceptance criteria; mechanical micro-ops are dropped (the agent does its own mkdir/install).

### A3. Structural gaps
- **Broken pipeline**: refine → ⟂ (plan/workflow deleted) → execute. The middle is missing.
- **Provider split**: Claude refines, Codex executes; no shared abstraction, `agents/*.yaml` unused.
- **No traceability**: nothing links requirement → task → validation → log, so you can't tell whether the build did what was asked.
- **No quality gate**: no architectural-conformance or static-analysis step; no real test generation.

---

## Part B — Target Architecture

### B1. Provider abstraction (your choice: multi-provider)
Introduce `llm/provider.py` defining a typed `AgentRunner` Protocol:

```
class AgentRunner(Protocol):
    def run(self, instruction: str, *, system: str | None, context_paths: list[str],
            model: str, read_only: bool) -> AgentResult: ...
```

- Implementations: `ClaudeCliRunner` (wraps existing `ClaudeCliClient`), `CodexRunner` (wraps `CodexExecutor`). Cursor later.
- **Load `agents/*.yaml`** (currently dead config) via an `AgentRegistry` factory → maps `provider` name to runner + validates the requested `model` against the YAML's model list.
- Per-task `provider`/`model` in the manifest resolve through the registry. This finally *uses* the YAML and unifies planner/executor dispatch.

### B2. Per-stage model config (your choice: configurable, default Sonnet)
Extend `config.py` with a `models` block, **default `sonnet`**, `haiku` only allowed for cheap/mechanical stages:

```yaml
models:
  refine:   sonnet
  plan:     opus      # reasoning-heavy
  workflow: sonnet
  execute:  sonnet
  refactor: sonnet
  test:     sonnet
```
Remove `haiku` as the global default. Each graph node reads its stage model from config.

---

## Part C — The Structured Plan Format

Your proposed sections are the right backbone. Final structure for the generated `plan.md` (planner system prompt `system_prompts/planner.md`):

1. **Intro / Objective** — what was requested and what will be built, in plain language for any future reader.
2. **Assumptions & Open Questions** *(ADDED — critical)* — every assumption the planner made explicit; unresolved questions surfaced for review *before* execution.
3. **Constraints** — must-not-do / handle-with-care, sourced from the refined prompt **and** from `CLAUDE.md`/`AGENTS.md`.
4. **Out of Scope** *(ADDED)* — explicit non-goals, distinct from constraints, to stop scope creep.
5. **Technologies** — chosen stack **with pinned versions**; must first detect an existing stack (read `package.json`, `pyproject.toml`, lockfiles) rather than inventing one.
6. **Architecture & Clean-Code Guidelines** — read from `CLAUDE.md`/`AGENTS.md` if present; otherwise emit sensible defaults (layer separation presentation/service/DAO, SRP, no god files, no `any`).
7. **Module & File Map (Scaffolding)** — explicit folder/file tree following standard patterns (auth module, schemas, API/router layer, service layer, DAO/repository, config). Drives the scaffolding task.
8. **Plan / Task Breakdown** — ordered, dependency-aware tasks. **Each task carries: objective · files impacted · requirement IDs it satisfies · acceptance criteria.** This is what compiles into `workflow.json`.
9. **Data Model & Contracts** *(ADDED)* — schemas, API contracts, error model — so agents share one source of truth and don't each invent their own.
10. **Test Strategy → `TEST.md`** — the plan specifies *what* to test; emits a separate `TEST.md` (unit/integration/e2e + requirement→test traceability matrix) consumed by the tester agent.
11. **Risks & Rollback** *(ADDED)* — what could break and how to undo.
12. **Definition of Done / Acceptance Criteria** *(ADDED)* — measurable, per requirement; the contract the refactorer + tester gates check against.

**Missing-from-your-list, now added:** Assumptions/Open Questions, Out of Scope, Data Model & Contracts, Risks & Rollback, Definition of Done, version pinning, and existing-stack detection. These close the **requirement → task → validation → log** traceability loop that the logging and tester stages depend on.

---

## Part D — `workflow.json` Redesign (keep, raise abstraction level)

Trim and enrich `workflow/schema.py`:

- **Drop** `file_task` and `validation_task` as first-class node types (agents do mkdir/install; validation moves to acceptance criteria + the tester/refactorer gates). Keep `shell_task` for genuinely deterministic, non-agentic commands (e.g. `git init`, dependency install you want pinned) — optional.
- **Enrich `agent_task`** to carry intent:

```jsonc
{
  "task_id": "auth_module",
  "agent_name": "builder",
  "provider": "claude",
  "model": "sonnet",
  "objective": "Implement JWT auth module with service + DAO separation",
  "instructions": "<full natural-language instruction, not a thin prompt>",
  "requirement_ids": ["R3", "R4"],          // traceability
  "plan_refs": ["§5 Technologies", "§6 Architecture", "§9 Data Model"], // curated pointers into plan.md
  "context_paths": ["plans/plan.md", "src/auth/", "src/schemas/"],
  "include_full_plan": false,               // escape hatch for cross-cutting tasks
  "acceptance_criteria": [                    // replaces file_exists
    "POST /login returns 200 + JWT for valid creds",
    "Service layer has no direct DB driver imports"
  ],
  "dependencies": ["scaffold"],
  "retry": { "max_attempts": 2 },
  "may_require_clarification": false
}
```

- Keep validation (`parse_workflow_json`, `clean_llm_json`) and the dependency-DAG checks — they remain useful for a reviewable manifest.
- **Net effect:** fewer tasks, each a coherent agent unit with continuity-preserving instructions and *meaningful* acceptance criteria. Still reviewable before you run — but you're inspecting *intent* rather than a list of file operations.

### D1. Layered context model (how agents get plan context)
Decision: agents reach the plan by **reference, not by value**. Single source of truth = `plans/plan.md`. No per-agent sub-plan documents (they duplicate and drift); no whole-plan paste into prompts (token bloat, attention dilution, scope bleed). Three layers, assembled by the executor at dispatch time:

1. **Global context — always injected, small.** The executor extracts the stable sections from `plan.md` — Objective (§1), Constraints (§3), Technologies (§5), Architecture & Clean-Code (§6) — and prepends them to every agent's system/instruction. These are the guardrails every agent must honor; they are cheap and universally relevant.
2. **Task brief — per task.** `objective` + `instructions` + `acceptance_criteria` + `requirement_ids`: the agent's actual job.
3. **Plan reference — on demand.** `plan.md` sits in `context_paths`; `plan_refs` names the sections relevant to this task so the agent reads deeper only when needed. `include_full_plan: true` is a rare escape hatch for genuinely cross-cutting tasks (e.g. a final integration/wiring task).

Implementation notes:
- Add a small assembler in `execution/` (e.g. `context_builder.py`) that, given a `WorkflowTask` + the plan path, produces the layered instruction: global header + task brief + a note pointing at `plan_refs`.
- `plan_refs` and `include_full_plan` are new optional fields on `agent_task` in `workflow/schema.py`; the workflow generator (`graphs/workflow_gen.py` + `system_prompts/workflow_gen.md`) must populate `plan_refs` with the sections each task depends on.
- Because context is curated by pointer, editing `plan.md` propagates to all agents automatically — no stale copies.

---

## Part E — Structured Per-Agent Logging

Append-only **JSONL** per run (`.orcostrator/logs/<run-id>.jsonl`) + a rendered human `RUN.md` summary. One record per agent task. Schema (`logging/agent_log.py`):

**Your requested fields** → `summary` (what it did), `requirement_conflicts`, `unexpected_changes`, `suspected_prior_bug`.

**Add:**
- `task_id`, `agent_name`, `provider`, `model`
- `started_at`, `ended_at`, `duration_s`, `attempt`
- `status`: `success | partial | failed | blocked`
- `requirement_ids` (traceability to plan)
- `files_created`, `files_modified`, `files_deleted`
- `commands_run`
- `acceptance_criteria`: `[{criterion, met: bool}]`
- `assumptions_made`
- `suspected_prior_bug`: `{task_id, description}` (reference the culprit)
- `follow_ups` / `tech_debt_flags`
- `artifact_ref`: pointer to full stdout/diff on disk

**Remove / avoid:** inline full stdout or full diffs in the structured log — store them as artifacts and reference by `artifact_ref`. Keeps logs queryable, not a dumping ground.

---

## Part F — Refactorer Agents (specialized, gate after execution)

Three focused roles (system prompts under `system_prompts/refactorers/`), invoked via the provider abstraction, run as a **quality gate** after execution and feeding the logging system:

1. **architecture-conformance** — reads plan §6 (Architecture) + §5 (Technologies); verifies layer separation (presentation/service/DAO isolated in folders), confirms the *chosen* tech was actually used, flags god files / mixed responsibilities.
2. **design-pattern** — detects `if/else` and `switch` chains, long functions, duplicated branching; proposes factory/strategy/facade refactors. Read-analyze → propose patch (apply behind confirmation).
3. **static-analysis runner** — orchestrates tools, not an LLM judgment: **ruff** (use the existing `ruff-linting` skill), typing/`no-any` (mypy/pyright), security (bandit/semgrep), and **SonarLint via MCP**.
   - ⚠️ *Prereq:* SonarLint MCP requires a configured MCP server ("SonarQube for IDE" MCP). The plan must add a setup step + graceful skip if the MCP server is absent — do not hard-fail the gate on a missing optional tool.

Findings are written to the agent log (`tech_debt_flags`) and block "Done" only when they violate Definition of Done.

---

## Part G — Tester Agent + `TEST.md`

System prompt `system_prompts/tester.md`. Loop:
1. Read `TEST.md`; generate suites split **unit / integration / e2e** following the test pyramid.
2. **Run** them.
3. Measure coverage; find untested scenarios (uncovered branches, requirements with no mapped test).
4. Add cases for gaps; **update `TEST.md`** and its requirement→test traceability matrix.
5. Re-run until green or surface blocking failures to the log.

Must be **idempotent / re-runnable**. Coverage gap analysis needs a coverage tool wired per stack (pytest-cov / c8). Uncovered requirement IDs flow back into the log.

---

## Phased Roadmap (core first)

### Phase 0 — Foundations
- `config.py`: add per-stage `models` block, default `sonnet`; drop global `haiku` default.
- `llm/provider.py`: `AgentRunner` Protocol + `AgentResult`. Wrap `ClaudeCliClient` and `CodexExecutor` as runners.
- `llm/registry.py`: load `.orcostrator/agents/*.yaml`, validate provider+model, factory for runners.
- Tests: registry loads YAML, rejects unknown model; fake runner.

### Phase 1 — Re-enable & harden the pipeline (core value)
- `system_prompts/planner.md`: new structured-plan prompt (Part C); reads `CLAUDE.md`/`AGENTS.md` + existing manifests.
- `graphs/plan.py` (reintroduced): Claude provider, structured plan, emits `plan.md` **and** `TEST.md`. Keep `planning/plan_quality.py` oversplitting heuristics where still relevant; retire `file_exists`-centric assumptions.
- `system_prompts/workflow_gen.md` + `graphs/workflow_gen.py`: emit **raised-altitude** manifest (Part D).
- `workflow/schema.py`: enrich `agent_task` (objective, instructions, requirement_ids, acceptance_criteria); drop `file_task`/`validation_task` node types.
- `execution/`: dispatch via `AgentRunner` registry instead of hard-coded Codex; carry full instructions + acceptance criteria.
- Wire `graphs/prompt_refine.py` downstream (replace commented stub) or add `graphs/pipeline.py`. CLI: `plan`, `generate-workflow`, and end-to-end `build`.
- Tests on `tests/test-project/`: refined prompt → structured plan with all sections + `TEST.md` → valid manifest → dry-run execution.

### Phase 2 — Logging + Refactorer gate
- `logging/agent_log.py`: JSONL schema (Part E) + `RUN.md` renderer; hook into execution per task.
- `system_prompts/refactorers/*`, refactorer dispatch, static-analysis runner (ruff + typing + security + SonarLint MCP with graceful skip). CLI `refactor` / post-execute gate.

### Phase 3 — Tester agent
- `system_prompts/tester.md`, `TEST.md` consumer, suite generation + run + coverage-gap loop + `TEST.md` update. CLI `test`.

---

## Critical Files

| Concern | Path |
|---|---|
| Per-stage models | `src/orcostrator/config.py` |
| Provider abstraction (new) | `src/orcostrator/llm/provider.py`, `src/orcostrator/llm/registry.py` |
| Existing runners to wrap | `src/orcostrator/llm/claude_cli.py`, `src/orcostrator/execution/codex_executor.py` |
| Agent configs (finally used) | `.orcostrator/agents/{codex,cursor}.yaml` |
| Plan graph (reintroduce) | `src/orcostrator/graphs/plan.py` |
| Workflow graph (reintroduce) | `src/orcostrator/graphs/workflow_gen.py` |
| Pipeline wiring | `src/orcostrator/graphs/prompt_refine.py:53-59` |
| Manifest schema (enrich) | `src/orcostrator/workflow/schema.py` |
| Planner prompt (new) | `src/orcostrator/system_prompts/planner.md` |
| Logging (new) | `src/orcostrator/logging/agent_log.py` |
| Refactorer/tester prompts (new) | `src/orcostrator/system_prompts/{refactorers,tester}.md` |

---

## Verification

- **Unit**: extend the `FakeClaudeClient` pattern (`tests/test_prompt_refine.py`) to a `FakeRunner`; assert plan contains all 12 sections + `TEST.md` emitted; assert manifest validates and references only earlier `task_id`s; assert registry rejects unknown provider/model.
- **Pipeline (integration)**: run refine→plan→workflow end-to-end on `tests/test-project/requirements.md`; verify traceability (every requirement ID appears in ≥1 task and ≥1 `TEST.md` row).
- **Execution (dry-run)**: a `--dry-run` that prints resolved per-task runner/model/instructions without invoking providers.
- **Logging**: after a real run, assert one JSONL record per task with required fields populated; `RUN.md` renders.
- **Gates**: ruff via the `ruff-linting` skill must pass; refactorer flags surface in the log; tester run produces green suites or logged blocking failures.
- **Quality gate (per global rules)**: lint + full test suite green before any phase is marked done; every new feature ships with tests.

## Tech-Debt / Notes (notify, not yet touched)
- `.orcostrator/config.yaml` test fixture still carries stale `ollama_base_url`/`ollama_model` — remove.
- `codex_task` vs `agent_task` duplication in the schema's type literal — collapse to one `agent_task` once provider abstraction lands.
- `planning/plan_postprocess.py` regex task-parsing is brittle against the new richer plan format — revisit when reintroducing `plan.py`.
- SonarLint MCP is an external dependency requiring a server; the static-analysis gate must degrade gracefully if absent.
