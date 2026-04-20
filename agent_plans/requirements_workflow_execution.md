# Requirements — Workflow Execution Engine for OrcoStrator

## Purpose

Implement the OrcoStrator feature that reads an existing `workflow.json` file and executes it as a workflow of subagent tasks.

This feature belongs to a separate development branch/thread and is focused only on **workflow execution**, not on requirements planning or workflow generation.

The goal is to make OrcoStrator able to:

- read a workflow definition from `workflow.json`
- build an execution graph from that workflow using **LangGraph**
- execute each workflow step in dependency order
- invoke **Codex CLI** for tasks of type `codex_task`
- pass the task prompt and task context to Codex
- validate execution results using programmatic validation methods
- retry failed tasks according to the workflow retry policy
- write a human-readable Markdown error report if a task fails permanently

---

## Scope

This feature covers only the execution phase.

Included:
- reading and validating `workflow.json`
- building the execution graph
- running workflow tasks through Codex CLI
- validating task outputs
- retry logic
- task failure reporting
- execution status tracking for the current run

Not included:
- generating the workflow from a plan
- asking the LLM to refine the workflow
- parallel execution
- non-Codex providers
- non-`codex_task` task types
- advanced validations beyond `file_exists`
- human clarification handling logic
- resume/recovery across process restarts

---

## High-Level Behavior

The execution engine must work as follows:

1. Load `workflow.json`
2. Parse and validate the workflow structure
3. Build an internal task graph from the workflow dependencies
4. Convert that graph into a LangGraph workflow
5. Execute workflow nodes in the correct order
6. For each task:
   - prepare the execution context
   - invoke Codex CLI with the task prompt
   - validate the expected outputs using the configured validation method
   - retry if validation fails and retry attempts remain
7. If a task still fails after all retries:
   - stop the workflow
   - generate an execution error report as Markdown
   - write the file to `~/.orcostrator/execution_errors/{task_id}-{agent_name}.md`

---

## Technology Stack

Use the following stack:

- **Python 3.11+**
- **uv** for dependency management
- **LangGraph** for workflow graph execution
- **Pydantic** for workflow schema validation
- **Typer** if a CLI command is needed for manual testing
- **subprocess** for Codex CLI invocation
- Python standard library for:
  - file I/O
  - path handling
  - JSON parsing
  - retries
  - timestamps
  - error reporting

Do not add unnecessary infrastructure.

---

## Workflow Input Contract

The execution engine must read a `workflow.json` structured as a JSON array of tasks.

Each task contains:

- `task_id`
- `agent_name`
- `type`
- `prompt`
- `context`
- `outputs`
- `validation`
- `retry`
- `may_require_clarification`
- `dependencies`

### Example task

```json
{
  "task_id": "init_project",
  "agent_name": "pandemic",
  "type": "codex_task",
  "prompt": "Initialize a new Node.js project using Bun. Create an initial `package.json` file with basic scripts: dev, build, and start.",
  "context": {
    "paths": ["."]
  },
  "outputs": {
    "files": ["package.json"]
  },
  "validation": {
    "type": "file_exists",
    "paths": ["package.json"]
  },
  "retry": {
    "max_attempts": 2
  },
  "may_require_clarification": false,
  "dependencies": []
}
```

---

## Functional Requirements

### 1. Workflow Loading

The system must load a workflow from a JSON file path.

Required behavior:
- accept a file path to `workflow.json`
- read the file from disk
- parse it as JSON
- reject invalid JSON with a clear error

### 2. Workflow Schema Validation

Before any execution begins, the workflow must be validated programmatically.

Validation must ensure:
- the top-level structure is a JSON array
- each task contains all required fields
- each field has the correct type
- `type` is currently supported
- `task_id` values are unique
- dependencies reference valid task ids
- there are no circular dependencies
- `retry.max_attempts` is an integer greater than or equal to zero
- `validation.type` is currently supported

If schema validation fails, execution must not start.

### 3. Supported Task Types

For now, support only:

- `codex_task`

If any other task type is encountered, fail before execution with a clear error.

### 4. Graph Construction

The engine must transform the validated workflow into an execution graph.

Required behavior:
- each workflow task becomes one LangGraph node
- dependencies define execution order
- tasks with no dependencies are entry-ready
- execution remains sequential for now
- graph construction must reflect the dependency chain exactly

### 5. LangGraph Integration

Use LangGraph as the internal execution engine.

Requirements:
- build workflow nodes dynamically from the parsed workflow
- each node must execute a single task
- the workflow must stop on permanent task failure
- node execution result must be persisted in the run state

The implementation does not need parallel branches yet.

### 6. Codex CLI Execution

For each `codex_task`, the execution engine must invoke Codex CLI.

Required behavior:
- build the prompt from the task `prompt`
- pass the relevant task context
- execute Codex in the current repository working directory
- capture:
  - return code
  - stdout
  - stderr

The orchestration code must be written so that the Codex invocation is isolated in a dedicated execution module/class/function.

### 7. Context Passing

The workflow task contains:

```json
"context": {
  "paths": ["."]
}
```

This context must be passed to Codex as part of the execution instruction.

The execution layer must include the context paths explicitly in the final prompt or execution request given to Codex.

Context handling requirements:
- include only the paths declared for the task
- preserve the order of the declared paths
- if `"."` is present, treat the whole repo as allowed context
- do not silently expand missing paths without explicit logic

### 8. Output Expectations

The workflow task contains expected outputs such as:

```json
"outputs": {
  "files": ["package.json"]
}
```

These outputs are the expected artifacts of the task and are used by validation logic.

The execution engine must:
- preserve them in task execution state
- use them for reporting
- not assume success only because the CLI returned code 0

Validation must be the source of truth for task success.

### 9. Validation Engine

For now, implement only one validation type:

- `file_exists`

Example:

```json
"validation": {
  "type": "file_exists",
  "paths": ["package.json"]
}
```

Required behavior:
- after task execution, verify that every file in `validation.paths` exists
- use repository-relative paths
- return success only if all required paths exist
- return failure if any required path is missing

Validation must be implemented in a dedicated validation module so other validation types can be added later.

### 10. Retry Logic

Each task contains:

```json
"retry": {
  "max_attempts": 2
}
```

Required behavior:
- if validation fails, retry the same task
- maximum attempts must respect the configured retry count
- each retry must be tracked
- after the final failed attempt, mark the task as permanently failed
- stop workflow execution on permanent failure

Clarify retry semantics in implementation:
- `max_attempts` means total attempts including the first run

Example:
- `max_attempts = 2` means:
  - first execution attempt
  - one retry if needed

### 11. Failure Reporting

If a task fails permanently, the orchestrator must generate a Markdown error report.

Write the file to:

```text
~/.orcostrator/execution_errors/{task_id}-{agent_name}.md
```

Example:

```text
~/.orcostrator/execution_errors/init_project-pandemic.md
```

The report must include:
- task id
- agent name
- task type
- task prompt
- context paths
- expected outputs
- validation definition
- retry configuration
- number of attempts performed
- failure timestamp
- Codex return code
- stdout
- stderr
- validation result
- clear explanation of why the task was considered failed

The directory must be created automatically if it does not exist.

### 12. Execution State Tracking

The execution engine must keep in-memory state for the current run.

Minimum state to track:
- current task id
- completed tasks
- failed tasks
- pending tasks
- attempt count per task
- last stdout/stderr for each task
- validation result per task

This does not need full resume support yet, but the design should not make future persistence hard.

---

## Suggested Internal Modules

A clean implementation should separate concerns.

Suggested structure:

```text
src/orcostrator/execution/
  workflow_loader.py
  workflow_models.py
  workflow_validator.py
  graph_builder.py
  codex_executor.py
  validators/
    base.py
    file_exists.py
  retry.py
  error_reporter.py
  run_state.py
```

This exact layout is not mandatory, but the responsibilities must be clearly separated.

---

## Detailed Implementation Requirements

### Workflow Models
Implement Pydantic models for:
- workflow task
- context object
- outputs object
- validation object
- retry object

### Workflow Validator
Implement programmatic validation for:
- schema
- duplicate ids
- dependency correctness
- cycle detection
- supported task/validation types

### Graph Builder
Implement logic that:
- converts validated tasks into LangGraph nodes
- wires dependencies correctly
- executes tasks in dependency order

### Codex Executor
Implement a dedicated execution layer for:
- building the final Codex request
- invoking subprocess
- capturing result
- returning structured execution output

### Validation Layer
Implement `file_exists` validation as a separate validator class/function.

### Retry Handler
Implement reusable retry logic instead of embedding retries in the node code directly.

### Error Reporter
Implement reusable Markdown error report generation.

---

## Error Handling Requirements

The system must fail clearly and predictably.

It must:
- fail early on invalid workflow input
- fail clearly on unsupported task types
- fail clearly on invalid dependencies
- fail clearly if Codex execution cannot be started
- fail clearly if validation fails after retries
- always generate an error report on permanent task failure

Do not swallow exceptions silently.

---

## Logging Expectations

Basic logging is required.

At minimum, log:
- workflow load started
- workflow validation passed/failed
- task started
- task attempt number
- task execution completed
- validation passed/failed
- retry started
- task permanently failed
- error report written

Logging can be simple stdout logging for now.

---

## Testing Requirements

Implement tests for at least the following:

### Workflow parsing and schema validation
- valid workflow loads correctly
- invalid workflow JSON fails
- duplicate task ids fail
- unknown dependency fails
- cycle detection fails

### File exists validation
- passes when file exists
- fails when file does not exist

### Retry logic
- retries the configured number of times
- stops after max attempts

### Error reporting
- creates Markdown report in the correct folder
- includes task metadata and execution output

### Graph execution
- tasks execute in dependency order
- later tasks do not run if an earlier dependency fails permanently

Mock Codex execution in tests. Do not require real Codex runs for unit tests.

---

## Out of Scope for This Branch

Do not implement in this task:
- planning from requirements
- workflow generation from plan
- support for other providers besides Codex
- support for validation types other than `file_exists`
- human clarification flow
- parallel execution
- persistent resume after restart
- Cursor execution support

---

## Definition of Done

This feature is complete when it can:

- load a `workflow.json`
- validate its structure and dependencies
- build a LangGraph execution flow from it
- execute `codex_task` tasks through Codex CLI
- pass the task prompt and context into execution
- validate results using `file_exists`
- retry failed tasks according to `max_attempts`
- stop the workflow on permanent failure
- generate a Markdown failure report in `~/.orcostrator/execution_errors/{task_id}-{agent_name}.md`
- provide test coverage for the critical behavior above
