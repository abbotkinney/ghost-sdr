# CHIRP NCAP Interoperability: TEDS, JSON, Canoe, and CoT

**Status:** architecture and mapping contract; no IEEE 1451 conformance or ATAK interoperability is claimed by this document.

## Decision

Use one normalized NCAP observation model and attach optional output adapters:

- Canoe local WebSocket: native binary observation events plus JSON control/status;
- JSON: general application, logging, and integration output;
- IEEE 1451 adapter: standards-defined TEDS and transducer-service mapping;
- Cursor-on-Target (CoT): optional XML event adapter for consumers such as ATAK.

CoT is not the RF protocol, not a replacement for TEDS, and not required for ordinary consumer installations. Keep it in an independently enabled adapter package. Do not make tactical/defense output a dependency of the radio decoder or local Canoe UI.

## IEEE 1451.0 and P1451.5.5 status

IEEE 1451.0-2024 defines common network services, transducer services, implementation-independent APIs, UUID, time synchronization, security, and standardized TEDS formats for the IEEE 1451 family. TEDS are structured standard data blocks (including Meta-TEDS and channel-related TEDS), not an arbitrary application-defined TLV namespace.

The sample `ghost_teds.py` proposal must therefore **not** be labelled IEEE 1451.0-conformant:

- a 10-byte `uuid10` is not the standard 128-bit UUID;
- the proposed one-byte TLV type assignments have not been established as IEEE 1451.0 field identifiers;
- a custom six-byte PHY descriptor is a Ghost-SDR extension unless mapped to a defined standard extension mechanism;
- calibration and physical-unit fields must follow the applicable TEDS definitions and encodings, not an invented compact layout.

IEEE P1451.5.5 is an active project proposal for a LoRa smart-transducer interface. Its scope includes WTIM, NCAP, application interfaces, TEDS, security/privacy, and RF planning. It is not a published standard at this time. Track its drafts and published status; do not claim P1451.5.5 conformance until an approved standard and applicable requirements are available.

Implementation sequence:

1. obtain the licensed IEEE 1451.0-2024 text and the current P1451.5.5 working-group materials;
2. implement the exact generic TEDS framing, identifiers, field encodings, checksums, and mandatory TEDS;
3. add versioned Ghost-SDR PHY metadata only through a documented extension/vendor-specific mechanism;
4. validate against independent published examples and vectors;
5. preserve the original on-air bytes and attach the TEDS version/digest to each interpreted observation.

References:
- IEEE 1451.0-2024: https://standards.ieee.org/ieee/1451.0/11001/
- NIST publication announcement: https://www.nist.gov/news-events/news/2024/07/ieee-14510-2024-standard-published-under-leadership-nist-researchers
- IEEE P1451.5.5 project: https://standards.ieee.org/ieee/1451.5.5/10611/
- IEEE P1451.5.5 project authorization: https://sagroups.ieee.org/p1451-5-5/wp-content/uploads/sites/502/2022/05/P1451.5.5.pdf

## Normalized NCAP observation

The NCAP should retain both the native record and its interpreted view. Suggested fields:

- observation ID and source node identity;
- native profile ID and profile version;
- original payload bytes and integrity digest;
- receive timestamp and time-quality/source;
- channel identifier and TEDS UUID/version/digest, when known;
- raw integer value(s), scale/calibration reference, physical unit;
- calibrated value(s), with calibration provenance;
- RF metadata (frequency, bandwidth, spreading factor, polarity, RSSI/SNR/CFO when actually measured);
- location plus location source/accuracy, only when available;
- validation state, decoder confidence, and unresolved warnings.

Unknown fields stay unknown. A decoded integer must not be presented as a calibrated physical measurement without a matching channel definition and calibration.

## Canoe and JSON output

The local WebSocket remains the primary UI contract. Binary messages carry native observation records; JSON messages carry status, subscriptions, command requests, and receipts. The API binds to loopback by default. LAN access is a separately configured deployment mode with explicit origin and access policy.

For the proposed 0x01 observation header, the field types must match the documented signedness. The correct Python struct prefix for the proposed fields is `>BQIiHB` (not `>BQIIhB`): CFO is signed 32-bit and PSR is unsigned 16-bit. The fixed header is 20 bytes before payload. Implementations must enforce field ranges, payload maximum, and exact message length.

A TX acknowledgement means only that a validated command entered a bounded queue. Separate receipts are required for accepted, dispatched, transmitted, failed, and expired states. The browser API must not report successful RF transmission merely because a WebSocket message was accepted.

## Optional CoT adapter

CoT is a downstream representation of a normalized observation, not a direct dump of the RF payload. Enable it only when a deployment explicitly requests a CoT consumer.

The adapter must require and validate:

- stable event UID derived from an authenticated/registered source identity;
- event type selected from a documented CoT profile;
- observation time and a bounded stale/expiry time;
- valid coordinates and a declared location source/accuracy when the event type requires a point;
- provenance linking the CoT event back to the NCAP observation and original payload;
- XML escaping, schema validation, size limits, and output rate limits.

Never invent a location or substitute (0,0) for unknown coordinates. If location is unavailable, emit the non-geospatial JSON/Canoe observation and do not fabricate a position event. CoT output should be independently testable against the target ATAK/CoT profile and transport.

## Standards and platform boundaries

- IEEE 1451 TEDS describes transducer identity, channel characteristics, units, calibration, and related metadata; it does not define Ghost-SDR's four-symbol PHY.
- A common Rust/C DSP API does not by itself make a waveform JTRS SCA-compliant. SCA conformance includes a component framework, interfaces, packaging/deployment descriptors, and platform integration.
- An SX1262 packet-mode interface is not a general raw-IQ stream. Do not assume the same arbitrary-IQ DSP core can run through an SX1262 packet modem.
- RTL-SDR is receive-only; transmit-capable SDR hardware has different RF, driver, and regulatory constraints.
- RF bands, power, duty-cycle, and emission requirements must be checked for the actual hardware, waveform, jurisdiction, and operating mode. A bridge to another radio does not waive the rules on either hop.
- FIPS 140-3 applies to validated cryptographic modules, not merely to a choice of AES-GCM algorithm. A short 16-bit authentication tag is not suitable for privileged or high-consequence control.

## Explicitly deferred

- IEEE 1451.0 binary TEDS encoder/decoder until the exact licensed field definitions and test vectors are available;
- P1451.5.5 conformance until publication and review of the final standard;
- CoT XML serializer and ATAK integration tests until the target event profile and transport are selected;
- STANAG 4586, which is a separate interface family and not a small CoT serialization option;
- any tactical/defense certification, security approval, or operational suitability claim.
