"""Phone peer lane: a phone on hub A reaches a phone on hub B (over the authenticated hub link)
and the LoRa radio on hub A, with one identical frame on every lane (only TTL changes per hop).
The phone side is the real phone-peer.js running in Node."""
import asyncio, json, os, pathlib, shutil, socket, subprocess, sys
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import ghost_hub_v2 as v2

HERE = pathlib.Path(__file__).parent


def port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class FakeRadio(v2.Transport):
    name, is_radio = "radio", True
    def __init__(self): self.sent = []
    async def send(self, frame): self.sent.append(frame)


NODE_SCRIPT = r"""
import { connectPhonePeer } from "%s";
const key = Uint8Array.from(Buffer.from(process.argv[3], "hex"));
const got = [];
const p = await connectPhonePeer(process.argv[2], key, { node: 7, onFrame: (f) => got.push(Buffer.from(f).toString("hex")) });
if (process.argv[4]) await p.send(Uint8Array.from(Buffer.from(process.argv[4], "hex")));
await new Promise((r) => setTimeout(r, 1500));
console.log(JSON.stringify(got)); p.close(); process.exit(0);
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_phone_to_phone_across_hubs_and_radio(tmp_path):
    script = tmp_path / "phone.mjs"
    script.write_text(NODE_SCRIPT % (HERE / "phone-peer.js").as_posix())
    key, link = os.urandom(32), os.urandom(32)

    async def go():
        pa, pb, ta = port(), port(), port()
        A = v2.GhostHubV2(node_id=1); B = v2.GhostHubV2(node_id=2)
        radio = A.add(FakeRadio())
        A.add(v2.TcpMeshTransport(ta, host="127.0.0.1", link_key=link))
        B.add(v2.TcpMeshTransport(port(), [("127.0.0.1", ta)], host="127.0.0.1", link_key=link))
        A.add(v2.PhonePeerTransport("127.0.0.1", pa, key)); B.add(v2.PhonePeerTransport("127.0.0.1", pb, key))
        await A.start(); await B.start(); await asyncio.sleep(0.5)
        frame = v2.pack_frame(v2.FLAG_PUBLIC_CHIRP, 1, 4, 0xABCD0007, v2.BROADCAST, b"hello from phone A")
        listener = await asyncio.create_subprocess_exec("node", str(script), f"ws://127.0.0.1:{pb}", key.hex(),
                                                       stdout=asyncio.subprocess.PIPE)
        await asyncio.sleep(0.6)
        sender = await asyncio.create_subprocess_exec("node", str(script), f"ws://127.0.0.1:{pa}", key.hex(), frame.hex(),
                                                     stdout=asyncio.subprocess.PIPE)
        out_b = json.loads((await listener.communicate())[0]); await sender.communicate()
        await asyncio.sleep(0.5)
        return frame, out_b, radio.sent, A.stats, B.stats

    frame, got_b, radio_sent, sa, sb = asyncio.run(go())
    # hub A relays at TTL 3 (to LoRa and hub B); hub B relays at TTL 2 to phone B. Nothing else changes.
    assert got_b == [v2.with_ttl(frame, 2).hex()]
    assert radio_sent and radio_sent[0] == v2.with_ttl(frame, 3)
    assert v2.dedup_key(radio_sent[0]) == v2.dedup_key(frame)
    assert sa["phone_peers"] == 1 and sb["phone_peers"] == 1


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_wrong_key_phone_is_dropped(tmp_path):
    script = tmp_path / "phone.mjs"
    script.write_text(NODE_SCRIPT % (HERE / "phone-peer.js").as_posix())

    async def go():
        p = port(); A = v2.GhostHubV2(node_id=1); radio = A.add(FakeRadio())
        A.add(v2.PhonePeerTransport("127.0.0.1", p, os.urandom(32))); await A.start()
        frame = v2.pack_frame(1, 1, 4, 5, v2.BROADCAST, b"forged")
        proc = await asyncio.create_subprocess_exec("node", str(script), f"ws://127.0.0.1:{p}", os.urandom(32).hex(),
                                                   frame.hex(), stdout=asyncio.subprocess.PIPE)
        await proc.communicate(); await asyncio.sleep(0.3)
        return radio.sent, A.stats
    sent, st = asyncio.run(go())
    assert sent == [] and st["phone_auth_fail"] == 1


def test_phone_lane_requires_key():
    with pytest.raises(ValueError):
        v2.PhonePeerTransport(link_key=None)
