# Requirements — feat/extend_task_types (Refined)

## Branch
feat/extend_task_types

---

## Purpose

Extend OrcoStrator with foundational capabilities required before full workflow-enhanced execution:

1. Support additional task types:
   - `shell_task`
   - `file_task`
2. Extend validation system to support:
   - file existence
   - directory existence
3. Update planner and workflow generator prompts to correctly produce these new constructs
4. Strengthen workflow schema validation
5. Update execution engine to dispatch tasks based on type

---

## Core Principles

1. **config.yaml is the single source of truth**
2. **Task types must be configuration-driven**
3. **Validation must distinguish files vs directories**
4. **Execution must be deterministic per task type**
5. **Planner + generator must explicitly support new capabilities**

---

## Configuration

### config.yaml (SOURCE OF TRUTH)

```yaml
workflow:
  allowed_task_types:
    - agent_task
    - shell_task
    - file_task
    - validation_task

  validation_rules:
    required_paths:
      - package.json
      - tsconfig.json
      - node_modules/
```

### Rules

- Trailing `/` means **directory**
- No trailing `/` means **file**
- This rule must be used globally

---

## Planner System Prompt Changes

The planner MUST be updated to:

### New Capabilities

It must explicitly understand and plan for:

- file existence requirements
- directory existence requirements
- shell execution steps
- file system operations

### Planner Instructions (must be added)

Planner must:

- include steps for creating directories explicitly
- include steps for installing dependencies as `shell_task`
- include file structure requirements explicitly
- include validation expectations for both files and directories

### Example planning behavior

```text
- Create project structure (directories)
- Install dependencies (shell)
- Create files
- Validate required structure (files + directories)
```

---

## Workflow Generator System Prompt Changes

The workflow generator MUST be updated to support new task types.

### Required behavior

It must:

1. Read allowed task types from `config.yaml`
2. Generate tasks using:
   - `agent_task`
   - `shell_task`
   - `file_task`
3. Use correct structure depending on task type

---

### Required JSON Patterns

#### Example: shell_task

```json
{
  "type": "shell_task",
  "command": ["bun", "install"]
}
```

---

#### Example: file_task

```json
{
  "type": "file_task",
  "operation": "create_directories",
  "targets": ["src/", "src/services/", "src/routes/"]
}
```

---

#### Example: validation paths

```json
"validation": {
  "type": "file_exists",
  "paths": ["package.json", "node_modules/"]
}
```

---

### Generator MUST:

- use `/` suffix to indicate directories
- generate correct task types (NOT everything as agent_task)
- NEVER assign provider/model to shell/file tasks

---

## Workflow Schema Validation Layer

The validation layer MUST be extended.

### Required checks

1. Task type MUST exist in `config.yaml`
2. Each task must include required fields:

#### agent_task
- provider
- model
- prompt

#### shell_task
- command

#### file_task
- operation
- targets

#### validation_task
- validation

---

### Additional rules

- Reject unknown task types
- Reject missing required fields
- Reject provider/model in non-agent tasks
- Validate dependency integrity (unchanged)

---

## Validation Engine Changes

### Current limitation

Only supports:

file_exists

---

### New behavior

The validation engine MUST:

1. Detect if path is a file or directory

### Rule

If path ends with "/" → directory  
Else → file

---

### Implementation

File validation:
os.path.isfile(path)

Directory validation:
os.path.isdir(path)

---

### Example

"paths": [
  "package.json",
  "node_modules/"
]

Validation result:

- package.json → must be file
- node_modules/ → must be directory

---

## Execution Engine Changes

Execution must dispatch by task type.

---

### agent_task

- unchanged behavior

---

### shell_task

Must:

- execute command via subprocess
- respect working directory
- capture stdout/stderr
- validate after execution

---

### file_task

Must:

Support operations:

- create_directories
- create_file (optional future)

Example logic:

for each target:
  if endswith("/"):
    create directory
  else:
    create file if needed

---

### validation_task

Must:

- run validation rules
- check both files and directories
- produce failure if missing

---

## Error Handling

Must fail if:

- unknown task type
- invalid schema
- missing required fields
- validation fails
- shell command fails
- file operation fails

---

## Testing Requirements

Must include tests for:

### Validation

- file exists
- directory exists
- mixed validation

---

### Schema

- valid task types
- invalid task types
- missing fields

---

### Execution

- shell_task execution
- file_task execution
- validation_task behavior

---

## Definition of Done

Feature is complete when:

- planner can reason about files and directories
- workflow generator produces correct task types
- validation layer supports directories
- execution engine dispatches correctly
- config.yaml controls allowed task types
- system correctly distinguishes files vs directories
