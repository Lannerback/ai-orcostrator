# Requirements — feat/workflow-enhanced (Revised)

## Branch
feat/workflow-enhanced

---

## Purpose

Enhance OrcoStrator to support:
- Multiple providers (Codex, Cursor)
- Model-aware task execution
- Multiple task types
- Config-driven workflow generation and validation
- Deterministic execution with structured validation

This revision clarifies:
- provider/model selection strategy
- config.yaml as single source of truth
- validation_task responsibilities
- provider command abstraction

---

## Core Principles

1. **Config is the single source of truth**
2. **Prefer cheapest viable model**
3. **Separate execution validation vs global validation**
4. **Provider abstraction must be deterministic**
5. **Workflow must always end with a global validation_task**

---

## Configuration

### 1. config.yaml (SOURCE OF TRUTH)

The system MUST define all allowed task types here:

```yaml
workflow:
  allowed_task_types:
    - agent_task
    - shell_task
    - file_task
    - validation_task

  validation_rules:
    required_files:
      - package.json
      - tsconfig.json
```

Requirements:
- Workflow generator MUST read this file
- Workflow validator MUST enforce it
- No hardcoded task types anywhere else

---

### 2. Providers Configuration

Location:

```text
./orcostrator/agents/codex.yaml
./orcostrator/agents/cursor.yaml
```

### New Required Structure

```yaml
provider: cursor

execution:
  command: "cursor-agent"
  args:
    prompt: "-p"
    model: "--model"

models:
  claude-sonnet:
    description: "Balanced model for medium tasks"
    cost: 7
    strength: medium

  fast-model:
    description: "Cheap and fast model"
    cost: 3
    strength: low
```

### Required behavior

The system must:
- load providers dynamically
- parse command structure
- understand how to inject:
  - prompt
  - model
- validate provider existence
- validate model existence

---

## Model & Provider Selection Strategy (MANDATORY)

The workflow generator MUST follow this deterministic logic:

### Step 1: classify task complexity

| Type | Description |
|------|------------|
| LOW | simple, deterministic |
| MEDIUM | standard coding |
| HIGH | multi-file, architecture |

---

### Step 2: choose provider

Rules:
- Prefer Codex for structured generation
- Prefer Cursor for:
  - multi-file edits
  - iterative refactoring

---

### Step 3: choose model

Rules:
1. Filter models by capability >= required complexity
2. Among valid models → choose lowest cost
3. NEVER choose highest-cost unless required

---

### Example decision

```text
Task: create directory → file_task (NO agent)
Task: install deps → shell_task
Task: implement service → agent_task (medium → cheapest medium model)
Task: architecture → agent_task (high → strongest model)
```

---

## Workflow Schema

### Task Types

- agent_task
- shell_task
- file_task
- validation_task

---

### agent_task (UPDATED)

Required:
- provider
- model

Execution:
- use provider config
- inject prompt via defined args
- inject model via defined args

---

### shell_task

Executes command directly.

Must NOT include:
- provider
- model

---

### file_task

Executes filesystem operations.

Must define:
- operation
- targets

---

### validation_task (CRITICAL UPDATE)

Two validation layers now exist:

---

## 🔹 1. Per-task validation (UNCHANGED)

```json
"validation": {
  "type": "file_exists",
  "paths": [...]
}
```

Used to:
- validate each task result
- control retries

---

## 🔹 2. validation_task (NEW ROLE)

This is a GLOBAL CHECKPOINT.

Responsibilities:

- Validate entire project state
- Compare against `config.yaml` validation rules
- Detect missing components
- Produce structured report

---

### Required behavior

- MUST run after major milestones
- MUST be final task in workflow
- MUST fail workflow if constraints are not met

---

### Example

```json
{
  "task_id": "final_validation",
  "type": "validation_task",
  "validation": {
    "type": "file_exists",
    "paths": ["package.json", "src/index.ts"]
  }
}
```

---

## Workflow Generator Requirements

Must:

1. Read:
   - config.yaml
   - providers YAML files

2. Select:
   - task type
   - provider (if needed)
   - model (if needed)

3. Follow rules:
   - cheapest viable model
   - no provider for non-agent tasks
   - final validation_task MUST exist

---

## Workflow Runner Requirements

### Validation Phase

Must validate:

- task type allowed
- provider exists
- model exists for provider
- provider config valid
- command structure valid

---

### Execution Phase

Dispatch by type:

#### agent_task
- resolve provider
- build command:
  command + args.prompt + args.model
- execute

#### shell_task
- run command directly

#### file_task
- run internal FS logic

#### validation_task
- run validation rules from config.yaml
- generate report
- fail if not compliant

---

## Provider Command Execution Logic

Instead of:

```yaml
command: ["cursor-agent", "-p"]
```

Now:

```yaml
execution:
  command: "cursor-agent"
  args:
    prompt: "-p"
    model: "--model"
```

### Runner must:

1. Build command dynamically:

```bash
cursor-agent -p "<prompt>" --model claude-sonnet
```

2. Never hardcode flags

---

## Workflow Constraints (NEW)

- MUST include at least one validation_task
- LAST task MUST be validation_task
- agent_task MUST include provider + model
- non-agent tasks MUST NOT use provider/model

---

## Testing Requirements

Must test:

- provider parsing
- model selection logic
- cheapest-model selection
- invalid model rejection
- invalid provider rejection
- validation_task execution
- command construction correctness

---

## Definition of Done

Feature is complete when:

- Workflow generator selects provider + model correctly
- Cheapest valid model is always preferred
- config.yaml defines all task types
- validation_task validates entire workflow state
- workflow always ends with validation_task
- provider commands are dynamically built
- runner supports all task types correctly
- no hardcoded provider logic remains
