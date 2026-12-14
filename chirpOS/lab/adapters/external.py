"""Explicit hand-off contracts for standards whose full decoders are external."""
from dataclasses import dataclass

@dataclass(frozen=True)
class ExternalDecodeRequest:
    profile_id: str
    input_kind: str
    payload: bytes
    required_decoder: str
    status: str = "NOT_DECODED"

class ExternalDecoderAdapter:
    def __init__(self, profile_id, input_kind, required_decoder):
        self.profile_id=profile_id; self.input_kind=input_kind; self.required_decoder=required_decoder
    def prepare(self, payload):
        if not isinstance(payload,(bytes,bytearray,memoryview)): raise TypeError("payload must be bytes")
        return ExternalDecodeRequest(self.profile_id,self.input_kind,bytes(payload),self.required_decoder)

JS8CALL=ExternalDecoderAdapter("human.js8call","audio-or-iq","JS8Call-compatible modem/decoder")
M17=ExternalDecoderAdapter("human.m17","demodulated-M17-frame","M17-compatible modem/protocol decoder")
