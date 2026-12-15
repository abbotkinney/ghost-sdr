# CHIRP Language Intelligence: interpretation and generation architecture

**Status:** design contract; no trained LLM is currently present in CHIRP OS.  
**Dictionary and candidate research:** `abbotkinney/Dechirping`.  
**Deterministic adapter and signal laboratory:** `chirpOS/` in Ghost-SDR.  
**Connected signal engine:** RTT-Ping `rf-engine/learning_mcp/`.  
**Evidence assessment:** Oscar (`abbotkinney/oscar-resolve`); Phonecian Supervisor remains the execution authority.

## Purpose

Build an AI-assisted CHIRP interpreter and generator that can translate in both directions:

- human language or later voice -> a typed, validated message -> a named binary/signal format;
- captured or received signal -> verified decoded message -> human-readable meaning or later speech.

This is not one universal chirp format. It is a semantic and adapter layer over distinct signal and message families.

## Existing pieces (do not duplicate)

- Dechirping owns the credited dictionary, candidate register, source attribution, and experiment evidence. Its unverified candidates remain first-class research records.
- Oscar evaluates attribution, schema completeness, evidence references, and verification claims; it cannot promote model-generated claims to verified.
- `lab/symbols.py`: canonical language-neutral symbol-table implementation.
- `lab/adapters/`: existing Morse, packet, AX.25, APRS, Ghost and RTT-Ping adapters.
- `lab/interchange.py`: immutable raw-observation and derivation/provenance records.
- `lab/dsp/`: existing synthetic CSS codec and RTT-Ping IQ analysis.
- `rf-engine/learning_mcp/encoder.py`: RTT-Ping 25-byte authenticated MAC frame -> synthetic complex64 IQ.
- `rf-engine/learning_mcp/decoder.py`: IQ -> authenticated RTT-Ping frames; requires the matching 32-byte MAC key.
- `rf-engine/learning_mcp/challenge.py`: deterministic software channel round-trip and benchmark.
- `rf-engine/learning_mcp/capture.py`: preserves supplied IQ capture and derives decoder-rate IQ.
- `rf-engine/learning_mcp/discovery.py`: conservative chirp-shape hypotheses, not protocol recognition.

The RTT-Ping learning MCPs are algorithmic PHY tools. They do not contain a trained language model. Do not rename them as an LLM or claim they understand arbitrary chirps.

## Three semantic families

1. **Human CHIRP:** human-originated meaning and established conventions such as Morse, operator-entered digital messages, and eventually speech.
2. **Machine CHIRP:** typed machine messages and the user's separate two-byte-header format. The authoritative field layout and golden vectors must be found before implementing this parser.
3. **Ghost CHIRP:** our generated compact representation and synthetic codec.

The family label describes message meaning/origin, not the physical waveform. A human-authored message may be transported by machine-generated CSS. A chirp-shaped waveform does not reveal its payload meaning.

## Layered architecture

1. **Observation intake:** preserve original bytes, IQ, or audio with SHA-256 and declared provenance.
2. **Signal/profile detection:** produce candidate hypotheses only. Do not label a protocol from waveform resemblance alone.
3. **Protocol decoder:** use the owner-approved deterministic parser/PHY implementation. Authentication and integrity checks remain mandatory where defined.
4. **Typed semantic representation:** normalize verified decoded content into a versioned object with explicit source format, field types, and unknown fields.
5. **Language interpretation model:** explain, classify, translate, summarize, or map human intent into a proposed typed object. Return confidence and unresolved fields.
6. **Schema validation and policy:** reject invalid or unauthorized proposals. Unknown fields cannot be silently discarded.
7. **Deterministic encoder:** the format owner converts validated objects to exact bytes/symbols using golden-tested code.
8. **Transport/PHY:** a separately authorized transport moves the result. Model output alone never triggers transmission.

## Model boundary

The model must never:
- invent a missing header layout, opcode, symbol mapping, MAC key, or protocol;
- replace captured evidence with a cleaned-up reconstruction;
- convert low confidence into certainty;
- bypass authentication, replay checks, or human approval;
- emit arbitrary bytes directly onto a radio interface.

The model may:
- explain a verified message in plain language;
- classify among supported, versioned profiles while retaining alternatives;
- map human requests into a typed draft;
- ask for one missing required field or mark the request unresolved;
- generate a human-readable response from verified decoded content.

## Training and evaluation plan

Do not train a general model from scratch as the first step. Start with a deterministic translator and build a curated corpus containing input, expected typed meaning, expected canonical bytes where applicable, source/provenance, schema/profile version, and review status.

Keep synthetic, captured, derived, human-authored, and unverified records distinct. Exclude unverified chirps from the gold evaluation set. Split evaluation data by source/session, not merely random rows, to reduce leakage. Measure exact-byte round-trip accuracy, field-level semantic accuracy, unknown/abstention quality, false profile identification, and robustness to malformed or adversarial inputs.

Only after that baseline exists should a small task-specific fine-tune or classifier be considered. It can improve interpretation and profile selection; it cannot replace deterministic protocol code.

## First deliverable

A text-only, offline translator for one explicitly supported profile:
- human text -> typed object -> existing deterministic encoder;
- existing decoder output -> typed object -> human explanation;
- golden fixtures for both directions;
- raw input and derivation evidence preserved;
- unknown/unsupported inputs safely rejected.

Voice, generalized waveform recognition, model fine-tuning, and over-the-air transmission are later increments, not prerequisites for the first reliable slice.
