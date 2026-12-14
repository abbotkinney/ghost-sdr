import unittest

from chirpOS.lab.adapters.rtt_ping import (
    IQ_FORMAT,
    IQ_PROFILE,
    RttPingAgentClient,
    SiteAgentError,
    _validate_base_url,
    observation_from_iq_session,
)


SESSION = {
    "id": "0123456789abcdef0123456789abcdef",
    "state": "created",
    "created_at": 1797240000,
    "duration_s": 0.5,
    "sample_rate_hz": 250000,
    "center_frequency_hz": 903900000,
    "format": IQ_FORMAT,
    "max_bytes": 250000,
}


class RttPingAdapterTests(unittest.TestCase):
    def test_capture_preserves_exact_iq_and_labels_hardware_provenance(self):
        raw = b"\x80\x81\x82\x83"
        observation = observation_from_iq_session(SESSION, raw, site_id="roof")
        self.assertEqual(observation.raw_data, raw)
        self.assertEqual(observation.native_format, IQ_FORMAT)
        self.assertEqual(observation.profile_id, IQ_PROFILE)
        self.assertEqual(observation.provenance["kind"], "captured")
        self.assertEqual(observation.provenance["source"], "rtt-ping-site-agent")
        self.assertEqual(observation.native_parameters["sample_rate_hz"], 250000)
        self.assertEqual(observation.native_parameters["center_frequency_hz"], 903900000)
        self.assertEqual(observation.native_parameters["site_id"], "roof")
        self.assertTrue(observation.verify_integrity())

    def test_capture_rejects_odd_cu8_byte_count(self):
        with self.assertRaises(SiteAgentError):
            observation_from_iq_session(SESSION, b"\x80")

    def test_capture_rejects_data_over_session_budget(self):
        with self.assertRaises(SiteAgentError):
            observation_from_iq_session(SESSION, b"\x00" * (SESSION["max_bytes"] + 2))

    def test_capture_rejects_unexpected_format(self):
        session = dict(SESSION, format="audio/pcm")
        with self.assertRaises(SiteAgentError):
            observation_from_iq_session(session, b"\x80\x81")

    def test_agent_url_requires_https_except_loopback(self):
        self.assertEqual(_validate_base_url("https://10.8.0.4:9443/"), "https://10.8.0.4:9443")
        self.assertEqual(_validate_base_url("http://127.0.0.1:9443"), "http://127.0.0.1:9443")
        with self.assertRaises(ValueError):
            _validate_base_url("http://10.8.0.4:9443")
        with self.assertRaises(ValueError):
            _validate_base_url("https://user:pass@example.net")

    def test_client_requires_token_and_bounds_capture_duration(self):
        with self.assertRaises(ValueError):
            RttPingAgentClient("https://radio.example.net", "")
        client = RttPingAgentClient("https://radio.example.net", "site-token")
        with self.assertRaises(ValueError):
            client.create_iq_session(31)

    def test_client_capture_returns_a_native_observation(self):
        client = RttPingAgentClient("https://radio.example.net", "site-token")
        client.create_iq_session = lambda duration_s: dict(SESSION, duration_s=duration_s)
        client._request_bytes = lambda path, **kwargs: (
            b"\x80\x81\x82\x83",
            {
                "x-iq-format": IQ_FORMAT,
                "x-iq-sample-rate": "250000",
                "x-iq-center-frequency-hz": "903900000",
            },
        )
        observation = client.capture_iq(0.5, site_id="roof")
        self.assertEqual(observation.raw_data, b"\x80\x81\x82\x83")
        self.assertEqual(observation.provenance["kind"], "captured")


if __name__ == "__main__":
    unittest.main()
