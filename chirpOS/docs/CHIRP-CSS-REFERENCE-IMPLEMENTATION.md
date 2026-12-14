# Ghost CSS SF10 Reference Implementation

**Status:** experimental software reference; not a standards-conformant LoRa modem and not hardware validated.

## Scope

This increment adds a reproducible Python implementation for the candidate SF10 custom CSS profile:

- the existing closed-form discrete phase equation;
- up/down dechirp and FFT-bin mapping;
- circular three-point log-parabolic sub-bin peak estimation;
- a continuous-stream integer-sample-offset scan for the four-symbol pattern
  `[up anchor, up data, down anchor, down data]`;
- dual-anchor CFO and residual timing-bin estimates;
- deterministic little-endian complex-float32 fixture generation with SHA-256 manifests.

It deliberately does not claim to implement Semtech LoRa packet framing, LoRaWAN, RF transmission, a complete GNU Radio channel model, or a validated fractional-sample-delay receiver.

## Important measurement boundary

The detector examines every possible integer sample start, which makes the
reference behavior simple to inspect but computationally expensive. Nearby
partial windows can also produce chirp-like peaks; candidate selection uses the
dual-anchor residual timing estimate and peak evidence to choose a boundary.

The interpolation test demonstrates sub-bin estimation on a synthetic complex
tone. The dual-anchor test demonstrates fractional CFO recovery on the
project's synthetic burst model. **Fractional sample-delay recovery is not yet
accepted:** it needs a separately defined band-limited delay channel, fractional
timing sweep, and measured bias/error envelope. Do not equate fractional FFT-bin
interpolation with proven fractional-sample synchronization.

The timing output is named `timing_bins` and remains an estimate in the model's
bin coordinate system. It is not a universal time-of-arrival measurement.

## Golden IQ fixtures

Run from the repository root:

```sh
python -m pip install numpy
python -m chirpOS.lab.tools.generate_cf32_fixtures --output-dir ./build/ghost-fixtures
```

The generator writes:

- `ghost_sf10_4up_40bit.cf32`
- `ghost_sf10_2up2dn_hybrid.cf32`
- `ghost_sf10_cf32_manifest.json`

The samples are little-endian IEEE-754 complex float32, interleaved I/Q, with
explicit sample rate, bandwidth, symbol sequence, polarity, and SHA-256 in the
manifest. They are synthetic reference vectors, not recordings from a radio.

## Tests

```sh
python -m pip install numpy
python -m unittest chirpOS.lab.tests.test_ghost_css chirpOS.lab.tests.test_cf32_fixtures -v
```

The test suite checks all 1,024 symbol indices in both chirp polarities, a
fractional-bin tone, modulo boundaries, continuous-stream acquisition at an
unaligned integer sample offset, fractional CFO, noise-only rejection, input
validation, and deterministic fixture hashes.

## Deferred acceptance tests

Before treating the receiver as suitable for a live SDR path, add and pass:

1. fractional sample delay using a documented band-limited interpolation model;
2. sample-clock offset and drift;
3. CFO plus timing offset over the full declared operating region;
4. AWGN curves with calibrated active-signal SNR;
5. multipath and adjacent-burst interference;
6. false-alarm and missed-detection statistics over long noise-only streams;
7. independently generated C11/Rust golden IQ and symbol vectors;
8. comparison against an identified modem/reference implementation.

A passing Python unit suite validates only the tested software model. It does not establish RF interoperability or hardware performance.
