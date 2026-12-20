#!/usr/bin/env python3
"""Ghost Hub v3 launcher with its RP13 admission hook connected to Track C.

This is an opt-in integration shim: the existing Ghost hub and all transports remain
where they are. Only _rp13_local's state-admission call is redirected over the local
LWR1/LWS1 Unix socket. If Track C is unavailable, frames fail closed; there is no
fallback to the hub's in-process StateEngine.
"""
from __future__ import annotations
import argparse
import os
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ghost_hub_v3 as hub
from rp13_runtime_client import RP13RuntimeClient

_original_init = hub.GhostHubV3.__init__
_original_rp13_local = hub.GhostHubV3._rp13_local

def _init_with_runtime(self, *args, **kwargs):
    _original_init(self, *args, **kwargs)
    socket_path = os.environ.get("LWEB_RP13_RUNTIME_SOCKET")
    timeout = float(os.environ.get("LWEB_RP13_RUNTIME_TIMEOUT", "2.0"))
    self._track_c_rp13 = RP13RuntimeClient(socket_path, timeout) if socket_path else None

def _rp13_local_via_track_c(self, frame: bytes):
    client = getattr(self, "_track_c_rp13", None)
    if client is None:
        # Missing configuration is a hard failure. Never bypass Track C and
        # silently run the in-process StateEngine instead.
        self.stats["rp13_runtime_unavailable"] += 1
        print("[RP13][TRACK-C-DROP] runtime socket not configured; no local fallback", flush=True)
        return
    self.stats["rp13_rx"] += 1
    try:
        outcome = client.process_frame(
            frame, now_ms=int(time.monotonic() * 1000), profile="rp13-v1"
        )
    except (OSError, TimeoutError, ValueError, ConnectionError) as exc:
        self.stats["rp13_runtime_unavailable"] += 1
        print(f"[RP13][TRACK-C-DROP] runtime unavailable; no local fallback: {exc}", flush=True)
        return
    reason = outcome.reason.value
    self.stats["rp13_" + reason.lower()] += 1
    for callback in self.on_rp13:
        callback(frame, outcome)
    # Bell is a Ghost application responder, not RP13 admission state. It still
    # hears the unchanged canonical frame after Track C has made the admission decision.
    if self.responder:
        for answer in self.responder.hear(frame, int(time.monotonic() * 1000)):
            self.stats["bell_answers"] += 1
            import asyncio
            asyncio.get_event_loop().call_soon(self.originate, answer)

hub.GhostHubV3.__init__ = _init_with_runtime
hub.GhostHubV3._rp13_local = _rp13_local_via_track_c

def main(argv=None):
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--runtime-socket", default="/run/lweb/rp13.sock")
    parser.add_argument("--runtime-timeout", type=float, default=2.0)
    opts, remaining = parser.parse_known_args(argv)
    if opts.runtime_timeout <= 0:
        raise SystemExit("--runtime-timeout must be positive")
    os.environ["LWEB_RP13_RUNTIME_SOCKET"] = opts.runtime_socket
    os.environ["LWEB_RP13_RUNTIME_TIMEOUT"] = str(opts.runtime_timeout)
    hub.main(remaining)

if __name__ == "__main__":
    main()
