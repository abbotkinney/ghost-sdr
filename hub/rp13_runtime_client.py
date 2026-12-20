"""Strict client for the Track C canonical RP13 runtime (LWR1/LWS1)."""
from __future__ import annotations
import socket
import struct
from types import SimpleNamespace

_REQ = struct.Struct("!4sBBHQHH")
_RES = struct.Struct("!4sBBHBHBBB32s")
_REASON = {
    1: "APPLIED",
    2: "malformed_frame",
    3: "invalid_v1_frame_length",
    4: "unsupported_v1_version",
    5: "unknown_profile",
    6: "profile_below_peer_minimum",
    7: "protected_profile_not_installed",
    8: "protected_profile_rejected",
}

def _exact(sock, size):
    data = bytearray()
    while len(data) < size:
        part = sock.recv(size - len(data))
        if not part:
            raise ConnectionError("Track C RP13 runtime closed IPC stream")
        data.extend(part)
    return bytes(data)

class RP13RuntimeClient:
    """Calls Track C over a local Unix socket; no network/radio access."""

    def __init__(self, path="/run/lweb/rp13.sock", timeout=2.0):
        self.path = path
        self.timeout = float(timeout)

    def process_frame(self, frame, *, now_ms, profile="rp13-v1"):
        if profile != "rp13-v1":
            raise ValueError("Ghost Hub v3 currently supports only explicit rp13-v1")
        raw = bytes(frame)
        if len(raw) != 13:
            raise ValueError("Ghost Hub v3 RP13 lane requires exactly 13 bytes")
        if not 0 <= int(now_ms) <= 0xffffffffffffffff:
            raise ValueError("monotonic timestamp out of range")
        # No transport-derived peer identity is asserted by this adapter.
        request = _REQ.pack(b"LWR1", 1, 1, 0, int(now_ms), 0xffff, len(raw)) + raw
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(self.timeout)
            sock.connect(self.path)
            sock.sendall(request)
            header = _exact(sock, _RES.size)
            fields = _RES.unpack(header)
            detail_len = fields[8]
            if detail_len > 64:
                raise ValueError("invalid Track C response detail length")
            payload = header + _exact(sock, detail_len)
        magic, version, accepted, code, opcode, node, page, slot, n, digest = _RES.unpack_from(payload)
        if magic != b"LWS1" or version != 1 or accepted not in (0, 1) or n > 64 or len(payload) != _RES.size + n:
            raise ValueError("invalid Track C LWS1 response")
        detail = payload[_RES.size:].decode("ascii", "replace")
        reason = _REASON.get(code, f"runtime_reason_{code}")
        if detail and code not in _REASON:
            reason = detail
        # Match the small outcome surface Ghost Hub's callbacks already consume.
        return SimpleNamespace(
            accepted=bool(accepted),
            reason=SimpleNamespace(value=reason),
            opcode=None if opcode == 255 else opcode,
            node_id=None if node == 65535 else node,
            page_id=None if page == 255 else page,
            slot_id=None if slot == 255 else slot,
            state_digest=digest.hex(),
            detail=detail,
        )
