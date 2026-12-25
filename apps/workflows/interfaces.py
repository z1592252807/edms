from typing import Mapping, Protocol


class WorkflowEngine(Protocol):
    """Future Flowable REST adapter. Business layer supplies idempotency and audit."""
    def start_process(self, definition_key: str, business_key: str,
                      variables: Mapping[str, object]) -> str: ...
    def complete_task(self, task_id: str, *, actor_id: int,
                      variables: Mapping[str, object]) -> None: ...
    def cancel_process(self, instance_id: str, *, reason: str) -> None: ...
