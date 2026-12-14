# CHIRP Research, Protocol Rationale, and Evidence Register

**Status:** Research baseline; not a finalized wire protocol  
**Scope:** Cross-modality signal and data representation research for CHIRP Laboratory  
**Audience:** Implementers, protocol reviewers, security researchers, interoperability partners, and early adopters

> This document records why the laboratory is being built the way it is. It distinguishes verified behavior in existing systems from design proposals and unresolved questions. It is not a claim that Ghost-SDR currently implements every listed modem, codec, or transport.

## 1. Purpose

CHIRP Laboratory investigates how different communication systems represent information and how those representations can be preserved, decoded, compared, and mapped into common application-level meaning.

The objective is **not** to invent one universal alphabet or force every medium into one symbol set. The objective is to identify the common binary/data concepts underneath different systems while retaining each system's native representation and physical-layer behavior.

The guiding rule is:

**Preserve what was actually received; attach interpretations as traceable, independently testable derivations.**

This makes it possible for another decoder, researcher, or implementation to challenge an interpretation without destroying the original evidence.

## 2. Evidence labels

Claims in this document should be read using these labels:

- **Verified in source:** behavior directly inspected in the cited implementation.
- **Specified:** behavior described by a published standard or vendor specification.
- **Observed in project code:** behavior found in this repository or a related project; not independently validated over hardware.
- **Design proposal:** a recommended CHIRP architecture choice, not an existing standard.
- **Unresolved:** insufficient evidence; do not implement by guessing.

A source-code inspection proves what that source version does. It does not prove interoperability, regulatory compliance, hardware performance, or conformance to a separate standard.

## 3. Terminology: keep the layers distinct

These terms are not interchangeable:

| Term | Meaning |
|---|---|
| Sample | A measured value at a point in time (for example, one PCM amplitude or one complex IQ value). |
| Symbol | A discrete decision or value used by a modulation or coding scheme. |
| Codeword | A sequence after error-control coding, such as Reed–Solomon parity. |
| Frame | A protocol-defined bounded unit with framing/header/payload/check fields. |
| Payload | The data carried by a frame or packet. |
| Transcript | A semantic interpretation such as recognized speech text. |
| Profile | A named set of parameters and rules needed to interpret a representation. |
| Transformation | A documented operation that derives one representation from another. |

A byte is not automatically a symbol. A detected tone is not automatically a character. A speech transcript is not the original audio. A packet payload from a radio's packet engine is not raw RF or raw IQ.

## 4. Existing systems examined

### 4.1 Cawfree/OpenChirp: acoustic multi-frequency tone modem

**Evidence:** implementation source inspected in `ChirpFactory.java` and `MainActivity.java`.

Repository: https://github.com/Cawfree/OpenChirp

Verified implementation details:

- Uses a 32-character alphabet, `0123456789abcdefghijklmnopqrstuv`, representing 5-bit symbol values.
- Tone frequencies are generated from a base frequency of 1760 Hz with semitone-ratio spacing (approximately 1.05946311 per symbol).
- A tone lasts approximately 85 ms.
- Audio output is 44.1 kHz, mono, signed 16-bit PCM; samples are emitted little-endian.
- The logical Reed–Solomon codeword has 31 symbols over a 5-bit field: 23 data positions and 8 parity positions.
- The transmitted content consists of a two-symbol identifier/header plus a fixed ten-symbol payload, followed by eight parity symbols. The receiver restores the omitted zero-padding positions before decoding.
- The receiver detects pitch, selects a symbol candidate, reconstructs the codeword, performs Reed–Solomon decoding, and checks the identifier.

Important distinction: this is an **acoustic multi-frequency tone modem**. It is not Semtech LoRa chirp spread spectrum merely because its project name contains “Chirp.”

Design lessons:

1. A symbol alphabet can be medium-specific and need not be a natural-language alphabet.
2. Error correction operates on symbol values and a defined finite field; it is a separate layer from the payload's meaning.
3. Framing/identifier checks are distinct from error correction.
4. Tone timing, pitch estimation, and confidence are receiver observations and should be preserved when available.
5. The original audio samples and the detected symbol sequence are different evidence objects.

Sources:
- https://github.com/Cawfree/OpenChirp/blob/master/android/app/src/main/java/io/github/cawfree/chirp/ChirpFactory.java
- https://github.com/Cawfree/OpenChirp/blob/master/android/app/src/main/java/io/github/cawfree/chirp/MainActivity.java

### 4.2 Google Cloud Speech-to-Text: PCM is not text

**Evidence:** official Google Cloud documentation.

References:
- https://cloud.google.com/speech-to-text/docs/encoding
- https://cloud.google.com/speech-to-text/docs/reference/rest/v2/projects.locations.recognizers

Key findings:

- `LINEAR16` denotes signed 16-bit little-endian linear PCM samples.
- Sample rate, channel count, and encoding are interpretation parameters, not optional descriptive decoration.
- WAV is a container. It can contain PCM or other encodings; the container name alone does not identify the sample encoding.
- A transcript, word timestamps, alternatives, and confidence are recognition outputs. They are not a reversible representation of the source waveform.
- A lossless audio codec/container and a recognition transcript serve different purposes.

Design lessons:

1. Keep original audio bytes and audio-format parameters together.
2. Keep recognition output as a derived interpretation, with model/service identity and confidence if available.
3. Never substitute transcript text for the source recording in an evidence record.
4. Distinguish raw sample representation from file/container representation.

### 4.3 OpenChirp Easybits: bytes interpreted through schemas

**Evidence:** OpenChirp Easybits repository README and Go service implementation inspected.

Repository: https://github.com/OpenChirp/easybits-service

The inspected flow is:

1. MQTT receives a Base64 representation of raw device bytes.
2. The service decodes Base64 to recover the bytes.
3. A byte translator maps configured offsets to named transducer values.
4. Easybits uses a configured Protobuf field map to interpret/construct fields.
5. Named values are published to MQTT topics; transmit performs the reverse construction/serialization path.

The central lesson is that **the bytes and the schema are separate**. A receiver may have bytes but not know their meaning until it has the correct mapping.

Protobuf's wire format uses field tags derived from field number and wire type. Field names and application meaning are not embedded in the serialized message. A schema is required to interpret fields correctly. Nanopb demonstrates a constrained embedded implementation strategy with generated descriptors and bounded resource use.

Design lessons:

1. Unknown schemas must remain unknown, not be guessed from plausible values.
2. Preserve raw bytes even when a schema successfully decodes them.
3. Keep schema/profile identifiers and versions alongside interpretations.
4. A flexible schema system is useful at the interpretation layer, but it does not automatically make a good tiny radio wire format.

References:
- https://github.com/OpenChirp/easybits-service
- https://protobuf.dev/programming-guides/encoding/
- https://github.com/nanopb/nanopb

### 4.4 Semtech SX126x / LoRa CSS: packet modem versus raw signal

**Evidence:** Semtech SX1261/2 datasheet material and related implementation/research material reviewed.

Reference:
- https://www.semtech.com/products/wireless-rf/lora-connect/sx1262
- https://device.report/m/3a82d71d6096a1a6a489a956dc5f9899c305567ae5f62d9c6fb8012f4003b73f

Key findings:

- LoRa CSS symbols are modem-level discrete values; for spreading factor SF, the symbol alphabet has (2^{SF}) possible values.
- The modem uses chirp-based modulation and receiver-side dechirping/detection to recover symbol values.
- SX126x packet mode provides packet framing behavior, including explicit/implicit header modes, payload length/configuration, and optional payload CRC behavior.
- The packet engine abstracts modem-internal physical-layer processing. A host receiving packet-mode payload bytes must not claim it has captured raw IQ or the full PHY symbol stream.
- The SX126x documentation also describes GFSK-specific features such as whitening. Those GFSK details must not be casually attributed to LoRa mode.

Design lessons:

1. Label packet-mode payload acquisition differently from IQ capture and demodulated-symbol capture.
2. Record modem, radio, PHY mode, spreading factor, bandwidth, coding-rate configuration, sync word, CRC/header mode, and other known profile parameters.
3. Do not claim generic CSS compatibility equals LoRa interoperability.
4. Keep PHY-specific processing in a profile/adapter, not in a universal symbol alphabet.

### 4.5 Optical and LED communications: OOK, Manchester, and PPM

**Evidence:** IEEE 802.15.7 VLC literature and NASA/JPL optical PPM research reviewed.

References:
- https://ieeexplore.ieee.org/document/639284
- https://ntrs.nasa.gov/
- https://www.nasa.gov/

Relevant concepts:

- OOK represents information through on/off intensity states.
- Manchester coding constrains transitions and can support clock recovery.
- PPM represents a value by the position of a pulse among time slots. For a power-of-two number of slots, the position can represent a fixed number of bits.
- Timing recovery and synchronization are essential: a slot-boundary error can become a symbol error.

Design lessons:

1. A pulse's position and duration are measured observations, not text characters.
2. Preserve timing units, sampling resolution, thresholding method, and synchronization evidence.
3. Treat line coding (for example Manchester) separately from application payload encoding.
4. LED/optical links can be represented by the same observation/transform framework without pretending their physical layer is identical to RF or audio.

### 4.6 CryogenicPlanet/chirp: a name collision, not a signal codec

Repository: https://github.com/CryogenicPlanet/chirp

The repository identified under this spelling is a self-hosted coordination board for humans and AI agents, with topics, messages, agents, events, pages, and HTTP/JSON interfaces. It is not evidence of a waveform, modem, or signal encoding standard.

The spelling matters: “CryogenicPlanet” is not “CryptogenicPlanet.” If another repository was intended, it must be identified and reviewed separately.

## 5. Current project boundaries

### Ghost-SDR / CHIRP Laboratory

Current lab foundations include:

- `chirpOS/lab/symbols.py`: language-neutral symbol tables with explicit unknown-symbol handling.
- Morse adapter: operates on measured mark/space timing runs; it is not raw audio DSP.
- AX.25 adapter: parses already-demodulated bytes; it is not AFSK/GFSK demodulation.
- APRS parser: interprets application content above AX.25.
- LoRa packet adapter: accepts packet-mode bytes and metadata; it is not an arbitrary IQ decoder.
- JS8Call and M17 external-decoder handoff records: they do not claim to implement those modems.
- Machine CHIRP schema gate: refuses to parse until the authoritative two-byte header definition and golden vectors are available.

The existing `symbols.py` is the canonical symbol-table implementation. If it is later relocated under an expanded `encoding/symbols/` package, retain a compatibility import. Do not create a second symbol-table implementation.

### RTT-Ping integration boundary

RTT-Ping has its own experimental CSS-like RF engine and its own fixed 25-byte authenticated frame. It is not automatically standards-compliant Semtech LoRa because it uses CSS-like chirps.

The integration approach is an adapter that exposes observations and decoded results to CHIRP Laboratory. Do not move or duplicate RTT-Ping's PHY implementation into Ghost-SDR, and do not change its frame format as part of this research interchange work.

No hardware interoperability claim is made by this document.

## 6. Proposed architecture: immutable observation plus derivation graph

This is a **design proposal**, not a wire protocol.

### 6.1 Native observation

An observation records what was actually acquired:

- Original binary bytes or a stable reference to the original binary object.
- Native representation identifier (for example PCM, complex IQ, packet payload, byte frame, pulse timing runs).
- Modem/device/profile identifier, if known.
- Sample rate, channel count, sample width, endianness, numeric representation, and other relevant capture parameters.
- Time reference and capture conditions, if known.
- Source/provenance statement: synthetic, captured, imported, derived, or unknown.
- Integrity digest over the exact original bytes.
- Acquisition tool/version and operator/source identity, when known.

Unknown fields remain unknown. Do not fill missing values with guessed defaults.

### 6.2 Derived representations

Every interpretation is a separate derivation linked to its parent observation or prior derivation:

- Sample normalization or filtering.
- Feature extraction.
- Timing/pulse detection.
- Tone or frequency estimation.
- Symbol decisions.
- Deinterleaving and error correction.
- Frame parsing and integrity checks.
- Protocol decoding.
- Semantic interpretation, including text or language output.

Each transformation records:

- Transformation identifier and version.
- Input object/hash and output object/hash.
- Parameters and profile/schema identifiers.
- Tool/implementation identity and version.
- Whether the transformation is reversible, lossy, or unknown.
- Warnings, validation results, confidence, and unresolved hypotheses.

This is a graph, not a single mandatory pipeline. Multiple independent decoders may interpret the same observation. A later decoder must not overwrite the earlier result.

### 6.3 Research interchange record

Initial logical fields:

| Field | Purpose |
|---|---|
| `record_version` | Version of the research-record schema. |
| `observation_id` | Stable identifier for the original observation. |
| `raw_data` | Original bytes or content-addressed object reference. |
| `native_format` | Representation type. |
| `native_parameters` | Sample/frame/modem parameters needed to interpret the original. |
| `profile_id` | Known profile identifier and version, if any. |
| `time_reference` | Capture time/clock basis, if available. |
| `derived_data` | Zero or more linked interpretations. |
| `transformations` | Transformation graph and parameters. |
| `integrity` | Digest algorithm and digest over exact original bytes. |
| `provenance` | Acquisition source and evidence chain. |
| `confidence` | Confidence attached to a specific derived result, not to the raw bytes. |
| `hypotheses` | Unresolved candidate interpretations and supporting evidence. |
| `symbol_sequence` | Optional derived sequence; never required for an observation. |

The interchange record is a research/archive format. It is **not** the compact transport frame and must not be mistaken for one.

## 7. Design decisions and rationale

| Decision | Rationale | Consequence |
|---|---|---|
| Preserve original bytes first | PCM, IQ, packets, and frames have distinct native semantics. | No lossy interpretation replaces the source observation. |
| No universal character/symbol alphabet | Different media use samples, tones, pulse positions, bit cells, and modem symbols. | Symbol tables are profile-specific and optional. |
| Separate sample, symbol, codeword, frame, payload, transcript | Each belongs to a different processing layer. | Adapters declare exactly what their input/output represents. |
| Schema/profile is explicit | Bytes alone may be ambiguous; OpenChirp Easybits demonstrates schema-driven interpretation. | Unknown schema means unknown interpretation, not guessed parsing. |
| Keep transformations traceable | Filtering, FEC, demodulation, and recognition can be lossy or implementation-dependent. | Derived outputs record parameters, tool versions, and integrity links. |
| Do not equate packet bytes with raw IQ | Packet-mode radio APIs abstract the PHY. | Capture type is explicit in every adapter result. |
| Reuse the existing symbol-table module | Avoid parallel implementations and incompatible behavior. | Future package expansion preserves import compatibility. |
| Keep RTT-Ping PHY separate | Its experimental CSS engine and frame are project-specific. | Cross-project integration occurs through a documented adapter. |
| Keep research interchange separate from transport | Archival evidence needs provenance and extensibility; small transports need bounded overhead. | No premature universal wire format. |

## 8. Security and adversarial review

The format should be designed for skeptical readers. At minimum, reviewers should be able to ask:

- Can a decoder silently replace or normalize the original observation?
- Are lengths, offsets, sample counts, and integer ranges bounded before allocation?
- Are unknown profile IDs and schema versions rejected or preserved safely?
- Can a malicious input trigger excessive CPU, memory, recursion, or decompression?
- Are claimed hashes computed over precisely defined bytes?
- Is provenance authenticated, merely asserted by a caller, or independently verified?
- Can confidence values be mistaken for cryptographic integrity?
- Can two decoders produce conflicting interpretations without one erasing the other?
- Are parser errors and partial results explicit?
- Are test vectors sufficient to reproduce each claimed transformation?

A digest detects changes relative to a trusted digest; it does not by itself prove who captured the data or whether the source was truthful. Provenance claims must identify their trust level.

## 9. Reference-vector plan

The implementation should ship with small, human-inspectable, machine-verifiable vectors:

1. PCM: a tiny signed 16-bit little-endian sample sequence with explicit rate/channel metadata.
2. OpenChirp acoustic modem: known 5-bit symbols, tone-frequency mapping, logical Reed–Solomon codeword, transmitted sequence, and decoded payload.
3. Reed–Solomon: known input/output vectors including error and erasure cases.
4. CSS: synthetic IQ plus expected symbol decisions for a clearly identified profile; never label a generic vector “LoRa compliant” without a conformance basis.
5. Optical: OOK/Manchester/PPM pulse timings with explicit clock and slot assumptions.
6. RP13: known protocol bytes with authoritative field definitions only.
7. RTT-Ping: adapter-level fixtures that preserve its native 25-byte frame and distinguish synthetic IQ from actual captures.

Each vector should include source, generator, expected result, transformation version, and a digest. Include negative vectors: truncated input, invalid lengths, unknown profile, bad checksum, ambiguous timing, and corrupted symbols.

## 10. Interoperability and contribution policy

Early adopters should be able to implement an adapter without adopting every CHIRP component.

An adapter contribution should declare:

- Exact input representation and whether it is raw, demodulated, or packet-mode.
- Supported profile IDs and versions.
- Output representation and semantic layer.
- Required parameters and defaults (defaults must be explicit).
- Known lossiness and reversibility.
- Validation performed and validation not performed.
- Reference vectors and independent tests.
- Hardware/software versions used for any claimed interoperability result.
- Known limitations and unresolved hypotheses.

Do not claim “supports LoRa,” “supports Morse,” or “supports speech” without naming the layer actually supported (for example, SX126x packet payload ingestion, Morse timing-run decoding, or PCM-to-transcript handoff).

Contributions should favor small adapters, reproducible vectors, transparent assumptions, and evidence-backed claims over large rewrites.

## 11. Open questions — intentionally not decided

- Which native formats need first-class binary storage versus external content-addressed blobs?
- Which digest algorithms and canonical metadata serialization should the research corpus standardize on?
- What is the minimal common transformation vocabulary that remains useful without becoming a universal abstraction tax?
- Which audio, IQ, optical, and radio profiles have enough public golden vectors for independent interoperability testing?
- What is the authoritative Machine CHIRP two-byte header schema and its golden packet set?
- Which metadata should be mandatory for a valid observation, and which should be explicitly unknown?
- How should large captures be chunked while preserving whole-object and per-chunk integrity?

These are open because premature choices would create false certainty or unnecessary protocol complexity.

## 12. Implementation sequence

1. Keep `chirpOS/lab/symbols.py` as the existing implementation; add compatibility-preserving package structure only when needed.
2. Add the research interchange record as a separate archival model, not a radio wire frame.
3. Add native-format descriptors and transformation/provenance records.
4. Add the first reference vectors and tests for exact byte preservation and hash verification.
5. Add one adapter at a time, beginning with representations already handled in the lab.
6. Add RTT-Ping through a boundary adapter without moving its PHY or changing its frame.
7. Publish conformance expectations and a security review checklist before calling the format stable.

## 13. Repository implementation status

The initial research interchange model is implemented in `chirpOS/lab/interchange.py`. It preserves the native observation bytes, computes/verifies SHA-256, and records derived representations as hash-linked transformations. Initial machine-readable vectors and tests cover signed PCM byte interpretation, the documented OpenChirp tone-index formula, one declared Manchester convention, four-slot PPM indexing, unknown profile preservation, and derivation integrity.

This is an archival/research model, not a transport wire protocol. The fixtures do not claim a complete OpenChirp Reed–Solomon message, standards-conformant LoRa PHY vector, optical hardware interoperability, authoritative RP13/Machine CHIRP packet, or RTT-Ping hardware capture. Those remain future work requiring authoritative specifications or reproducible captures. The implementation status must be updated alongside code and tests.

Current implementation notes remain in:
- `chirpOS/lab/README.md`
- `chirpOS/lab/symbols.py`
- `chirpOS/lab/adapters/`

---

**Review principle:** If a claim cannot be tied to source code, a published specification, a reproducible vector, or an explicitly labeled hypothesis, it must not be presented as a protocol fact.
