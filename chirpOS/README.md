# chirpOS

**The radio and hardware operating-environment track inside Ghost-SDR.**

chirpOS is the hardware-facing layer for bringing radio devices, SDRs, concentrators, and related peripherals into the Ghost-SDR ecosystem. It is inspired by the practical architecture of ChirpStack GatewayOS, but is not a fork of GatewayOS and is not itself the Ghost-SDR messaging protocol.

## Boundary

- **chirpOS:** host integration, hardware discovery, device capability inventory, driver/adapter lifecycle, resource limits, diagnostics, and eventually deployable radio-node images.
- **Ghost-SDR core:** peer identity, encrypted messaging, store-and-forward, routing, replay protection, delivery receipts, and shared Android/browser protocol semantics.
- **SDR agent:** the site-local process that owns radio hardware and exposes a narrow authenticated API. It must not expose arbitrary shell execution.
- **RTT-Ping:** radio-site discovery, endpoint health/capabilities, RF test orchestration, and measured RF/network diagnostics.
- **Transports:** IP/WireGuard, Wi-Fi Aware, Bluetooth, and radio links remain adapters; no single transport is mandatory for all operation.

## Design principles

1. **Linux first.** Begin as a user-space operating environment on ordinary Linux/OpenWrt-class hosts. A custom kernel or complete OS image is a later milestone, not a current claim.
2. **Hardware-neutral contracts.** Define a common adapter lifecycle and capability manifest. Hardware-specific drivers stay behind adapters.
3. **Discover, then verify.** A manifest describes claimed capabilities; successful initialization and runtime checks establish what the device can actually do.
4. **Resource-bounded operation.** Services and jobs declare memory, CPU, storage, and I/O budgets. Defer work rather than destabilize the host.
5. **Offline-capable.** Local inventory, diagnostics, and safe local operations continue without cloud access.
6. **Separation of privilege.** The SDR agent owns device access and exposes only explicit authenticated operations. No arbitrary shell or unrestricted hardware passthrough.
7. **Safe lifecycle.** Supervise workers, record enough state to recover, and design future updates for verification and rollback.
8. **Auditable interfaces.** Prefer compact deterministic binary formats on constrained links, with human-readable manifests and diagnostics at configuration boundaries.

## Initial module layout

- `adapters/` — common adapter contract and hardware-specific implementations. See [packet transport contract](adapters/packet-transport-contract.md) for the optional RP13 CDF one-way data path.
- `inventory/` — read-only device discovery and capability reporting.
- `runtime/` — worker lifecycle, health, resource budgets, and recovery.
- `radio/` — radio/concentrator abstractions; no unverified hardware assumptions.
- `sdr-agent/` — narrow authenticated site-local API boundary.
- `profiles/` — documented host and hardware profiles with tested compatibility notes.
- `docs/` — architecture decisions, hardware matrix, bring-up and test procedures.

## Relationship to the rest of Venice

| Project | Owns |
|---|---|
| Ghost-SDR | Digital communications, identity, messaging, routing, and transport semantics |
| chirpOS | Radio hardware operating environment, adapters, and SDR-node runtime |
| RTT-Ping | Site registry, RF diagnostics, and test orchestration |
| RP13 / RP13E | Constrained binary link formats and authenticated envelope options where adopted |
| Venice Kernel (`kernal`) | General machine resource runtime and machine-level contracts; not this radio-specific project |
| Venice Oracle | Federation, assertions, and governance records; not a local boot dependency |

chirpOS should integrate with Ghost-SDR through the SDR-agent and adapter contracts. It must not duplicate Ghost-SDR's messaging, identity, or routing core.

## First implementation milestone

1. Define a versioned hardware-adapter manifest and lifecycle contract.
2. Implement read-only hardware inventory on a normal Linux host.
3. Report detected devices separately from initialized and verified devices.
4. Add a small resource/health supervisor for adapter workers.
5. Add the first radio adapter only after its supported hardware and driver versions are explicitly documented.
6. Add automated tests using simulated devices so development does not depend on physical hardware.

## Non-goals for the first milestone

- Replacing Linux or claiming a new kernel.
- Reimplementing Ghost-SDR identity, encrypted messaging, store-and-forward, or routing.
- Assuming a detected radio is authorized for transmission.
- Exposing arbitrary shell commands through the SDR agent.
- Claiming GatewayOS or hardware compatibility before testing the exact host, driver, and device combination.

## Experimental CDF packet integration

RP13 now has an independent Chirp Data Frame (CDF v1) profile for one-way binary data, plus a bounded fragment reassembler and a UDP reference adapter. chirpOS may expose the same packet interface for radio hardware, but CDF is not the Ghost-SDR identity or encrypted messaging protocol. The adapter contract is documented separately; no radio driver or hardware transmission is claimed as implemented.

## CHIRP Laboratory

See [CHIRP Laboratory MCP](docs/CHIRP-LAB-MCP.md) for the profile taxonomy and signal-processing pipeline. It keeps Ghost CHIRP, human-originated radio profiles, the user's two-byte machine CHIRP, RTT-Ping's RF frame, Chirp Bridge's 13-byte frame, and Reticulum/RNode as separate layers.

The working directory and file ownership map are documented in [CHIRP OS / CHIRP Laboratory Project Index](PROJECT-INDEX.md). The executable laboratory is under `lab/`; its tests, synthetic CSS codec, binary UDP software loop, RTT-Ping receive adapter and IQ analysis path are described in [lab/README.md](lab/README.md).

## Status

**Partially implemented; not a complete radio operating system.** The CHIRP Laboratory registry, parser adapters, synthetic software CSS path, UDP echo, RTT-Ping receive adapter and capture-analysis derivation are implemented and covered by the current passing laboratory CI. The CHIRP Laboratory MCP document remains a specification, not a running MCP server. Hardware inventory, general adapter supervisor, deployable radio-node image, physical radio drivers and over-the-air interoperability are not established. The experimental CSS path is not a Semtech LoRa implementation.
