#!/usr/bin/env python3
"""Two real nodes on one computer. One command:

    python3 two_nodes.py            # start both, ring once, stay up for Canoe
    python3 two_nodes.py --once     # start both, ring, print the transcript, stop

Node A (RP-13 id 11) and node B (RP-13 id 22) run as two separate processes and talk
over a real TCP link, exactly as two machines would over Tailscale or WireGuard. B is an
automatic Bell node that holds a welcome file. A third little process plays "Canoe": it
connects to A's WebSocket, hears B's beacon, rings B's sigil, and checks the bytes that
come back against the sigil.

With the nodes up, open Canoe's Bell or TV page on this computer and connect to
ws://localhost:8765 with the token printed below.
"""
import argparse, asyncio, json, os, pathlib, secrets, subprocess, sys, tempfile, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "vendor"))
import bell                                    # noqa: E402
import rp13_codec as codec                     # noqa: E402

WELCOME = b"Hello from node B. You found me by sigil, over a real socket, in 13-byte frames."
NAMES = {0x01: "HELLO", 0x20: "WEB_OPEN", 0x22: "WEB_ACTION", 0x23: "WEB_PATCH_EX", 0x12: "FAX_DELTA"}


def say(who, msg):
    print(f"{time.strftime('%H:%M:%S')}  {who:<7} {msg}", flush=True)


def describe(f):
    d = codec.decode(f, strict=False) or {}
    op = NAMES.get(d.get("opcode"), hex(f[0]))
    extra = ""
    if op == "WEB_OPEN":
        extra = f"node {d['node_id']} page {d['page_id']} slug {d['slug_short']!r}"
    elif op == "WEB_PATCH_EX":
        extra = f"node {d['node_id']} page {d['page_id']} slot {d['slot_id']} {d['utf8_bytes'].rstrip(bytes(1)).decode(errors='replace')!r}"
    elif op == "WEB_ACTION":
        extra = f"from {d['sender_id']} arg {d['arg_bytes'][:6].decode(errors='replace')!r}"
    elif op == "HELLO":
        extra = f"node {d['node_id']}"
    return f"{f.hex()}  {op} {extra}"


async def canoe(token, ws_port):
    import websockets
    me = bell.Asker(100)
    async with websockets.connect(f"ws://127.0.0.1:{ws_port}") as ws:
        await ws.send(json.dumps({"hello": "two-nodes-demo", "auth": token, "rp13": True}))
        say("canoe", "connected to node A: " + await ws.recv())

        async def listen(secs):
            end = time.monotonic() + secs
            while (left := end - time.monotonic()) > 0:
                try:
                    m = await asyncio.wait_for(ws.recv(), left)
                except asyncio.TimeoutError:
                    return
                if isinstance(m, bytes) and len(m) == 13:
                    say("canoe <", describe(m))
                    me.hear(m, int(time.monotonic() * 1000))

        await listen(4)
        if not me.known:
            say("canoe", "no beacon heard yet"); return False
        s = bell.sigil(WELCOME)
        frame = me.ring(s, int(time.monotonic() * 1000), 3000)
        say("canoe >", describe(frame) + f"   (ringing sigil {s})")
        await ws.send(frame)
        await listen(3)
        (r,) = me.settle(10**12, force=True)
        for node, outcome in r.outcomes.items():
            say("canoe", f"node {node}: {outcome}")
        ok = r.content == WELCOME
        say("canoe", ("VERIFIED " if ok else "NOT VERIFIED ") + repr((r.content or b'')[:80].decode(errors='replace')))
        return ok


async def main_async(a):
    token = a.token or ("tok-" + secrets.token_hex(12))
    share = pathlib.Path(tempfile.mkdtemp(prefix="node-b-share-"))
    (share / "welcome.txt").write_bytes(WELCOME)
    hub = str(HERE / "ghost_hub_v3.py")
    py = sys.executable
    A = subprocess.Popen([py, "-u", hub, "--rp13-id", "11", "--tcp-port", str(a.tcp), "--ws-port", str(a.ws),
                          "--ws-tx-token", token, "--no-rns", "--no-ble"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    await asyncio.sleep(1.0)
    B = subprocess.Popen([py, "-u", hub, "--rp13-id", "22", "--tcp-port", str(a.tcp + 1), "--ws-port", str(a.ws + 1),
                          "--peer", f"127.0.0.1:{a.tcp}", "--bell-dir", str(share), "--beacon-secs", "3",
                          "--no-rns", "--no-ble"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    say("system", f"node A pid {A.pid}  ·  node B pid {B.pid}  ·  two separate processes, linked over TCP {a.tcp}")

    async def pipe(p, who):
        loop = asyncio.get_running_loop()
        while True:
            line = await loop.run_in_executor(None, p.stdout.readline)
            if not line:
                return
            if not line.startswith("[RP13]"):
                say(who, line.rstrip())
    tasks = [asyncio.create_task(pipe(A, "node A")), asyncio.create_task(pipe(B, "node B"))]
    await asyncio.sleep(2.0)
    try:
        ok = await canoe(token, a.ws)
        if a.once:
            return 0 if ok else 1
        say("system", f"Up. Open Canoe Bell or TV on this computer → Connect to ws://localhost:{a.ws} · token {token}")
        say("system", "Ctrl-C to stop.")
        await asyncio.Event().wait()
    finally:
        for p in (A, B):
            p.terminate()
        for t in tasks:
            t.cancel()


def main():
    ap = argparse.ArgumentParser(description="Start two real RP-13/Ghost nodes and make them talk")
    ap.add_argument("--once", action="store_true", help="ring once, print the transcript, exit")
    ap.add_argument("--ws", type=int, default=8765)
    ap.add_argument("--tcp", type=int, default=9009)
    ap.add_argument("--token", help="transmit token for browsers (default: random)")
    a = ap.parse_args()
    try:
        sys.exit(asyncio.run(main_async(a)))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
