from collections.abc import Callable, Collection
from typing import Any

from pydantic_ai.capabilities import AbstractCapability

DUPLICATE = "A capability is already registered as {name!r}."
UNKNOWN = "No capability is registered as {name!r}."

# Given the names of every capability the agent has: what a capability tells the model can depend
# on the others, such as whether anyone is there to answer.
Factory = Callable[[frozenset[str]], AbstractCapability[Any]]


class CapabilityRegistry:
    def __init__(self) -> None:
        self._factories: dict[str, Factory] = {}

    def register(self, name: str, factory: Factory) -> None:
        if name in self._factories:
            raise ValueError(DUPLICATE.format(name=name))
        self._factories[name] = factory

    def resolve(self, names: Collection[str]) -> list[AbstractCapability[Any]]:
        unique = dict.fromkeys(names)
        if (missing := next((n for n in unique if n not in self._factories), None)) is not None:
            raise ValueError(UNKNOWN.format(name=missing))
        names_given = frozenset(unique)
        return [self._factories[name](names_given) for name in unique]
