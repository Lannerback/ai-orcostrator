# OrcoStrator Commands

OrcoStrator is a CLI orchestrator that drives an AI development pipeline: refine a request, plan it, generate a reviewable workflow, then execute it. Run all commands from your project root (where `requirements.md` and `.orcostrator/config.yaml` live, if you have them).

---

## Pipeline Overview

The standard workflow is:

```
refine → plan → workflow → execute-workflow
```

Or use `build` to run the first three in one shot, then review before executing.

---

## Commands

### `orcostrator refine "<request>"`

**What it does:** Takes a raw, informal change request and rewrites it into a precise, reviewed prompt via interactive clarification.

**Syntax:**
```bash
orcostrator refine "<your raw request>"
```

**Options:**
- `--verbose` / `-v` — Show orchestrator progress logs (INFO level).

**Output:**
- Writes a refined prompt to `.prompts/<UTC-timestamp>.md` (e.g., `.prompts/20260618T143022Z.md`).
- Prints the refined prompt to the console.
- The refined prompt is the input for the next stage.

**Example:**
```bash
orcostrator refine "add user authentication with JWT to the notes API"
```

**What happens inside:**
1. Sends your raw request to Claude (Sonnet by default, configurable via `config.yaml`).
2. Claude reads `CLAUDE.md` / `AGENTS.md` if they exist and grounds the request in your actual codebase (via Read/Grep/Glob).
3. Asks clarifying questions if the request is ambiguous, risky, or mismatched with the code.
4. You answer interactively (up to 5 rounds of clarification).
5. Outputs a final, verified prompt.

**When to use:**
- First stage of any new feature or bug fix. Always start here for reproducible, intent-verified work.

**Alias:** `orcostrator prompt "<request>"` (legacy name, still works).

---

### `orcostrator plan [--prompt PROMPT_FILE]`

**What it does:** Generates a structured, 11-section implementation plan and a TEST.md strategy document from a refined prompt.

**Syntax:**
```bash
orcostrator plan [--prompt <path/to/prompt.md>]
```

**Options:**
- `--prompt` / `-p <path>` — Use a specific refined prompt file (default: latest `.prompts/*.md`).
- `--verbose` / `-v` — Show progress logs.

**Output:**
- `plans/plan.md` — The implementation plan with sections:
  1. Objective
  2. Assumptions & Open Questions
  3. Constraints
  4. Out of Scope
  5. Technologies (with pinned versions, detected from existing manifests)
  6. Architecture & Clean-Code Guidelines (from `CLAUDE.md` / `AGENTS.md`)
  7. Module & File Map (scaffolding structure)
  8. Plan (ordered tasks: T1, T2, …)
  9. Data Model & Contracts
  10. Risks & Rollback
  11. Definition of Done
- `plans/TEST.md` — Test strategy split into unit / integration / e2e, plus requirement→test traceability matrix.

**Example:**
```bash
orcostrator plan
```

Or with a specific prompt:
```bash
orcostrator plan --prompt .prompts/20260618T143022Z.md
```

**What happens inside:**
1. Reads your refined prompt (or auto-finds the latest).
2. Loads `CLAUDE.md` and `AGENTS.md` if they exist (for architectural rules).
3. Calls Claude Opus (reasoning-heavy; configurable via `models.plan` in config).
4. Claude generates all 11 sections + TEST.md.
5. Writes both files to `plans/`.

**When to use:**
- After `refine`, before `workflow`. Review the plan on disk to ensure it matches your intent, aligns with architecture, and covers all requirements before the workflow is generated.

**Key output to review:**
- Section 8 (Plan): does it split work the way you expect?
- Section 5 (Technologies): are versions and stack choices correct?
- TEST.md: do the unit/integration/e2e splits make sense?

---

### `orcostrator workflow [--plan PLAN_FILE]`

**What it does:** Compiles the structured plan into a reviewable `workflow.json` — a JSON array of agent tasks with full instructions, curated plan context, and acceptance criteria.

**Syntax:**
```bash
orcostrator workflow [--plan <path/to/plan.md>]
```

**Options:**
- `--plan <path>` — Use a specific plan file (default: `plans/plan.md`).
- `--verbose` / `-v` — Show progress logs.

**Output:**
- `plans/workflow.json` — A JSON array of tasks. Each task carries:
  - Objective and full instructions (not a thin prompt).
  - Curated `plan_refs` pointers (e.g., "§5 Technologies", "§6 Architecture").
  - `requirement_ids` for traceability.
  - `acceptance_criteria` (what "done" means).
  - `context.paths` including `plans/plan.md` so the agent can read the plan on demand.
  - Provider/model (e.g., "codex" / "gpt-5.4") chosen from your `.orcostrator/agents/*.yaml` config.

**Example:**
```bash
orcostrator workflow
```

Or with a specific plan:
```bash
orcostrator workflow --plan plans/my-custom-plan.md
```

**What happens inside:**
1. Reads the plan.
2. Loads your agent registry from `.orcostrator/agents/*.yaml` (codex.yaml, cursor.yaml, etc.).
3. Calls Claude Sonnet (configurable via `models.workflow`).
4. Claude generates a JSON array of agent tasks (raised-altitude: objective + instructions + criteria, not file/shell micro-ops).
5. Validates that all `provider`/`model` pairs are configured in your agent registry.
6. Writes the workflow to `plans/workflow.json`.

**When to use:**
- After `plan`, before `execute-workflow`. Open `plans/workflow.json` in an editor and review:
  - Does each task make sense as a coherent unit of work?
  - Are the `requirement_ids` accurate?
  - Do the `acceptance_criteria` capture what "done" means?
  - Can you trace each requirement → task(s) → acceptance criteria?

**Important:**
- If a task targets a provider/model not in your `.orcostrator/agents/*.yaml`, the workflow generator rejects it. Update your agent configs or the plan as needed.

---

### `orcostrator build "<request>"`

**What it does:** Runs the full generation pipeline in one shot: `refine` → `plan` → `workflow`. Stops before execution so you can review everything.

**Syntax:**
```bash
orcostrator build "<your raw request>"
```

**Options:**
- `--verbose` / `-v` — Show progress logs.

**Output:**
- `.prompts/<timestamp>.md` — Refined prompt.
- `plans/plan.md` — Structured plan.
- `plans/TEST.md` — Test strategy.
- `plans/workflow.json` — Reviewable workflow.

**Example:**
```bash
orcostrator build "add JWT auth to the notes API with email + password login, no OAuth"
```

**What happens inside:**
1. Runs `refine`: interactive clarification, writes `.prompts/<ts>.md`.
2. Runs `plan` on that refined prompt, writes `plans/plan.md` + `plans/TEST.md`.
3. Runs `workflow` on that plan, writes `plans/workflow.json`.
4. Prints a message: "Pipeline complete. Review plans/ then run `orcostrator execute-workflow`."

**When to use:**
- When you have a clear request and want to generate everything in one go.
- **Always review the outputs before the next step.** Open `plans/plan.md`, `plans/TEST.md`, and `plans/workflow.json` in an editor and verify they match your intent.

---

### `orcostrator execute-workflow [--workflow WORKFLOW_FILE] [--repo REPO_ROOT] [--task-id TASK_ID]`

**What it does:** Executes the reviewed `workflow.json` sequentially, dispatching each task to Codex (or another configured agent) and tracking success/failure.

**Syntax:**
```bash
orcostrator execute-workflow [options]
```

**Options:**
- `--workflow` / `-w <path>` — Path to workflow.json (default: `plans/workflow.json`).
- `--repo` / `-r <path>` — Repository root passed to Codex as workspace (default: current directory).
- `--task-id` / `-t <id>` — Execute only this task (e.g., `-t auth_module`), ignoring dependencies. Useful for re-running a single task.
- `--codex-arg <token>` — Extra argv tokens for `codex exec` (repeat for multiple). If any are set, they replace the default `--full-auto`. Example: `--codex-arg --streaming --codex-arg --edit-mode`.
- `--verbose` / `-v` — Show progress logs.

**Output:**
- For each task:
  - Task execution log (STDOUT/STDERR).
  - Validation output (file existence checks, etc.).
  - Retry info if a task fails and is retried.
- Summary: "Workflow finished. Completed tasks: [task_id_1, task_id_2, ...]"
- Error reports (`.orcostrator/errors/`) if a task permanently fails.

**Example:**
```bash
# Execute the full workflow
orcostrator execute-workflow

# Execute only the "auth_module" task
orcostrator execute-workflow --task-id auth_module

# Execute in a different workspace
orcostrator execute-workflow --repo /path/to/repo

# Pass extra Codex flags
orcostrator execute-workflow --codex-arg --streaming
```

**What happens inside:**
1. Loads `plans/workflow.json`.
2. Topologically sorts tasks (respects dependencies).
3. For each task:
   - Loads the plan from disk (for context).
   - Assembles a layered instruction: global guardrails (objective, constraints, architecture) + task brief + plan section pointers.
   - Dispatches to Codex via `codex exec -C <repo> [--full-auto|other flags] <instruction>`.
   - Tracks STDOUT, STDERR, and exit code.
   - Validates outputs (file existence by default).
   - Retries on failure (up to `retry.max_attempts`).
4. Prints a summary of what succeeded and what failed.

**When to use:**
- After reviewing and approving `plans/workflow.json`.
- You can re-run `execute-workflow --task-id X` if a task fails and you've fixed something locally.

**Important:**
- The executor loads `plans/plan.md` at runtime and passes relevant sections to each agent, so agents always have access to the full plan context without it being pasted into every task instruction.

---

## Configuration (`config.yaml`)

Create `.orcostrator/config.yaml` in your project root to customize behavior:

```yaml
# Claude models per stage (default: Sonnet everywhere, Opus for planning)
models:
  refine: sonnet      # used by `refine`
  plan: opus          # used by `plan` (reasoning-heavy)
  workflow: sonnet    # used by `workflow`
  execute: sonnet     # (not yet used; reserved for future Claude-based execution)
  refactor: sonnet    # (reserved for refactorer agents, Phase 2)
  test: sonnet        # (reserved for tester agent, Phase 3)

# Planning behavior
planning:
  granularity: balanced   # small | balanced | large
  target_task_count: 6    # aim for this many tasks
  max_task_count: 12      # do not exceed this
  refine:
    enabled: true
    mode: auto            # auto | always | never
    max_attempts: 2

# Workflow execution
workflow:
  allowed_task_types:
    - agent_task
    - shell_task
    - file_task
    - validation_task
  max_attempts: 3
  default_provider: codex             # fallback for workflow gen
  default_agent_model: gpt-5.4        # fallback for workflow gen

# Path defaults
requirements_path: requirements.md
plans_dir: plans
prompts_dir: .prompts
```

---

## Agent Registry (`.orcostrator/agents/`)

Create YAML files in `.orcostrator/agents/` to define execution agents. The workflow generator will only emit tasks targeting providers/models you've configured.

**Example: `codex.yaml`**
```yaml
provider_name: codex
command: ["codex", "exec", "--auto-edit"]
models:
  gpt-5.4: "Latest frontier agentic coding model."
  gpt-5.2-codex: "Frontier agentic coding model."
  # ... more models
```

**Example: `cursor.yaml`**
```yaml
provider_name: cursor
command: ["cursor-agent", "-p"]
models:
  auto: "Autocomposer-2-fast"
  composer-2: "Composer 2"
  # ... more models
```

The generator will use `default_provider` and `default_agent_model` from config if not otherwise specified, and will reject any workflow targeting an unknown provider/model.

---

## Typical Workflow

```bash
# 1. Refine the request
orcostrator refine "add user authentication to the notes API"

# 2. Review the refined prompt (printed above, also in .prompts/)
# Verify it matches your intent.

# 3. Generate the plan
orcostrator plan

# 4. Review plans/plan.md and plans/TEST.md
# Open in your editor and verify:
#   - The 11 sections are present
#   - Technologies match your stack
#   - Architecture rules from CLAUDE.md are honored
#   - TEST.md covers all requirements

# 5. Generate the workflow
orcostrator workflow

# 6. Review plans/workflow.json
# Verify each task:
#   - Objective is clear
#   - Instructions are complete
#   - Acceptance criteria are measurable
#   - plan_refs point to relevant sections

# 7. Execute
orcostrator execute-workflow

# 8. If a task fails, fix it locally and re-run just that task:
orcostrator execute-workflow --task-id auth_module
```

Or in one shot:
```bash
orcostrator build "your request" && echo "Review plans/ then run: orcostrator execute-workflow"
```

---

## Tips

- **Always run from your project root.** The CLI looks for `.orcostrator/config.yaml`, `CLAUDE.md`, `AGENTS.md`, `requirements.md` relative to the current directory.
- **Keep CLAUDE.md up to date.** It's read by the planner and refiner, so your architecture rules are automatically honored.
- **Review everything before executing.** The `build` and `workflow` commands stop before execution specifically so you can catch issues.
- **Use `--task-id` to iterate.** If one task fails, fix the code locally and re-run just that task with `--task-id`.
- **Check `.orcostrator/agents/` for your available providers.** The workflow generator will only emit tasks targeting providers you've configured.
- **Logs are in `INFO` level by default; use `--verbose` for more detail.**

---

## Next Phases (Not Yet Implemented)

- **Phase 2:** `orcostrator refactor` (architectural conformance, design-pattern detection, static analysis).
- **Phase 3:** `orcostrator test` (test-suite generation from TEST.md, coverage gap analysis).
