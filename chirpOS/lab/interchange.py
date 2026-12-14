"""Research interchange records: preserve native observations and trace derivations.

This is an archival/research model, not a transport frame or wire protocol.
The original byte sequence is authoritative; interpretations are separate records.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any, Mapping
import re

_HEX_64 = re.compile(r"^[0-9a-f]{64}$")


class InterchangeError(ValueError):
    """Invalid research interchange record or derivation."""


def sha256_hex(data: bytes) -> str:
    return sha256(bytes(data)).hexdigest()


@dataclass(frozen=True)
class NativeObservation:
    observation_id: str
    raw_data: bytes
    native_format: str
    native_parameters: Mapping[str, Any] = field(default_factory=dict)
    profile_id: str | None = None
    provenance: Mapping[str, Any] = field(default_factory=dict)
    integrity_sha256: str | None = None
    record_version: int = 1

    def __post_init__(self):
        if not self.observation_id or not isinstance(self.observation_id, str):
            raise InterchangeError("observation_id must be a non-empty string")
        if not isinstance(self.raw_data, bytes):
            raise InterchangeError("raw_data must be bytes")
        if not self.native_format or not isinstance(self.native_format, str):
            raise InterchangeError("native_format must be a non-empty string")
        if self.record_version != 1:
            raise InterchangeError("unsupported record_version")
        digest = sha256_hex(self.raw_data)
        if self.integrity_sha256 is not None:
            if not _HEX_64.fullmatch(self.integrity_sha256):
                raise InterchangeError("integrity_sha256 must be 64 lowercase hex characters")
            if self.integrity_sha256 != digest:
                raise InterchangeError("raw_data integrity check failed")
        object.__setattr__(self, "integrity_sha256", digest)

    def verify_integrity(self) -> bool:
        return self.integrity_sha256 == sha256_hex(self.raw_data)


@dataclass(frozen=True)
class Derivation:
    derivation_id: str
    parent_id: str
    input_sha256: str
    output_sha256: str
    output_format: str
    transformation_id: str
    transformation_version: str
    parameters: Mapping[str, Any] = field(default_factory=dict)
    reversibility: str = "unknown"
    confidence: float | None = None
    warnings: tuple[str, ...] = ()

    def __post_init__(self):
        for name in ("derivation_id", "parent_id", "output_format",
                     "transformation_id", "transformation_version"):
            if not getattr(self, name):
                raise InterchangeError(f"{name} must be non-empty")
        for name in ("input_sha256", "output_sha256"):
            if not _HEX_64.fullmatch(getattr(self, name)):
                raise InterchangeError(f"{name} must be a SHA-256 hex digest")
        if self.reversibility not in ("reversible", "lossy", "unknown"):
            raise InterchangeError("reversibility must be reversible, lossy, or unknown")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise InterchangeError("confidence must be between 0 and 1")


@dataclass
class ResearchRecord:
    observation: NativeObservation
    derivations: list[Derivation] = field(default_factory=list)

    def add_derivation(self, derivation: Derivation, output_data: bytes) -> None:
        """Attach a derived byte representation without modifying the observation."""
        if not self.observation.verify_integrity():
            raise InterchangeError("source observation integrity check failed")
        known = {self.observation.observation_id: self.observation.integrity_sha256}
        known.update({d.derivation_id: d.output_sha256 for d in self.derivations})
        if derivation.derivation_id in known:
            raise InterchangeError("duplicate derivation_id")
        if derivation.parent_id not in known:
            raise InterchangeError("parent_id does not identify an existing observation or derivation")
        if derivation.input_sha256 != known[derivation.parent_id]:
            raise InterchangeError("derivation input digest does not match its parent")
        if derivation.output_sha256 != sha256_hex(output_data):
            raise InterchangeError("derivation output digest does not match output_data")
        self.derivations.append(derivation)

    def verify(self) -> bool:
        if not self.observation.verify_integrity():
            return False
        known = {self.observation.observation_id: self.observation.integrity_sha256}
        for item in self.derivations:
            if item.derivation_id in known or known.get(item.parent_id) != item.input_sha256:
                return False
            known[item.derivation_id] = item.output_sha256
        return True

    def to_manifest(self) -> dict[str, Any]:
        """Return JSON-compatible metadata; raw bytes remain a separate binary object."""
        return {
            "record_version": self.observation.record_version,
            "observation": {
                "observation_id": self.observation.observation_id,
                "native_format": self.observation.native_format,
                "native_parameters": dict(self.observation.native_parameters),
                "profile_id": self.observation.profile_id,
                "raw_length": len(self.observation.raw_data),
                "integrity": {"algorithm": "sha256", "digest": self.observation.integrity_sha256},
                "provenance": dict(self.observation.provenance),
            },
            "derivations": [
                {
                    "derivation_id": d.derivation_id,
                    "parent_id": d.parent_id,
                    "input_sha256": d.input_sha256,
                    "output_sha256": d.output_sha256,
                    "output_format": d.output_format,
                    "transformation_id": d.transformation_id,
                    "transformation_version": d.transformation_version,
                    "parameters": dict(d.parameters),
                    "reversibility": d.reversibility,
                    "confidence": d.confidence,
                    "warnings": list(d.warnings),
                }
                for d in self.derivations
            ],
        }
