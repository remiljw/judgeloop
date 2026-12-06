"""A judge's verdict: parsed once from the judge's final text, then trusted."""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum, IntEnum


class Severity(IntEnum):
    MINOR = 1
    MAJOR = 2
    CRITICAL = 3

    @classmethod
    def parse(cls, value: object) -> Severity:
        """Unknown or missing severities count as major, so a vague finding still blocks."""
        try:
            return cls[str(value).upper()]
        except KeyError:
            return cls.MAJOR


class Quorum(Enum):
    ANY = "any"
    ALL = "all"
    MAJORITY = "majority"


@dataclass(frozen=True)
class Finding:
    severity: Severity
    issue: str
    file: str | None = None
    fix: str | None = None


@dataclass(frozen=True)
class Verdict:
    judge: str
    approved: bool
    summary: str
    findings: tuple[Finding, ...]

    def passes(self, block_on: Severity) -> bool:
        """The judge approves and raised nothing at or above the blocking severity."""
        return self.approved and not self.blocking(block_on)

    def blocking(self, block_on: Severity) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.severity >= block_on)


def approved_by(quorum: Quorum, verdicts: list[Verdict], block_on: Severity) -> bool:
    passed = sum(v.passes(block_on) for v in verdicts)
    if quorum is Quorum.ANY:
        return passed > 0
    if quorum is Quorum.ALL:
        return passed == len(verdicts)
    return passed * 2 > len(verdicts)


def parse_verdict(judge: str, text: str) -> Verdict | None:
    """Read the last JSON object in the text that carries a boolean "approved"."""
    for raw in reversed(_json_objects(text)):
        if isinstance(raw.get("approved"), bool):
            return Verdict(
                judge=judge,
                approved=raw["approved"],
                summary=str(raw.get("summary") or ""),
                findings=tuple(_findings(raw.get("findings"))),
            )
    return None


def _findings(raw: object):
    for item in raw if isinstance(raw, list) else ():
        if isinstance(item, dict) and item.get("issue"):
            yield Finding(
                severity=Severity.parse(item.get("severity")),
                issue=str(item["issue"]),
                file=_optional(item.get("file")),
                fix=_optional(item.get("fix")),
            )


def _optional(value: object) -> str | None:
    return str(value) if value else None


def _json_objects(text: str) -> list[dict]:
    decoder = json.JSONDecoder()
    found, start = [], text.find("{")
    while start != -1:
        try:
            value, end = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            start = text.find("{", start + 1)
            continue
        if isinstance(value, dict):
            found.append(value)
        start = text.find("{", end)
    return found
