import unittest
import numpy as np

from chirpOS.lab.dsp.ghost_css import (
    N, chirp_closed_form, detect_and_decode_stream, make_test_burst,
    parabolic_peak_bin, signed_mod,
)


class GhostCssReferenceTests(unittest.TestCase):
    def test_phase_law_and_fft_mapping_for_all_1024_symbols(self):
        n = np.arange(N)
        for symbol in range(N):
            up = chirp_closed_form(symbol, False)
            down = chirp_closed_form(symbol, True)
            np.testing.assert_allclose(np.abs(up), 1.0, atol=1e-14)
            np.testing.assert_allclose(np.abs(down), 1.0, atol=1e-14)
            up_bin = int(np.argmax(np.abs(np.fft.fft(
                up * np.conjugate(chirp_closed_form(0, False))))))
            down_bin = int(np.argmax(np.abs(np.fft.fft(
                down * np.conjugate(chirp_closed_form(0, True))))))
            self.assertEqual(up_bin, symbol)
            self.assertEqual(down_bin, (-symbol) % N)

    def test_parabolic_interpolation_recovers_fractional_tone_bin(self):
        frac = 17.25
        n = np.arange(N)
        tone = np.exp(2j * np.pi * frac * n / N)
        peak, psr = parabolic_peak_bin(np.abs(np.fft.fft(tone)))
        self.assertAlmostEqual(peak, frac, delta=0.2)
        self.assertGreater(psr, 500.0)

    def test_signed_mod_wrap_boundaries(self):
        self.assertAlmostEqual(signed_mod(1025.25), 1.25)
        self.assertAlmostEqual(signed_mod(-1025.25), -1.25)
        self.assertAlmostEqual(signed_mod(512), -512)

    def test_continuous_stream_finds_non_aligned_integer_sample_start(self):
        stream = make_test_burst(prefix_samples=137, suffix_samples=91)
        found = detect_and_decode_stream(stream, anchor_up=128, anchor_down=640)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["sample_offset"], 137)
        self.assertEqual((found[0]["d0"], found[0]["d1"]), (319, 884))
        self.assertAlmostEqual(found[0]["cfo_bins"], 0.0, delta=0.2)
        self.assertAlmostEqual(found[0]["timing_bins"], 0.0, delta=0.2)

    def test_dual_anchor_estimates_fractional_cfo_and_decodes_data(self):
        stream = make_test_burst(cfo_bins=7.25, prefix_samples=53)
        found = detect_and_decode_stream(stream, anchor_up=128, anchor_down=640)
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0]["d0"], found[0]["d1"]), (319, 884))
        self.assertAlmostEqual(found[0]["cfo_bins"], 7.25, delta=0.2)

    def test_noise_only_stream_does_not_create_detection(self):
        rng = np.random.default_rng(20261214)
        noise = (rng.normal(size=5 * N) + 1j * rng.normal(size=5 * N)) / np.sqrt(2)
        self.assertEqual(detect_and_decode_stream(noise), [])

    def test_rejects_invalid_stream_shape_and_nonfinite_samples(self):
        with self.assertRaises(ValueError):
            detect_and_decode_stream(np.zeros((4, N), dtype=np.complex128))
        bad = np.zeros(4 * N, dtype=np.complex128)
        bad[10] = np.nan + 0j
        with self.assertRaises(ValueError):
            detect_and_decode_stream(bad)


if __name__ == "__main__":
    unittest.main()
