"""Language-neutral CHIRP Lab interchange record; not a radio wire format."""
from __future__ import annotations
from dataclasses import dataclass, field
import base64
import hashlib
from typing import Any, Mapping


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Transformation:
    """One explicit encoding/decoding step in an evidence chain."""
    name: str
    stage: str
    parameters: Mapping[str, Any] = field(default_factory=dict)
    input_sha256: str | None = None
    output_sha256: str | None = None
    notes: str | None = None

    def __post_init__(self):
        if not self.name.strip() or not self.stage.strip():
            raise ValueError("transformation name and stage are required")
        for digest in (self.input_sha256, self.output_sha256):
            if digest is not None and (len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)):
                raise ValueError("transformation hashes must be lowercase SHA-256 hex")


@dataclass(frozen=True)
class InterchangeRecord:
    """Portable observation preserving bytes, context, provenance and uncertainty."""
    original_bytes: bytes
    modem_id: str
    profile_id: str
    symbol_sequence: tuple[str, ...] | None = None
    sample_rate_hz: float | None = None
    signal_metadata: Mapping[str, Any] = field(default_factory=dict)
    transformations: tuple[Transformation, ...] = ()
    provenance: Mapping[str, Any] = field(default_factory=dict)
    confidence: float | None = None
    unresolved_hypotheses: tuple[str, ...] = ()
    expected_sha256: str | None = None

    def __post_init__(self):
        object.__setattr__(self, "original_bytes", bytes(self.original_bytes))
        if not self.modem_id.strip() or not self.profile_id.strip():
            raise ValueError("modem_id and profile_id are required")
        if self.sample_rate_hz is not None and self.sample_rate_hz <= 0:
            raise ValueError("sample_rate_hz must be positive when supplied")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")
        if self.expected_sha256 is not None and self.expected_sha256 != self.sha256:
            raise ValueError("original_bytes SHA-256 does not match expected_sha256")

    @property
    def sha256(self) -> str:
        return _sha256(self.original_bytes)

    def to_dict(self) -> dict[str, Any]:
        """JSON-compatible interchange; original bytes are base64, never lossy text."""
        return {
            "schema": "chirp-lab.interchange.v1",
            "original_bytes_b64": base64.b64encode(self.original_bytes).decode("ascii"),
            "original_bytes_length": len(self.original_bytes), "sha256": self.sha256,
            "symbol_sequence": list(self.symbol_sequence) if self.symbol_sequence is not None else None,
            "modem_id": self.modem_id, "profile_id": self.profile_id,
            "sample_rate_hz": self.sample_rate_hz, "signal_metadata": dict(self.signal_metadata),
            "transformations": [{"name": step.name, "stage": step.stage,
                "parameters": dict(step.parameters), "input_sha256": step.input_sha256,
                "output_sha256": step.output_sha256, "notes": step.notes}
                for step in self.transformations],
            "provenance": dict(self.provenance), "confidence": self.confidence,
            "unresolved_hypotheses": list(self.unresolved_hypotheses),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "InterchangeRecord":
        """Restore a record and verify original byte length and integrity digest."""
        if raw.get("schema") != "chirp-lab.interchange.v1":
            raise ValueError("unsupported interchange schema")
        try:
            payload = base64.b64decode(raw["original_bytes_b64"], validate=True)
        except (KeyError, ValueError) as exc:
            raise ValueError("invalid original_bytes_b64") from exc
        if len(payload) != raw.get("original_bytes_length"):
            raise ValueError("original byte length mismatch")
        steps = tuple(Transformation(**item) for item in raw.get("transformations", ()))
        return cls(original_bytes=payload, modem_id=raw["modem_id"], profile_id=raw["profile_id"],
            symbol_sequence=tuple(raw["symbol_sequence"]) if raw.get("symbol_sequence") is not None else None,
            sample_rate_hz=raw.get("sample_rate_hz"), signal_metadata=raw.get("signal_metadata", {}),
            transformations=steps, provenance=raw.get("provenance", {}), confidence=raw.get("confidence"),
            unresolved_hypotheses=tuple(raw.get("unresolved_hypotheses", ())), expected_sha256=raw.get("sha256"))
