"""Receive-side Morse decoder for measured mark/space runs; no audio DSP or RF I/O."""
from dataclasses import dataclass
from statistics import median
from ..symbols import SymbolTable

ITU_MORSE = {
".-":"A","-...":"B","-.-.":"C","-..":"D",".":"E","..-.":"F","--.":"G","....":"H","..":"I",
".---":"J","-.-":"K",".-..":"L","--":"M","-.":"N","---":"O",".--.":"P","--.-":"Q",
".-.":"R","...":"S","-":"T","..-":"U","...-":"V",".--":"W","-..-":"X","-.--":"Y","--..":"Z",
"-----":"0",".----":"1","..---":"2","...--":"3","....-":"4",".....":"5","-....":"6",
"--...":"7","---..":"8","----.":"9",".-.-.-":".","--..--":",","..--..":"?","-..-.":"/",
".----.":"'","-.--.":"(","-.--.-":")","-...-":"=",".-.-.":"+","-....-":"-",".-..-.":'"'
}
TABLE = SymbolTable("morse.itu", ITU_MORSE)

@dataclass(frozen=True)
class Run:
    mark: bool
    duration: float

def decode_runs(runs, unit=None, table=TABLE):
    """Runs alternate mark/space; durations share one time unit (e.g. ms)."""
    runs = [r if isinstance(r, Run) else Run(bool(r[0]), float(r[1])) for r in runs]
    marks = [r.duration for r in runs if r.mark and r.duration > 0]
    if not marks or any(r.duration <= 0 for r in runs):
        raise ValueError("runs must contain positive mark and space durations")
    unit = float(unit) if unit else float(median(sorted(marks)[:max(1, (len(marks)+1)//2)]))
    if unit <= 0: raise ValueError("unit must be positive")
    chars, current = [], ""
    warnings = []
    for r in runs:
        ratio = r.duration / unit
        if r.mark:
            if 0.45 <= ratio <= 2.0: current += "."
            elif 2.0 < ratio <= 5.0: current += "-"
            else: warnings.append("mark duration outside dot/dash tolerance")
        else:
            if ratio >= 5.0:
                if current: chars.append(current); current = ""
                chars.append("/")
            elif ratio >= 2.0:
                if current: chars.append(current); current = ""
            elif ratio > 1.0:
                warnings.append("space duration near character boundary")
    if current: chars.append(current)
    tokens = []
    for item in chars:
        if item == "/": tokens.append(" ")
        else: tokens.append(TABLE.symbols.get(item, "�"))
    return {"text":"".join(tokens), "unit":unit, "tokens":chars, "warnings":warnings}
