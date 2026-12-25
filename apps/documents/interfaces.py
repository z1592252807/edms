from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True)
class DocumentVersionRef:
    document_id: UUID
    version_id: UUID
    object_key: str
    sha256: str
    content_type: str


class DocumentRepository(Protocol):
    """Future metadata boundary; authorization is required before returning a version."""
    def get_version(self, version_id: UUID, *, actor_id: int) -> DocumentVersionRef: ...
