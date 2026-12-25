from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class DirectoryIdentity:
    external_id: str
    username: str
    email: str
    display_name: str
    department_code: str | None = None


class DirectoryProvider(Protocol):
    """Future LDAP adapter; must use TLS, protect credentials and map stable IDs."""
    def authenticate(self, username: str, password: str) -> DirectoryIdentity | None: ...
