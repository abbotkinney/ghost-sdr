# CHIRP Laboratory

The lab separates signal acquisition, modem decoding, link framing, application payloads,
network transport, and semantic interpretation. A profile match is never inferred from
language alone.

## Implemented foundations

- Language-neutral Unicode symbol tables in encoding/symbols/; the previous
  chirpOS.lab.symbols import remains compatible.
- A common interchange record preserving original bytes, optional symbol sequence,
  modem/profile identifiers, sample rate, signal metadata, transformation history,
  evidence provenance, SHA-256 integrity, confidence, and unresolved hypotheses.
- Receive-side Morse decoder for measured mark/space runs (not raw audio DSP).
- AX.25 frame parser for already-demodulated bytes and KISS-unwrapped frames.
- APRS text payload parser for validated AX.25 UI information fields.
- LoRa packet-mode byte adapter with explicit payload limits and metadata.
- Explicit external-decoder handoff records for JS8Call and M17; these do not claim to decode.
- Machine CHIRP schema gate: refuses to parse until the authoritative two-byte schema is supplied.
- Ghost codec injection boundary requiring matching codec and model/corpus identity.

## Deliberate boundaries

- The interchange record is an exchange/archive model, not a new radio wire format.
- Original bytes remain authoritative; symbols are optional observations and never replace them.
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
python -m unittest chirpOS.lab.tests.test_registry chirpOS.lab.tests.test_decoders chirpOS.lab.tests.test_interchange -v
```

## Interchange flow

1. Preserve the exact original byte sequence and calculate SHA-256.
2. Attach a modem ID and documented profile ID; do not infer either from language alone.
3. Add a symbol sequence only when a decoder actually produced one.
4. Record sample rate and signal metadata when known.
5. Append each encoding/decoding transformation with its parameters and optional input/output hashes.
6. Record evidence provenance, confidence, and unresolved hypotheses separately.
7. Exchange the versioned record; each project may consume the fields it understands and retain the rest.

The JSON-compatible interchange representation base64-encodes original bytes to avoid text corruption.
It is not used as the constrained-link or radio packet format.

## Machine CHIRP

The parser remains intentionally blocked until the authoritative two-byte header
definition and golden packet vectors are imported. No field widths, endianness,
opcode meanings, or 0x01 field semantics are invented here.
