"""Experimental RTT-Ping CU8 -> Ghost-SDR SF10 analysis bridge.

Raw CU8 bytes remain the authoritative NativeObservation. The detector output
is a separate, lossy, versioned binary derivation. This does not claim that
every captured signal is Ghost CSS or that hardware decoding is validated.
"""
from __future__ import annotations

import struct

import numpy as np

from chirpOS.lab.adapters.rtt_ping import IQ_FORMAT
from chirpOS.lab.dsp.ghost_css import detect_and_decode_stream
from chirpOS.lab.interchange import Derivation, NativeObservation, ResearchRecord, sha256_hex

RESULT_HEADER = struct.Struct(">4sHH")
RESULT_RECORD = struct.Struct(">IHHfff")
RESULT_MAGIC = b"GSD1"
RESULT_VERSION = 1


class RttPingDspError(ValueError):
    """Invalid input for the experimental RTT-Ping/Ghost-SDR DSP bridge."""


def cu8_to_complex(raw_iq: bytes) -> np.ndarray:
    """Convert unsigned interleaved I/Q bytes to normalized complex samples."""
    if not isinstance(raw_iq, bytes) or len(raw_iq) % 2:
        raise RttPingDspError("CU8 data must be bytes containing complete I/Q pairs")
    values = np.frombuffer(raw_iq, dtype=np.uint8).astype(np.float64).reshape(-1, 2)
    return ((values[:, 0] - 127.5) / 127.5
            + 1j * (values[:, 1] - 127.5) / 127.5)


def encode_detections(detections: list[dict]) -> bytes:
    """Encode detector output as a compact deterministic big-endian record."""
    if len(detections) > 0xFFFF:
        raise RttPingDspError("too many detections for GSD1")
    output = bytearray(RESULT_HEADER.pack(RESULT_MAGIC, RESULT_VERSION, len(detections)))
    for item in detections:
        offset = int(item["sample_offset"])
        d0 = int(item["d0"])
        d1 = int(item["d1"])
        cfo = float(item["cfo_bins"])
        timing = float(item["timing_bins"])
        psr = float(item["psr_min"])
        if not 0 <= offset <= 0xFFFFFFFF or not 0 <= d0 < 1024 or not 0 <= d1 < 1024:
            raise RttPingDspError("detection integer is outside the GSD1 field range")
        if not np.all(np.isfinite([cfo, timing, psr])):
            raise RttPingDspError("detection contains non-finite measurements")
        output.extend(RESULT_RECORD.pack(offset, d0, d1, cfo, timing, psr))
    return bytes(output)


def analyze_observation(
    observation: NativeObservation,
    *,
    psr_threshold: float = 8.0,
) -> tuple[ResearchRecord, list[dict]]:
    """Preserve a CU8 observation and attach a traceable Ghost-SDR derivation."""
    if not isinstance(observation, NativeObservation):
        raise RttPingDspError("observation must be a NativeObservation")
    if observation.native_format != IQ_FORMAT:
        raise RttPingDspError("observation format must be rtl_tcp-cu8")
    if not observation.verify_integrity():
        raise RttPingDspError("source observation integrity check failed")
    sample_rate = observation.native_parameters.get("sample_rate_hz")
    if not isinstance(sample_rate, int) or sample_rate <= 0:
        raise RttPingDspError("observation must contain a positive sample_rate_hz")

    samples = cu8_to_complex(observation.raw_data)
    detections = detect_and_decode_stream(samples, psr_threshold=psr_threshold)
    output = encode_detections(detections)
    record = ResearchRecord(observation)
    derivation = Derivation(
        derivation_id=f"ghost-css:{observation.observation_id}",
        parent_id=observation.observation_id,
        input_sha256=observation.integrity_sha256,
        output_sha256=sha256_hex(output),
        output_format="ghost-css-detections-v1",
        transformation_id="ghost-css-sf10-stream-detector",
        transformation_version="1",
        parameters={
            "spreading_factor": 10,
            "samples_per_symbol": 1024,
            "sample_rate_hz": sample_rate,
            "input_format": IQ_FORMAT,
            "psr_threshold": float(psr_threshold),
            "result_header_bytes": RESULT_HEADER.size,
            "result_record_bytes": RESULT_RECORD.size,
        },
        reversibility="lossy",
        warnings=(
            "experimental SF10 detector; signal may not be Ghost CSS",
            "no hardware, RF channel, multipath, or sample-clock validation claimed",
        ),
    )
    record.add_derivation(derivation, output)
    return record, detections
