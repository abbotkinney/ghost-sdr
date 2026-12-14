# CHIRP Laboratory registry

This is the first executable registry layer for Ghost-SDR's CHIRP Laboratory.
It uses only the Python standard library.

## What it does

- Catalogues waveform, human protocol, machine format, Ghost codec and transport profiles.
- Distinguishes physical, link, application, network and semantic layers.
- Records whether a decoder exists, is external, is experimental, or is blocked.
- Provides explicit profile lookup and metadata-only candidate filtering.
- Preserves UNKNOWN and AMBIGUOUS outcomes.

## What it deliberately does not do

- It does not claim to demodulate IQ or audio.
- It does not implement Morse, AX.25, APRS, JS8Call, M17 or LoRa decoders yet.
- It does not guess the Machine CHIRP two-byte schema. Its decoder remains blocked until the authoritative definition and vectors are imported.
- It does not treat Reticulum, RNode, APRS or LoRa as interchangeable layers.
- It does not transmit RF.

## Run tests

From the repository root:

```sh
python -m unittest chirpOS.lab.tests.test_registry -v
```

## Registry API

```python
from chirpOS.lab import load_default_registry

registry = load_default_registry()
profile = registry.get("human.morse.itu")
print(profile.name, profile.layer)

# This is advisory metadata filtering, not signal recognition.
print(registry.metadata_candidates(medium="audio"))
```

## First decoder integration order

1. Implement a Morse receive decoder against labelled audio fixtures and ITU-R M.1677-1.
2. Add AX.25 frame parsing for already-demodulated/KISS input; keep modem decoding separate.
3. Add APRS payload parsing above AX.25.
4. Integrate JS8Call and M17 through their own compatible implementations or documented APIs.
5. Add LoRa packet-mode transport through an adapter; do not pretend packet-mode SX126x exposes arbitrary raw IQ.
6. Add the Ghost codec benchmark as a separate byte codec, then test it over simulated packet payloads.
7. Import the authoritative Machine CHIRP header definition before implementing its parser.

Decoder adapters must return raw input, validation status, profile identity and warnings. A failed or uncertain decode must never be silently reclassified as another protocol.
