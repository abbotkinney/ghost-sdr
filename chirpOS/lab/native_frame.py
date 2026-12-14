"""Layer 1 canonical binary envelope for Ghost-SDR.

This is an application-level byte representation, not a PHY or transport frame.
"""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass
from enum import IntEnum

NATIVE_MAGIC = 0x47
NATIVE_VERSION = 0x01
HEADER_STRUCT = struct.Struct(">BBHHIBB")
HEADER_SIZE = HEADER_STRUCT.size
MAX_PAYLOAD_BYTES = 255


class NativeMessageType(IntEnum):
    TELEMETRY_SHORT = 0x01
    COMMAND_SHORT = 0x02
    OCTP_BULK_REF = 0x03
    TEDS_CAPABILITY = 0x04


class NativeFrameError(ValueError):
    """Invalid canonical native frame."""


@dataclass(frozen=True)
class NativeFrame:
    msg_type: NativeMessageType
    node_id: int
    session_epoch: int
    payload: bytes
    version: int = NATIVE_VERSION
    reserved: int = 0

    def __post_init__(self) -> None:
        if isinstance(self.msg_type, bool) or not isinstance(self.msg_type, int):
            raise NativeFrameError("msg_type must be an integer message type")
        try:
            normalized_type = NativeMessageType(self.msg_type)
        except ValueError as exc:
            raise NativeFrameError(f"Unknown message type: {self.msg_type!r}") from exc
        object.__setattr__(self, "msg_type", normalized_type)
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version != NATIVE_VERSION:
            raise NativeFrameError(f"Unsupported version: {self.version}")
        if isinstance(self.node_id, bool) or not isinstance(self.node_id, int) or not 0 <= self.node_id <= 0xFFFF:
            raise NativeFrameError("node_id must fit uint16")
        if isinstance(self.session_epoch, bool) or not isinstance(self.session_epoch, int) or not 0 <= self.session_epoch <= 0xFFFFFFFF:
            raise NativeFrameError("session_epoch must fit uint32")
        if isinstance(self.reserved, bool) or not isinstance(self.reserved, int) or self.reserved != 0:
            raise NativeFrameError("reserved byte must be integer zero")
        if not isinstance(self.payload, bytes) or len(self.payload) > MAX_PAYLOAD_BYTES:
            raise NativeFrameError("payload must be bytes of length 0..255")

    def to_bytes(self) -> bytes:
        return HEADER_STRUCT.pack(
            NATIVE_MAGIC, self.version, int(self.msg_type), self.node_id,
            self.session_epoch, self.reserved, len(self.payload)
        ) + self.payload

    @property
    def sha256_hex(self) -> str:
        return hashlib.sha256(self.to_bytes()).hexdigest()

    @classmethod
    def from_bytes(cls, raw: bytes) -> "NativeFrame":
        if not isinstance(raw, bytes) or len(raw) < HEADER_SIZE:
            raise NativeFrameError("frame shorter than canonical header")
        magic, version, msg_type, node_id, epoch, reserved, payload_len = (
            HEADER_STRUCT.unpack(raw[:HEADER_SIZE])
        )
        if magic != NATIVE_MAGIC:
            raise NativeFrameError(f"invalid magic: 0x{magic:02x}")
        if len(raw) != HEADER_SIZE + payload_len:
            raise NativeFrameError("declared payload length does not match frame length")
        return cls(
            msg_type=msg_type, node_id=node_id, session_epoch=epoch,
            payload=raw[HEADER_SIZE:], version=version, reserved=reserved
        )


VECTOR_TELEMETRY = NativeFrame(
    NativeMessageType.TELEMETRY_SHORT, 0x0042, 1, bytes.fromhex("6cea")
)
VECTOR_COMMAND = NativeFrame(
    NativeMessageType.COMMAND_SHORT, 0x0107, 10, bytes.fromhex("deadbe")
)
