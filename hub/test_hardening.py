"""Hub hardening tests (2026-12-19): nonce counter, replay window, reassembly caps,
authenticated hub links, WebSocket origin gate, BLE receive-only, key files."""
import asyncio, json, os, stat, struct, sys, tempfile, pathlib
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import ghost_hub_v2 as v2

KEY = bytes(range(32))


def test_counter_never_reused_across_restarts(tmp_path):
    st = str(tmp_path / "s.json")
    a = v2.GhostCrypto(KEY, state_path=st)
    used = {struct.unpack("!I", a.seal(0, 1, 1, 2, b"x")[:4])[0] for _ in range(5)}
    b = v2.GhostCrypto(KEY, state_path=st)            # "crash" and restart
    nxt = struct.unpack("!I", b.seal(0, 1, 1, 2, b"x")[:4])[0]
    assert nxt > max(used)
    assert stat.S_IMODE(os.stat(st).st_mode) == 0o600


def test_replay_window_survives_restart(tmp_path):
    tx = v2.GhostCrypto(KEY, state_path=str(tmp_path / "tx.json"))
    rx_path = str(tmp_path / "rx.json")
    blob = tx.seal(0, 1, 7, 9, b"hello")
    rx = v2.GhostCrypto(KEY, state_path=rx_path)
    assert rx.open(0, 1, 7, 9, blob) == b"hello"
    rx._save(force=True)
    rx2 = v2.GhostCrypto(KEY, state_path=rx_path)       # restart
    assert rx2.open(0, 1, 7, 9, blob) is None             # recorded frame replayed after restart


def test_other_key_gets_its_own_state(tmp_path):
    st = str(tmp_path / "s.json")
    a = v2.GhostCrypto(KEY, state_path=st); [a.seal(0, 1, 1, 2, b"x") for _ in range(3)]
    b = v2.GhostCrypto(bytes(32), state_path=st)
    assert b.replay == {}


def test_reassembly_rejects_bad_index_and_caps_memory():
    r = v2.Reassembler()
    bad = {"flags": v2.FLAG_FRAGMENTED, "src_id": 1, "dst_id": 2, "mod_hint": (5 << 4) | 1,
           "payload": struct.pack("!HB", 1, 2) + b"zz"}
    assert r.add(bad) is None and not r.parts                       # index 5 of 2
    for i in range(20):                                              # one sender, many open messages
        r.add({"flags": v2.FLAG_FRAGMENTED, "src_id": 1, "dst_id": 2, "mod_hint": 1,
               "payload": struct.pack("!HB", i, 3) + b"a"})
    assert len(r.parts) == v2.Reassembler.MAX_PER_SRC


def test_tcp_link_needs_key_off_loopback():
    with pytest.raises(ValueError):
        v2.TcpMeshTransport(9, host="10.0.0.5")
    v2.TcpMeshTransport(9, host="10.0.0.5", link_key=os.urandom(32))


class Sink:
    def __init__(self): self.got = []; self.stats = __import__("collections").Counter()
    def on_frame(self, f, t, meta): self.got.append(f)


def _run(coro):
    return asyncio.run(coro)


def _free_port():
    import socket
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def test_authenticated_link_delivers_and_rejects_forgery():
    async def go():
        k = os.urandom(32); pa = _free_port()
        A = v2.TcpMeshTransport(pa, host="127.0.0.1", link_key=k); A.hub = Sink()
        A.deliver = lambda f, **m: A.hub.got.append(f)
        await A.start()
        B = v2.TcpMeshTransport(_free_port(), [("127.0.0.1", pa)], host="127.0.0.1", link_key=k); B.hub = Sink()
        B.deliver = lambda f, **m: None
        await B.start(); await asyncio.sleep(0.4)
        await B.send(b"\x01" * 20); await asyncio.sleep(0.2)
        assert A.hub.got == [b"\x01" * 20]
        # forger with the wrong key: link dropped, nothing delivered
        r, w = await asyncio.open_connection("127.0.0.1", pa)
        await r.readexactly(16); w.write(os.urandom(16))
        body = b"\x02" * 20 + os.urandom(12); w.write(struct.pack("!H", len(body)) + body); await w.drain()
        await asyncio.sleep(0.2)
        assert A.hub.got == [b"\x01" * 20] and A.hub.stats["tcp_auth_fail"] == 1
    _run(go())


def test_ws_origin_gate_and_token():
    t = v2.WebSocketTransport(tx_tokens=["s3cret-token"], origins=["https://raw.githack.com"])
    assert t._origin_ok(None) and t._origin_ok("http://localhost:5173") and t._origin_ok("https://raw.githack.com")
    assert not t._origin_ok("https://evil.example") and not t._origin_ok("http://localhost.evil.example")
    assert t._tx_ok("s3cret-token") and not t._tx_ok("wrong") and not t._tx_ok(None) and not t._tx_ok("")


def test_ws_server_refuses_foreign_origin():
    websockets = pytest.importorskip("websockets")
    async def go():
        port = _free_port(); t = v2.WebSocketTransport("127.0.0.1", port); t.hub = Sink()
        await t.start()
        from websockets.asyncio.client import connect
        async with connect(f"ws://127.0.0.1:{port}", origin="http://localhost") as ws:
            await ws.send(json.dumps({"hello": 1})); assert json.loads(await ws.recv())["mode"] == "rx"
        with pytest.raises(Exception):
            async with connect(f"ws://127.0.0.1:{port}", origin="https://evil.example") as ws:
                await ws.send(json.dumps({"hello": 1})); await ws.recv()
        assert t.hub.stats["ws_origin_denied"] == 1
    _run(go())


def test_ble_is_receive_only_by_default():
    b = v2.BleTransport(); b.hub = Sink(); sent = []
    b.hub.originate = lambda f, source=None: sent.append(f)
    b._write(bytearray(b"\x01" * 25)); assert sent == [] and b.hub.stats["ble_tx_denied"] == 1
    b2 = v2.BleTransport(allow_tx=True); b2.hub = b.hub; b2._write(bytearray(b"\x01" * 25)); assert len(sent) == 1


def test_key_file_must_be_private(tmp_path):
    p = tmp_path / "k"; p.write_text(KEY.hex()); os.chmod(p, 0o644)
    with pytest.raises(SystemExit):
        v2.read_secret_file(str(p), "channel key")
    os.chmod(p, 0o600); assert v2.read_secret_file(str(p), "channel key") == KEY
