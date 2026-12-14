# Encoding layer

This is the shared representation layer inside CHIRP Laboratory.

- symbols/ is the canonical home for language-neutral symbol tables.
- chirpOS.lab.symbols remains a compatibility import for existing adapters.
- interchange.py at the lab root defines the common observation record.

The layer does not define a universal alphabet, waveform, modem, or radio wire
format. Adapters identify their own profile and exchange preserved bytes,
optional symbols, transformations, signal metadata, provenance, and uncertainty.
