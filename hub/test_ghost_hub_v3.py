"""End-to-end: Canoe-style client -> hub A -> TCP -> hub B (automatic Bell node) -> back."""
import asyncio, json, os, pathlib, socket, sys, tempfile
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "vendor"))
for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
    os.environ.pop(k, None)
import pytest
import websockets
import ghost_hub_v2 as v2
import ghost_hub_v3 as v3
import bell
import rp13_codec as codec


def free():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


async def mesh(tmp, with_bell=True):
    (tmp / "hello.txt").write_bytes(b"Hello from hub B, found by sigil over Ghost + RP-13.")
    (tmp / "big.bin").write_bytes(bytes(range(256)) * 12)          # 3,072 B -> constellation
    ta, tb, wa = free(), free(), free()
    A = v3.GhostHubV3(rp13_id=11, airtime_pct=10)
    A.add(v2.TcpMeshTransport(ta, [], host="127.0.0.1"))
    ws = A.add(v3.WebSocketTransportV3("127.0.0.1", wa, ["tok-" + "x" * 24], False))
    B = v3.GhostHubV3(rp13_id=22, bell_dir=str(tmp) if with_bell else None)
    B.add(v2.TcpMeshTransport(tb, [("127.0.0.1", ta)], host="127.0.0.1"))
    await A.start(); await B.start()
    for _ in range(50):
        if A.transports[0].writers:
            break
        await asyncio.sleep(0.05)
    return A, B, wa


async def canoe(wa, token="tok-" + "x" * 24):
    c = await websockets.connect(f"ws://127.0.0.1:{wa}")
    await c.send(json.dumps({"hello": "canoe", "auth": token, "rp13": True}))
    hello = json.loads(await c.recv())
    return c, hello


async def pump(c, asker, secs):
    end = asyncio.get_event_loop().time() + secs
    got = []
    while True:
        left = end - asyncio.get_event_loop().time()
        if left <= 0:
            return got
        try:
            m = await asyncio.wait_for(c.recv(), left)
        except asyncio.TimeoutError:
            return got
        if isinstance(m, bytes):
            assert len(m) == 13 and codec.decode(m, strict=False)   # bare canonical RP-13 only
            got.append(m); asker.hear(m, 1000)


def run(coro):
    return asyncio.run(asyncio.wait_for(coro, 20))


def test_ring_across_hubs_gets_verified_answer(tmp_path):
    async def go():
        A, B, wa = await mesh(tmp_path)
        c, hello = await canoe(wa)
        assert hello == {"mode": "tx", "rp13": True, "rp13_id": 11}
        me = bell.Asker(100)
        B.bell_beacon()
        await pump(c, me, 0.5)
        assert 22 in me.known
        s = bell.sigil(b"Hello from hub B, found by sigil over Ghost + RP-13.")
        await c.send(me.ring(s, 1000))
        await pump(c, me, 1.0)
        (r,) = me.settle(10**9, force=True)
        await c.close()
        return r, B.stats
    r, stats = run(go())
    assert r.outcomes == {22: "HAVE"} and r.content.startswith(b"Hello from hub B")
    assert stats["bell_answers"] >= 1


def test_unknown_sigil_is_a_none_answer(tmp_path):
    async def go():
        A, B, wa = await mesh(tmp_path)
        c, _ = await canoe(wa)
        me = bell.Asker(100); B.bell_beacon(); await pump(c, me, 0.4)
        await c.send(me.ring("Z0Z0Z0", 1000)); await pump(c, me, 0.8)
        (r,) = me.settle(10**9, force=True); await c.close(); return r
    assert run(go()).outcomes == {22: "NONE"}


def test_constellation_over_the_hubs(tmp_path):
    async def go():
        A, B, wa = await mesh(tmp_path)
        c, _ = await canoe(wa)
        me = bell.Asker(100); B.bell_beacon(); await pump(c, me, 0.4)
        root, _ = bell.constellation(bytes(range(256)) * 12)
        await c.send(me.ring(root, 1000)); await pump(c, me, 0.8)
        manifest = me.settle(10**9, force=True)[0].content.decode().split()
        data = b""
        for s in manifest[2:]:
            await c.send(me.ring(s, 1000)); await pump(c, me, 1.0)
            data += me.settle(10**9, force=True)[0].content
        await c.close(); return data
    assert run(go()) == bytes(range(256)) * 12


def test_rx_only_client_cannot_ring(tmp_path):
    async def go():
        A, B, wa = await mesh(tmp_path)
        c, hello = await canoe(wa, token="wrong")
        me = bell.Asker(100)
        await c.send(me.ring("Z0Z0Z0", 1000)); await pump(c, me, 0.5)
        await c.close(); return hello, A.stats
    hello, stats = run(go())
    assert hello["mode"] == "rx" and stats["ws_tx_denied"] == 1


def test_malformed_rp13_is_never_carried(tmp_path):
    async def go():
        A, B, wa = await mesh(tmp_path, with_bell=False)
        bad = bytes([0x7F]) + bytes(12)                            # unknown opcode
        A.originate(bad)
        A.originate(v2.pack_frame(v3.FLAG_RP13, 1, 4, A.node_id, v2.BROADCAST, bad))
        await asyncio.sleep(0.3)
        return A.stats, B.stats
    a, b = run(go())
    assert a["rp13_bad"] == 2 and b["rp13_rx"] == 0


def test_legacy_ghost_frames_still_flow(tmp_path):
    async def go():
        got = []
        A, B, wa = await mesh(tmp_path, with_bell=False)
        B.on_message = lambda s, d, body, pr: got.append(body)
        A.send_message(v2.BROADCAST, b"old-style chirp still works")
        await asyncio.sleep(0.3)
        return got
    assert run(go()) == [b"old-style chirp still works"]


def test_refuses_open_binds():
    with pytest.raises(SystemExit):
        v3.main(["--tcp-host", "0.0.0.0"])
    with pytest.raises(SystemExit):
        v3.main(["--rp13-id", "0"])


class LoopPort:
    """A fake chirpOS packet transport: two ends of one air."""
    def __init__(self, inbox, outbox, size=64):
        self.inbox, self.outbox, self.max_packet_size = inbox, outbox, size
    def send_packet(self, b): self.outbox.append(bytes(b))
    def receive_packet(self): return self.inbox.pop(0) if self.inbox else None


def test_ring_over_a_chirpos_packet_transport(tmp_path):
    (tmp_path / "x.txt").write_bytes(b"over chirpOS air")
    async def go():
        air_ab, air_ba = [], []
        A = v3.GhostHubV3(rp13_id=11, airtime_pct=100); B = v3.GhostHubV3(rp13_id=22, bell_dir=str(tmp_path), airtime_pct=100)
        A.add(v3.ChirpOSPacketTransport(LoopPort(air_ba, air_ab), allow_tx=True))
        B.add(v3.ChirpOSPacketTransport(LoopPort(air_ab, air_ba), allow_tx=True))
        heard = []
        A.on_rp13.append(lambda fr, out: heard.append(fr))
        await A.start(); await B.start()
        me = bell.Asker(100)
        B.bell_beacon(); await asyncio.sleep(0.6)
        for fr in heard: me.hear(fr, 1000)
        heard.clear()
        A.originate(me.ring(bell.sigil(b"over chirpOS air"), 1000)); await asyncio.sleep(1.2)
        for fr in heard: me.hear(fr, 1000)
        return me.settle(10**9, force=True)[0]
    r = run(go())
    assert r.outcomes == {22: "HAVE"} and r.content == b"over chirpOS air"


def test_chirpos_transmit_is_off_by_default():
    async def go():
        out = []
        A = v3.GhostHubV3(rp13_id=11)
        t = A.add(v3.ChirpOSPacketTransport(LoopPort([], out)))
        await A.start(); A.originate(codec.pack_hello(11, 0, 0, 1)); await asyncio.sleep(0.2)
        return out, A.stats
    out, stats = run(go())
    assert out == [] and stats["chirpos_tx_blocked"] >= 1
