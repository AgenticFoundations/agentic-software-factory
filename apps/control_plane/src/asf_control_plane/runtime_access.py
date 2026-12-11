from dataclasses import dataclass
from typing import Protocol


class RuntimeAccess(Protocol):
    def url(self, slug: str, /) -> str:
        """The root URL of the project's runtime, without a trailing slash.

        Only says where it answers; whether it is up shows when it is called. Reads and changes
        nothing, so requests may use it.
        """
        ...


@dataclass(frozen=True)
class SharedRuntime:
    """One runtime answering for every project, as `make dev` runs on the host."""

    base_url: str

    def url(self, _slug: str, /) -> str:
        return self.base_url
