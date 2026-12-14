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
- Experimental SF10 custom-CSS reference detector with dual anchors and sub-bin peak interpolation.
- Deterministic little-endian complex-float32 IQ fixture generator and SHA-256 manifest.
- Version-1 Canoe binary observation packer/parser for the local WebSocket API.
- RTT-Ping Site Agent receive adapter for bounded CU8 IQ capture; preserves native bytes and labels hardware-originated data as `captured`.

## Deliberate boundaries

- Morse timing decode is not audio filtering, tone detection, or RF reception.
- AX.25 parsing is not AFSK/GFSK demodulation; FCS is checked when requested.
- APRS is parsed above AX.25, not treated as a waveform.
- JS8Call and M17 need their own compatible modem/protocol implementations.
- SX126x packet mode transports payload bytes; it is not an arbitrary raw-IQ interface.
- The supplied Ghost CSS benchmark is a custom experimental profile, not interoperable LoRa by assumption.
- Machine CHIRP's two-byte header is not guessed. The RP13-derived placeholder is not authoritative.
- Nothing here transmits RF or controls radio hardware.
- The current continuous detector scans integer sample starts; fractional-sample timing under realistic channel impairments remains unvalidated.

## Run tests

Install the optional DSP dependency and run the complete lab suite from the repository root:

```sh
python -m pip install numpy
python -m unittest chirpOS.lab.tests.test_registry chirpOS.lab.tests.test_decoders chirpOS.lab.tests.test_interchange chirpOS.lab.tests.test_ghost_css chirpOS.lab.tests.test_ghost_css_codec chirpOS.lab.tests.test_ghost_css_udp_echo chirpOS.lab.tests.test_rtt_ping_css chirpOS.lab.tests.test_udp_frame_link chirpOS.lab.tests.test_cf32_fixtures chirpOS.lab.tests.test_canoe_wire chirpOS.lab.tests.test_cross_medium chirpOS.lab.tests.test_rtt_ping_adapter -v
```

## Research interchange and reference vectors

- `interchange.py` provides a version-1 archival observation/derivation model. It preserves original bytes, verifies SHA-256, and links derived outputs to their parent hashes. It is not a transport frame.
- `tests/fixtures/reference_vectors.json` contains initial PCM, OpenChirp tone-index, Manchester, and four-slot PPM vectors. These are deliberately small and disclose their assumptions.
- `tests/test_interchange.py` checks byte preservation, metadata, profile uncertainty, transformation provenance, and vector calculations.


## Native binary and medium-adapter foundation

See [Ghost-SDR Native Frame Contract](../docs/CHIRP-NATIVE-FRAME-CONTRACT.md) for the exact experimental v1 header layout, its boundaries with original source bytes and Canoe's local API, and the decisions still open before interoperability.

- `native_frame.py` defines a 12-byte, big-endian Layer 1 envelope: magic, version, message type, node ID, session epoch, reserved byte, and payload length, followed by up to 255 payload bytes. It contains no PHY parameters.
- `medium_adapter.py` defines immutable frame metadata and transformation records plus deterministic ideal-channel symbol-packing fixtures for CSS-shaped 10-bit symbols, acoustic tone indices, and optical slot indices. Its internal length prefix is uint16 so it can carry the maximum 267-byte Layer 1 frame; that prefix is adapter framing, not part of the native frame.
- These reference adapters prove reversible digital packing only. They are **not** LoRa CSS waveform modems, acoustic FSK/chirp transceivers, or optical OOK/PPM waveform implementations. IQ polarity labels are metadata in the CSS fixture, not a physical IQ conjugation or receiver validation.
- `interchange.py` remains the archival observation/derivation record. Use it to preserve original bytes and link transformation outputs; do not create a second archival history in the adapter layer.
- `tests/test_cross_medium.py` checks exact byte equality across the six ideal-channel reference profiles (including 267-byte inputs), malformed native frames, recursive metadata immutability, and symbol padding validation. The recorded source digest is a consistency claim carried with the reference frame, not authenticated provenance. These tests do not establish hardware interoperability or channel robustness.

The canonical invariant for lossless digital adapters is:

`decode(encode(native_bytes)) == native_bytes`

Waveform generation, synchronization, CFO/TOA estimation, FEC, noise/channel models, and hardware acceptance remain separate future work with their own evidence and reference vectors.

## SF10 custom CSS reference implementation

See [Ghost CSS SF10 Reference Implementation](../docs/CHIRP-CSS-REFERENCE-IMPLEMENTATION.md) for the detector's scope, limitations, test coverage, and fixture generation instructions.

Generate portable reference IQ files:

```sh
python -m chirpOS.lab.tools.generate_cf32_fixtures --output-dir ./build/ghost-fixtures
```

The generated files are synthetic test vectors, not captures from an RF device.

## RTT-Ping Site Agent adapter

`adapters/rtt_ping.py` is a standard-library client for the existing
`rtt-ping/remote-sdr/agent.py` API. It reads capabilities/status, creates a
bounded receive-only IQ session, streams CU8 bytes, and wraps the exact bytes
in the existing `NativeObservation` record with frequency, sample rate,
session metadata, SHA-256 integrity, and `provenance.kind = captured`.

This adapter does not implement a second PHY, modify RTT-Ping's authenticated
25-byte RF frame, invoke RF transmit, or turn synthetic IQ into a hardware
capture. It requires the site-agent bearer token supplied by the local runtime;
credentials are not written into observation records. HTTP is accepted only
for loopback development; remote site-agent URLs must use HTTPS.

The client is an adapter library, not the missing long-running Ghost-SDR Node
Runtime. A future runtime can own its lifecycle, multi-site registry mapping,
reverse-pointer resolution, and local browser event API while reusing this
client and the existing Site Agent.

## Integrated RTT-Ping -> Ghost-SDR analysis path

The existing Site Agent client and the experimental DSP bridge now compose
without replacing the native observation:

~~~python
from chirpOS.lab.adapters.rtt_ping import RttPingAgentClient
from chirpOS.lab.dsp.rtt_ping_css import analyze_observation

agent = RttPingAgentClient(site_agent_url, site_agent_token)
observation = agent.capture_iq(duration_s=5.0, site_id="site-a")
record, detections = analyze_observation(observation)
assert record.verify()
~~~

The CU8 bytes are converted to normalized complex samples for the experimental
SF10 detector. The original NativeObservation.raw_data remains unchanged;
the GSD1 detection record is attached as a separate SHA-256-linked
Derivation. GSD1 is an 8-byte big-endian header (magic, version, count)
followed by fixed 20-byte records (sample offset, two 10-bit symbols, CFO,
timing and peak/median ratio). It is an analysis result, not a wire protocol.

A real capture is not assumed to contain Ghost CSS. No detection is a valid
result. The current detector's SF10 anchors and timing assumptions are
experimental; this path has not been validated against a physical radio,
multipath, arbitrary sample-clock offset, or an over-the-air channel.

## Chirp Bridge UDP software loop

- transports/udp_link.py sends and receives opaque Chirp Bridge datagrams
  without rewriting their 13-byte header or adding JSON.
- dsp/ghost_css_codec.py encodes an opaque 13–4096 byte frame into the
  GCS1 big-endian length/CRC envelope, groups five bytes into four 10-bit
  symbols, and synthesizes two SF10 bursts per group.
- transports/ghost_css_udp_echo.py receives one datagram, runs the GCS1
  synthetic encode/decode path, checks byte equality, and returns the original
  frame to the sender. It binds to loopback by default; non-loopback binding
  requires an exact --peer host:port allowlist.

This is a software-only modulation loop. It does not implement Semtech LoRa,
an SX1262 driver, RF transmission, or a real radio channel. UDP itself is not
cryptographically authenticated; use loopback or a trusted network.

## Canoe binary API

`canoe_wire.py` defines the 20-byte big-endian 0x01 observation header and strict pack/unpack validation. CFO is signed 32-bit; PSR is unsigned 16-bit. This is a local application API envelope, not an RF frame or an active WebSocket server.

## NCAP, TEDS, Canoe, and CoT

See [CHIRP NCAP Interoperability](../docs/CHIRP-NCAP-INTEROPERABILITY.md). The NCAP uses one normalized observation model with optional Canoe, JSON, IEEE 1451, and CoT output adapters. The supplied compact TEDS TLV proposal is not treated as IEEE 1451.0-conformant; CoT remains optional and requires validated event semantics and location provenance.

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
