"""Small adapter contract for protocol-specific decoders."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class DecoderUnavailable(RuntimeError):
    """Raised when a profile has no installed decoder implementation."""


@dataclass(frozen=True)
class DecodeResult:
    profile_id: str
    valid: bool
    raw: bytes
    decoded: Any = None
    warnings: tuple[str, ...] = ()


class DecoderAdapter(Protocol):
    profile_id: str

    def decode(self, payload: bytes) -> DecodeResult:
        """Decode bytes for exactly one profile; never auto-switch profiles."""
        ...
