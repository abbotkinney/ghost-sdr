#!/usr/bin/env python3
"""
ghost_hub_v2.py - Ghost-SDR hub, version 2 (2026-12-16)

Wire-compatible with v1: every frame is still the 13-byte Ghost header
  flags(1) mod_hint(1) ttl(1) src_id(4) dst_id(4) crc16(2), big-endian, + payload
so the stateless browser (index.html) and v1 hubs keep working unchanged.

What v2 adds, aimed at matching or beating Meshtastic as a mesh layer:
  1. A real LoRa radio: MeshtasticTransparentTransport drives a node running
     Meshtastic 2.8.3+ with LoRaConfig.transparent_mode (field 108) over USB
     serial or TCP :4403. The node becomes a bare modem; Ghost owns the mesh.
     Frames go out with Meshtastic hop_limit=0, so ordinary Meshtastic nodes
     do not relay them and community airtime is not spent twice.
  2. Managed flooding: radio relays wait a contention window scaled by SNR
     (far nodes, low SNR, go first) and cancel if they hear someone else relay
     the same frame first. Internet links (TCP/RNS/WS) relay at once.
  3. Authenticated encryption: FLAG_PRIVATE_ENC payloads are
     ctr(4) || ChaCha20-Poly1305(ciphertext + 16-byte tag), nonce
     src|ctr|dst, header bound as AAD (TTL excluded so relays can decrement it),
     with a per-sender replay window.
  4. Fragmentation: messages up to 16 fragments (mod_hint high nibble =
     fragment index, FLAG_MORE_FRAGS on all but the last), each fragment
     carrying msg_id(2) total(1); reassembly with a timeout.
  5. Per-transport MTU: 226-byte Ghost payload over Meshtastic (255 minus
     Meshtastic's 16-byte header minus our 13), 242 elsewhere.
  6. Airtime budget: LoRa time-on-air per frame against a rolling one-hour
     duty-cycle budget (default 10%), so a node cannot hog the channel.
  7. Time-bounded dedup (10 minutes) instead of a fixed 1024-entry list.

  pip install websockets cryptography meshtastic pyserial rns bless   # last four optional
  python3 ghost_hub_v2.py --radio-serial /dev/ttyUSB0 [--key-hex ...] [--peer HOST:PORT]
  python3 ghost_hub_v2.py --radio-tcp 192.168.1.50      # node on Wi-Fi, port 4403

Status: tested in simulation only (see test_ghost_hub_v2.py). Not yet run
against a real 2.8.3 node.
"""
import argparse
import hashlib
import hmac
import json
import asyncio
import collections
import math
import os
import random
import struct
import threading
import time
import zlib

try:
    import websockets
except ImportError:
    websockets = None
try:
    from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
except ImportError:
    ChaCha20Poly1305 = None
try:
    import RNS
except ImportError:
    RNS = None
try:
    from bless import BlessServer, GATTCharacteristicProperties, GATTAttributePermissions
except ImportError:
    BlessServer = None

# ==========================================
# 1. GHOST FRAME (unchanged from v1)
# ==========================================
HEADER_FORMAT = "!BBBIIH"
HEADER_SIZE = 13
MAX_PAYLOAD_SIZE = 242
BROADCAST = 0xFFFFFFFF

FLAG_PUBLIC_CHIRP = 0x01
FLAG_PRIVATE_ENC = 0x02
FLAG_MORE_FRAGS = 0x04
FLAG_CONTROL = 0x08
FLAG_FRAGMENTED = 0x10       # v2: payload starts with msg_id(2) total(1)

NUS_SERVICE_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
NUS_TX_CHAR_UUID = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
NUS_RX_CHAR_UUID = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"

assert struct.calcsize(HEADER_FORMAT) == HEADER_SIZE


def payload_crc16(payload: bytes) -> int:
    return zlib.crc32(payload) & 0xFFFF


def unpack_frame(raw: bytes):
    if len(raw) < HEADER_SIZE or len(raw) > HEADER_SIZE + MAX_PAYLOAD_SIZE:
        return None
    flags, mod_hint, ttl, src_id, dst_id, crc = struct.unpack(HEADER_FORMAT, raw[:HEADER_SIZE])
    payload = raw[HEADER_SIZE:]
    if payload_crc16(payload) != crc:
        return None
    return {"flags": flags, "mod_hint": mod_hint, "ttl": ttl, "src_id": src_id,
            "dst_id": dst_id, "crc": crc, "payload": payload}


def pack_frame(flags, mod_hint, ttl, src_id, dst_id, payload: bytes) -> bytes:
    return struct.pack(HEADER_FORMAT, flags, mod_hint, ttl, src_id, dst_id,
                       payload_crc16(payload)) + payload


def dedup_key(frame: bytes) -> int:
    return zlib.crc32(frame[:2] + frame[3:])          # TTL byte excluded


def with_ttl(frame: bytes, ttl: int) -> bytes:
    return frame[:2] + bytes([ttl]) + frame[3:]


# ==========================================
# 2. CRYPTO (FLAG_PRIVATE_ENC)
# ==========================================
class GhostCrypto:
    """ChaCha20-Poly1305 with a shared 32-byte channel key."""
    OVERHEAD = 4 + 16

    CTR_BLOCK = 1024          # counters reserved on disk before use, so a crash never reuses a nonce

    def __init__(self, key: bytes, state_path=None):
        if ChaCha20Poly1305 is None:
            raise RuntimeError("pip install cryptography")
        if len(key) != 32:
            raise ValueError("key must be 32 bytes")
        self.aead = ChaCha20Poly1305(key)
        # State is per key: a different key gets its own counter and replay table.
        self.state_path = state_path
        self.key_tag = hashlib.sha256(b"ghost-state" + key).hexdigest()[:16]
        self.replay = {}                                       # src_id -> (highest, bitmap)
        self.ctr, self.reserved = 0, 0
        self._last_save = 0.0
        if state_path:
            self._load()
        else:
            # No state file: random start. Safe only for a single short-lived process; warn loudly.
            self.ctr = int.from_bytes(os.urandom(3), "big")
            self.reserved = 0xFFFFFFFF
            print("[CRYPTO] warning: no --state-dir, so the nonce counter and replay window reset on restart")

    def _load(self):
        try:
            with open(self.state_path) as f:
                st = json.load(f)
        except (OSError, ValueError):
            st = {}
        if st.get("key_tag") == self.key_tag:
            self.ctr = self.reserved = int(st.get("reserved", 0))   # resume ABOVE everything ever reserved
            self.replay = {int(k): (v[0], v[1]) for k, v in st.get("replay", {}).items()}
        self._save(force=True)

    def _save(self, force=False):
        if not self.state_path:
            return
        now = time.monotonic()
        if not force and now - self._last_save < 1.0:
            return
        self._last_save = now
        tmp = self.state_path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"key_tag": self.key_tag, "reserved": self.reserved,
                       "replay": {str(k): list(v) for k, v in self.replay.items()}}, f)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, self.state_path)

    def _next_ctr(self):
        if self.ctr >= 0xFFFFFFFF:
            raise RuntimeError("nonce counter exhausted for this key: rotate the channel key")
        self.ctr += 1
        if self.ctr > self.reserved:
            self.reserved = min(self.ctr + self.CTR_BLOCK, 0xFFFFFFFF)
            self._save(force=True)                               # on disk before the counter is used
        return self.ctr

    @staticmethod
    def _aad(flags, mod_hint, src, dst):
        return struct.pack("!BBII", flags, mod_hint, src, dst)

    def seal(self, flags, mod_hint, src, dst, plaintext: bytes) -> bytes:
        ctr = self._next_ctr()
        nonce = struct.pack("!III", src, ctr, dst)
        return struct.pack("!I", ctr) + self.aead.encrypt(
            nonce, plaintext, self._aad(flags, mod_hint, src, dst))

    def open(self, flags, mod_hint, src, dst, blob: bytes):
        if len(blob) < self.OVERHEAD:
            return None
        ctr = struct.unpack("!I", blob[:4])[0]
        if not self._replay_ok(src, ctr):
            return None
        try:
            pt = self.aead.decrypt(struct.pack("!III", src, ctr, dst), blob[4:],
                                   self._aad(flags, mod_hint, src, dst))
        except Exception:
            return None
        self._replay_mark(src, ctr)
        self._save()
        return pt

    def _replay_ok(self, src, ctr):
        hi, bm = self.replay.get(src, (None, 0))
        if hi is None or ctr > hi:
            return True
        d = hi - ctr
        return d < 64 and not (bm >> d) & 1

    def _replay_mark(self, src, ctr):
        hi, bm = self.replay.get(src, (None, 0))
        if hi is None:
            self.replay[src] = (ctr, 1)
        elif ctr > hi:
            shift = ctr - hi
            self.replay[src] = (ctr, ((bm << shift) | 1) & ((1 << 64) - 1) if shift < 64 else 1)
        else:
            self.replay[src] = (hi, bm | (1 << (hi - ctr)))


# ==========================================
# 3. FRAGMENTATION
# ==========================================
FRAG_HDR = 3   # msg_id(2) total(1)


def fragment(flags, mod, ttl, src, dst, body: bytes, mtu: int):
    """Return a list of frames. mtu = max Ghost payload for the narrowest link."""
    if len(body) <= mtu:
        return [pack_frame(flags, mod & 0x0F, ttl, src, dst, body)]
    chunk = mtu - FRAG_HDR
    parts = [body[i:i + chunk] for i in range(0, len(body), chunk)]
    if len(parts) > 16:
        raise ValueError(f"message too long: {len(parts)} fragments, max 16")
    msg_id = random.getrandbits(16)
    out = []
    for i, p in enumerate(parts):
        f = flags | FLAG_FRAGMENTED | (FLAG_MORE_FRAGS if i < len(parts) - 1 else 0)
        out.append(pack_frame(f, (i << 4) | (mod & 0x0F), ttl, src, dst,
                              struct.pack("!HB", msg_id, len(parts)) + p))
    return out


class Reassembler:
    MAX_OPEN, MAX_PER_SRC = 64, 8      # caps so a flood of first-fragments can't eat memory

    def __init__(self, timeout=60.0):
        self.timeout = timeout
        self.parts = {}

    def add(self, p, now=None):
        now = now or time.monotonic()
        for k in [k for k, v in self.parts.items() if now - v["t"] > self.timeout]:
            del self.parts[k]
        if not p["flags"] & FLAG_FRAGMENTED:
            return p["payload"]
        if len(p["payload"]) < FRAG_HDR:
            return None
        msg_id, total = struct.unpack("!HB", p["payload"][:FRAG_HDR])
        idx = p["mod_hint"] >> 4
        if not 1 <= total <= 16 or idx >= total:
            return None
        key = (p["src_id"], p["dst_id"], msg_id)
        if key not in self.parts:
            if len(self.parts) >= self.MAX_OPEN or \
                    sum(1 for k in self.parts if k[0] == p["src_id"]) >= self.MAX_PER_SRC:
                return None
        e = self.parts.setdefault(key, {"t": now, "total": total, "got": {}})
        if e["total"] != total:
            return None
        e["got"][idx] = p["payload"][FRAG_HDR:]
        if len(e["got"]) == e["total"]:
            del self.parts[key]
            return b"".join(e["got"][i] for i in range(e["total"]))
        return None


# ==========================================
# 4. AIRTIME
# ==========================================
MOD_TABLE = {1: {"sf": 7, "bw": 250_000, "cr": 5},     # fast chirp
             2: {"sf": 12, "bw": 125_000, "cr": 8}}    # deep range


def lora_airtime(nbytes, sf=7, bw=250_000, cr=5, preamble=16, crc=True, explicit=True):
    """Semtech AN1200.13 time-on-air in seconds. cr is 5..8 (4/5..4/8)."""
    tsym = (2 ** sf) / bw
    de = 1 if tsym > 0.016 else 0
    num = 8 * nbytes - 4 * sf + 28 + (16 if crc else 0) - (0 if explicit else 20)
    payload_syms = 8 + max(math.ceil(num / (4 * (sf - 2 * de))) * cr, 0)
    return (preamble + 4.25) * tsym + payload_syms * tsym


class AirtimeBudget:
    def __init__(self, pct=10.0, window=3600.0):
        self.limit = window * pct / 100.0
        self.window = window
        self.log = collections.deque()

    def used(self, now=None):
        now = now or time.monotonic()
        while self.log and now - self.log[0][0] > self.window:
            self.log.popleft()
        return sum(a for _, a in self.log)

    def take(self, seconds, now=None):
        now = now or time.monotonic()
        if self.used(now) + seconds > self.limit:
            return False
        self.log.append((now, seconds))
        return True


# ==========================================
# 5. TRANSPORTS
# ==========================================
class Transport:
    name = "transport"
    is_radio = False
    mtu = MAX_PAYLOAD_SIZE          # max Ghost payload bytes
    hub = None

    async def start(self):
        pass

    async def send(self, frame: bytes):
        raise NotImplementedError

    def deliver(self, frame: bytes, **meta):
        if self.hub:
            self.hub.on_frame(frame, self, meta)


class MeshtasticTransparentTransport(Transport):
    """A Meshtastic 2.8.3+ node in LoRaConfig.transparent_mode as a bare LoRa modem.

    Client API stream framing: 0x94 0xC3 len16 protobuf (serial and TCP :4403).
    Uses the meshtastic Python package's protobufs; transparent_mode (field 108)
    is newer than the published protobufs, so it is written as a raw field.
    """
    name = "meshtastic"
    is_radio = True
    mtu = 255 - 16 - HEADER_SIZE        # 226
    START = b"\x94\xc3"
    TRANSPARENT_FIELD = b"\xe0\x06\x01"  # field 108, varint, true
    GHOST_CHANNEL_HASH = 0x47            # 'G': no Meshtastic channel will match it

    def __init__(self, serial_port=None, tcp_host=None, tcp_port=4403, phy=None):
        from meshtastic.protobuf import mesh_pb2, admin_pb2, config_pb2, portnums_pb2
        self.pb = (mesh_pb2, admin_pb2, config_pb2, portnums_pb2)
        self.serial_port, self.tcp_host, self.tcp_port = serial_port, tcp_host, tcp_port
        self.phy = phy or {}             # e.g. {"spread_factor": 7, "bandwidth": 250, "coding_rate": 5}
        self.reader = self.writer = self.ser = None
        self.node_num = None
        self.lora = None
        self.ready = asyncio.Event()

    # --- framing ---
    @classmethod
    def frame_bytes(cls, pb_bytes: bytes) -> bytes:
        return cls.START + struct.pack("!H", len(pb_bytes)) + pb_bytes

    @classmethod
    def deframe(cls, buf: bytearray):
        """Yield complete protobuf payloads from buf, consuming them (debug text is skipped)."""
        while True:
            i = buf.find(cls.START)
            if i < 0:
                del buf[:max(0, len(buf) - 1)]
                return
            del buf[:i]
            if len(buf) < 4:
                return
            n = struct.unpack("!H", buf[2:4])[0]
            if n > 512:
                del buf[:2]
                continue
            if len(buf) < 4 + n:
                return
            pkt = bytes(buf[4:4 + n])
            del buf[:4 + n]
            yield pkt

    async def _write(self, pb_bytes: bytes):
        data = self.frame_bytes(pb_bytes)
        if self.writer:
            self.writer.write(data)
            await self.writer.drain()
        elif self.ser:
            await asyncio.get_running_loop().run_in_executor(None, self.ser.write, data)

    async def start(self):
        asyncio.create_task(self._run())

    async def _run(self):
        while True:
            try:
                await self._connect_and_read()
            except Exception as e:
                print(f"[RADIO] link lost ({e}); retrying in 5 s")
            self.ready.clear()
            await asyncio.sleep(5)

    async def _connect_and_read(self):
        loop = asyncio.get_running_loop()
        q = asyncio.Queue()
        if self.tcp_host:
            self.reader, self.writer = await asyncio.open_connection(self.tcp_host, self.tcp_port)

            async def pump():
                while True:
                    d = await self.reader.read(1024)
                    if not d:
                        raise ConnectionError("tcp closed")
                    await q.put(d)
            pump_task = asyncio.create_task(pump())
        else:
            import serial
            self.ser = serial.Serial(self.serial_port, 115200, timeout=0.2)
            self.ser.write(b"\xc3" * 32)          # wake the node's API

            def reader():
                while self.ser:
                    d = self.ser.read(256)
                    if d:
                        loop.call_soon_threadsafe(q.put_nowait, d)
            threading.Thread(target=reader, daemon=True).start()
            pump_task = None
        mesh_pb2 = self.pb[0]
        nonce = random.randint(1, 0x7FFFFFFF)
        await self._write(mesh_pb2.ToRadio(want_config_id=nonce).SerializeToString())
        buf = bytearray()
        try:
            while True:
                buf += await q.get()
                for pkt in self.deframe(buf):
                    await self._on_fromradio(pkt, nonce)
        finally:
            if pump_task:
                pump_task.cancel()

    async def _on_fromradio(self, pkt: bytes, nonce: int):
        mesh_pb2 = self.pb[0]
        fr = mesh_pb2.FromRadio()
        try:
            fr.ParseFromString(pkt)
        except Exception:
            return
        kind = fr.WhichOneof("payload_variant")
        if kind == "my_info":
            self.node_num = fr.my_info.my_node_num
        elif kind == "config" and fr.config.WhichOneof("payload_variant") == "lora":
            self.lora = fr.config.lora
        elif kind == "config_complete_id" and fr.config_complete_id == nonce:
            if self.lora is not None and self.TRANSPARENT_FIELD in self.lora.SerializeToString():
                print(f"[RADIO] node !{self.node_num:08x} is in transparent mode")
                self.ready.set()
            else:
                await self._enable_transparent()
        elif kind == "packet":
            p = fr.packet
            if p.HasField("decoded") or not p.encrypted:
                return
            frame = bytes(p.encrypted)
            if unpack_frame(frame):
                self.deliver(frame, snr=p.rx_snr, rssi=p.rx_rssi)

    async def _enable_transparent(self):
        mesh_pb2, admin_pb2, config_pb2, portnums_pb2 = self.pb
        lora = config_pb2.Config.LoRaConfig()
        if self.lora is not None:
            lora.CopyFrom(self.lora)
        for k, v in self.phy.items():
            setattr(lora, k, v)
        if self.phy:
            lora.use_preset = False
        lora.hop_limit = 0
        raw = lora.SerializeToString() + self.TRANSPARENT_FIELD
        lora = config_pb2.Config.LoRaConfig.FromString(raw)          # keeps field 108 as unknown
        admin = admin_pb2.AdminMessage(set_config=config_pb2.Config(lora=lora))
        pkt = mesh_pb2.MeshPacket(to=self.node_num, id=random.getrandbits(32), want_ack=True,
                                  decoded=mesh_pb2.Data(portnum=portnums_pb2.PortNum.ADMIN_APP,
                                                        payload=admin.SerializeToString(),
                                                        want_response=True))
        await self._write(mesh_pb2.ToRadio(packet=pkt).SerializeToString())
        print("[RADIO] asked node to enter transparent mode; it may reboot, then we re-handshake")

    def build_toradio(self, frame: bytes) -> bytes:
        mesh_pb2 = self.pb[0]
        p = unpack_frame(frame)
        pkt = mesh_pb2.MeshPacket(
            to=BROADCAST, id=random.getrandbits(32), channel=self.GHOST_CHANNEL_HASH,
            hop_limit=0, hop_start=0, encrypted=frame)
        setattr(pkt, "from", (p["src_id"] if p else 0) or (self.node_num or 0))
        return mesh_pb2.ToRadio(packet=pkt).SerializeToString()

    async def send(self, frame: bytes):
        if len(frame) - HEADER_SIZE > self.mtu:
            print(f"[RADIO] frame too big for LoRa ({len(frame)} B), dropped")
            return
        if not self.ready.is_set():
            return
        await self._write(self.build_toradio(frame))


class TcpMeshTransport(Transport):
    """Hub-to-hub links (LA <-> Chicago), length-prefixed frames, as in v1."""
    name = "tcp"

    MAX_FRAME = 512
    TAG = 12

    def __init__(self, port=9009, peers=(), host="127.0.0.1", link_key=None):
        # Default: this machine only. With link_key set, every link is authenticated: each side sends a
        # fresh 16-byte nonce, and every frame carries HMAC-SHA256(key, peer_nonce | seq | frame)[:12]
        # with a per-link sequence number, so frames can't be forged, replayed or moved to another link.
        # Without link_key the link is open, so it may only bind loopback.
        if link_key is None and host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("a non-loopback hub link needs a link key (--link-key-file)")
        if link_key is not None and len(link_key) < 32:
            raise ValueError("link key must be at least 32 bytes")
        self.host, self.port, self.peers, self.writers = host, port, list(peers), set()
        self.link_key = link_key
        self.links = {}                    # writer -> {"peer_nonce", "tx_seq", "my_nonce", "rx_seq"}

    def _tag(self, nonce, seq, frame):
        return hmac.new(self.link_key, nonce + struct.pack("!Q", seq) + frame, hashlib.sha256).digest()[:self.TAG]

    async def start(self):
        await asyncio.start_server(self._handle, self.host, self.port)
        asyncio.create_task(self._dial())

    async def _handle(self, reader, writer):
        try:
            st = None
            if self.link_key:
                my_nonce = os.urandom(16)
                writer.write(my_nonce); await writer.drain()
                peer_nonce = await asyncio.wait_for(reader.readexactly(16), 10)
                st = {"peer_nonce": peer_nonce, "my_nonce": my_nonce, "tx_seq": 0, "rx_seq": 0}
                self.links[writer] = st
            self.writers.add(writer)
            while True:
                n = struct.unpack("!H", await reader.readexactly(2))[0]
                if n > self.MAX_FRAME + self.TAG:
                    break                                        # oversize: drop the link
                body = await reader.readexactly(n)
                if st is not None:
                    if n < self.TAG:
                        break
                    frame, tag = body[:-self.TAG], body[-self.TAG:]
                    st["rx_seq"] += 1
                    if not hmac.compare_digest(tag, self._tag(st["my_nonce"], st["rx_seq"], frame)):
                        if self.hub:
                            self.hub.stats["tcp_auth_fail"] += 1
                        break                                    # forged or replayed: drop the link
                    body = frame
                self.deliver(body, link=writer)
        except Exception:
            pass
        finally:
            self.writers.discard(writer)
            self.links.pop(writer, None)
            writer.close()

    async def _dial(self):
        up = {}
        while True:
            for host, port in self.peers:
                if up.get((host, port)) in self.writers:
                    continue
                try:
                    r, w = await asyncio.open_connection(host, port)
                    up[(host, port)] = w
                    asyncio.create_task(self._handle(r, w))
                    print(f"[MESH] linked to {host}:{port}")
                except Exception:
                    pass
            await asyncio.sleep(10)

    async def send(self, frame: bytes, exclude=None):
        if len(frame) > self.MAX_FRAME:
            return
        for w in list(self.writers):
            if w is exclude:
                continue
            body = frame
            st = self.links.get(w)
            if self.link_key:
                if st is None:
                    continue
                st["tx_seq"] += 1
                body = frame + self._tag(st["peer_nonce"], st["tx_seq"], frame)
            try:
                w.write(struct.pack("!H", len(body)) + body)
                await w.drain()
            except Exception:
                self.writers.discard(w)


class WebSocketTransport(Transport):
    """The stateless browser connects here.

    Permission gate: every client can receive. A client can transmit only if its
    first message is JSON {"hello": ..., "auth": <token>} with a token in
    tx_tokens, or if open_tx is set (v1 browser compatibility). The hub answers
    {"mode": "tx"} or {"mode": "rx"}. Frames from rx-only clients are dropped.
    """
    name = "ws"

    LOCAL_ORIGINS = [None, "http://localhost", "https://localhost", "http://127.0.0.1", "https://127.0.0.1"]

    def __init__(self, host="localhost", port=8765, tx_tokens=(), open_tx=False, origins=()):
        self.host, self.port = host, port
        self.tx_tokens, self.open_tx = [t for t in tx_tokens if t], open_tx
        # Origin allow-list: stops any random website in your browser from reading or driving the hub
        # (DNS rebinding / cross-site WebSocket). Local pages and non-browser clients are always allowed.
        self.origins = self.LOCAL_ORIGINS + [o.rstrip("/") for o in origins]
        self.clients = {}                       # ws -> may transmit

    def _tx_ok(self, token):
        if self.open_tx:
            return True
        if not isinstance(token, str) or not token:
            return False
        return any(hmac.compare_digest(token.encode(), t.encode()) for t in self.tx_tokens)

    def _origin_ok(self, origin):
        if origin is None:
            return True
        o = origin.rstrip("/")
        for allowed in self.origins:
            if allowed is None:
                continue
            if o == allowed or (allowed.startswith(("http://localhost", "https://localhost", "http://127.0.0.1",
                                                   "https://127.0.0.1")) and o.startswith(allowed + ":")):
                return True
        return False

    async def start(self):
        async def gate(ws):
            origin = getattr(getattr(ws, "request", None), "headers", {}).get("Origin") \
                if hasattr(ws, "request") else getattr(ws, "request_headers", {}).get("Origin")
            if not self._origin_ok(origin):
                if self.hub:
                    self.hub.stats["ws_origin_denied"] += 1
                await ws.close(1008, "origin not allowed")
                return
            await self._handler(ws)
        await websockets.serve(gate, self.host, self.port, max_size=4096)

    async def _handler(self, ws):
        import json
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
                        await ws.send(json.dumps({"mode": "tx" if self.clients[ws] else "rx"}))
                elif self.hub:
                    if self.clients.get(ws):
                        self.hub.originate(msg, source=self)
                    else:
                        self.hub.stats["ws_tx_denied"] += 1
        except Exception:
            pass
        finally:
            self.clients.pop(ws, None)

    async def send(self, frame: bytes):
        if self.clients:
            await asyncio.gather(*(c.send(frame) for c in list(self.clients)), return_exceptions=True)


class PhonePeerTransport(Transport):
    """Phones as first-class mesh nodes, not clients.

    A phone on this lane is a peer like a radio or a hub link: its frames go through the same
    dedup, TTL and relay rules, and it receives every relayed frame so it can relay too. Frames
    cross the lane byte for byte (only the TTL byte changes per hop, as on every lane), so the
    same frame has the same dedup key on LoRa, TCP and the phone. Relay on this lane is
    immediate and deterministic (no random contention: it is not a shared channel).

    Each phone proves it holds the phone link key, then every frame is tagged:
      hub  -> phone  {"ghost_peer": 1, "nonce": hex16}
      phone-> hub    {"ghost_peer": 1, "nonce": hex16, "node": u32}
      then binary messages: frame || HMAC-SHA256(key, receiver_nonce | seq_be64 | frame)[:12]
    with a separate counting seq each way. A bad tag closes the phone's link.
    """
    name = "phone"
    TAG = 12

    def __init__(self, host="127.0.0.1", port=8770, link_key=None, origins=()):
        if link_key is None or len(link_key) < 32:
            raise ValueError("the phone lane needs a link key of 32+ bytes (--phone-key-file)")
        self.host, self.port, self.link_key = host, port, link_key
        self.gate = WebSocketTransport(origins=origins)       # same Origin allow-list rules
        self.peers = {}                                         # ws -> state

    def _tag(self, nonce, seq, frame):
        return hmac.new(self.link_key, nonce + struct.pack("!Q", seq) + frame, hashlib.sha256).digest()[:self.TAG]

    async def start(self):
        await websockets.serve(self._handler, self.host, self.port, max_size=1024)

    async def _handler(self, ws):
        origin = getattr(getattr(ws, "request", None), "headers", {}).get("Origin") \
            if hasattr(ws, "request") else getattr(ws, "request_headers", {}).get("Origin")
        if not self.gate._origin_ok(origin):
            await ws.close(1008, "origin not allowed")
            return
        my_nonce = os.urandom(16)
        try:
            await ws.send(json.dumps({"ghost_peer": 1, "nonce": my_nonce.hex()}))
            hello = json.loads(await asyncio.wait_for(ws.recv(), 10))
            peer_nonce = bytes.fromhex(hello["nonce"])
            if hello.get("ghost_peer") != 1 or len(peer_nonce) != 16:
                raise ValueError
            st = {"my_nonce": my_nonce, "peer_nonce": peer_nonce, "rx": 0, "tx": 0, "node": int(hello.get("node", 0))}
        except Exception:
            await ws.close(1002, "bad hello")
            return
        self.peers[ws] = st
        if self.hub:
            self.hub.stats["phone_peers"] += 1
        try:
            async for msg in ws:
                if not isinstance(msg, (bytes, bytearray)) or len(msg) < self.TAG + HEADER_SIZE:
                    break
                frame, tag = bytes(msg[:-self.TAG]), bytes(msg[-self.TAG:])
                st["rx"] += 1
                if not hmac.compare_digest(tag, self._tag(st["my_nonce"], st["rx"], frame)):
                    if self.hub:
                        self.hub.stats["phone_auth_fail"] += 1
                    break
                self.deliver(frame, link=ws)
        except Exception:
            pass
        finally:
            self.peers.pop(ws, None)
            await ws.close()

    async def send(self, frame: bytes, exclude=None):
        for ws, st in list(self.peers.items()):
            if ws is exclude:
                continue
            st["tx"] += 1
            try:
                await ws.send(frame + self._tag(st["peer_nonce"], st["tx"], frame))
            except Exception:
                self.peers.pop(ws, None)


class BleTransport(Transport):
    """BLE is receive-only by default: anyone in range can write to a GATT characteristic,
    so writes are ignored unless allow_tx is set (--ble-tx)."""
    name = "ble"

    def __init__(self, allow_tx=False):
        self.server = None
        self.allow_tx = allow_tx

    def _write(self, value):
        if not self.hub:
            return
        if not self.allow_tx or len(value) > 512:
            self.hub.stats["ble_tx_denied"] += 1
            return
        self.hub.originate(bytes(value), source=self)

    async def start(self):
        if not BlessServer:
            print("[BLE] skipped (pip install bless)")
            return
        try:
            self.server = BlessServer(name="GhostSDR-Node")
            self.server.write_request_func = lambda c, v, **k: self._write(v)
            await self.server.add_new_service(NUS_SERVICE_UUID)
            await self.server.add_new_characteristic(
                NUS_SERVICE_UUID, NUS_TX_CHAR_UUID,
                GATTCharacteristicProperties.write | GATTCharacteristicProperties.write_without_response,
                None, GATTAttributePermissions.writeable)
            await self.server.add_new_characteristic(
                NUS_SERVICE_UUID, NUS_RX_CHAR_UUID,
                GATTCharacteristicProperties.notify | GATTCharacteristicProperties.read,
                None, GATTAttributePermissions.readable)
            await self.server.start()
            print("[BLE] advertising as GhostSDR-Node")
        except Exception as e:
            self.server = None
            print(f"[BLE] skipped ({e})")

    async def send(self, frame: bytes):
        if self.server:
            try:
                ch = self.server.get_characteristic(NUS_RX_CHAR_UUID)
                ch.value = bytearray(frame)
                self.server.update_value(NUS_SERVICE_UUID, NUS_RX_CHAR_UUID)
            except Exception:
                pass


class ReticulumTransport(Transport):
    name = "rns"

    def __init__(self):
        self.out = None

    async def start(self):
        if not RNS:
            print("[RNS] skipped (pip install rns)")
            return
        loop = asyncio.get_running_loop()
        RNS.Reticulum()
        inn = RNS.Destination(None, RNS.Destination.IN, RNS.Destination.PLAIN, "ghostsdr", "chirp")
        inn.set_packet_callback(lambda d, p: loop.call_soon_threadsafe(self.deliver, bytes(d)))
        self.out = RNS.Destination(None, RNS.Destination.OUT, RNS.Destination.PLAIN, "ghostsdr", "chirp")
        print("[RNS] up on ghostsdr.chirp")

    async def send(self, frame: bytes):
        if self.out:
            try:
                RNS.Packet(self.out, frame).send()
            except Exception as e:
                print(f"[RNS] send failed: {e}")


# ==========================================
# 6. HUB
# ==========================================
class GhostHubV2:
    def __init__(self, node_id=None, key=None, airtime_pct=10.0,
                 slot=0.05, window_slots=8, dedup_secs=600.0, on_message=None, state_path=None):
        self.node_id = node_id or random.getrandbits(32)
        self.crypto = GhostCrypto(key, state_path=state_path) if key else None
        self.transports = []
        self.seen = {}                      # dedup key -> time
        self.dedup_secs = dedup_secs
        self.pending = {}                   # dedup key -> asyncio.TimerHandle (radio relays)
        self.airtime = AirtimeBudget(airtime_pct)
        self.slot, self.window_slots = slot, window_slots
        self.reasm = Reassembler()
        self.on_message = on_message        # callback(src, dst, bytes, private: bool)
        self.stats = collections.Counter()

    def add(self, t: Transport):
        t.hub = self
        self.transports.append(t)
        return t

    async def start(self):
        for t in self.transports:
            await t.start()

    # --- dedup ---
    def _seen(self, k, now):
        for old in [x for x, ts in self.seen.items() if now - ts > self.dedup_secs]:
            del self.seen[old]
        if k in self.seen:
            return True
        self.seen[k] = now
        return False

    # --- airtime ---
    def _airtime_ok(self, frame, p):
        m = MOD_TABLE.get(p["mod_hint"] & 0x0F, MOD_TABLE[1])
        ok = self.airtime.take(lora_airtime(len(frame) + 16, m["sf"], m["bw"], m["cr"]))
        if not ok:
            self.stats["airtime_drop"] += 1
        return ok

    def _send(self, t, frame, **kw):
        coro = t.send(frame, **kw) if kw else t.send(frame)
        asyncio.ensure_future(coro)

    def _fanout(self, frame, p, exclude=None, radio=True):
        for t in self.transports:
            if t is exclude:
                continue
            if t.is_radio:
                if radio and self._airtime_ok(frame, p):
                    self._send(t, frame)
                    self.stats["radio_tx"] += 1
            else:
                self._send(t, frame)

    # --- local originations (browser, BLE, Python API) ---
    def originate(self, frame: bytes, source=None):
        p = unpack_frame(frame)
        if not p or self._seen(dedup_key(frame), time.monotonic()):
            return
        self.stats["originated"] += 1
        self._fanout(frame, p)
        self._local(p)

    def send_message(self, dst: int, body: bytes, private=False, ttl=4, mod=1):
        flags = FLAG_PUBLIC_CHIRP
        if private:
            if not self.crypto:
                raise RuntimeError("no key configured")
            flags = FLAG_PRIVATE_ENC
            body = self.crypto.seal(flags | (FLAG_FRAGMENTED if len(body) + GhostCrypto.OVERHEAD >
                                             self._mtu() else 0), mod & 0x0F, self.node_id, dst, body)
            flags |= FLAG_FRAGMENTED if len(body) > self._mtu() else 0
        frames = fragment(flags, mod, ttl, self.node_id, dst, body, self._mtu())
        for f in frames:
            self.originate(f)
        return frames

    def _mtu(self):
        return min([t.mtu for t in self.transports] or [MAX_PAYLOAD_SIZE])

    # --- received from a transport ---
    def on_frame(self, frame: bytes, t: Transport, meta: dict):
        p = unpack_frame(frame)
        if not p:
            self.stats["bad"] += 1
            return
        k = dedup_key(frame)
        if self._seen(k, time.monotonic()):
            self.stats["dup"] += 1
            h = self.pending.pop(k, None)
            if h and t.is_radio:
                h.cancel()                   # someone closer to the edge already relayed it
                self.stats["relay_cancelled"] += 1
            return
        self.stats["rx"] += 1
        self._local(p)
        for c in self.transports:            # always echo to local clients
            if c.name in ("ws", "ble") and c is not t:
                self._send(c, frame)
        if p["ttl"] <= 1 or p["dst_id"] == self.node_id:
            return
        relayed = with_ttl(frame, p["ttl"] - 1)
        for c in self.transports:            # internet links relay at once
            if c is t or c.is_radio or c.name in ("ws", "ble"):
                continue
            if c.name in ("tcp", "phone"):
                self._send(c, relayed, exclude=meta.get("link"))
            else:
                self._send(c, relayed)
        radios = [c for c in self.transports if c.is_radio]
        if radios:
            delay = self._contention_delay(meta.get("snr"))
            loop = asyncio.get_running_loop()
            self.pending[k] = loop.call_later(delay, self._radio_relay, k, relayed, p)

    def _contention_delay(self, snr):
        # Low SNR = far away = relay first (reaches new ground). Range -20..+10 dB.
        if snr is None:
            frac = random.random()
        else:
            frac = min(max((snr + 20.0) / 30.0, 0.0), 1.0)
        return self.slot * (frac * self.window_slots + random.random())

    def _radio_relay(self, k, relayed, p):
        if self.pending.pop(k, None) is None:
            return
        for c in self.transports:
            if c.is_radio and self._airtime_ok(relayed, p):
                self._send(c, relayed)
                self.stats["radio_relay"] += 1

    def _local(self, p):
        if p["dst_id"] not in (self.node_id, BROADCAST) or not self.on_message:
            return
        body = self.reasm.add(p)
        if body is None:
            return
        private = bool(p["flags"] & FLAG_PRIVATE_ENC)
        if private:
            if not self.crypto:
                return
            body = self.crypto.open(p["flags"] & ~(FLAG_MORE_FRAGS),
                                    p["mod_hint"] & 0x0F, p["src_id"], p["dst_id"], body)
            if body is None:
                self.stats["auth_fail"] += 1
                return
        self.on_message(p["src_id"], p["dst_id"], body, private)


def read_secret_file(path, what, min_len=32):
    """Read a key file that only its owner can read. Accepts raw bytes or hex text."""
    st = os.stat(path)
    if st.st_mode & 0o077:
        raise SystemExit(f"{what} file {path} is readable by others: chmod 600 it")
    raw = open(path, "rb").read().strip()
    try:
        val = bytes.fromhex(raw.decode())
    except (UnicodeDecodeError, ValueError):
        val = raw
    if len(val) < min_len:
        raise SystemExit(f"{what} must be at least {min_len} bytes")
    return val


def load_channel_key(a):
    """--key-file (preferred), GHOST_KEY_HEX env, or --key-hex (deprecated: visible in ps and shell history)."""
    if getattr(a, "key_file", None):
        k = read_secret_file(a.key_file, "channel key")
    elif os.environ.get("GHOST_KEY_HEX"):
        k = bytes.fromhex(os.environ["GHOST_KEY_HEX"])
    elif getattr(a, "key_hex", None):
        print("[CRYPTO] warning: --key-hex shows the key to every user on this machine; use --key-file")
        k = bytes.fromhex(a.key_hex)
    else:
        return None
    if len(k) != 32:
        raise SystemExit("channel key must be exactly 32 bytes")
    return k


def state_file(a):
    d = os.path.expanduser(getattr(a, "state_dir", None) or "~/.ghost-sdr")
    os.makedirs(d, mode=0o700, exist_ok=True)
    return os.path.join(d, "crypto-state.json")


def add_hardening_args(ap):
    ap.add_argument("--key-file", help="file holding the 32-byte channel key (chmod 600)")
    ap.add_argument("--state-dir", help="where the nonce counter and replay window live (default ~/.ghost-sdr)")
    ap.add_argument("--link-key-file", help="shared key (32+ bytes, chmod 600) that authenticates hub-to-hub links")
    ap.add_argument("--ws-origin", action="append", default=[],
                    help="web page origin allowed to use the hub, e.g. https://raw.githack.com (repeatable)")
    ap.add_argument("--ble-tx", action="store_true", help="let BLE writes transmit (default receive-only)")
    ap.add_argument("--rns", action="store_true", help="turn on Reticulum (default off: PLAIN destination is open)")
    ap.add_argument("--phone-key-file", help="shared key (32+ bytes, chmod 600) for phones as mesh peers; turns the phone lane on")
    ap.add_argument("--phone-port", type=int, default=8770, help="phone peer lane port (default 8770)")
    ap.add_argument("--phone-host", default="127.0.0.1", help="phone lane bind address (a private-network IP to reach phones)")


def add_phone_lane(hub, a):
    if not getattr(a, "phone_key_file", None):
        return
    if a.phone_host in ("0.0.0.0", "::"):
        raise SystemExit("Refusing to bind every interface. Use a private-network address.")
    if not websockets:
        raise SystemExit("the phone lane needs the 'websockets' package")
    hub.add(PhonePeerTransport(a.phone_host, a.phone_port,
                               read_secret_file(a.phone_key_file, "phone key"), origins=a.ws_origin))


def main():
    ap = argparse.ArgumentParser(description="Ghost-SDR hub v2")
    ap.add_argument("--radio-serial", help="USB serial port of a Meshtastic 2.8.3+ node")
    ap.add_argument("--radio-tcp", help="IP of a Meshtastic 2.8.3+ node on Wi-Fi (port 4403)")
    ap.add_argument("--sf", type=int), ap.add_argument("--bw", type=int), ap.add_argument("--cr", type=int)
    ap.add_argument("--peer", action="append", default=[], help="HOST:PORT of another hub")
    ap.add_argument("--tcp-port", type=int, default=9009)
    ap.add_argument("--tcp-host", default="127.0.0.1",
                    help="bind address for hub-to-hub links (default 127.0.0.1); use a private-network IP, never 0.0.0.0")
    ap.add_argument("--ws-port", type=int, default=8765)
    ap.add_argument("--ws-host", default="localhost")
    ap.add_argument("--key-hex", help="32-byte channel key, hex, for FLAG_PRIVATE_ENC")
    ap.add_argument("--airtime-pct", type=float, default=10.0)
    ap.add_argument("--ws-tx-token", action="append", default=[],
                    help="token a browser must present to transmit (repeatable); without one, browsers are receive-only")
    ap.add_argument("--ws-open-tx", action="store_true", help="let any local browser transmit (v1 behaviour)")
    ap.add_argument("--no-rns", action="store_true", help="(kept for old scripts; Reticulum is now off unless --rns)")
    ap.add_argument("--no-ble", action="store_true")
    add_hardening_args(ap)
    a = ap.parse_args()
    key = load_channel_key(a)
    link_key = read_secret_file(a.link_key_file, "link key") if a.link_key_file else None

    hub = GhostHubV2(key=key, airtime_pct=a.airtime_pct, state_path=state_file(a) if key else None,
                     on_message=lambda s, d, b, pr: print(f"[MSG] {s:08x}->{d:08x} "
                                                          f"{'private ' if pr else ''}{b[:60]!r}"))
    phy = {k: v for k, v in (("spread_factor", a.sf), ("bandwidth", a.bw), ("coding_rate", a.cr)) if v}
    if a.radio_serial or a.radio_tcp:
        hub.add(MeshtasticTransparentTransport(serial_port=a.radio_serial, tcp_host=a.radio_tcp, phy=phy))
    peers = [(p.rsplit(":", 1)[0], int(p.rsplit(":", 1)[1])) for p in a.peer]
    if a.tcp_host in ("0.0.0.0", "::") or a.ws_host in ("0.0.0.0", "::"):
        raise SystemExit("Refusing to bind every interface. Bind a private-network IP instead.")
    try:
        hub.add(TcpMeshTransport(a.tcp_port, peers, host=a.tcp_host, link_key=link_key))
    except ValueError as e:
        raise SystemExit(str(e))
    if websockets:
        hub.add(WebSocketTransport(a.ws_host, a.ws_port, a.ws_tx_token, a.ws_open_tx, origins=a.ws_origin))
    if not a.no_ble:
        hub.add(BleTransport(allow_tx=a.ble_tx))
    if a.rns:
        hub.add(ReticulumTransport())
    add_phone_lane(hub, a)

    async def run():
        await hub.start()
        print(f"[HUB v2] node {hub.node_id:08x} | ws://{a.ws_host}:{a.ws_port} | tcp {a.tcp_host}:{a.tcp_port}"
              f"{' | LoRa via Meshtastic transparent node' if (a.radio_serial or a.radio_tcp) else ''}")
        await asyncio.Event().wait()
    asyncio.run(run())


if __name__ == "__main__":
    main()
