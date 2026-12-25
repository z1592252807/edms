from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True)
class SealRequest:
    source_object_key: str
    output_object_key: str
    document_version_id: UUID
    approval_id: str
    signer_id: int


class SignatureProvider(Protocol):
    """Future processor produces a new object; visual stamps are not cryptographic signatures."""
    def apply_seal(self, request: SealRequest) -> str: ...
