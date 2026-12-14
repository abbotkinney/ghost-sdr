# CHIRP Edge Gateway: Local-First RF-to-Canoe Architecture

Status: architecture decision; implementation contract, not a claim of working RF or browser connectivity.

## Decision

Use a compact, medium-specific CHIRP message at the RF edge and terminate radio decoding at a local gateway. The gateway exposes decoded application records to Canoe over a local browser interface. WireGuard is an optional routed backhaul adapter, never a prerequisite for local operation.

The local path must work with no WAN, no DNS service, no STUN/TURN, and no WireGuard handshake:

`RF/modem -> decoder -> native binary record -> gateway policy -> local browser API -> Canoe UI`

The reverse path is:

`Canoe UI -> local browser API -> gateway command queue -> selected radio/modem adapter`

## Why this boundary

- A radio link should not need to carry WireGuard's IP/UDP encapsulation or Noise handshake.
- A UDP datagram sent to a WireGuard listener is not the same as an application packet routed through the local `wg0` interface.
- The browser needs application events and commands, not raw Ethernet adjacency.
- WebSocket is a suitable local full-duplex API, but it is not itself a radio protocol or a security layer.
- WireGuard remains useful when a decoded record must reach a remote IP peer. It is an optional egress path.
- A cached Canoe/PWA can render local data while offline, subject to browser secure-context and local-origin rules.

## Layer responsibilities

| Layer | Responsibility | Must not own |
|---|---|---|
| PHY/modem adapter | IQ/audio/optical acquisition, synchronization, demodulation, modem-specific FEC | Browser sessions, IP routing |
| Link/frame adapter | Native frame parsing, frame integrity, sequence/replay metadata | WireGuard handshakes |
| Native record | Preserve decoded bytes and profile/provenance metadata | HTTP or browser-specific fields |
| Gateway policy | Validate, authorize, deduplicate, route, queue and timestamp records | Reinterpret unknown bytes |
| Local browser API | Publish events and accept bounded commands | RF modulation details |
| `wg0` adapter | Optional IP backhaul using OS routing through an established WireGuard interface | RF framing or local browser availability |

## Four-symbol payload arithmetic: important qualification

For an ideal LoRa modulation symbol at spreading factor SF, the symbol index has (2^{SF}) possible values and therefore carries SF uncoded bits. Four SF10 symbol indices can be represented as 40 bits (five bytes) if the application deliberately packs four indices.

That arithmetic does **not** mean four arbitrary chirps form a complete interoperable LoRa packet. Standard LoRa packet framing, preamble, sync, header mode, coding rate, interleaving, whitening, CRC, and regional constraints remain applicable when claiming LoRa compatibility. A custom four-chirp sequence must be named and documented as a custom PHY/profile unless it implements the relevant standard packet structure.

Do not confuse four modulation symbols with four bytes, four LoRaWAN application bytes, or a complete packet.

## Security decision: deliberately not frozen yet

AES-CTR preserves length but provides confidentiality only; it does not authenticate a frame. A counter/nonce must never repeat under the same key. A rolling counter alone also needs defined reboot, resynchronization, replay-window, and key-rotation behavior.

The gateway must not label unauthenticated CTR data as authenticated or trusted. Before selecting an RF security profile, specify:

1. threat model and trust boundary;
2. sender identity and key provisioning;
3. unique nonce/counter construction and persistence;
4. integrity/authentication mechanism;
5. replay window and out-of-order behavior;
6. reboot and lost-state recovery;
7. overhead budget and resulting application capacity.

A four-symbol/40-bit budget may be too small to carry payload, freshness, and a meaningful authentication tag together. This is a real capacity trade-off, not something to conceal by stripping headers. Keep a plaintext lab profile for reproducible DSP work and a separately named authenticated profile once its construction is specified.

## Local browser API contract

The first implementation should expose a local, full-duplex WebSocket endpoint with a versioned application envelope. The API is not the RF wire format.

Inbound gateway event categories:
- `observation`: decoded native bytes plus profile, receive metadata, validation state and provenance reference;
- `status`: receiver/gateway health and transport state;
- `receipt`: accepted, rejected, queued, transmitted, expired or failed command status.

Browser-to-gateway command categories:
- `command`: bounded application command with destination/profile, expiry and caller/session context;
- `subscribe`: request event classes and filters;
- `unsubscribe`: remove a subscription.

The API implementation must:
- bind to loopback by default; LAN exposure requires an explicit configuration;
- reject oversized messages and unknown mandatory versions/types;
- validate every command against a gateway policy before dispatch;
- apply bounded queues, expiry and backpressure;
- report command receipts rather than claiming RF transmission succeeded on enqueue;
- keep browser UI state separate from radio frame bytes;
- never execute shell commands received from the browser or radio;
- use an origin policy and an appropriate secure local origin when required by browser mixed-content rules.

WebSocket payloads should be binary when carrying native binary records. JSON may be used for human-readable control/status metadata, but must not replace the native binary record or become the RF encoding.

## Optional WireGuard adapter

The gateway may forward selected application records to a remote service by sending ordinary IP packets to the remote peer's inner tunnel address. The operating system must route those packets through `wg0`, and the peer's `AllowedIPs` must cover the destination.

Do not send application datagrams to the WireGuard UDP listen port and describe that as injection into `wg0`. Do not make local browser operation wait for WireGuard. PersistentKeepalive is a peer/NAT reachability choice, not a general radio scheduling mechanism; configure it only when the deployment needs it.

## Initial implementation sequence

1. Define a typed gateway observation/command interface independent of a specific radio.
2. Add a loopback-only local browser bridge with bounded queues and explicit receipts.
3. Add a deterministic fake-radio adapter for software-only end-to-end tests.
4. Add a Ghost-SDR adapter that consumes decoded frames without claiming to acquire IQ.
5. Add optional `wg0` egress as a separate adapter, tested independently from local delivery.
6. Only then bind a real radio/modem implementation and schedule real-world hardware validation.

## Acceptance criteria

Software acceptance:
- local event delivery works with networking disabled except loopback;
- a browser client can subscribe, receive an observation, submit a command and receive a receipt;
- invalid versions, oversized messages, unauthorized commands, duplicate IDs and expired commands are rejected deterministically;
- bounded queues apply backpressure without unbounded memory growth;
- the fake-radio adapter tests pass without hardware;
- optional WireGuard routing is disabled by default and does not affect local operation;
- original native bytes and transformation provenance remain recoverable.

Hardware acceptance is a later, separate gate. Software tests do not establish RF range, regulatory compliance, interoperability, or successful over-the-air operation.

## Related work

- [CHIRP Research, Protocol Rationale, and Evidence Register](CHIRP-RESEARCH-AND-PROTOCOL-RATIONALE.md)
- [CHIRP Laboratory](../lab/README.md)
- [Ghost-SDR](../../README.md)
