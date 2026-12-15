# CHIRP OS / CHIRP Laboratory project index

**Canonical home:** `chirpOS/` inside [Ghost-SDR](https://github.com/abbotkinney/ghost-sdr). Do not create a second `chirpOS` root or move these files into another project merely to make the tree look flatter.

## Language intelligence direction

The bidirectional human-language / CHIRP interpreter and generator are specified in [`docs/CHIRP-LANGUAGE-INTELLIGENCE.md`](docs/CHIRP-LANGUAGE-INTELLIGENCE.md). This is a design contract; no trained LLM is currently present. Existing RTT-Ping learning MCPs provide deterministic signal encoding, decoding, capture intake, discovery hypotheses, and synthetic challenge tools.

## What lives here

| Path | Responsibility | Canonical? |
|---|---|---|
| `docs/` | Research, protocol rationale, edge-gateway design, native-frame and CSS contracts, MCP specification | Yes |
| `lab/registry.py`, `profiles.json` | Profile registry and metadata | Yes |
| `lab/adapters/` | Human/radio packet parsers, Ghost codec boundary, RTT-Ping client adapter | Yes |
| `lab/dsp/` | Synthetic CSS waveform, codec, RTT-Ping IQ analysis | Yes |
| `lab/transports/` | Binary UDP frame transport and software-only CSS UDP echo | Yes |
| `lab/native_frame.py` | Existing experimental native frame; not a universal machine CHIRP schema | Yes, status remains experimental |
| `lab/interchange.py` | Raw observation, SHA-256 integrity and derivation provenance | Yes |
| `lab/symbols.py` | Existing symbol table compatibility implementation | Yes; do not relocate or replace as part of this integration |
| `lab/medium_adapter.py` | Ideal-channel digital packing fixtures, not physical modems | Yes |
| `lab/tests/` | Conformance tests and fixtures | Yes |
| `archive/` | Preserved competing or superseded proposals with provenance | Historical only; never import at runtime |

## Integrated software path

1. Canoe Stateless uses the authenticated Chirp Bridge browser-facing API.
2. Chirp Bridge keeps its 13-byte application frame opaque and forwards configured UDP datagrams; its separate SDR proxy retains the Site Agent credential server-side.
3. Ghost-SDR provides the synthetic GCS1/SF10 encode/decode path and returns the exact original frame after verification.
4. RTT-Ping owns the receive-only Site Agent and CU8 IQ capture.
5. Ghost-SDR converts captured CU8 into derived complex samples and records detector results as a hash-linked derivation. The original observation remains authoritative.

This is a software-defined modulation and transport demonstration. It is not Semtech LoRa, physical RF transmission, or hardware validation. The experimental CSS detector is not assumed to recognize arbitrary radio captures.

## Protocol boundaries

- Chirp Bridge application frame, RP13/RP13E frames, RTT-Ping RF frames, native observation records, GCS1 software-codec envelope, and GSD1 detector derivation are distinct formats with distinct purposes.
- The GCS1 envelope is for the Ghost-SDR synthetic codec path. GSD1 is a detector result, not a wire protocol.
- The authoritative two-byte machine CHIRP schema remains a separate unresolved contract; the RP13-derived placeholder is not promoted to authority.
- Do not infer a shared language alphabet or replace source bytes with symbols.

## Preserved proposal

[PR #5 alternate interchange and symbol-package proposal](archive/2026-12-14-pr5-alternate-model/README.md) is preserved because it conflicts with the established `NativeObservation` / `Derivation` implementation. The existing `lab/symbols.py` remains canonical. The alternate proposal is not imported or used by runtime code.

## Current implementation status

- CHIRP Laboratory registry, parser adapters, synthetic CSS codec, UDP echo, RTT-Ping adapter and DSP analysis path: implemented with passing GitHub CI on the inspected main commit.
- Chirp Bridge binary UDP and RTT-Ping proxy endpoints: merged; current main CI is failing and requires repair before the bridge can be called green.
- Canoe Stateless UDP and receive-only SDR browser clients: merged; current main CI passed.
- Physical RF driver, over-the-air interoperability, arbitrary CSS demodulation under realistic channel conditions, native Android Bluetooth bridge, and full long-running Ghost-SDR Node Runtime: not established by these merges.
- CHIRP Laboratory MCP: specification exists; this does not mean a production MCP server is running.

## Preservation rule

Before moving or replacing any file, record its original path, source branch/PR, and content hash. Prefer a compatibility import or a clearly labeled archive over deletion. Canonical code must have one import path and one owner.
