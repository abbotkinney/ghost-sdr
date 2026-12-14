# Preserved alternate CHIRP interchange proposal

This directory preserves the alternate implementation proposed in [Ghost-SDR PR #5](https://github.com/abbotkinney/ghost-sdr/pull/5), which remains open and conflicts with the canonical main-branch interchange implementation.

## Canonical decision

- Canonical observation/provenance model: `chirpOS/lab/interchange.py` (`NativeObservation`, `Derivation`, `ResearchRecord`).
- Canonical symbol implementation: `chirpOS/lab/symbols.py` (`SymbolTable`).
- This archive is retained for comparison and recovery. It is not imported by runtime code and is not a second active implementation.
- PR #5's proposed `InterchangeRecord` / `Transformation` model is not merged into main because its filename collides with the established implementation and its package relocation is unnecessary for the current binary-first direction.

The PR and its source branch are also retained in GitHub history. Nothing in this directory should be moved over the canonical files without a new review and tests.
