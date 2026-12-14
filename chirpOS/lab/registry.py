"""Load and query the CHIRP Laboratory technology registry.

This module indexes documented profiles. It does not demodulate signals or guess
unknown binary layouts. Classification based on metadata is deliberately advisory.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Iterable


class RegistryError(ValueError):
    """Raised when a registry is malformed or contains duplicate identifiers."""


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    family: str
    layer: str
    medium: tuple[str, ...]
    status: str
    decoder: str
    description: str
    references: tuple[str, ...]

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Profile":
        required = ("id", "name", "family", "layer", "medium", "status", "decoder", "description")
        missing = [key for key in required if key not in raw]
        if missing:
            raise RegistryError(f"profile missing required fields: {', '.join(missing)}")
        if not isinstance(raw["medium"], list) or not raw["medium"]:
            raise RegistryError(f"{raw['id']}: medium must be a non-empty list")
        return cls(
            id=str(raw["id"]), name=str(raw["name"]), family=str(raw["family"]),
            layer=str(raw["layer"]), medium=tuple(str(x) for x in raw["medium"]),
            status=str(raw["status"]), decoder=str(raw["decoder"]),
            description=str(raw["description"]),
            references=tuple(str(x) for x in raw.get("references", [])),
        )


class ProfileRegistry:
    def __init__(self, profiles: Iterable[Profile], schema_version: int = 1):
        self.schema_version = schema_version
        self._profiles: dict[str, Profile] = {}
        for profile in profiles:
            if profile.id in self._profiles:
                raise RegistryError(f"duplicate profile id: {profile.id}")
            self._profiles[profile.id] = profile

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "ProfileRegistry":
        if raw.get("schema_version") != 1:
            raise RegistryError("unsupported registry schema_version")
        items = raw.get("profiles")
        if not isinstance(items, list):
            raise RegistryError("profiles must be a list")
        return cls((Profile.from_dict(item) for item in items), raw["schema_version"])

    @classmethod
    def load(cls, path: str | Path) -> "ProfileRegistry":
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RegistryError(str(exc)) from exc
        if not isinstance(raw, dict):
            raise RegistryError("registry root must be an object")
        return cls.from_dict(raw)

    def get(self, profile_id: str) -> Profile:
        try:
            return self._profiles[profile_id]
        except KeyError as exc:
            raise KeyError(f"unknown profile: {profile_id}") from exc

    def all(self) -> tuple[Profile, ...]:
        return tuple(self._profiles[key] for key in sorted(self._profiles))

    def query(self, *, family: str | None = None, layer: str | None = None,
              medium: str | None = None, status: str | None = None) -> tuple[Profile, ...]:
        found = self.all()
        if family is not None:
            found = tuple(p for p in found if p.family == family)
        if layer is not None:
            found = tuple(p for p in found if p.layer == layer)
        if medium is not None:
            found = tuple(p for p in found if medium in p.medium)
        if status is not None:
            found = tuple(p for p in found if p.status == status)
        return found

    def metadata_candidates(self, *, medium: str | None = None,
                            family: str | None = None) -> dict[str, Any]:
        """Return candidates only; metadata is not proof of signal identity."""
        candidates = self.query(medium=medium, family=family)
        return {
            "classification": "AMBIGUOUS" if candidates else "UNKNOWN",
            "basis": "metadata-filter-only",
            "candidates": [p.id for p in candidates],
            "warning": "No waveform or payload was decoded. Select a profile explicitly and validate its frame.",
        }

    def summary(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for profile in self._profiles.values():
            counts[profile.family] = counts.get(profile.family, 0) + 1
        return dict(sorted(counts.items()))


def load_default_registry() -> ProfileRegistry:
    return ProfileRegistry.load(Path(__file__).with_name("profiles.json"))
