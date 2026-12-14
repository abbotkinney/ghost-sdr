"""Transport boundary adapters: packet bytes in/out, never raw IQ or modem claims."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Packet:
    profile_id: str
    payload: bytes
    rssi_dbm: int | None = None
    snr_db: float | None = None
    metadata: tuple[tuple[str,str], ...] = ()

class LoRaPacketAdapter:
    profile_id="phy.lora-css.sx126x"
    def __init__(self, max_payload=255):
        if not 1 <= max_payload <= 255: raise ValueError("max_payload must be 1..255")
        self.max_payload=max_payload
    def receive(self, payload, *, rssi_dbm=None, snr_db=None):
        payload=bytes(payload)
        if len(payload)>self.max_payload: raise ValueError("packet exceeds configured payload limit")
        return Packet(self.profile_id,payload,rssi_dbm,snr_db)
    def transmit_payload(self, payload):
        payload=bytes(payload)
        if len(payload)>self.max_payload: raise ValueError("packet exceeds configured payload limit")
        return payload
