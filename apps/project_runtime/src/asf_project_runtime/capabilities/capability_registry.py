from collections.abc import Callable, Collection
from typing import Any

from pydantic_ai.capabilities import AbstractCapability

DUPLICATE = "A capability is already registered as {name!r}."
UNKNOWN = "No capability is registered as {name!r}."


class CapabilityRegistry:
    def __init__(self) -> None:
        self._factories: dict[str, Callable[[], AbstractCapability[Any]]] = {}

    def register(self, name: str, factory: Callable[[], AbstractCapability[Any]]) -> None:
        if name in self._factories:
            raise ValueError(DUPLICATE.format(name=name))
        self._factories[name] = factory

    def resolve(self, names: Collection[str]) -> list[AbstractCapability[Any]]:
        unique = dict.fromkeys(names)
        if (missing := next((n for n in unique if n not in self._factories), None)) is not None:
            raise ValueError(UNKNOWN.format(name=missing))
        return [self._factories[name]() for name in unique]
