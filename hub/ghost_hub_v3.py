#!/usr/bin/env python3
"""Ghost-SDR hub v3: the unified hub. Canonical RP-13 on every Ghost transport.

v3 keeps everything in ghost_hub_v2 (Meshtastic transparent radio, hub-to-hub TCP,
WebSocket for Canoe, BLE, Reticulum, managed flood, airtime budget, ChaCha20 private
frames) and adds one lane:

  RP-13 lane  A canonical RP-13 v1 frame (exactly 13 bytes, byte 0 = version|opcode)
              rides as the payload of a Ghost frame with FLAG_RP13 set. The hub CARRIES
              it and never reinterprets it: it is checked with the reference codec on the
              way in and on the way out, and admitted locally by the reference
              StateEngine. Ghost's TTL, dedup and relay logic move it; RP-13 says what it
              means. A bare 13-byte frame from a local client (Canoe, the Python API) is
              wrapped automatically.

  Bell        With --bell-dir, the hub is an automatic node: it answers every Bell ring
              (HAVE with verified bytes, or NONE) for the files in that folder, addressed
              by sigil. Rings from Canoe travel hub -> hub -> radio and back.

  Canoe       A WebSocket client that says {"hello": ..., "rp13": true} receives bare
              13-byte RP-13 frames, exactly what Canoe's engine and Bell page speak.

Defaults stay safe: loopback binds, transmit from WebSocket only with a token, RP-13 v1
is unauthenticated (use FLAG_PRIVATE_ENC or RP-13E for anything private).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "vendor"))
sys.path.insert(0, str(HERE))

import ghost_hub_v2 as v2                                  # noqa: E402
import rp13_codec as codec                                  # noqa: E402
from rp13_state_engine import StateEngine                  # noqa: E402
import bell                                                 # noqa: E402

FLAG_RP13 = 0x20
RP13_MOD = 1


def is_canonical(frame: bytes) -> bool:
    return len(frame) == codec.FRAME_SIZE and codec.decode(frame, strict=False) is not None


class WebSocketTransportV3(v2.WebSocketTransport):
    """v2's permission gate, plus an RP-13 mode for Canoe clients."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.rp13_clients = set()

    async def _handler(self, ws):
        self.clients[ws] = self.open_tx
        try:
            async for msg in ws:
                if isinstance(msg, str):
                    try:
                        m = json.loads(msg)
                    except ValueError:
                        continue
                    if "hello" in m:
                        self.clients[ws] = self._tx_ok(m.get("auth"))
                        if m.get("rp13"):
                            self.rp13_clients.add(ws)
                        await ws.send(json.dumps({"mode": "tx" if self.clients[ws] else "rx",
                                                  "rp13": ws in self.rp13_clients,
                                                  "rp13_id": self.hub.rp13_id if self.hub else None}))
                elif self.hub:
                    if self.clients.get(ws):
                        self.hub.originate(bytes(msg), source=self)
                    else:
                        self.hub.stats["ws_tx_denied"] += 1
        except Exception:
            pass
        finally:
            self.clients.pop(ws, None)
            self.rp13_clients.discard(ws)

    async def send(self, frame: bytes):
        if not self.clients:
            return
        p = v2.unpack_frame(frame)
        bare = p["payload"] if p and p["flags"] & FLAG_RP13 and is_canonical(p["payload"]) else None
        sends = []
        for c in list(self.clients):
            if c in self.rp13_clients:
                if bare is not None:
                    sends.append(c.send(bare))
            else:
                sends.append(c.send(frame))
        await asyncio.gather(*sends, return_exceptions=True)


class ChirpOSPacketTransport(v2.Transport):
    """Bridges any chirpOS packet transport (chirpOS/adapters/packet-transport-contract.md):
    an object with max_packet_size, send_packet(bytes) and receive_packet() -> bytes | None.
    One Ghost frame = one packet; bytes are never altered. Transmit is OFF unless allow_tx is
    set, because owning a packet transport is not permission to transmit."""
    name = "chirpos"
    is_radio = True

    def __init__(self, port, allow_tx=False, poll_secs=0.02):
        self.port, self.allow_tx, self.poll = port, allow_tx, poll_secs
        self.mtu = max(0, int(port.max_packet_size) - v2.HEADER_SIZE)

    async def start(self):
        asyncio.get_running_loop().create_task(self._rx())

    async def _rx(self):
        while True:
            pkt = await asyncio.to_thread(self.port.receive_packet)
            if pkt:
                self.deliver(bytes(pkt))
            else:
                await asyncio.sleep(self.poll)

    async def send(self, frame: bytes):
        if not self.allow_tx:
            if self.hub:
                self.hub.stats["chirpos_tx_blocked"] += 1
            return
        if len(frame) > self.port.max_packet_size:
            if self.hub:
                self.hub.stats["chirpos_oversize"] += 1
            return
        await asyncio.to_thread(self.port.send_packet, frame)


class GhostHubV3(v2.GhostHubV2):
    def __init__(self, *a, rp13_id=None, bell_dir=None, rp13_ttl=4, **kw):
        super().__init__(*a, **kw)
        self.rp13_id = rp13_id or ((self.node_id & 0xFFFF) % 0xFFFE) + 1
        self.rp13_ttl = rp13_ttl
        self.engine = StateEngine(codec.pack_anchor(0, 0))
        self.engine.register_template(bell.TPL_BELL, slots=(1,), actions=(bell.ASK,))
        self.engine.register_template(bell.TPL_REPLY, slots=tuple(range(1, 255)))
        self.on_rp13 = []                                   # callbacks(frame, outcome)
        self.responder = None
        if bell_dir:
            self.responder = bell.Responder(self.rp13_id)
            self.load_bell_dir(bell_dir)

    # --- Bell store ---
    def load_bell_dir(self, path):
        n = 0
        for f in sorted(pathlib.Path(path).iterdir()):
            if f.is_file() and f.stat().st_size <= bell.MAX_BYTES:
                s = self.responder.offer(f.read_bytes()); n += 1
                print(f"[BELL] {s}  {f.name}")
            elif f.is_file():
                root, store = bell.constellation(f.read_bytes())
                self.responder.store.update(store); n += 1
                print(f"[BELL] {root}  {f.name} (constellation, {len(store) - 1} parts)")
        return n

    def bell_beacon(self):
        if self.responder:
            self._beacons = getattr(self, "_beacons", 0) + 1
            for fr in self.responder.beacon(self._beacons):
                self.originate(fr)

    # --- RP-13 lane ---
    def wrap(self, rp13_frame: bytes, ttl=None) -> bytes:
        return v2.pack_frame(FLAG_RP13 | v2.FLAG_PUBLIC_CHIRP, RP13_MOD, ttl or self.rp13_ttl,
                             self.node_id, v2.BROADCAST, rp13_frame)

    def originate(self, frame: bytes, source=None):
        if len(frame) == codec.FRAME_SIZE:                   # bare RP-13 from a local client
            if not is_canonical(frame):
                self.stats["rp13_bad"] += 1
                return
            frame = self.wrap(frame)
        p = v2.unpack_frame(frame)
        if p and p["flags"] & FLAG_RP13 and not is_canonical(p["payload"]):
            self.stats["rp13_bad"] += 1
            return
        super().originate(frame, source=source)

    def on_frame(self, frame: bytes, t, meta: dict):
        p = v2.unpack_frame(frame)
        if p and p["flags"] & FLAG_RP13 and not is_canonical(p["payload"]):
            self.stats["rp13_bad"] += 1                     # never relay a malformed RP-13 payload
            return
        super().on_frame(frame, t, meta)

    def _local(self, p):
        if p["flags"] & FLAG_RP13:
            self._rp13_local(p["payload"])
            return
        super()._local(p)

    def _rp13_local(self, fr: bytes):
        self.stats["rp13_rx"] += 1
        out = self.engine.apply(fr, int(time.monotonic() * 1000))
        self.stats["rp13_" + out.reason.value.lower()] += 1
        for cb in self.on_rp13:
            cb(fr, out)
        if self.responder:
            for answer in self.responder.hear(fr, int(time.monotonic() * 1000)):
                self.stats["bell_answers"] += 1
                # answers go out a moment later so the event loop isn't re-entered
                asyncio.get_event_loop().call_soon(self.originate, answer)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ghost-SDR hub v3 (unified: Ghost transports + canonical RP-13 + Bell)")
    ap.add_argument("--radio-serial"); ap.add_argument("--radio-tcp")
    ap.add_argument("--sf", type=int); ap.add_argument("--bw", type=int); ap.add_argument("--cr", type=int)
    ap.add_argument("--peer", action="append", default=[], help="HOST:PORT of another hub (private network)")
    ap.add_argument("--tcp-port", type=int, default=9009); ap.add_argument("--tcp-host", default="127.0.0.1")
    ap.add_argument("--ws-port", type=int, default=8765); ap.add_argument("--ws-host", default="localhost")
    ap.add_argument("--ws-tx-token", action="append", default=[])
    ap.add_argument("--ws-open-tx", action="store_true", help="any local browser may transmit")
    ap.add_argument("--key-hex"); ap.add_argument("--airtime-pct", type=float, default=10.0)
    ap.add_argument("--rp13-id", type=int, help="this hub's 16-bit RP-13 node ID (1..65534)")
    ap.add_argument("--bell-dir", help="answer Bell rings for the files in this folder")
    ap.add_argument("--beacon-secs", type=float, default=30.0)
    ap.add_argument("--no-rns", action="store_true"); ap.add_argument("--no-ble", action="store_true")
    v2.add_hardening_args(ap)
    a = ap.parse_args(argv)
    if a.tcp_host in ("0.0.0.0", "::") or a.ws_host in ("0.0.0.0", "::"):
        raise SystemExit("Refusing to bind every interface. Use a private-network address.")
    if a.rp13_id is not None and not 1 <= a.rp13_id <= 0xFFFE:
        raise SystemExit("--rp13-id must be 1..65534")
    key = v2.load_channel_key(a)
    if key and v2.ChaCha20Poly1305 is None:
        raise SystemExit("a channel key needs the 'cryptography' package")
    link_key = v2.read_secret_file(a.link_key_file, "link key") if a.link_key_file else None

    hub = GhostHubV3(key=key, state_path=v2.state_file(a) if key else None, airtime_pct=a.airtime_pct,
                     rp13_id=a.rp13_id, bell_dir=a.bell_dir,
                     on_message=lambda s, d, b, pr: print(f"[MSG] {s:08x}->{d:08x} {b[:60]!r}"))
    hub.on_rp13.append(lambda fr, out: print(f"[RP13] {fr.hex()} {out.reason.value}"))
    phy = {k: v for k, v in (("spread_factor", a.sf), ("bandwidth", a.bw), ("coding_rate", a.cr)) if v}
    if a.radio_serial or a.radio_tcp:
        hub.add(v2.MeshtasticTransparentTransport(serial_port=a.radio_serial, tcp_host=a.radio_tcp, phy=phy))
    peers = [(p.rsplit(":", 1)[0], int(p.rsplit(":", 1)[1])) for p in a.peer]
    try:
        hub.add(v2.TcpMeshTransport(a.tcp_port, peers, host=a.tcp_host, link_key=link_key))
    except ValueError as e:
        raise SystemExit(str(e))
    if v2.websockets:
        hub.add(WebSocketTransportV3(a.ws_host, a.ws_port, a.ws_tx_token, a.ws_open_tx, origins=a.ws_origin))
    if not a.no_ble and v2.BlessServer:
        hub.add(v2.BleTransport(allow_tx=a.ble_tx))
    if a.rns and v2.RNS:
        hub.add(v2.ReticulumTransport())
    v2.add_phone_lane(hub, a)

    async def run():
        await hub.start()
        print(f"[HUB v3] ghost {hub.node_id:08x} · rp13 {hub.rp13_id} · ws://{a.ws_host}:{a.ws_port} · "
              f"tcp {a.tcp_host}:{a.tcp_port}{' · bell on' if hub.responder else ''}", flush=True)
        while True:
            hub.bell_beacon()
            await asyncio.sleep(a.beacon_secs)
    asyncio.run(run())


if __name__ == "__main__":
    main()
