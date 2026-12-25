from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Actor:
    """The acting user as the services see it. `is_system` is the application itself (imports, recomputation
    from the command line); it bypasses the matrix and is logged as 'system'."""
    id: Optional[int]
    username: str
    role: str
    department_id: Optional[int] = None
    is_system: bool = False

    @property
    def label(self) -> str:
        return "system" if self.is_system else self.username


SYSTEM = Actor(id=None, username="system", role="administrator", department_id=None, is_system=True)


def actor_from_user(user) -> Actor:
    return Actor(id=user.id, username=user.username, role=user.role, department_id=user.department_id)
