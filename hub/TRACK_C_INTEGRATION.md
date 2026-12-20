# Track C ↔ Ghost Hub v3 integration

This integration connects the existing Ghost-SDR RP13 lane to the Track C runtime.
It does **not** move or replace Ghost transports, the Ghost packet wrapper, Canoe,
Bell, or the 13-byte RP13 wire frame.

## Runtime path

`GhostHubV3._local()` removes the Ghost envelope and passes only its RP13 payload
to `_rp13_local()`. The opt-in launcher in `ghost_hub_v3_track_c.py` hooks that
admission point and sends the unchanged 13-byte payload to Track C using its
LWR1/LWS1 Unix-domain socket protocol. The profile is explicitly `rp13-v1`.
No peer identity is asserted by this adapter because the current Ghost ingress
metadata is not established here as an authenticated peer binding.

If the socket is missing, times out, or returns malformed IPC, the frame is dropped.
The launcher never falls back to the hub's in-process StateEngine. Ghost's existing
TCP, WebSocket, Meshtastic, BLE, Reticulum, relay, TTL, and dedup code remains intact.
Bell's application responder remains in Ghost and receives the same frame after the
Track C decision.

## Run the two-node Canoe/Bell test through Track C

Start two isolated Track C runtime instances first (one per Ghost node):

```sh
sudo systemctl daemon-reload
sudo systemctl start lweb-rp13-runtime@a.service lweb-rp13-runtime@b.service
python3 two_nodes_track_c.py --runtime-socket-a /run/lweb-a/rp13.sock \\
  --runtime-socket-b /run/lweb-b/rp13.sock --once
```

The harness still starts the existing Node A, Node B, and Canoe-style client as separate
processes. Only the child hub executable is substituted with `ghost_hub_v3_track_c.py`.
Omit `--once` to leave the demo running for Canoe.

For manual operation, start each Ghost node with this launcher instead of
`ghost_hub_v3.py`:

```sh
python3 ghost_hub_v3_track_c.py --runtime-socket /run/lweb/rp13.sock \
  --rp13-id 11 --tcp-port 9009 --ws-port 8765 --ws-tx-token "$TOKEN" --no-rns --no-ble

python3 ghost_hub_v3_track_c.py --runtime-socket /run/lweb/rp13.sock \
  --rp13-id 22 --peer 127.0.0.1:9009 --tcp-port 9010 --ws-port 8766 \
  --bell-dir ./share --no-rns --no-ble
```

Each Track C socket must be accessible to its corresponding Ghost process. Keep the two
runtime instances isolated: Bell uses page 1 on each node, so one shared admission state
would make those page IDs ambiguous.

## Current boundaries

- This hook supports Ghost Hub v3's existing 13-byte RP13 v1 lane only. RP13E
  remains a separate protected-profile integration and is not inferred or downgraded.
- The Unix socket is local IPC; this does not expose the runtime over TCP or radio.
- No authenticated peer context is passed. Operations requiring peer attribution
  must therefore be rejected by the canonical engine unless a separately verified
  identity binding is added.
- This PR does not install the runtime inside a guest image or enable radio TX.
  Track C runtime deployment remains a separate change.
