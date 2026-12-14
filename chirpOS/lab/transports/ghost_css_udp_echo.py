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


def process_one(sock: socket.socket, *, timeout_s: float | None = None) -> EchoResult:
    """Receive one raw Bridge datagram, synthesize/decode it, and echo exact bytes."""
    sock.settimeout(timeout_s)
    payload, peer = sock.recvfrom(MAX_DATAGRAM_BYTES + 1)
    validate_frame(payload)
    waveform = encode_frame(payload)
    recovered = decode_stream(waveform)
    if recovered != payload:
        raise UdpFrameError("synthetic CSS round-trip changed the source frame")
    sent = sock.sendto(recovered, peer)
    if sent != len(payload):
        raise UdpFrameError("synthetic CSS echo was not sent as one complete datagram")
    return EchoResult((str(peer[0]), int(peer[1])), len(payload), len(waveform))


def serve(host: str = "127.0.0.1", port: int = 8767) -> None:
    """Run the local software-only UDP echo service indefinitely."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((host, port))
        logging.info("Ghost CSS synthetic UDP echo listening on %s", sock.getsockname())
        while True:
            try:
                result = process_one(sock)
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
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING)
    serve(args.host, args.port)


if __name__ == "__main__":
    main()
