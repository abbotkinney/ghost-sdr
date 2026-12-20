#!/usr/bin/env python3
"""Run the existing two-node Canoe/Bell demo with both hubs admitted by Track C."""
from __future__ import annotations
import argparse
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import two_nodes as demo

_original_popen = subprocess.Popen

def _track_c_popen(args, *pargs, **kwargs):
    command = list(args) if not isinstance(args, str) else args
    if isinstance(command, list) and len(command) >= 2:
        if pathlib.Path(command[1]).name == "ghost_hub_v3.py":
            command = [
                command[0],
                str(HERE / "ghost_hub_v3_track_c.py"),
                "--runtime-socket",
                _RUNTIME_SOCKET,
                *command[2:],
            ]
    return _original_popen(command, *pargs, **kwargs)

def main():
    global _RUNTIME_SOCKET
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--runtime-socket", default="/run/lweb/rp13.sock")
    options, remaining = parser.parse_known_args()
    _RUNTIME_SOCKET = options.runtime_socket
    # two_nodes.py's existing launcher/test remains the source of truth; only its
    # hub executable is substituted so both child nodes use the Track C hook.
    subprocess.Popen = _track_c_popen
    sys.argv = [sys.argv[0], *remaining]
    demo.main()

if __name__ == "__main__":
    main()
