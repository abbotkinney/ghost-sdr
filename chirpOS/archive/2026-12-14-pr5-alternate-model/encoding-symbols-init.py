"""Canonical home for language-neutral symbol tables.

The old chirpOS.lab.symbols module remains a compatibility import.
Signal/modem adapters exchange tokens without assuming all media share one alphabet.
"""
from dataclasses import dataclass
from typing import Mapping

@dataclass(frozen=True)
class SymbolTable:
    table_id: str
    symbols: Mapping[str, str]
    unknown: str = "�"

    def decode(self, tokens):
        return "".join(self.symbols.get(token, self.unknown) for token in tokens)

    def encode(self, text):
        reverse = {value: key for key, value in self.symbols.items()}
        missing = [ch for ch in text if ch not in reverse]
        if missing:
            raise ValueError(f"unsupported characters: {''.join(sorted(set(missing)))}")
        return tuple(reverse[ch] for ch in text)

    def with_mapping(self, mapping):
        return SymbolTable(self.table_id, {**self.symbols, **mapping}, self.unknown)

__all__ = ["SymbolTable"]
