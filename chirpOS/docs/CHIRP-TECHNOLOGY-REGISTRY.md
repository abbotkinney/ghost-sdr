# CHIRP Technology Registry — Research and Integration Map

**Status:** Initial implementation map, 2026-12-13  
**Home:** `Ghost-SDR/chirpOS`  
**Purpose:** Reuse mature signal and protocol technology; build only the recognition, translation, interoperability and Ghost-specific pieces that are missing.

## 1. Terminology: separate the layers

"Chirp" is overloaded. The registry treats these as distinct:

- **Waveform / physical layer:** LFM, chirp spread spectrum (CSS), LoRa modulation, acoustic chirps.
- **Modem / demodulation:** synchronization, symbol decisions, FEC, packet recovery.
- **Link framing:** AX.25, KISS/TNC boundaries and other frame formats.
- **Application payload:** APRS, human text, telemetry, files, Machine CHIRP.
- **Network / delivery:** Reticulum, LXMF, IP, serial, radio interfaces.
- **Semantic interpretation:** speech transcription, human context, translation by an LLM.

A signal may be machine-generated while carrying human-authored words. Family labels (HUMAN, MACHINE, GHOST) describe the content/protocol role, not necessarily the waveform's origin.

## 2. Technology catalogue

| Technology | Layer | What is already established | What Ghost-SDR should do |
|---|---|---|---|
| Linear FM (LFM) | Physical waveform | Frequency sweep and matched-filter/correlation detection are established radar/sonar techniques. LFM is not automatically a data alphabet. | Treat as waveform candidate; add IQ analysis only when raw samples and parameters are available. |
| Generic CSS | Physical waveform | Chirp-based spread-spectrum family; symbol mapping is system-specific. | Require named profile parameters; never decode generic CSS by guessing. |
| Semtech LoRa CSS | Physical/modem | Established modem with spreading factor, bandwidth, coding rate, preamble/sync and packet settings. | Use SX126x/RNode packet APIs for payload bytes first. Keep custom raw-IQ experiments separate. |
| CW / International Morse | Human-origin encoding | ITU-R M.1677-1 defines the international Morse character set. Timing and signal detection remain acquisition/decoder work. | Implement receive-only audio/envelope decoder with labelled test fixtures; send transcript and timing confidence to LLM. |
| AX.25 | Link | Established amateur packet-radio link framing. It is not an RF waveform by itself. | Parse already-demodulated AX.25/KISS frames first; modem/TNC remains a separate adapter. |
| APRS | Application | APRS data commonly rides in AX.25 UI frames. It is not a modulation or generic chirp. | Parse APRS payload only after AX.25 frame validation. |
| JS8Call | Modem + application | Existing weak-signal digital messaging system and compatible decoder ecosystem. | Integrate its supported output/API or a compatible decoder; do not recreate the modem blindly. |
| M17 | Digital-radio protocol | Open protocol with separate physical, data-link and application concerns. | Add an independent profile adapter with conformance vectors. |
| Speech | Semantic source | Speech recognition can produce transcript candidates from audio. | LLM interprets transcript; preserve original audio, timestamps and confidence. |
| Machine CHIRP | Application | User confirms a two-byte header and defined 0x01 fields; the initial RP13-derived document is only a placeholder. | Preserve format. Do not implement parser until authoritative schema/sample vectors are available. |
| Ghost codec | Codec / experimental PHY | Uploaded benchmark contains a statistical byte codec and custom CSS simulation. | Port codec separately; compare byte-payload mode with custom IQ mode. |
| Reticulum | Network | Interface abstraction spans radio, packet TNC, serial, TCP/UDP, Wi-Fi/Ethernet. | Integrate as network adapter; do not call it a chirp alphabet or modem. |
| LXMF | Messaging/delivery | Messaging and delivery protocol over Reticulum, designed to work on low-bandwidth links. | Use for message delivery when Reticulum is selected; keep application payload codec separate. |
| RNode | Radio interface | Open radio interface platform commonly using LoRa modulation; supported boards depend on firmware version. | Treat as packet radio interface, not arbitrary custom-IQ transmitter. |

## 3. What the technology implies for our architecture

### 3.1 LoRa is a modem, not our language

The radio performs chirp modulation and demodulation. The application receives bytes. Therefore:

1. Ghost codec creates payload bytes.
2. LoRa packet modem transports the bytes.
3. Receiver obtains payload bytes.
4. Ghost codec decodes the bytes.

This is the first interoperability route. It does not require a custom waveform.

A custom Ghost CSS waveform is a separate SDR/raw-IQ experiment. It must not be represented as SX1262/RNode compatible unless a real implementation and conformance test establish that fact.

### 3.2 Machine CHIRP is not a general signal classifier

The two-byte header and 0x01 fields belong to the application protocol. The radio layer may carry those bytes through LoRa, another modem or a wired transport. The protocol parser must be deterministic and independent of LLM interpretation.

The authoritative two-byte schema is not present in the current placeholder contract. No field layout, endianness, lengths, or type allocation is inferred here. The registry marks this profile `schema-unverified` and blocks its decoder.

### 3.3 Human CHIRP is a decoder pipeline plus interpretation

For known protocols, use the protocol's own decoder/parser first:

- Morse: timing and character decoding.
- AX.25: link-frame validation.
- APRS: application parsing after AX.25.
- JS8Call: compatible modem implementation.
- M17: M17-specific decoding.
- Speech: speech recognition.

Only after a valid transcript or structured message exists should the LLM interpret, translate or summarize it. Retain raw samples, decoder version, timestamps, confidence and ambiguity.

### 3.4 Ghost CHIRP is our codec, not a claim about the physical layer

The uploaded benchmark is a synthetic CSS/codec experiment. Its simulated performance does not establish SX1262, RNode, LoRaWAN, Reticulum or over-the-air compatibility. The initial integration should test Ghost-encoded bytes as ordinary packet payloads, independently of custom IQ waveform work.

## 4. Registry and adapter implementation

The executable registry is in `chirpOS/lab/`:

- `profiles.json`: versioned technology catalogue.
- `registry.py`: standard-library profile loading, validation, lookup and metadata filtering.
- `adapters/base.py`: protocol-specific decoder adapter contract.
- `tests/test_registry.py`: tests for uniqueness, profile boundaries, unknown/ambiguous behavior and machine-schema blocking.

Metadata filtering is not signal recognition. It returns candidates only. A production classifier will need labelled fixtures, waveform features, decoder outcomes and measured false-positive rates.

## 5. Build sequence

1. **Registry (implemented):** profile catalogue, explicit IDs, layer/family metadata, UNKNOWN/AMBIGUOUS behavior.
2. **Morse receive adapter:** labelled WAV fixtures, timing estimator, Farnsworth spacing support, ITU character mapping, confidence and tests.
3. **AX.25 parser:** input is already-demodulated bytes/KISS; validate framing/FCS before exposing fields.
4. **APRS parser:** application parsing only after AX.25 validation.
5. **Ghost byte codec:** port benchmark's deterministic codec and tests; keep the model table digest explicit.
6. **LoRa packet adapter:** transport payload bytes through supported modem/RNode interfaces; do not inject arbitrary IQ through packet APIs.
7. **JS8Call/M17 adapters:** integrate protocol-specific compatible implementations.
8. **Machine CHIRP parser:** blocked until authoritative two-byte header specification and golden byte vectors are imported.
9. **Object transfer:** bounded manifest/chunks, deduplication, whole-object digest, completion receipt.
10. **Semantic bridge:** LLM receives validated transcript/events and returns a separate interpretation object with provenance.

## 6. Acceptance criteria

- Registry validates at startup and rejects duplicate IDs.
- Unknown media stays UNKNOWN; metadata-only matches are AMBIGUOUS candidates.
- APRS cannot be selected as a physical waveform.
- Machine CHIRP decoder is unavailable while schema is unverified.
- AX.25 and APRS are separate profiles and separate parser stages.
- Reticulum/LXMF/RNode remain network, messaging and radio-interface layers respectively.
- Ghost benchmark remains labelled experimental until packet-mode and/or SDR tests establish actual interoperability.
- Decoder adapters preserve raw bytes, validation state and warnings.
- No RF transmission is triggered by classification or decode tools.
