"""Layer 2/3 deterministic symbol-packing reference adapters.

IMPORTANT: These are ideal-channel software packing fixtures. They do not
implement or claim LoRa CSS waveform generation, acoustic transducers/FSK
waveforms, or optical pulse timing/detection. Those require separate PHY
adapters and measured/reference waveform vectors.
"""
from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Any, Mapping


MAX_ADAPTER_BYTES = 0xFFFF


def _freeze_metadata(value: Any) -> Any:
    """Recursively freeze metadata so a frozen frame cannot be mutated indirectly."""
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_metadata(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_metadata(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze_metadata(item) for item in value)
    return value


class IQPolarity(str, Enum):
    NORMAL = "normal"
    INVERTED = "inverted"
    MIXED_2UP_2DN = "mixed_2up_2dn"
    NOT_APPLICABLE = "n/a"


@dataclass(frozen=True)
class MediumFrame:
    medium: str
    phy_profile: str
    representation: str
    data: tuple[int, ...]
    iq_polarity: IQPolarity = IQPolarity.NOT_APPLICABLE
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not all(isinstance(v, str) and v for v in (
            self.medium, self.phy_profile, self.representation
        )):
            raise ValueError("medium, phy_profile and representation are required")
        if not isinstance(self.data, tuple) or any(
            isinstance(v, bool) or not isinstance(v, int) or v < 0 for v in self.data
        ):
            raise ValueError("reference frame data must be a tuple of non-negative integers")
        try:
            polarity = IQPolarity(self.iq_polarity)
        except ValueError as exc:
            raise ValueError("unknown IQ polarity label") from exc
        object.__setattr__(self, "iq_polarity", polarity)
        if not isinstance(self.metadata, Mapping):
            raise ValueError("metadata must be a mapping")
        object.__setattr__(self, "metadata", _freeze_metadata(self.metadata))


@dataclass(frozen=True)
class TransformationRecord:
    original_sha256: str
    recovered_sha256: str
    medium: str
    phy_profile: str
    iq_polarity: IQPolarity
    symbols: tuple[int, ...]
    steps: tuple[str, ...]
    fec_corrected_errors: int = 0
    provenance: str = "ideal_software_symbol_packing_reference"
    unresolved_assumptions: tuple[str, ...] = ()

    @property
    def hash_match(self) -> bool:
        """Compare a frame-carried source-digest claim with recovered bytes.

        This is a consistency check, not authenticated provenance: metadata travels
        with the reference frame and can be replaced by its producer.
        """
        return self.original_sha256 == self.recovered_sha256


class MediumAdapter(ABC):
    @abstractmethod
    def encode(self, native_bytes: bytes) -> MediumFrame:
        raise NotImplementedError

    @abstractmethod
    def decode(self, frame: MediumFrame) -> tuple[bytes, TransformationRecord]:
        raise NotImplementedError


def _bytes_to_symbols(data: bytes, bits_per_symbol: int) -> tuple[int, ...]:
    if not isinstance(data, bytes) or len(data) > MAX_ADAPTER_BYTES:
        raise ValueError(f"input must be bytes of length 0..{MAX_ADAPTER_BYTES}")
    if not 1 <= bits_per_symbol <= 16:
        raise ValueError("bits_per_symbol must be 1..16")
    # A uint16 length is required: a valid Layer 1 frame can be 12 + 255 = 267 bytes.
    framed = len(data).to_bytes(2, "big") + data
    bit_count = len(framed) * 8
    symbol_count = (bit_count + bits_per_symbol - 1) // bits_per_symbol
    padded_count = symbol_count * bits_per_symbol
    value = int.from_bytes(framed, "big") << (padded_count - bit_count)
    mask = (1 << bits_per_symbol) - 1
    return tuple(
        (value >> (bits_per_symbol * (symbol_count - 1 - i))) & mask
        for i in range(symbol_count)
    )


def _symbols_to_bytes(symbols: tuple[int, ...], bits_per_symbol: int) -> bytes:
    if not isinstance(symbols, tuple) or not symbols:
        raise ValueError("symbol stream must be a non-empty tuple")
    if not 1 <= bits_per_symbol <= 16:
        raise ValueError("bits_per_symbol must be 1..16")
    limit = 1 << bits_per_symbol
    if any(not isinstance(s, int) or not 0 <= s < limit for s in symbols):
        raise ValueError("symbol outside configured radix")
    value = 0
    for symbol in symbols:
        value = (value << bits_per_symbol) | symbol
    total_bits = len(symbols) * bits_per_symbol
    if total_bits < 16:
        raise ValueError("missing uint16 length prefix")

    # Read the prefix before removing padding. Padding can span a whole byte
    # (or more generally bits_per_symbol - 1 bits), so total_bits % 8 is
    # not a reliable way to infer its length.
    declared_length = (value >> (total_bits - 16)) & 0xFFFF
    expected_bits = (2 + declared_length) * 8
    pad_bits = total_bits - expected_bits
    if pad_bits < 0 or pad_bits >= bits_per_symbol:
        raise ValueError("symbol stream length does not match embedded byte length")
    if pad_bits and value & ((1 << pad_bits) - 1):
        raise ValueError("non-zero trailing pad bits")
    raw = (value >> pad_bits).to_bytes(2 + declared_length, "big")
    return raw[2:]


class _RadixReferenceAdapter(MediumAdapter):
    medium = ""
    representation = ""
    bits_per_symbol = 0
    step_name = ""

    def __init__(self, profile: str, polarity: IQPolarity = IQPolarity.NOT_APPLICABLE):
        self.phy_profile = profile
        self.iq_polarity = polarity

    def _map_encode(self, symbols: tuple[int, ...]) -> tuple[int, ...]:
        return symbols

    def _map_decode(self, symbols: tuple[int, ...]) -> tuple[int, ...]:
        return symbols

    def encode(self, native_bytes: bytes) -> MediumFrame:
        symbols = self._map_encode(_bytes_to_symbols(native_bytes, self.bits_per_symbol))
        return MediumFrame(
            self.medium, self.phy_profile, self.representation, symbols,
            self.iq_polarity, {"original_sha256": hashlib.sha256(native_bytes).hexdigest(),
                               "bits_per_symbol": self.bits_per_symbol}
        )

    def decode(self, frame: MediumFrame) -> tuple[bytes, TransformationRecord]:
        if (frame.medium, frame.phy_profile, frame.representation) != (
            self.medium, self.phy_profile, self.representation
        ):
            raise ValueError("medium frame does not match adapter profile")
        symbols = self._map_decode(frame.data)
        recovered = _symbols_to_bytes(symbols, self.bits_per_symbol)
        digest = hashlib.sha256(recovered).hexdigest()
        original_digest = frame.metadata.get("original_sha256")
        if not isinstance(original_digest, str):
            original_digest = ""
        record = TransformationRecord(
            original_sha256=original_digest,
            recovered_sha256=digest,
            medium=self.medium,
            phy_profile=self.phy_profile,
            iq_polarity=frame.iq_polarity,
            symbols=frame.data,
            steps=(self.step_name, f"unpack_msb_{self.bits_per_symbol}bit_symbols"),
            unresolved_assumptions=("ideal noiseless symbol channel; no waveform or timing model",)
        )
        return recovered, record


class CSSReferenceAdapter(_RadixReferenceAdapter):
    """SF-sized symbol packing fixture, not a LoRa CSS modem."""
    medium = "css_rf"
    representation = "symbols"
    step_name = "ideal_css_symbol_index_mapping"

    def __init__(self, phy_profile: str = "2up2dn", sf: int = 10):
        if phy_profile not in ("2up2dn", "4up") or not 5 <= sf <= 12:
            raise ValueError("unsupported CSS reference profile or spreading factor")
        self.sf = sf
        polarity = IQPolarity.MIXED_2UP_2DN if phy_profile == "2up2dn" else IQPolarity.NORMAL
        super().__init__(phy_profile, polarity)

    @property
    def bits_per_symbol(self) -> int:
        return self.sf

    def _map_encode(self, symbols: tuple[int, ...]) -> tuple[int, ...]:
        if self.phy_profile != "2up2dn":
            return symbols
        mask = (1 << self.sf) - 1
        return tuple(((-s) & mask) if i % 2 else s for i, s in enumerate(symbols))

    def _map_decode(self, symbols: tuple[int, ...]) -> tuple[int, ...]:
        return self._map_encode(symbols)


class AcousticReferenceAdapter(_RadixReferenceAdapter):
    """Tone-index packing fixture; not an acoustic waveform modem."""
    medium = "acoustic"
    representation = "tones"
    step_name = "ideal_acoustic_tone_index_mapping"

    def __init__(self, phy_profile: str = "fsk"):
        if phy_profile not in ("fsk", "chirp"):
            raise ValueError("unsupported acoustic reference profile")
        self.bits_per_symbol = 4 if phy_profile == "fsk" else 8
        super().__init__(phy_profile)


class OpticalReferenceAdapter(_RadixReferenceAdapter):
    """Pulse-slot packing fixture; not an optical waveform modem."""
    medium = "optical"
    representation = "pulses"
    step_name = "ideal_optical_slot_index_mapping"

    def __init__(self, phy_profile: str = "ppm"):
        if phy_profile not in ("ook", "ppm"):
            raise ValueError("unsupported optical reference profile")
        self.bits_per_symbol = 1 if phy_profile == "ook" else 4
        super().__init__(phy_profile)
