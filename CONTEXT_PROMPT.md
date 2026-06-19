# Context Prompt for ChatGPT / Claude

Use this prompt to give ChatGPT or Claude context about the orcostrator project:

---

## Context for AI Assistants

I'm working on **orcostrator**, a Python CLI orchestrator that drives an AI-assisted development pipeline. It refines requirements, generates structured implementation plans, compiles reviewable workflows, and executes them via capable AI agents (Codex, Claude, Cursor).

### Problem Statement

The original orcostrator was built for **local LLMs (Ollama)** with a "minimize tokens" mandate. This led to:
- Weak output quality (default Haiku model, truncation overhead, thin prompts).
- Brittle task decomposition (`workflow.json` with `file_task`/`validation_task` micro-ops: mkdir, touch, file_exists checks).
- Loss of agent context (cold subprocess dispatch, no continuity between tasks).
- No traceability (requirements → tasks → validation → logs not linked).

### Solution & Architecture

**The pipeline (5 commands):**
1. `refine` — Raw request → reviewed prompt (interactive clarification via Claude).
2. `plan` — Refined prompt → 11-section plan.md + TEST.md strategy (Opus, reasoning-heavy).
3. `workflow` — Plan.md → reviewable plans/workflow.json (raised-abstraction agent tasks, not file micro-ops).
4. `execute-workflow` — Run workflow via Codex/Claude/Cursor with task retry & validation.
5. `build` — Refine→plan→workflow in one shot (stops for review).

**Key design decisions:**

1. **Per-stage models** (default: Sonnet, Opus for planning): killed the Haiku default; configurable in `config.yaml`.

2. **Structured 11-section plan format:**
   - 1. Objective, 2. Assumptions, 3. Constraints, 4. Out of Scope
   - 5. Technologies (pinned versions, detected from existing manifests)
   - 6. Architecture & Clean-Code Guidelines (read from `CLAUDE.md`/`AGENTS.md`)
   - 7. Module & File Map (scaffolding structure)
   - 8. Plan (ordered tasks T1, T2, … with requirement IDs)
   - 9. Data Model & Contracts, 10. Risks & Rollback, 11. Definition of Done
   - Plus: auto-generated `TEST.md` with unit/integration/e2e split + requirement→test traceability.

3. **Raised-altitude workflow.json:**
   - Each task carries full `objective` + `instructions` (not a thin prompt) + `acceptance_criteria`.
   - Curated `plan_refs` pointers (e.g., "§5 Technologies", "§6 Architecture") instead of pasting the whole plan.
   - `requirement_ids` for end-to-end traceability.
   - `include_full_plan: true` escape hatch for cross-cutting tasks.
   - Fewer, richer agent units (not mkdir/touch micro-ops).

4. **Layered context assembly (runtime):**
   - Every agent gets a **global header** (objective, constraints, architecture — the guardrails).
   - Plus a **task brief** (instructions + acceptance criteria).
   - Plus **plan_refs pointers** (the agent reads `plans/plan.md` on demand, using the section names as bookmarks).
   - No whole-plan pasting → avoids token bloat, attention dilution, scope bleed.

5. **Agent registry** (`.orcostrator/agents/*.yaml`):
   - Formally load provider/model definitions (codex, cursor, claude, etc.).
   - The workflow generator **validates** against the registry: only emit tasks targeting providers/models you've actually configured.
   - Multi-provider abstraction ready for Phase 2 (Claude-based execution, not just Codex).

6. **One-shot LLM interface** (`TextLLM` protocol):
   - Planner and workflow generator use a narrower contract (`generate(system, user) → str`).
   - Refiner uses the conversational `ClaudeCliClient` (multi-turn clarification).
   - Decouples generation graphs from any concrete provider.

### Implementation Status

**Phase 0 + Phase 1 (DONE):**
- ✅ Per-stage model config, killed Haiku default.
- ✅ Provider foundation (TextLLM, AgentRegistry).
- ✅ Structured planner (11 sections + TEST.md).
- ✅ Raised-altitude workflow gen (rich agent_task, registry validation).
- ✅ Enriched schema (objective, instructions, plan_refs, acceptance_criteria).
- ✅ Layered context assembly (global header + task brief + pointers).
- ✅ All 5 CLI commands working.
- ✅ 55 tests passing, lint-clean.

**Phase 2 (NOT STARTED):**
- Three specialised refactorer agents (architecture-conformance, design-pattern, static-analysis runner).
- Structured per-agent JSONL logging + RUN.md renderer.
- SonarLint MCP integration (graceful skip if absent).

**Phase 3 (NOT STARTED):**
- Tester agent: reads TEST.md, generates unit/integration/e2e suites, runs them, fills coverage gaps, re-runs.

### Key Files

- `src/orcostrator/cli.py` — Command surface (refine, plan, workflow, build, execute-workflow).
- `src/orcostrator/config.py` — Per-stage model config, StageModels.
- `src/orcostrator/llm/provider.py` — TextLLM protocol + ClaudeTextLLM adapter.
- `src/orcostrator/llm/registry.py` — AgentRegistry (loads & validates `.orcostrator/agents/*.yaml`).
- `src/orcostrator/graphs/plan.py` — Plan generation graph (11 sections + TEST.md).
- `src/orcostrator/graphs/workflow_gen.py` — Workflow generation (rich tasks, registry validation).
- `src/orcostrator/execution/context_builder.py` — Layered context assembly (global header + brief + pointers).
- `src/orcostrator/workflow/schema.py` — Enriched WorkflowTask (objective, instructions, plan_refs, acceptance_criteria).
- `COMMANDS.md` — Full CLI documentation with examples and typical workflow.
- `CONTEXT_PROMPT.md` — This file.

### What Makes It Different

1. **Quality over micro-ops:** Rich agent instructions + acceptance criteria instead of file/shell task splitting.
2. **Context without bloat:** Layered assembly (global guardrails + task brief + pointers) instead of pasting the whole plan.
3. **Traceability:** Requirement IDs flow through plan → task → acceptance criteria → logs.
4. **Agent-aware architecture:** Reads CLAUDE.md/AGENTS.md; respects your clean-code rules in the plan.
5. **Reviewable at every step:** Refine → plan → workflow, each stopped for human review before the next.
6. **Multi-provider ready:** Registry validates provider/model; Phase 2 will dispatch to Claude/Codex/Cursor at runtime.

### How to Use It

```bash
# 1. Refine: raw request → reviewed prompt
orcostrator refine "add JWT auth to the notes API"

# 2. Plan: refined prompt → plan.md + TEST.md
orcostrator plan

# 3. Review plans/plan.md, plans/TEST.md

# 4. Workflow: plan.md → workflow.json
orcostrator workflow

# 5. Review plans/workflow.json

# 6. Execute
orcostrator execute-workflow
```

Or:
```bash
# One shot (refine + plan + workflow, then review):
orcostrator build "your request"
```

### Configuration

`.orcostrator/config.yaml`:
```yaml
models:
  refine: sonnet
  plan: opus        # reasoning-heavy
  workflow: sonnet
  # ...

planning:
  granularity: balanced
  target_task_count: 6
  max_task_count: 12

workflow:
  default_provider: codex
  default_agent_model: gpt-5.4
  max_attempts: 3
```

`.orcostrator/agents/codex.yaml` (or cursor.yaml, etc.):
```yaml
provider_name: codex
command: ["codex", "exec", "--auto-edit"]
models:
  gpt-5.4: "Latest frontier model"
  # ...
```

### Questions I Can Help With

- Expanding the planner prompt to cover more sections or emit different plan formats.
- Adding new graph stages (e.g., a "validate" stage that checks the plan against a rubric).
- Integrating additional LLM providers (Claude API vs CLI, OpenAI, Anthropic SDK).
- Building the Phase 2 refactorer agents (architecture check, design-pattern detection, static-analysis runner).
- Building the Phase 3 tester agent (test generation, coverage analysis, TEST.md updates).
- Extending the logging system (per-agent structured logs, artifact storage, summary reports).
- Improving the context_builder to handle edge cases (very large plans, multi-file context, etc.).
- Adding execution hooks (post-task validation, custom metrics, etc.).

---

**TL;DR:** orcostrator is a strong, opinionated AI development pipeline: it refines your requests, plans them with full reasoning (Opus), generates reviewable high-altitude workflows, and executes them with agents. Each stage is human-reviewable. Built for capable models, not local LLMs. Ready for multi-agent execution and specialized quality gates (Phases 2–3).
