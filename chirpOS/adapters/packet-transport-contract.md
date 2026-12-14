# Chirp packet transport contract

**Status:** integration contract draft. This is an optional raw-data transport profile, not a replacement for Ghost-SDR messaging.

## Boundary

RP13 owns the experimental CDF v1 byte format and reference codec. Ghost-SDR owns peer identity, encrypted messaging, store-and-forward, routing, replay protection, and receipts. chirpOS owns hardware discovery, radio adapter lifecycle, diagnostics, and hardware-specific packet I/O.

A chirpOS radio adapter may expose a packet transport compatible with CDF, but it must not duplicate the CDF codec or silently turn raw CDF data into privileged Ghost-SDR commands.

## Minimal packet interface

A packet transport exposes:

- `max_packet_size`: maximum complete packet size in bytes, including the CDF header.
- `send_packet(packet: bytes)`: send exactly one packet; raise an error if the adapter cannot accept it.
- `receive_packet()`: return exactly one received packet, preserving packet boundaries.

A radio adapter may provide additional metadata (RSSI, SNR, frequency profile, timestamp, receive errors) in a separate local receive record. Do not insert hardware metadata into the CDF payload or alter packet bytes.

## Data-path rules

1. One CDF packet maps to one transport packet.
2. CDF DATA can be sent without HELLO, peer discovery, a session, or an ACK.
3. A transport must not invent an ACK or retry unless a higher-level profile explicitly requests it.
4. The adapter enforces its actual radio payload budget; the CDF 255-byte payload ceiling is not a radio capability claim.
5. Unknown CDF payload kinds are opaque data. They are never interpreted as commands.
6. A raw CDF sender is not proof of peer identity or authorization.
7. Radio transmit permission remains a separate local policy decision. Merely possessing a packet transport does not grant permission to transmit.
8. Keep PHY settings and hardware lifecycle in the adapter/profile layer, not in the CDF codec.

## Security separation

CDF v1 is plaintext and unauthenticated. It is suitable only for non-sensitive experimental data. It must not bypass Ghost-SDR's authenticated/encrypted message path, identity checks, replay protection, or authorization rules. Do not bridge arbitrary received CDF bytes into privileged operations.

## Reference implementation

The RP13 repository currently contains:

- `chirp_data_codec.py`: CDF v1 binary encoder/decoder.
- `chirp_data_runtime.py`: transport-neutral fragmentation sender and bounded reassembler.
- `chirp_data_udp.py`: UDP packet adapter for software-only integration tests.

These are reference implementations, not evidence of an operational radio adapter. Hardware integration follows only after the adapter's exact board, driver, payload limit, and transmit policy are documented and simulated tests pass.
