"""Version-1 Canoe binary observation envelope.

This is a local gateway API format, not an RF wire format. JSON control/status
messages are separate WebSocket text messages.
"""
from __future__ import annotations

import struct
from typing import Any

OBSERVATION_TYPE = 0x01
_HEADER = struct.Struct(">BQIiHB")
HEADER_SIZE = _HEADER.size
MAX_PAYLOAD = 255


class CanoeWireError(ValueError):
    """Malformed or out-of-range Canoe binary message."""


def pack_observation(
    timestamp_ms: int,
    frequency_khz: int,
    cfo_milli_bins: int,
    psr_x100: int,
    payload: bytes,
) -> bytes:
    """Pack one 0x01 observation (20-byte header plus up to 255 raw bytes)."""
    if not isinstance(payload, bytes):
        raise CanoeWireError("payload must be bytes")
    if len(payload) > MAX_PAYLOAD:
        raise CanoeWireError("payload exceeds one-byte length field")
    values = (
        ("timestamp_ms", timestamp_ms, 0, 0xFFFFFFFFFFFFFFFF),
        ("frequency_khz", frequency_khz, 0, 0xFFFFFFFF),
        ("cfo_milli_bins", cfo_milli_bins, -0x80000000, 0x7FFFFFFF),
        ("psr_x100", psr_x100, 0, 0xFFFF),
    )
    for name, value, low, high in values:
        if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
            raise CanoeWireError(f"{name} must be an integer in [{low}, {high}]")
    return _HEADER.pack(
        OBSERVATION_TYPE, timestamp_ms, frequency_khz, cfo_milli_bins,
        psr_x100, len(payload),
    ) + payload


def unpack_observation(frame: bytes) -> dict[str, Any]:
    """Decode exactly one complete 0x01 observation; trailing bytes are rejected."""
    if not isinstance(frame, bytes):
        raise CanoeWireError("frame must be bytes")
    if len(frame) < HEADER_SIZE:
        raise CanoeWireError("frame shorter than 20-byte observation header")
    msg_type, timestamp_ms, frequency_khz, cfo_milli_bins, psr_x100, payload_len = (
        _HEADER.unpack(frame[:HEADER_SIZE])
    )
    if msg_type != OBSERVATION_TYPE:
        raise CanoeWireError(f"unsupported message type 0x{msg_type:02X}")
    expected = HEADER_SIZE + payload_len
    if len(frame) != expected:
        raise CanoeWireError(f"frame length {len(frame)} does not equal declared length {expected}")
    return {
        "type": msg_type,
        "timestamp_ms": timestamp_ms,
        "frequency_khz": frequency_khz,
        "cfo_milli_bins": cfo_milli_bins,
        "psr_x100": psr_x100,
        "payload": frame[HEADER_SIZE:],
    }
