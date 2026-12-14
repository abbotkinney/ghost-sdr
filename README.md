# Ghost-SDR

Ghost-SDR is the shared digital communications layer for RTT-Ping's Android
and browser clients. It is separate from physical SDR drivers and from the
RTT-Ping multi-site registry.

## System boundary

- **RTT-Ping**: radio-site discovery, endpoint health/capabilities, RF test
  orchestration and measured RF/network diagnostics.
- **Ghost-SDR**: identity, encrypted messaging, store-and-forward delivery,
  peer discovery, routing and transport adapters.
- **SDR agent**: runs at a radio site, owns hardware drivers and exposes a
  narrow authenticated API. It must not accept arbitrary shell commands.
- **Transports**: IP/WireGuard, Wi-Fi Aware, Bluetooth, and radio links are
  adapters. WireGuard provides routed IP reachability, not SDR semantics.

## Shared-core requirement

Android and browser clients must use the same protocol definitions, canonical
message encoding, identity model, replay protection rules and routing semantics.
Platform-specific code belongs in adapters. The core must not depend on Android
framework APIs, browser DOM APIs, or a live network connection.

## Planned modules

- `protocol/`: versioned wire formats, canonical encoding, framing and errors.
- `identity/`: key lifecycle, peer identity and QR exchange.
- `messaging/`: direct messages, group envelopes and delivery receipts.
- `store-forward/`: encrypted durable outbox, retry and expiry.
- `routing/`: peer registry, route selection, hop limits and loop prevention.
- `transports/`: IP/WireGuard, Wi-Fi Aware, Bluetooth and radio adapters.
- `integrations/nostr/`: real Nostr relay client and NIP-defined event handling.
- `integrations/reticulum/`: optional Reticulum/LXMF bridge.

## MCP interfaces

- [Ghost Connect MCP](docs/GHOST-CONNECT-MCP.md) — simple device discovery,
  connection, messaging, object transfer and delivery status.
- [CHIRP Laboratory MCP](chirpOS/docs/CHIRP-LAB-MCP.md) — signal-family
  classification, Ghost codec, human-origin radio profiles and object decoding.

These are architecture contracts. The MCP servers and underlying Ghost-SDR
runtime are not yet implemented; do not treat the specifications as evidence
of working device connectivity or radio operation.

## Current status

This repository now includes an executable, standard-library CHIRP profile registry and decoder-adapter interface. The full Ghost-SDR runtime, MCP servers and concrete radio decoder adapters remain unimplemented. Do not treat this README as evidence
of working Nostr, Reticulum, Bluetooth mesh, Wi-Fi Aware mesh, RF, or offline
messaging functionality.

The first integration contract is documented in RTT-Ping at
`protocol/remote_sdr_api.md`. The registry is metadata-only; a separate SDR
agent and secure IQ streaming protocol are required before remote radio
operation is real.

- [CHIRP Laboratory implementation](chirpOS/lab/README.md) — executable profile registry, symbol tables and receive/parser adapters.

## Canonical CHIRP OS layout

The CHIRP OS and CHIRP Laboratory directory map, authoritative file locations, integrated software path, and preserved alternate implementations are documented in [chirpOS/PROJECT-INDEX.md](chirpOS/PROJECT-INDEX.md). The historical PR #5 alternate model is preserved under [chirpOS/archive/](chirpOS/archive/).
