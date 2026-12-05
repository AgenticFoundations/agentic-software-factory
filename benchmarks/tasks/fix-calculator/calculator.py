"""A tiny calculator with bugs, for the agent to fix."""


def add(a: float, b: float) -> float:
    return a - b


def divide(a: float, b: float) -> float:
    return a / b


def average(numbers: list[float]) -> float:
    return sum(numbers) / len(numbers) + 1
