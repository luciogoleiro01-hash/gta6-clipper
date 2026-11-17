"""Léxico de reações do chat (research R6). Arquivos em config/lexicon/*.yaml."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import yaml

MAX_WEIGHT = 2.0


@dataclass
class Lexicon:
    patterns: list[tuple[re.Pattern[str], float]] = field(default_factory=list)
    emotes: dict[str, float] = field(default_factory=dict)

    @classmethod
    def load(cls, paths: Iterable[str | Path]) -> Lexicon:
        lx = cls()
        for p in paths:
            path = Path(p)
            if not path.exists():
                continue
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            for r in data.get("reactions") or []:
                lx.patterns.append((re.compile(str(r["pattern"]), re.IGNORECASE), float(r.get("weight", 1.0))))
            for e in data.get("emotes") or []:
                lx.emotes[str(e["name"])] = max(lx.emotes.get(str(e["name"]), 0.0), float(e.get("weight", 1.0)))
        return lx

    @classmethod
    def default(cls) -> Lexicon:
        root = Path(__file__).resolve().parents[3] / "config" / "lexicon"
        here = Path("config") / "lexicon"
        base = here if here.exists() else root
        return cls.load(sorted(base.glob("*.yaml")))

    def weight(self, text: str) -> float:
        """Peso de reação da mensagem (0 = não é reação). Cada padrão conta uma vez; teto de 2."""
        if not text:
            return 0.0
        w = sum(weight for rx, weight in self.patterns if rx.search(text))
        if self.emotes:
            tokens = set(text.split())
            w += sum(weight for name, weight in self.emotes.items() if name in tokens)
        return min(w, MAX_WEIGHT)
