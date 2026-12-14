"""Reference SF10 custom CSS detector.

This is a research DSP implementation, not a Semtech LoRa packet modem.
Requires NumPy. Timing/CFO estimates are expressed in FFT-bin units; when
sample_rate == bandwidth, one bin corresponds numerically to one sample.
"""
from __future__ import annotations

from typing import Any
import numpy as np

SF = 10
N = 1 << SF


def chirp_closed_form(symbol: int, invert: bool = False) -> np.ndarray:
    """Generate the project's discrete SF10 chirp using its documented phase law."""
    if not isinstance(symbol, (int, np.integer)) or not 0 <= int(symbol) < N:
        raise ValueError(f"symbol must be in [0, {N - 1}]")
    n = np.arange(N, dtype=np.float64)
    s = int(symbol)
    wrap = np.maximum(0.0, n - float(N - s))
    phase = 2.0 * np.pi * (
        n * n / (2.0 * N)
        + (s / float(N) - 0.5 - 1.0 / (2.0 * N)) * n
        - wrap
    )
    return np.exp(-1j * phase if invert else 1j * phase)


_REF_UP_CONJ = np.conjugate(chirp_closed_form(0, invert=False))
_REF_DOWN_CONJ = np.conjugate(chirp_closed_form(0, invert=True))


def signed_mod(value: float, modulus: float = float(N)) -> float:
    """Map a value to [-modulus/2, modulus/2)."""
    return (float(value) + modulus / 2.0) % modulus - modulus / 2.0


def parabolic_peak_bin(magnitudes: np.ndarray) -> tuple[float, float]:
    """Return circular 3-point log-parabolic peak bin and peak/median ratio."""
    mags = np.asarray(magnitudes, dtype=np.float64)
    if mags.ndim != 1 or mags.size < 3:
        raise ValueError("expected a one-dimensional FFT magnitude array")
    if not np.all(np.isfinite(mags)) or np.any(mags < 0):
        raise ValueError("FFT magnitudes must be finite and non-negative")
    size = mags.size
    k0 = int(np.argmax(mags))
    km1, kp1 = (k0 - 1) % size, (k0 + 1) % size
    floor = np.finfo(np.float64).tiny
    ym1, y0, yp1 = (np.log(max(float(mags[k]), floor)) for k in (km1, k0, kp1))
    denom = ym1 - 2.0 * y0 + yp1
    delta = 0.0 if abs(denom) < 1e-15 else 0.5 * (ym1 - yp1) / denom
    delta = float(np.clip(delta, -0.5, 0.5))
    psr = float(mags[k0]) / (float(np.median(mags)) + 1e-12)
    return (k0 + delta) % size, psr


def _dechirp_peak(window: np.ndarray, invert: bool) -> tuple[float, float, float]:
    ref = _REF_DOWN_CONJ if invert else _REF_UP_CONJ
    mags = np.abs(np.fft.fft(window * ref))
    peak_bin, psr = parabolic_peak_bin(mags)
    total_power = float(np.sum(mags * mags))
    concentration = 0.0 if total_power == 0.0 else float(np.max(mags * mags)) / total_power
    return peak_bin, psr, concentration


def detect_and_decode_stream(
    stream: np.ndarray,
    *,
    anchor_up: int = 128,
    anchor_down: int = 640,
    psr_threshold: float = 8.0,
    max_abs_cfo_bins: float = N / 4,
    max_abs_toa_bins: float = N / 4,
    max_detections: int = 64,
    min_peak_fraction: float = 0.5,
) -> list[dict[str, Any]]:
    """Scan a continuous complex-IQ stream for [up, up, down, down] bursts.

    Every possible integer sample start is examined. This deliberately favors
    auditability over throughput. Fractional FFT-bin interpolation is applied
    to all four symbols. The dual-anchor timing result is a residual in bin
    units; it is not yet validated as fractional-sample timing under arbitrary
    channel delay, multipath, or sample-clock error.
    """
    x = np.asarray(stream)
    if x.ndim != 1 or not np.iscomplexobj(x):
        raise ValueError("stream must be a one-dimensional complex IQ array")
    if not np.all(np.isfinite(x)):
        raise ValueError("stream contains non-finite IQ samples")
    if not 0 <= anchor_up < N or not 0 <= anchor_down < N:
        raise ValueError("anchor symbols must be valid SF10 symbol indices")
    if psr_threshold <= 0 or max_detections <= 0:
        raise ValueError("threshold and max_detections must be positive")
    if not 0.0 < min_peak_fraction <= 1.0:
        raise ValueError("min_peak_fraction must be in (0, 1]")

    frame_len = 4 * N
    candidates: list[dict[str, Any]] = []
    offset = 0
    while offset + frame_len <= len(x):
        w0 = x[offset : offset + N]
        w2 = x[offset + 2 * N : offset + 3 * N]
        b0, psr0, frac0 = _dechirp_peak(w0, False)
        if psr0 >= psr_threshold and frac0 >= min_peak_fraction:
            b2, psr2, frac2 = _dechirp_peak(w2, True)
            if psr2 >= psr_threshold and frac2 >= min_peak_fraction:
                err_up = signed_mod(b0 - anchor_up)
                err_down = signed_mod(b2 + anchor_down)
                cfo = 0.5 * (err_up + err_down)
                toa = 0.5 * (err_up - err_down)
                if abs(cfo) <= max_abs_cfo_bins and abs(toa) <= max_abs_toa_bins:
                    b1, psr1, _ = _dechirp_peak(x[offset + N : offset + 2 * N], False)
                    b3, psr3, _ = _dechirp_peak(x[offset + 3 * N : offset + 4 * N], True)
                    d0 = int(round(signed_mod(b1 - (cfo + toa)))) % N
                    d1 = int(round(-signed_mod(b3 - (cfo - toa)))) % N
                    candidates.append({
                        "sample_offset": offset,
                        "d0": d0,
                        "d1": d1,
                        "cfo_bins": float(cfo),
                        "timing_bins": float(toa),
                        "psr_min": float(min(psr0, psr1, psr2, psr3)),
                    })
        offset += 1

    # Partial windows near a burst edge can also look chirp-like. Prefer the
    # candidate with the smallest residual timing estimate, then strongest PSR.
    candidates.sort(key=lambda item: (abs(item["timing_bins"]), -item["psr_min"]))
    detections: list[dict[str, Any]] = []
    for candidate in candidates:
        if all(abs(candidate["sample_offset"] - chosen["sample_offset"]) >= frame_len
               for chosen in detections):
            detections.append(candidate)
            if len(detections) >= max_detections:
                break
    return sorted(detections, key=lambda item: item["sample_offset"])


def make_test_burst(
    symbols: tuple[int, int, int, int] = (128, 319, 640, 884),
    *,
    cfo_bins: float = 0.0,
    prefix_samples: int = 0,
    suffix_samples: int = 0,
) -> np.ndarray:
    """Deterministic synthetic burst helper; not an RF channel simulator."""
    if len(symbols) != 4:
        raise ValueError("exactly four symbols are required")
    if prefix_samples < 0 or suffix_samples < 0:
        raise ValueError("prefix and suffix lengths must be non-negative")
    parts = [
        chirp_closed_form(symbols[0], False),
        chirp_closed_form(symbols[1], False),
        chirp_closed_form(symbols[2], True),
        chirp_closed_form(symbols[3], True),
    ]
    burst = np.concatenate(parts).astype(np.complex128)
    if cfo_bins:
        n = np.arange(len(burst), dtype=np.float64)
        burst *= np.exp(2j * np.pi * float(cfo_bins) * n / N)
    return np.concatenate((np.zeros(prefix_samples, np.complex128), burst,
                           np.zeros(suffix_samples, np.complex128)))
