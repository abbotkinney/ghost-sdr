"""One-datagram software CSS echo for Chirp Bridge integration tests.

Run with: python -m chirpOS.lab.transports.ghost_css_udp_echo
This is a deterministic synthetic modulation/demodulation loop. It is not an
RF receiver, LoRa modem, or secure network service.
"""
from __future__ import annotations

import argparse
import logging
import socket
from dataclasses import dataclass

from chirpOS.lab.dsp.ghost_css_codec import decode_stream, encode_frame
from chirpOS.lab.transports.udp_link import (
    MAX_DATAGRAM_BYTES,
    MIN_FRAME_BYTES,
    UdpFrameError,
    validate_frame,
)


@dataclass(frozen=True)
class EchoResult:
    peer: tuple[str, int]
    frame_bytes: int
    waveform_samples: int


def process_one(
    sock: socket.socket,
    *,
    timeout_s: float | None = None,
    allowed_peer: tuple[str, int] | None = None,
) -> EchoResult:
    """Receive one raw Bridge datagram, synthesize/decode it, and echo exact bytes."""
    sock.settimeout(timeout_s)
    payload, peer = sock.recvfrom(MAX_DATAGRAM_BYTES + 1)
    if allowed_peer is not None and (str(peer[0]), int(peer[1])) != allowed_peer:
        raise UdpFrameError("UDP sender is not the configured peer")
    validate_frame(payload)
    waveform = encode_frame(payload)
    recovered = decode_stream(waveform)
    if recovered != payload:
        raise UdpFrameError("synthetic CSS round-trip changed the source frame")
    sent = sock.sendto(recovered, peer)
    if sent != len(payload):
        raise UdpFrameError("synthetic CSS echo was not sent as one complete datagram")
    return EchoResult((str(peer[0]), int(peer[1])), len(payload), len(waveform))


def serve(
    host: str = "127.0.0.1",
    port: int = 8767,
    allowed_peer: tuple[str, int] | None = None,
) -> None:
    """Run the local software-only UDP echo service indefinitely."""
    if host not in {"127.0.0.1", "localhost", "::1"} and allowed_peer is None:
        raise ValueError("non-loopback Ghost CSS UDP bind requires --peer host:port")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((host, port))
        logging.info("Ghost CSS synthetic UDP echo listening on %s", sock.getsockname())
        while True:
            try:
                result = process_one(sock, allowed_peer=allowed_peer)
                logging.info(
                    "verified frame bytes=%d synthetic_iq_samples=%d peer=%s",
                    result.frame_bytes,
                    result.waveform_samples,
                    result.peer,
                )
            except (UdpFrameError, OSError, ValueError) as exc:
                logging.warning("discarded UDP frame: %s", exc)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--peer", help="exact allowed sender host:port (required for non-loopback bind)")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING)
    allowed_peer = None
    if args.peer:
        peer_host, separator, peer_port = args.peer.rpartition(":")
        if not separator or not peer_host:
            parser.error("--peer must be host:port")
        try:
            allowed_peer = (peer_host, int(peer_port))
        except ValueError:
            parser.error("--peer port must be an integer")
    serve(args.host, args.port, allowed_peer)


if __name__ == "__main__":
    main()
