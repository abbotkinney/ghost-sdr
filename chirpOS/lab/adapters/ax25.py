"""AX.25 UI-frame parser for already-demodulated bytes and KISS frames."""
from dataclasses import dataclass

class AX25Error(ValueError): pass

def fcs_x25(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8): crc = (crc >> 1) ^ (0x8408 if crc & 1 else 0)
    return crc ^ 0xFFFF

def kiss_unwrap(frame: bytes) -> bytes:
    if len(frame) < 3 or frame[0] != 0xC0 or frame[-1] != 0xC0:
        raise AX25Error("not a complete KISS frame")
    data = bytearray()
    i = 2
    while i < len(frame)-1:
        b=frame[i]; i+=1
        if b == 0xDB:
            if i >= len(frame)-1: raise AX25Error("truncated KISS escape")
            e=frame[i]; i+=1
            if e == 0xDC: data.append(0xC0)
            elif e == 0xDD: data.append(0xDB)
            else: raise AX25Error("invalid KISS escape")
        else: data.append(b)
    return bytes(data)

def _address(raw):
    if len(raw)!=7: raise AX25Error("invalid AX.25 address length")
    call="".join(chr((b >> 1) & 0x7F) for b in raw[:6]).rstrip()
    ssid=(raw[6] >> 1) & 0x0F
    return f"{call}-{ssid}" if ssid else call, bool(raw[6] & 1)

@dataclass(frozen=True)
class AX25Frame:
    destination: str
    source: str
    digipeaters: tuple[str,...]
    control: int
    pid: int | None
    information: bytes
    fcs_valid: bool | None

def parse_frame(raw: bytes, check_fcs=True) -> AX25Frame:
    data=bytes(raw); valid=None
    if check_fcs:
        if len(data)<18: raise AX25Error("frame too short")
        expected=int.from_bytes(data[-2:],"little")
        valid=(fcs_x25(data[:-2])==expected)
        if not valid: raise AX25Error("AX.25 FCS mismatch")
        data=data[:-2]
    if len(data)<16: raise AX25Error("frame too short")
    addrs=[]; offset=0; end=False
    while not end:
        if offset+7>len(data) or len(addrs)>=10: raise AX25Error("invalid address chain")
        addr,end=_address(data[offset:offset+7]); addrs.append(addr); offset+=7
    if len(addrs)<2 or offset>=len(data): raise AX25Error("missing control field")
    control=data[offset]; offset+=1; pid=None
    if control==0x03:
        if offset>=len(data): raise AX25Error("missing PID")
        pid=data[offset]; offset+=1
    return AX25Frame(addrs[0],addrs[1],tuple(addrs[2:]),control,pid,data[offset:],valid)
