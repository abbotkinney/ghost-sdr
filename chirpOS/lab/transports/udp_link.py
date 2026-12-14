"""Raw UDP transport for opaque Chirp Bridge application frames.

A UDP datagram contains the existing 13-byte Chirp Bridge header followed by
its opaque binary body. This module adds no wrapper, JSON, COBS, or new opcode.
It is a software transport for trusted local/test networks, not a secure
radio link or an authorization mechanism.
"""
from __future__ import annotations

import socket
from dataclasses import dataclass
from typing import Optional, Tuple

MIN_FRAME_BYTES = 13
MAX_DATAGRAM_BYTES = 1200
Address = Tuple[str, int]


class UdpFrameError(ValueError):
    """Invalid or incomplete Chirp Bridge UDP datagram."""


@dataclass(frozen=True)
class ReceivedFrame:
    frame: bytes
    peer: Address


def validate_frame(frame: bytes, *, maximum: int = MAX_DATAGRAM_BYTES) -> bytes:
    if not isinstance(frame, bytes):
        raise UdpFrameError("frame must be bytes")
    if len(frame) < MIN_FRAME_BYTES:
        raise UdpFrameError("frame is shorter than the 13-byte Chirp Bridge header")
    if len(frame) > maximum:
        raise UdpFrameError("frame exceeds the configured UDP datagram limit")
    return frame


class UdpFrameLink:
    """Small blocking UDP endpoint; datagrams are preserved byte-for-byte."""

    def __init__(
        self,
        bind: Address = ("127.0.0.1", 0),
        *,
        peer: Optional[Address] = None,
        maximum: int = MAX_DATAGRAM_BYTES,
    ) -> None:
        if not MIN_FRAME_BYTES <= maximum <= MAX_DATAGRAM_BYTES:
            raise ValueError("maximum must be between 13 and 1200 bytes")
        self.maximum = maximum
        self.peer = peer
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind(bind)

    @property
    def address(self) -> Address:
        host, port = self.socket.getsockname()[:2]
        return str(host), int(port)

    def send(self, frame: bytes, peer: Optional[Address] = None) -> int:
        payload = validate_frame(frame, maximum=self.maximum)
        destination = peer or self.peer
        if destination is None:
            raise UdpFrameError("no UDP peer is configured")
        sent = self.socket.sendto(payload, destination)
        if sent != len(payload):
            raise UdpFrameError("UDP send did not preserve the complete datagram")
        return sent

    def receive(self, timeout_s: Optional[float] = None) -> ReceivedFrame:
        self.socket.settimeout(timeout_s)
        payload, address = self.socket.recvfrom(self.maximum + 1)
        if len(payload) > self.maximum:
            raise UdpFrameError("received UDP datagram exceeds the configured limit")
        validate_frame(payload, maximum=self.maximum)
        return ReceivedFrame(payload, (str(address[0]), int(address[1])))

    def close(self) -> None:
        self.socket.close()

    def __enter__(self) -> "UdpFrameLink":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()
