# Ghost hub v3 · the unified hub

One hub, every Ghost transport, canonical RP-13 on all of them.

- **Keeps v2:** Meshtastic transparent radio, hub-to-hub TCP, WebSocket for Canoe, BLE,
  Reticulum, managed flood with relay cancel, airtime budget, ChaCha20-Poly1305 private frames.
- **RP-13 lane:** a canonical RP-13 v1 frame (13 bytes, byte 0 = version|opcode) rides as the
  payload of a Ghost frame with `FLAG_RP13` (0x20). The hub carries it and never reinterprets
  it: it is checked by the reference codec on the way in and out, admitted by the reference
  StateEngine, and moved by Ghost TTL/dedup/relay. Bare 13-byte frames from local clients are
  wrapped automatically. Legacy Ghost frames keep working unchanged.
- **Bell:** `--bell-dir FOLDER` makes the hub an automatic node. It answers every ring with
  HAVE (verified bytes) or NONE; silence is recorded by the asker. Files over 1,518 bytes are
  served as constellations (a manifest sigil plus part sigils).
- **chirpOS:** `ChirpOSPacketTransport` bridges any chirpOS packet transport
  (`max_packet_size`, `send_packet`, `receive_packet`, per chirpOS/adapters/packet-transport-contract.md).
  One Ghost frame = one packet, bytes untouched, and transmit stays OFF unless `allow_tx=True`.
- **Canoe:** a WebSocket client that sends `{"hello":…, "auth": token, "rp13": true}` gets bare
  13-byte RP-13 frames, which is what Canoe's Bell page speaks.

## Make it real: two nodes, one command
    pip install websockets
    python two_nodes.py

Starts node A and node B as two separate processes linked over TCP. B holds a file;
a Canoe-style client on A rings B's sigil and verifies the bytes that come back. It then
stays up: open Canoe Bell or TV on the same computer and connect to `ws://localhost:8765`
with the printed token. To use two computers, run `ghost_hub_v3.py` on each and point
`--peer` at the other over Tailscale or WireGuard.

## Run
    pip install websockets            # optional extras: cryptography, bless, rns
    python ghost_hub_v3.py --rp13-id 11 --ws-tx-token <24+ char token>
    python ghost_hub_v3.py --rp13-id 22 --peer 127.0.0.1:9009 --tcp-port 9010 --ws-port 8766 --bell-dir ./share
    python -m pytest -q               # 9 end-to-end tests

Then open Canoe → Bell → Connect to hub (`ws://localhost:8765` on the same phone, or `wss://`
through your private network). Add `--radio-serial /dev/ttyACM0` for a Meshtastic node in
transparent mode.

## Boundaries
- Loopback binds by default; `0.0.0.0` is refused. Hub-to-hub TCP has no auth of its own:
  link hubs over Tailscale/WireGuard/SSH.
- RP-13 v1 is unauthenticated. Use FLAG_PRIVATE_ENC or RP-13E for anything private.
- A transparent-mode radio talks to Ghost hubs only; stock Meshtastic nodes won't understand it.
- Tested in software and over real local sockets. Not yet tested on radio hardware.

## Hardening (2026-12-19)

Safe by default. What changed, and the flags:

| Risk | Now |
|---|---|
| Nonce reuse after a restart (AEAD counter started at random) | Counter blocks are reserved on disk before use (`--state-dir`, default `~/.ghost-sdr`, file mode 600). A restart always resumes above anything ever used. |
| Replay after a restart | The replay window is saved and reloaded per key. |
| Key on the command line (`--key-hex` shows in `ps`) | `--key-file` (must be chmod 600) or `GHOST_KEY_HEX`. `--key-hex` still works but warns. |
| Hub-to-hub TCP had no auth | `--link-key-file` (32+ bytes, chmod 600): fresh nonces per link, HMAC-SHA256 tag and sequence number on every frame. Forged or replayed frames drop the link. A non-loopback bind refuses to start without it. |
| Any website could open the local WebSocket | Origin allow-list: local pages and non-browser clients only, plus each `--ws-origin` (for the Canoe beta: `--ws-origin https://raw.githack.com`). Frames capped at 4 KB; tokens compared in constant time. |
| Anyone in BLE range could write frames | BLE is receive-only unless `--ble-tx`. |
| Reticulum PLAIN destination open to all | Off unless `--rns`. (`--no-rns` still accepted.) |
| Reassembly could be flooded or crash on a bad index | Index and count checked; at most 64 open messages, 8 per sender. |

Tests: `python -m pytest test_hardening.py test_ghost_hub_v3.py` (19 pass). Not yet run on radio hardware.

## Phone peer lane (2026-12-19)

Phones are first-class mesh nodes, not clients. A phone on this lane gets the same dedup, TTL and relay
rules as LoRa and hub links, receives every relayed frame, and relays too. Frames are byte-identical on
every lane (only TTL drops per hop). Phones mesh with each other over Wi-Fi Aware; one gateway phone links
up to the hub here.

    python ghost_hub_v3.py --phone-key-file ~/.ghost-sdr/phone.key --phone-host <private-net IP>

Default port 8770 (8765 stays for the browser WebSocket). Each phone proves the key; every frame carries
an HMAC tag and a sequence number each way. Client: `phone-peer.js` (browser, Android WebView, Node 22).
Tests: `test_phone_peer.py` runs real phone-peer.js in Node: phone A → hub A → LoRa + locked link → hub B → phone B.
