"""Decoder adapter interfaces; concrete decoders are added independently."""
from .base import DecodeResult, DecoderAdapter, DecoderUnavailable

__all__ = ["DecodeResult", "DecoderAdapter", "DecoderUnavailable"]
