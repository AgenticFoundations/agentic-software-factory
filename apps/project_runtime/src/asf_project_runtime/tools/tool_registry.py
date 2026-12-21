from collections.abc import Callable, Collection, Mapping
from dataclasses import replace
from typing import Any

from asf_contracts.agents import ToolOverride
from pydantic_ai.toolsets import AbstractToolset, CombinedToolset

DUPLICATE = "A tool is already registered as {name!r}."
UNKNOWN = "No tool is registered as {names}."

# Builds a toolset of exactly one tool, named as registered: entries combine without filtering,
# and an override reaches only that tool.
ToolFactory = Callable[[], AbstractToolset[Any]]


class ToolRegistry:
    def __init__(self) -> None:
        self._factories: dict[str, ToolFactory] = {}

    def register(self, name: str, factory: ToolFactory) -> None:
        if name in self._factories:
            raise ValueError(DUPLICATE.format(name=name))
        self._factories[name] = factory

    def resolve[Name: str](
        self, names: Collection[Name], tool_overrides: Mapping[Name, ToolOverride] | None = None
    ) -> AbstractToolset[Any]:
        unknown = sorted(set(names) - self._factories.keys())
        if unknown:
            listed = ", ".join(repr(name) for name in unknown)
            raise ValueError(UNKNOWN.format(names=listed))
        overrides = tool_overrides or {}
        return CombinedToolset(
            [self._build(name, overrides.get(name)) for name in dict.fromkeys(names)]
        )

    def _build(self, name: str, override: ToolOverride | None) -> AbstractToolset[Any]:
        toolset = self._factories[name]()
        if override is None:
            return toolset
        if override.description is not None:
            description = override.description
            toolset = toolset.prepared(
                lambda _ctx, tools: [replace(tool, description=description) for tool in tools]
            )
        if override.name is not None:
            toolset = toolset.renamed({override.name: name})
        return toolset
