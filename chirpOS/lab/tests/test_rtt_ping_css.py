import unittest

import numpy as np

from chirpOS.lab.adapters.rtt_ping import IQ_FORMAT, IQ_PROFILE
from chirpOS.lab.dsp.ghost_css import make_test_burst
from chirpOS.lab.dsp.rtt_ping_css import (
    RESULT_HEADER,
    RESULT_RECORD,
    RttPingDspError,
    analyze_observation,
    cu8_to_complex,
)
from chirpOS.lab.interchange import NativeObservation


def as_cu8(samples):
    i = np.clip(np.rint((samples.real + 1.0) * 127.5), 0, 255).astype(np.uint8)
    q = np.clip(np.rint((samples.imag + 1.0) * 127.5), 0, 255).astype(np.uint8)
    interleaved = np.empty(i.size * 2, dtype=np.uint8)
    interleaved[0::2] = i
    interleaved[1::2] = q
    return interleaved.tobytes()


class RttPingGhostDspTests(unittest.TestCase):
    def test_cu8_conversion_preserves_iq_pair_order(self):
        values = cu8_to_complex(bytes([0, 255, 255, 0]))
        self.assertAlmostEqual(values[0].real, -1.0)
        self.assertAlmostEqual(values[0].imag, 1.0)
        self.assertAlmostEqual(values[1].real, 1.0)
        self.assertAlmostEqual(values[1].imag, -1.0)

    def test_synthetic_cu8_observation_gets_separate_traceable_derivation(self):
        samples = make_test_burst(prefix_samples=137, suffix_samples=31)
        raw = as_cu8(samples)
        observation = NativeObservation(
            observation_id="synthetic-capture-1",
            raw_data=raw,
            native_format=IQ_FORMAT,
            native_parameters={
                "sample_rate_hz": 250000,
                "center_frequency_hz": 903900000,
                "sample_format": IQ_FORMAT,
            },
            profile_id=IQ_PROFILE,
            provenance={"kind": "synthetic", "source": "ghost-css-test-vector"},
        )
        record, detections = analyze_observation(observation)
        self.assertEqual(len(detections), 1)
        self.assertEqual(detections[0]["sample_offset"], 137)
        self.assertEqual((detections[0]["d0"], detections[0]["d1"]), (319, 884))
        self.assertTrue(record.verify())
        self.assertEqual(record.observation.raw_data, raw)
        self.assertEqual(record.derivations[0].output_format, "ghost-css-detections-v1")
        self.assertEqual(len(record.derivations[0].output_sha256), 64)
        self.assertEqual(RESULT_HEADER.size, 8)
        self.assertEqual(RESULT_RECORD.size, 20)

    def test_rejects_non_cu8_and_odd_byte_input(self):
        with self.assertRaises(RttPingDspError):
            cu8_to_complex(b"\x80")
        observation = NativeObservation(
            observation_id="wrong-format",
            raw_data=b"\x80\x81",
            native_format="audio/pcm",
        )
        with self.assertRaises(RttPingDspError):
            analyze_observation(observation)


if __name__ == "__main__":
    unittest.main()
