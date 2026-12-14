# CHIRP Laboratory

The lab separates signal acquisition, modem decoding, link framing, application payloads,
network transport, and semantic interpretation. A profile match is never inferred from
language alone.

## Research and protocol rationale

See [CHIRP Research, Protocol Rationale, and Evidence Register](../docs/CHIRP-RESEARCH-AND-PROTOCOL-RATIONALE.md) for the source-backed comparison of acoustic tone modems, PCM/speech recognition, schema-driven binary decoding, LoRa CSS, optical signaling, current project boundaries, design decisions, security review questions, and the reference-vector plan. It distinguishes verified findings from proposals and unresolved questions.

## Local-first edge gateway architecture

See [CHIRP Edge Gateway Architecture](../docs/CHIRP-EDGE-GATEWAY-ARCHITECTURE.md) for the decision to terminate compact radio messages at a local gateway, expose them to Canoe over a local browser API, and keep WireGuard as optional backhaul. This is an architecture contract; it does not claim the gateway or RF path is implemented yet.

## Implemented foundations

- Language-neutral Unicode symbol tables with explicit unknown-symbol handling.
- Receive-side Morse decoder for measured mark/space runs (not raw audio DSP).
- AX.25 frame parser for already-demodulated bytes and KISS-unwrapped frames.
- APRS text payload parser for validated AX.25 UI information fields.
- LoRa packet-mode byte adapter with explicit payload limits and metadata.
- Explicit external-decoder handoff records for JS8Call and M17; these do not claim to decode.
- Machine CHIRP schema gate: refuses to parse until the authoritative two-byte schema is supplied.
- Ghost codec injection boundary requiring matching codec and model/corpus identity.

## Deliberate boundaries

- Morse timing decode is not audio filtering, tone detection, or RF reception.
- AX.25 parsing is not AFSK/GFSK demodulation; FCS is checked when requested.
- APRS is parsed above AX.25, not treated as a waveform.
- JS8Call and M17 need their own compatible modem/protocol implementations.
- SX126x packet mode transports payload bytes; it is not an arbitrary raw-IQ interface.
- The supplied Ghost CSS benchmark is experimental and not interoperable LoRa by assumption.
- Machine CHIRP's two-byte header is not guessed. The RP13-derived placeholder is not authoritative.
- Nothing here transmits RF or controls radio hardware.

## Run tests

From the repository root:

```sh
python -m unittest chirpOS.lab.tests.test_registry chirpOS.lab.tests.test_decoders -v
```

## Research interchange and reference vectors

- `interchange.py` provides a version-1 archival observation/derivation model. It preserves original bytes, verifies SHA-256, and links derived outputs to their parent hashes. It is not a transport frame.
- `tests/fixtures/reference_vectors.json` contains initial PCM, OpenChirp tone-index, Manchester, and four-slot PPM vectors. These are deliberately small and disclose their assumptions.
- `tests/test_interchange.py` checks byte preservation, metadata, profile uncertainty, transformation provenance, and vector calculations.

Run the complete lab tests from the repository root:

```sh
python -m unittest chirpOS.lab.tests.test_registry chirpOS.lab.tests.test_decoders chirpOS.lab.tests.test_interchange -v
```

## Decoder flow

1. Identify the input representation and physical/modem profile.
2. Decode timing/audio/IQ with a profile-specific modem where applicable.
3. Validate link framing (for example AX.25 FCS).
4. Parse the application payload (for example APRS).
5. Pass decoded text or structured fields to semantic interpretation with provenance.
6. Preserve raw bytes, profile ID, validation status, timestamps and warnings.

## Machine CHIRP

The parser remains intentionally blocked until the authoritative two-byte header
definition and golden packet vectors are imported. No field widths, endianness,
opcode meanings, or 0x01 field semantics are invented here.
