"""Versioned manifests: what a derived dataset was built from, and with what.

A manifest records input digests, tool versions and output digests. Two builds
with equal manifests produced byte-identical outputs from identical inputs.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

SCHEMA_VERSION = 1


@dataclass(frozen=True)
class Manifest:
    name: str
    inputs: dict[str, str]  # role -> sha256
    tools: dict[str, str]  # tool -> version string
    outputs: dict[str, str]  # relative path -> sha256
    schema_version: int = field(default=SCHEMA_VERSION)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, sort_keys=True) + "\n"

    @classmethod
    def from_json(cls, text: str) -> Manifest:
        raw = json.loads(text)
        if raw.get("schema_version") != SCHEMA_VERSION:
            raise ValueError(f"unsupported manifest schema: {raw.get('schema_version')!r}")
        return cls(**raw)

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json())
