"""A station has no per-episode mutable state."""

from abc import ABC, abstractmethod
from typing import Annotated

from pydantic import Field, model_validator
from simple_rua.tools.catalog import Arguments


class PoseIK(Arguments):
    x: float
    y: float
    z: float
    yaw: float | None = None
    quat_wxyz: Annotated[list[float], Field(min_length=4, max_length=4)] | None = None

    @model_validator(mode="after")
    def orientation(self):
        if (self.yaw is None) == (self.quat_wxyz is None):
            raise ValueError("Provide either yaw or a four-component quat_wxyz")
        return self


def waypoints(size):
    class Waypoints(Arguments):
        points: list[Annotated[list[float], Field(min_length=size, max_length=size)]] = Field(min_length=1)

    return Waypoints


class Embodiment(ABC):
    rewindable = False

    @property
    @abstractmethod
    def tools(self): ...

    @abstractmethod
    def describe(self, world): ...

    @abstractmethod
    def create_controller(self, folder, output, stop): ...

    @abstractmethod
    def public_state(self, state): ...

    @abstractmethod
    def external(self): ...

    @abstractmethod
    def assets(self, data): ...

    @abstractmethod
    def visual_world(self, folder): ...

    def wrists(self, world):
        return {}

    def compose_observation(self, views):
        return views["external"]
