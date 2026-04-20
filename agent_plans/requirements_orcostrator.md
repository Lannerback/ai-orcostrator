# OrcoStrator — requirements.md

## 1. Purpose

Build **OrcoStrator**, a reusable **CLI-based Python orchestrator** for AI-assisted software development workflows.

OrcoStrator must help a user take a project-level `requirements.md`, transform it into an execution plan, wait for explicit human approval, and then execute the approved work through AI subagents.

The orchestrator must be designed for **daily use across different projects**, not as a one-off script.

The orchestrator is the **boss**. AI agents are only workers.

OrcoStrator has to use ollama qwen install locally.
---

## 2. High-level behavior

OrcoStrator must support this workflow:

1. The user runs OrcoStrator from the CLI in a project folder.
2. OrcoStrator reads the local `requirements.md`.
3. OrcoStrator uses a **local LLM through Ollama** to:
   - analyze the requirements
   - identify the project goal
   - decompose the work into implementation tasks
   - assign tasks to subagents
   - decide task dependencies
   - decide which tasks are sequential and which could theoretically be parallel
4. OrcoStrator writes the generated plan locally.
5. The user reviews the plan manually.
6. The user explicitly approves the plan.
7. Only after approval, OrcoStrator generates an execution workflow specification.
8. OrcoStrator executes the workflow through configured agent providers.
9. If any execution subagent needs clarification, OrcoStrator must ask the **human user directly**.
10. OrcoStrator validates results after every step.
11. OrcoStrator writes logs, reports, and machine-readable execution state locally.
12. OrcoStrator must support retry, stop, and resume behavior.

---

## 3. Non-goals

OrcoStrator must **not** do the following:

- It must not auto-execute code changes before a plan is approved.
- It must not allow execution agents to silently modify `main`.
- It must not let the local LLM impersonate the user.
- It must not assume cloud API keys are available.
- It must not hardcode one agent provider forever.
- It must not be tied to one single target project or one single language ecosystem.

---

## 4. Technology stack

Use the following stack:

### Core language and runtime
- **Python 3.11+**

### Package and environment management
- **uv** for dependency management and virtual environments

### CLI
- **Typer**

### Data validation and configuration
- **Pydantic**
- **PyYAML**

### Local LLM integration
- **Ollama** via local HTTP API

### Agent execution
- **subprocess**-based integration for:
  - **Codex CLI**
  - **Cursor CLI** (pluggable provider, optional if available in environment)

### Local project operations
- Python standard library
- git command-line integration through subprocess

### Optional terminal UX
- **Rich** for terminal output and readable progress/status messages

Do not design the system around cloud LLM APIs.

---

## 5. Supported execution model

### Planning and reasoning layer
Use a **local LLM through Ollama** for:
- reading requirements
- creating plans
- splitting tasks
- assigning subagent scopes
- identifying dependencies
- generating workflow files
- detecting potential conflicts
- generating summaries and reports

### Execution layer
Use **agent providers** for actual implementation work:
- Codex CLI
- Cursor CLI

The local LLM is used for **reasoning**.
Execution agents are used for **doing**.

---

## 6. Human-in-the-loop requirements

Human control is mandatory.

OrcoStrator must:
- stop after plan generation
- require explicit approval before execution
- ask the user directly if a subagent needs clarification
- never fabricate the user's answer through the LLM
- support explicit continue / stop / retry decisions from the user

If an execution subagent asks a question that requires a product, architectural, or requirements decision, OrcoStrator must pause and surface the question to the user.

---

## 7. Core functional requirements

### 7.1 Read project requirements
OrcoStrator must:
- locate and read `requirements.md`
- optionally support a custom requirements file path from CLI
- treat the requirements file as the source of truth for the run

### 7.2 Generate plan
OrcoStrator must generate:
- a machine-readable plan file
- a human-readable plan file

The plan must include:
- project goal
- assumptions
- identified constraints
- task list
- subagent list
- dependencies
- execution order
- risk/conflict notes
- validation strategy
- expected outputs

### 7.3 Store plans locally
Generated plans must be stored in a local `plans/` folder.

Minimum outputs:
- `plans/plan.json`
- `plans/plan.md`

### 7.4 Wait for approval
OrcoStrator must not proceed until the user explicitly approves the plan.

### 7.5 Generate workflow spec
After approval, OrcoStrator must generate a machine-readable workflow specification.

Recommended output:
- `plans/workflow.yaml`

This workflow must define:
- agent name
- provider
- scope
- dependencies
- order
- inputs
- expected outputs
- validation commands
- retry policy
- whether user clarification may be required

### 7.6 Execute subagents
OrcoStrator must:
- execute subagents according to the approved workflow
- inject only the context needed for each task
- keep each subagent narrow in scope
- keep subagents short-lived
- capture stdout/stderr
- capture changed files where possible
- record task result status

### 7.7 Validation and quality gates
After each major step, OrcoStrator must be able to run validation commands such as:
- lint
- tests
- build
- type-check
- custom project commands

Quality commands must be configurable per project.

### 7.8 Clarification handling
If a subagent requests clarification:
- OrcoStrator pauses execution
- surfaces the question to the user
- records the answer
- resumes the subagent flow with the user's answer

### 7.9 Reports and logs
OrcoStrator must create:
- step logs
- task execution records
- final summary/report

### 7.10 Fault tolerance
OrcoStrator must support:
- stopping on failure
- retrying a task
- resuming from a saved state
- preserving enough local run state to recover after interruption

---

## 8. Git and branch behavior

For tightly coupled sequential work, OrcoStrator should support working on the same integration branch.

Required behavior:
- never modify `main` directly
- create or use an integration branch for orchestrated work
- record git status before and after tasks
- show changed files or diffs when possible
- allow future extension to isolated worktrees for parallel or competing tasks

Default recommended behavior:
- sequential execution on a single integration branch

Optional future behavior:
- worktrees only when tasks are truly parallel, independent, risky, or competing implementations

---

## 9. Scalability and provider abstraction

OrcoStrator must be pluggable.

It must support a provider abstraction such that new execution backends can be added later without redesigning the whole orchestrator.

For now, required providers are:
- `codex`
- `cursor`

The orchestrator must not hardcode logic that only works with one provider.

A provider must be responsible only for:
- running a task
- returning output/status
- exposing failures cleanly

The orchestrator remains responsible for:
- planning
- approval
- sequencing
- validation
- clarification routing
- logging
- reporting
- state management

---

## 10. CLI requirements

The tool name is:

```text
OrcoStrator
```

The CLI must be reusable across projects.

Minimum commands to support:

### `orcostrator init`
Create local project configuration and folders.

### `orcostrator plan`
Read requirements and generate plan files.

### `orcostrator review-plan`
Display or validate the generated plan before execution.

### `orcostrator run`
Run the approved workflow.

### `orcostrator validate`
Run project quality gates manually.

### `orcostrator status`
Show current run status.

### `orcostrator report`
Generate or print the final execution report.

Optional later commands:
- `resume`
- `retry-task`
- `stop`
- `explain`

---

## 11. Local project structure

OrcoStrator must create and use a local project folder structure like this:

```text
.orcostrator/
  config.yaml
  runs/
  logs/
  state/
  tasks/

plans/
  workflow.json
  plan.md
```

### `.orcostrator/config.yaml`
Per-project configuration file.

This should define things like:
- default provider
- integration branch
- quality gate commands
- requirements file path
- allowed workflow mode
- ollama model name
- retry policy
- safety settings

---

## 12. Configuration requirements

OrcoStrator must support per-project configuration.

Configurable items should include:
- requirements file path
- plan output folder
- workflow output path
- default provider
- ollama host
- ollama model
- integration branch name
- quality gate commands
- retry behavior
- timeout behavior
- whether parallel execution is allowed
- safety rules
- forbidden file patterns or command patterns if needed

---

## 13. Planning requirements

The generated plan must be useful, not vague.

A valid plan must:
- identify concrete tasks
- state why tasks are separated
- define task dependencies
- state whether tasks are sequential or parallel
- justify parallelism if proposed
- identify conflict risks
- specify validation steps
- describe expected files or outputs when possible

If requirements are unclear, the planning phase must surface clarifying questions before execution.

---

## 14. Execution requirements

Execution must follow the approved workflow.

For each task, OrcoStrator must:
1. load task definition
2. select provider
3. build the task prompt/context
4. invoke the provider
5. capture result
6. run validations
7. persist task status
8. either continue, retry, or stop

Execution must be deterministic and reviewable as much as possible.

---

## 15. State persistence

OrcoStrator must persist execution state locally so the run can be resumed.

State should include:
- current run id
- current step
- completed tasks
- failed tasks
- pending tasks
- user answers to clarification questions
- provider outputs
- validation outcomes

---

## 16. Fault tolerance requirements

OrcoStrator must be fault tolerant enough for daily usage.

Minimum expectations:
- if a task fails, the orchestrator does not lose the whole run state
- if the process is interrupted, the run can be resumed
- if validation fails, the orchestrator must stop or retry according to policy
- failures must be logged clearly
- user-facing error messages must be readable

---

## 17. Parallelism policy

The default mode should be **sequential**.

Reason:
- sequential execution is simpler
- easier to validate
- better for tightly coupled tasks
- lower merge/conflict risk

Parallel execution is allowed only if:
- tasks are truly independent
- conflicts are unlikely
- the workflow explicitly states dependencies and merge strategy

Parallel mode is a future-capable feature, not the default assumption.

---

## 18. Prompting and output constraints for local LLM

When using the local LLM for planning and workflow generation:
- require strict structured output
- prefer JSON for machine validation
- allow YAML only after schema design is stable
- reject malformed output and retry if needed
- do not accept mixed explanatory text when machine-readable output is required

The orchestrator must validate generated structured output before using it.

---

## 19. Security and safety expectations

OrcoStrator must:
- avoid dangerous implicit actions
- require human confirmation for risky execution paths
- avoid silent destructive git behavior
- avoid letting an LLM make user decisions
- surface unclear assumptions before execution

---

## 20. Design goals

The final system should be:
- reusable
- pluggable
- deterministic where possible
- reviewable
- fault tolerant
- human-controlled
- suitable for daily software engineering workflows

---

## 21. Recommended build sequence for implementing OrcoStrator

Build the project in this order:

### Step 1 — project scaffold
Create the Python project scaffold using `uv`, Typer, Pydantic, PyYAML, and basic folder structure.

### Step 2 — configuration layer
Implement project config loading, defaults, and `.orcostrator/config.yaml`.

### Step 3 — requirements reader
Implement logic to read requirements files and normalize project inputs.

### Step 4 — local LLM planner
Integrate Ollama and implement plan generation.

### Step 5 — plan persistence and review
Write `plan.json` and `plan.md`, and add CLI flow for review/approval.

### Step 6 — workflow generation
Generate and validate `workflow.yaml` from the approved plan.

### Step 7 — provider abstraction
Implement execution provider interfaces.

### Step 8 — Codex provider
Implement Codex CLI execution provider.

### Step 9 — Cursor provider
Implement Cursor provider as optional or pluggable execution backend.

### Step 10 — execution engine
Implement task execution loop, sequencing, validation calls, and task state updates.

### Step 11 — clarification handling
Implement pause/resume behavior for human clarification.

### Step 12 — validation and reporting
Implement quality gate execution, task reports, and final report generation.

### Step 13 — state persistence and resume
Implement run state persistence, resume, and retry behavior.

### Step 14 — git integration
Implement integration branch handling, diff/status capture, and safe repo checks.

### Step 15 — hardening
Improve error handling, logging, and reliability for everyday usage.

---

## 22. Definition of done

OrcoStrator is complete when it can:

- run as a CLI tool in any project
- read a requirements file
- generate a structured plan using a local Ollama model
- save the plan locally
- wait for human approval
- generate an execution workflow
- run tasks through Codex and/or Cursor providers
- ask the user directly for clarifications
- run configurable validation commands
- persist state locally
- recover from interruption
- write logs and reports
- operate without requiring cloud API keys
