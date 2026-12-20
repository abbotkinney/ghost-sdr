import os
import socket
import struct
import threading

from rp13_runtime_client import RP13RuntimeClient

REQ = struct.Struct("!4sBBHQHH")
RES = struct.Struct("!4sBBHBHBBB32s")

def _exact(sock, n):
    data = bytearray()
    while len(data) < n:
        part = sock.recv(n - len(data))
        if not part:
            raise EOFError
        data.extend(part)
    return bytes(data)

def test_track_c_round_trip_uses_explicit_v1_and_no_peer_identity(tmp_path):
    path = str(tmp_path / "rp13.sock")
    seen = {}
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(path)
    listener.listen(1)

    def serve():
        conn, _ = listener.accept()
        with conn:
            header = _exact(conn, REQ.size)
            magic, version, profile, flags, now_ms, peer, size = REQ.unpack(header)
            frame = _exact(conn, size)
            seen.update(magic=magic, version=version, profile=profile, flags=flags,
                        peer=peer, frame=frame)
            digest = bytes.fromhex("11" * 32)
            response = RES.pack(b"LWS1", 1, 1, 1, 0x01, 11, 0xff, 0xff, 0, digest)
            conn.sendall(response)
        listener.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    frame = bytes.fromhex("01000000000000000000000000")
    outcome = RP13RuntimeClient(path).process_frame(frame, now_ms=1234, profile="rp13-v1")
    thread.join(timeout=2)
    assert seen == {"magic": b"LWR1", "version": 1, "profile": 1, "flags": 0,
                    "peer": 0xffff, "frame": frame}
    assert outcome.accepted is True
    assert outcome.reason.value == "APPLIED"
    assert outcome.opcode == 1
    assert outcome.node_id == 11
    assert outcome.state_digest == "11" * 32

def test_track_c_client_rejects_profile_guessing_and_non_13_byte_frames(tmp_path):
    client = RP13RuntimeClient(str(tmp_path / "missing.sock"))
    try:
        client.process_frame(b"x" * 13, now_ms=0, profile="rp13e")
        assert False, "profile must be explicit and supported"
    except ValueError:
        pass
    try:
        client.process_frame(b"x" * 12, now_ms=0, profile="rp13-v1")
        assert False, "frame length must be exact"
    except ValueError:
        pass


def test_missing_track_c_socket_fails_closed_without_in_process_fallback():
    from types import SimpleNamespace
    import ghost_hub_v3 as ghost_hub
    original_init = ghost_hub.GhostHubV3.__init__
    original_local = ghost_hub.GhostHubV3._rp13_local
    from ghost_hub_v3_track_c import _rp13_local_via_track_c
    # Importing the opt-in launcher installs class hooks; restore them here so
    # this unit test cannot contaminate the ordinary in-process regression suite.
    ghost_hub.GhostHubV3.__init__ = original_init
    ghost_hub.GhostHubV3._rp13_local = original_local

    hub = SimpleNamespace(
        _track_c_rp13=None,
        stats={"rp13_runtime_unavailable": 0},
        on_rp13=[],
        responder=None,
    )
    result = _rp13_local_via_track_c(hub, bytes.fromhex("01000000000000000000000000"))
    assert result is None
    assert hub.stats["rp13_runtime_unavailable"] == 1
