"""Adapter boundary for the supplied experimental LWeb/Ghost codec.

The benchmark codec is a custom CSS experiment, not Semtech LoRa packet mode.
A concrete codec implementation is injected so the lab does not silently couple
to NumPy, an unpinned model corpus, or a particular waveform implementation.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class GhostEncoded:
    payload: bytes
    codec_id: str
    model_id: str
    waveform: str = "custom-css-benchmark"

class GhostCodecAdapter:
    profile_id = "ghost.codec-bench"
    def __init__(self, *, codec_id, model_id, encode_fn, decode_fn):
        if not codec_id or not model_id or not callable(encode_fn) or not callable(decode_fn):
            raise ValueError("codec_id, model_id, encode_fn and decode_fn are required")
        self.codec_id=codec_id; self.model_id=model_id
        self._encode=encode_fn; self._decode=decode_fn
    def encode(self, text):
        payload=bytes(self._encode(text))
        return GhostEncoded(payload,self.codec_id,self.model_id)
    def decode(self, encoded, *, expected_model_id):
        if not isinstance(encoded,GhostEncoded): raise TypeError("expected GhostEncoded")
        if encoded.codec_id != self.codec_id: raise ValueError("codec mismatch")
        if encoded.model_id != expected_model_id or expected_model_id != self.model_id:
            raise ValueError("deterministic model/corpus identity mismatch")
        return self._decode(encoded.payload)
