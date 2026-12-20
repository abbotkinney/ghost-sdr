#!/usr/bin/env python3
"""Run the existing two-node Canoe/Bell demo with separate Track C runtimes."""
from __future__ import annotations
import argparse
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import two_nodes as demo

_original_popen = subprocess.Popen
_RUNTIME_SOCKET_A = "/run/lweb/a/rp13.sock"
_RUNTIME_SOCKET_B = "/run/lweb/b/rp13.sock"

def _track_c_popen(args, *pargs, **kwargs):
    command = list(args) if not isinstance(args, str) else args
    if isinstance(command, list):
        # two_nodes.py launches [python, "-u", ghost_hub_v3.py, ...].
        if len(command) >= 3 and pathlib.Path(command[2]).name == "ghost_hub_v3.py":
            try:
                node_arg = command[command.index("--rp13-id") + 1]
            except (ValueError, IndexError):
                raise RuntimeError("two-node harness omitted --rp13-id")
            runtime_socket = _RUNTIME_SOCKET_A if node_arg == "11" else _RUNTIME_SOCKET_B if node_arg == "22" else None
            if runtime_socket is None:
                raise RuntimeError(f"unexpected RP13 node ID {node_arg}")
            command = [
                command[0], command[1], str(HERE / "ghost_hub_v3_track_c.py"),
                "--runtime-socket", runtime_socket, *command[3:],
            ]
    return _original_popen(command, *pargs, **kwargs)

def main():
    global _RUNTIME_SOCKET_A, _RUNTIME_SOCKET_B
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--runtime-socket-a", default="/run/lweb/a/rp13.sock")
    parser.add_argument("--runtime-socket-b", default="/run/lweb/b/rp13.sock")
    options, remaining = parser.parse_known_args()
    _RUNTIME_SOCKET_A, _RUNTIME_SOCKET_B = options.runtime_socket_a, options.runtime_socket_b
    # Existing two_nodes.py remains the source of truth. Only its child hub
    # executable is substituted; each node gets an isolated admission state.
    subprocess.Popen = _track_c_popen
    sys.argv = [sys.argv[0], *remaining]
    demo.main()

if __name__ == "__main__":
    main()
