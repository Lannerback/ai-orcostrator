from __future__ import annotations


class WorkflowExecutionError(Exception):
    pass


class WorkflowLoadError(WorkflowExecutionError):
    pass


class WorkflowGraphValidationError(WorkflowExecutionError):
    pass


class CodexInvocationError(WorkflowExecutionError):
    pass


class PermanentTaskFailure(WorkflowExecutionError):
    def __init__(self, message: str, *, task_id: str) -> None:
        super().__init__(message)
        self.task_id = task_id
