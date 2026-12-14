"""Small APRS text payload parser. Input must already be a validated AX.25 UI information field."""
import re
class APRSError(ValueError): pass
_POSITION = re.compile(r"^!?=(\d{4}\.\d{2}[NS])/(\d{5}\.\d{2}[EW])")

def parse_payload(payload: bytes | str):
    text=payload.decode("ascii",errors="replace") if isinstance(payload,bytes) else str(payload)
    if not text: raise APRSError("empty APRS payload")
    result={"raw":text,"kind":"text"}
    m=_POSITION.match(text)
    if m:
        lat,lon=m.groups()
        result.update(kind="position",latitude=lat,longitude=lon,comment=text[m.end():])
    elif text.startswith(">"):
        result.update(kind="status",status=text[1:])
    elif text.startswith(":") and len(text)>=11:
        result.update(kind="message",addressee=text[1:10].strip(),message=text[11:])
    elif text.startswith(";") and len(text)>=19:
        result.update(kind="object",object_name=text[1:10].strip(),details=text[10:])
    return result
