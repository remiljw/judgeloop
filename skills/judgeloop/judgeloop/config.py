"""Run settings, parsed and checked once from TOML and command-line flags."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from .agents import ADAPTERS
from .verdict import Quorum, Severity


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class AgentSpec:
    name: str
    model: str | None = None
    args: tuple[str, ...] = ()

    def __post_init__(self):
        if self.name not in ADAPTERS:
            known = ", ".join(sorted(ADAPTERS))
            raise ConfigError(f"unknown agent {self.name!r}; known agents: {known}")

    @property
    def label(self) -> str:
        return f"{self.name}/{self.model}" if self.model else self.name


@dataclass(frozen=True)
class Config:
    worker: AgentSpec
    judges: tuple[AgentSpec, ...]
    max_rounds: int = 3
    quorum: Quorum = Quorum.ALL
    block_on: Severity = Severity.MAJOR
    timeout: int = 1800
    memory: bool = True
    memory_url: str = "http://127.0.0.1:37701"
    project: str | None = None
    criteria: str | None = None
    memory_wait: int = 120

    def __post_init__(self):
        if not self.judges:
            raise ConfigError("at least one judge is needed")
        if self.max_rounds < 1:
            raise ConfigError("max_rounds must be 1 or more")
        labels = [j.label for j in self.judges]
        if len(set(labels)) != len(labels):
            raise ConfigError("two judges share a label; give them different models")


def load(path: Path | None, **overrides) -> Config:
    """Read a TOML file (optional), then apply non-empty overrides from the command line."""
    raw = tomllib.loads(path.read_text()) if path else {}
    raw.update({k: v for k, v in overrides.items() if v not in (None, (), [])})
    try:
        return Config(
            worker=_agent(raw.get("worker", "claude")),
            judges=tuple(_agent(j) for j in raw.get("judges", ())),
            max_rounds=int(raw.get("max_rounds", 3)),
            quorum=Quorum(raw.get("quorum", "all")),
            block_on=Severity[str(raw.get("block_on", "major")).upper()],
            timeout=int(raw.get("timeout", 1800)),
            memory=bool(raw.get("memory", True)),
            memory_url=str(raw.get("memory_url", "http://127.0.0.1:37701")),
            project=raw.get("project"),
            criteria=raw.get("criteria"),
            memory_wait=int(raw.get("memory_wait", 120)),
        )
    except ConfigError:
        raise
    except (KeyError, ValueError, TypeError) as error:
        raise ConfigError(f"bad setting: {error}") from error


def _agent(raw: object) -> AgentSpec:
    if isinstance(raw, str):
        name, _, model = raw.partition(":")
        return AgentSpec(name, model or None)
    if isinstance(raw, dict):
        return AgentSpec(str(raw.get("agent")), raw.get("model"), tuple(raw.get("args", ())))
    raise ConfigError(f"an agent is a name or a table, not {raw!r}")


def warnings(config: Config) -> list[str]:
    worker_vendor = config.worker.name
    if any(j.name == worker_vendor for j in config.judges):
        return [f"{worker_vendor} judges its own work: expect self-review bias"]
    return []

