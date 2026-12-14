"""Software-only Ghost CSS byte codec.

This profile turns an opaque Chirp Bridge binary frame into deterministic
synthetic SF10 complex-IQ samples. It is a simulation/reference codec, not a
LoRa modem and not an RF capture. The source frame is preserved byte-for-byte
inside a length- and CRC-protected payload.
"""
from __future__ import annotations

import struct
import zlib

import numpy as np

from chirpOS.lab.dsp.ghost_css import (
    N,
    chirp_closed_form,
    detect_and_decode_stream,
)

MAGIC = b"GCS1"
HEADER = struct.Struct(">4sII")  # magic, payload length, CRC-32
MAX_FRAME_BYTES = 4096
ANCHOR_UP = 128
ANCHOR_DOWN = 640
SAMPLES_PER_BURST = 4 * N


class GhostCssCodecError(ValueError):
    """Invalid synthetic Ghost CSS frame or waveform."""


def _symbols_for_block(block: bytes) -> tuple[int, int, int, int]:
    if len(block) != 5:
        raise GhostCssCodecError("each codec block must contain exactly five bytes")
    value = int.from_bytes(block, "big")
    return tuple((value >> shift) & (N - 1) for shift in (30, 20, 10, 0))


def _make_burst(first: int, second: int) -> np.ndarray:
    parts = (
        chirp_closed_form(ANCHOR_UP, False),
        chirp_closed_form(first, False),
        chirp_closed_form(ANCHOR_DOWN, True),
        chirp_closed_form(second, True),
    )
    return np.concatenate(parts).astype(np.complex128, copy=False)


def encode_frame(frame: bytes) -> np.ndarray:
    """Encode one opaque binary frame as deterministic synthetic SF10 IQ."""
    if not isinstance(frame, bytes):
        raise GhostCssCodecError("frame must be bytes")
    if not 13 <= len(frame) <= MAX_FRAME_BYTES:
        raise GhostCssCodecError("frame must be 13 bytes to 4096 bytes")
    packet = HEADER.pack(MAGIC, len(frame), zlib.crc32(frame) & 0xFFFFFFFF) + frame
    padding = (-len(packet)) % 5
    packet += bytes(padding)

    bursts = []
    for offset in range(0, len(packet), 5):
        s0, s1, s2, s3 = _symbols_for_block(packet[offset:offset + 5])
        bursts.append(_make_burst(s0, s1))
        bursts.append(_make_burst(s2, s3))
    return np.concatenate(bursts)


def decode_stream(stream: np.ndarray) -> bytes:
    """Detect and decode one clean, concatenated software-generated frame."""
    samples = np.asarray(stream)
    if samples.ndim != 1 or not np.iscomplexobj(samples):
        raise GhostCssCodecError("stream must be one-dimensional complex IQ")
    if len(samples) == 0 or len(samples) % SAMPLES_PER_BURST:
        raise GhostCssCodecError("stream length must contain complete SF10 bursts")

    detections = detect_and_decode_stream(
        samples,
        anchor_up=ANCHOR_UP,
        anchor_down=ANCHOR_DOWN,
        max_detections=len(samples) // SAMPLES_PER_BURST,
    )
    expected = len(samples) // SAMPLES_PER_BURST
    if len(detections) != expected:
        raise GhostCssCodecError("missing or ambiguous synthetic CSS burst")

    symbols: list[int] = []
    for item in detections:
        symbols.extend((int(item["d0"]), int(item["d1"])))
    if len(symbols) % 4:
        raise GhostCssCodecError("decoded symbol count is not block-aligned")

    decoded = bytearray()
    for offset in range(0, len(symbols), 4):
        value = 0
        for symbol in symbols[offset:offset + 4]:
            if not 0 <= symbol < N:
                raise GhostCssCodecError("decoded symbol is outside SF10 range")
            value = (value << 10) | symbol
        decoded.extend(value.to_bytes(5, "big"))

    if len(decoded) < HEADER.size:
        raise GhostCssCodecError("decoded payload is shorter than its header")
    magic, frame_length, expected_crc = HEADER.unpack_from(decoded)
    if magic != MAGIC or not 13 <= frame_length <= MAX_FRAME_BYTES:
        raise GhostCssCodecError("invalid Ghost CSS frame header")
    end = HEADER.size + frame_length
    if end > len(decoded):
        raise GhostCssCodecError("declared frame length exceeds decoded bytes")
    frame = bytes(decoded[HEADER.size:end])
    if (zlib.crc32(frame) & 0xFFFFFFFF) != expected_crc:
        raise GhostCssCodecError("Ghost CSS payload CRC-32 mismatch")
    if any(decoded[end:]):
        raise GhostCssCodecError("non-zero trailing padding")
    return frame
