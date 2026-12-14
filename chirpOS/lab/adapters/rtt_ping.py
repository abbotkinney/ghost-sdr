"""Adapter for the existing RTT-Ping SDR Site Agent.

This module consumes the Site Agent's bounded receive-only IQ API. It does not
implement a modem, alter RTT-Ping's 25-byte RF frame, or transmit RF.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from chirpOS.lab.interchange import NativeObservation

MAX_IQ_BYTES = 64 * 1024 * 1024
IQ_FORMAT = "rtl_tcp-cu8"
IQ_PROFILE = "rtt-ping.rtl-tcp-cu8.v1"


class SiteAgentError(RuntimeError):
    """The RTT-Ping Site Agent request or response was invalid."""


def _valid_session_id(value: str) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 32
        and all(char in "0123456789abcdefABCDEF" for char in value)
    )


def _validate_base_url(base_url: str) -> str:
    parsed = urlsplit(base_url)
    host = (parsed.hostname or "").lower()
    loopback_http = parsed.scheme == "http" and host in {
        "localhost", "127.0.0.1", "::1",
    }
    if parsed.scheme != "https" and not loopback_http:
        raise ValueError("Site Agent URL must use HTTPS; HTTP is allowed only on loopback")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Site Agent URL must not embed credentials")
    if parsed.query or parsed.fragment:
        raise ValueError("Site Agent URL must not contain a query or fragment")
    if not parsed.netloc:
        raise ValueError("Site Agent URL must be absolute")
    return base_url.rstrip("/")


def observation_from_iq_session(
    session: Mapping[str, object],
    raw_iq: bytes,
    *,
    site_id: str | None = None,
) -> NativeObservation:
    """Preserve an exact CU8 receive capture as a captured native observation."""
    if not isinstance(session, Mapping):
        raise SiteAgentError("IQ session metadata must be a mapping")
    session_id = session.get("id")
    if not _valid_session_id(session_id):
        raise SiteAgentError("IQ session ID is invalid")
    if session.get("format") != IQ_FORMAT:
        raise SiteAgentError("unsupported IQ format; expected rtl_tcp-cu8")
    if not isinstance(raw_iq, bytes):
        raise SiteAgentError("IQ capture must be bytes")
    if len(raw_iq) % 2:
        raise SiteAgentError("CU8 capture must contain complete interleaved I/Q pairs")

    try:
        sample_rate = int(session["sample_rate_hz"])
        center_frequency = int(session["center_frequency_hz"])
        max_bytes = int(session["max_bytes"])
        created_at = int(session["created_at"])
        requested_duration = float(session["duration_s"])
    except (KeyError, TypeError, ValueError) as exc:
        raise SiteAgentError("IQ session metadata is incomplete or invalid") from exc

    if sample_rate <= 0 or center_frequency <= 0:
        raise SiteAgentError("sample rate and center frequency must be positive")
    if not 0 < max_bytes <= MAX_IQ_BYTES or len(raw_iq) > max_bytes:
        raise SiteAgentError("IQ capture exceeds the session byte budget")

    parameters = {
        "sample_rate_hz": sample_rate,
        "center_frequency_hz": center_frequency,
        "sample_format": IQ_FORMAT,
        "complex_sample_layout": "unsigned_interleaved_iq",
        "requested_duration_s": requested_duration,
        "actual_duration_s": len(raw_iq) / (2.0 * sample_rate),
        "session_created_at_unix_s": created_at,
        "session_max_bytes": max_bytes,
        "captured_bytes": len(raw_iq),
        "site_id": site_id,
        "site_agent_session_id": session_id,
    }
    provenance = {
        "kind": "captured",
        "source": "rtt-ping-site-agent",
        "site_id": site_id,
        "session_id": session_id,
    }
    return NativeObservation(
        observation_id=f"rtt-ping:{session_id}",
        raw_data=raw_iq,
        native_format=IQ_FORMAT,
        native_parameters=parameters,
        profile_id=IQ_PROFILE,
        provenance=provenance,
    )


class RttPingAgentClient:
    """Small standard-library client for one configured RTT-Ping Site Agent."""

    def __init__(self, base_url: str, bearer_token: str, *, timeout_s: float = 10.0):
        if not isinstance(bearer_token, str) or not bearer_token.strip():
            raise ValueError("a non-empty Site Agent bearer token is required")
        if timeout_s <= 0:
            raise ValueError("timeout_s must be positive")
        self.base_url = _validate_base_url(base_url)
        self._token = bearer_token
        self.timeout_s = float(timeout_s)

    def _request_bytes(
        self,
        path: str,
        *,
        method: str = "GET",
        body: Mapping[str, object] | None = None,
        timeout_s: float | None = None,
        max_response_bytes: int = 1024 * 1024,
    ) -> tuple[bytes, Mapping[str, str]]:
        data = None
        headers = {"Authorization": f"Bearer {self._token}", "Accept": "application/json"}
        if body is not None:
            data = json.dumps(body, separators=(",", ":")).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urlopen(request, timeout=timeout_s or self.timeout_s) as response:
                payload = response.read(max_response_bytes + 1)
                if len(payload) > max_response_bytes:
                    raise SiteAgentError("Site Agent response exceeded its configured size limit")
                response_headers = {
                    key.lower(): value for key, value in response.headers.items()
                }
                return payload, response_headers
        except HTTPError as exc:
            raise SiteAgentError(f"Site Agent returned HTTP {exc.code}") from exc
        except URLError as exc:
            raise SiteAgentError("Site Agent connection failed") from exc

    def _json(self, path: str, *, method: str = "GET",
              body: Mapping[str, object] | None = None) -> dict:
        payload, _ = self._request_bytes(path, method=method, body=body)
        try:
            value = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SiteAgentError("Site Agent returned invalid JSON") from exc
        if not isinstance(value, dict):
            raise SiteAgentError("Site Agent response must be a JSON object")
        return value

    def capabilities(self) -> dict:
        return self._json("/v1/radio/capabilities")

    def status(self) -> dict:
        return self._json("/v1/radio/status")

    def create_iq_session(self, duration_s: float = 5.0) -> dict:
        if not 0.5 <= float(duration_s) <= 30.0:
            raise ValueError("duration_s must be between 0.5 and 30 seconds")
        session = self._json(
            "/v1/radio/iq/sessions",
            method="POST",
            body={"duration_s": float(duration_s)},
        )
        if not _valid_session_id(session.get("id")):
            raise SiteAgentError("Site Agent returned an invalid IQ session ID")
        return session

    def stop_iq_session(self, session_id: str) -> dict:
        if not _valid_session_id(session_id):
            raise ValueError("invalid IQ session ID")
        return self._json(
            f"/v1/radio/iq/sessions/{session_id}",
            method="DELETE",
        )

    def capture_iq(self, duration_s: float = 5.0, *,
                   site_id: str | None = None) -> NativeObservation:
        """Create one bounded receive-only capture and preserve its exact CU8 bytes."""
        session = self.create_iq_session(duration_s)
        session_id = str(session["id"])
        max_bytes = int(session.get("max_bytes", 0))
        if not 0 < max_bytes <= MAX_IQ_BYTES:
            self.stop_iq_session(session_id)
            raise SiteAgentError("Site Agent returned an invalid IQ byte budget")

        path = f"/v1/radio/iq/sessions/{session_id}/stream"
        try:
            payload, headers = self._request_bytes(
                path,
                timeout_s=max(self.timeout_s, float(duration_s) + 10.0),
                max_response_bytes=max_bytes,
            )
            if headers.get("x-iq-format") != IQ_FORMAT:
                raise SiteAgentError("Site Agent stream format header is not rtl_tcp-cu8")
            if int(headers.get("x-iq-sample-rate", "0")) != int(session["sample_rate_hz"]):
                raise SiteAgentError("IQ stream sample rate disagrees with session metadata")
            if int(headers.get("x-iq-center-frequency-hz", "0")) != int(session["center_frequency_hz"]):
                raise SiteAgentError("IQ stream frequency disagrees with session metadata")
            return observation_from_iq_session(session, payload, site_id=site_id)
        except Exception:
            try:
                self.stop_iq_session(session_id)
            except SiteAgentError:
                pass
            raise
