"""Harness Adapter v1. See docs/harness-adapter.md for the source clock and identity rules."""

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class InferenceStarted:
    request_id: str
    at_ns: int


@dataclass(frozen=True)
class ToolCallEmitted:
    request_id: str
    call_id: str
    tool: str
    at_ns: int
    index: int
    upper_bound: bool = False


@dataclass(frozen=True)
class InferenceEnded:
    request_id: str
    at_ns: int
    calls: tuple[str, ...]
    final: bool = False
    outcome: str = "completed"


@dataclass(frozen=True)
class Immediate:
    pass


@dataclass(frozen=True)
class InferenceEnd:
    request_id: str


@dataclass(frozen=True)
class ToolResult:
    call_id: str


@dataclass(frozen=True, init=False)
class AllOf:
    conditions: tuple

    def __init__(self, *conditions):
        object.__setattr__(self, "conditions", conditions)


@dataclass(frozen=True, init=False)
class AnyOf:
    conditions: tuple

    def __init__(self, *conditions):
        if not conditions:
            raise ValueError("AnyOf requires an alternative")
        object.__setattr__(self, "conditions", conditions)


Condition = Immediate | InferenceEnd | ToolResult | AllOf | AnyOf
Event = InferenceStarted | ToolCallEmitted | InferenceEnded


def serial_streaming(call, history):
    """An emitted call can run as soon as the previous result arrives."""
    return ToolResult(history[-1].call_id) if history else Immediate()


def serial_after_end(call, history):
    """The native client drains its response before dispatching a serial batch."""
    end = InferenceEnd(call.request_id)
    return AllOf(end, ToolResult(history[-1].call_id)) if history else end


def all_results(inference, history):
    return AllOf(*(ToolResult(call.call_id) for call in history))


@runtime_checkable
class Synchronization(Protocol):
    """The complete policy surface. History never includes a future command."""

    def dispatch_condition(self, call: ToolCallEmitted, history: tuple[ToolCallEmitted, ...]) -> Condition: ...

    def resume_condition(self, inference: InferenceEnded, history: tuple[ToolCallEmitted, ...]) -> Condition: ...
