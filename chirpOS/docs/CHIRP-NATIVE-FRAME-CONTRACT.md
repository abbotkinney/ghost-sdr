# Ghost-SDR Native Frame Contract (Experimental v1)

## Status and scope

This document records the current internal Layer 1 envelope implemented by
`chirpOS/lab/native_frame.py`. It is an experimental Ghost-SDR application
message envelope, not a replacement for source-protocol bytes, a radio link
frame, a PHY frame, or an authenticated security envelope.

The implementation is test-covered as a deterministic binary structure. Its
message payload schemas and production identity/session semantics are not yet
frozen. Do not treat the message-type names as complete protocol definitions.

## Byte layout

All multi-byte integers are big-endian. The fixed header is 12 bytes, encoded
by Python struct format `>BBHHIBB`.

| Offset | Width | Field | Meaning |
|---:|---:|---|---|
| 0 | 1 | magic | `0x47` (ASCII "G") |
| 1 | 1 | version | `0x01` |
| 2 | 2 | message type | unsigned 16-bit value |
| 4 | 2 | node ID | unsigned 16-bit value |
| 6 | 4 | session epoch | unsigned 32-bit value |
| 10 | 1 | reserved | must be zero in v1 |
| 11 | 1 | payload length | unsigned byte, 0–255 |
| 12 | 0–255 | payload | opaque message-type-specific bytes |

The complete frame is exactly `12 + payload_length` bytes, with a maximum of
267 bytes. Decoders reject unknown message types, unsupported versions,
non-zero reserved values, truncation, and trailing bytes.

## Current message-type identifiers

| Value | Name | Payload schema status |
|---:|---|---|
| `0x0001` | `TELEMETRY_SHORT` | opaque; not yet frozen |
| `0x0002` | `COMMAND_SHORT` | opaque; not yet frozen |
| `0x0003` | `OCTP_BULK_REF` | opaque; not yet frozen |
| `0x0004` | `TEDS_CAPABILITY` | opaque; not yet frozen |

These identifiers classify intended message families only. They do not define
field offsets inside payloads, establish trust, authorize commands, or imply
that a payload has passed CRC, FEC, authentication, or semantic validation.

## Preserve original bytes

The Layer 1 envelope must not overwrite or normalize an acquired source
representation.

- `NativeObservation.raw_data` in `interchange.py` remains the authoritative
  byte-for-byte capture of the observed input.
- A Ghost-SDR `NativeFrame` created from that observation is a derived
  application representation. Record it as a derivation with its input and
  output hashes; retain the original observation unchanged.
- A LoRa packet payload, AX.25 frame, acoustic codeword, PCM sample stream,
  optical symbol stream, RP13 packet, or vendor-specific record is not
  automatically a Ghost-SDR NativeFrame. It needs an explicit, versioned
  decoder/mapper before conversion.
- Unknown or unsupported source formats remain opaque bytes with provenance.
  Do not guess their schemas.

## Keep adjacent formats distinct

### Medium adapter packing

`medium_adapter.py` provides ideal-channel digital symbol-packing fixtures.
Its private uint16 byte-length prefix allows an adapter to carry up to 65,535
input bytes; it is not part of the 12-byte NativeFrame and is not transmitted
as a universal CHIRP header. The current cross-medium tests include the
maximum 267-byte NativeFrame.

The integer symbol indices in these adapters are not characters and are not
the linguistic mappings in `symbols.py`. CSS polarity labels are metadata,
not physical IQ conjugation. These fixtures do not implement LoRa CSS,
acoustic waveforms, optical timing, synchronization, FEC, or hardware I/O.

### Canoe local API

`canoe_wire.py` defines a separate 20-byte local observation API header plus
its payload. It is not the NativeFrame header and is not an RF wire format.
Do not silently replace either format or assume one is embedded in the other.
Any future bridge between them must specify the exact mapping and retain the
source bytes.

### Existing protocols

RP13/RP13E, LoRaWAN, AX.25, APRS, OpenChirp, and other existing formats retain
their own specifications and byte semantics. This contract does not claim
compatibility with them.

## Integrity and security boundary

The v1 NativeFrame has no CRC, FEC, MAC, signature, encryption, replay window,
or authenticated identity. A SHA-256 digest is useful for detecting accidental
changes when the trusted original bytes are retained, but a digest carried in
the same untrusted frame is not proof of authenticity.

Keep these checks separate and explicit:

1. PHY/modem detection and synchronization.
2. Link framing and FEC validation.
3. NativeFrame structural validation.
4. Payload schema and semantic validation.
5. Identity, authentication, authorization, and replay protection.

A valid magic byte or message type must never promote an observation to
`CRYPTO_AUTHENTICATED` or authorize radio transmission.

## Decisions still open

Before this becomes a stable interoperable protocol, specify and test:

- node ID allocation, uniqueness, and reassignment rules;
- session epoch creation, persistence, reboot behavior, and wrap handling;
- exact payload schemas and versioning for each message type;
- fragmentation and bulk-reference semantics above the 255-byte payload cap;
- integrity and authentication profiles, including replay and key lifecycle;
- command authorization, queue limits, expiry, and receipt semantics;
- negotiation and downgrade behavior across protocol versions.

Until those decisions are documented and independently tested, keep this
contract experimental and keep radio transmit disabled by default.
