"""Buffer em anel de segmentos .ts com horário real (ADR 0002, FR-003).

O ffmpeg grava `seg_000123.ts` e acrescenta uma linha `arquivo,inicio,fim` no `list.csv` quando cada
segmento fecha (tempos relativos ao início da gravação). Ancoramos esses tempos no relógio do sistema
no momento em que a primeira linha aparece; o erro fica em torno de ±0,5 s, suficiente para cortes.
"""

from __future__ import annotations

import csv
import re
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Segment:
    path: Path
    start_ms: int  # horário real (UTC ms)
    end_ms: int


_SEG_NAME = re.compile(r"^seg_\d+\.ts$")


class SegmentBuffer:
    def __init__(self, directory: Path, buffer_minutes: float = 10.0) -> None:
        self.dir = directory
        self.list_file = directory / "list.csv"
        self.keep_ms = int(buffer_minutes * 60_000)
        self._segments: list[Segment] = []
        self._read_lines = 0
        self._offset_ms: int | None = None  # horário real do instante 0 da gravação
        self._seen: set[str] = set()

    def poll(self, now_ms: int | None = None) -> list[Segment]:
        """Lê segmentos novos do list.csv. Retorna os que fecharam desde a última chamada."""
        if not self.list_file.exists():
            return []
        now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        try:
            raw = self.list_file.read_bytes()
        except OSError:
            return []
        # O ffmpeg escreve o list.csv enquanto lemos. No Windows a leitura pode pegar a última linha pela metade ou
        # uma área ainda não escrita (bytes nulos). Só consumimos linhas completas e limpas; o resto fica para a
        # próxima leitura (antes, um nome com \x00 derrubava o modo ao vivo inteiro).
        lines = raw.split(b"\n")[:-1]  # o que vem depois do último \n ainda está sendo escrito
        complete: list[str] = []
        for ln in lines:
            if b"\x00" in ln:
                break
            complete.append(ln.decode("utf-8", errors="replace").rstrip("\r"))
        rows = list(csv.reader(complete))
        # Nunca volta: se esta leitura viu MENOS linhas que a anterior (trecho ainda não escrito no meio do
        # arquivo), não relê o que já foi lido. Antes isso duplicava segmentos e o corte repetia cada 2 s (18/11).
        new_rows = rows[self._read_lines:]
        self._read_lines = max(self._read_lines, len(rows))
        out = []
        for r in new_rows:
            if len(r) < 3 or not _SEG_NAME.match(r[0]):
                continue
            name, start, end = r[:3]
            try:
                s, e = float(start), float(end)
            except ValueError:
                continue
            if name in self._seen:  # cada segmento entra uma vez só
                continue
            self._seen.add(name)
            if self._offset_ms is None:
                self._offset_ms = now_ms - int(e * 1000)
            seg = Segment(self.dir / name, self._offset_ms + int(s * 1000), self._offset_ms + int(e * 1000))
            self._segments.append(seg)
            out.append(seg)
        return out

    def prune(self, now_ms: int | None = None) -> int:
        """Apaga segmentos mais velhos que o buffer. Retorna quantos apagou."""
        now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        limit = now_ms - self.keep_ms
        keep, removed = [], 0
        for seg in self._segments:
            if seg.end_ms < limit:
                seg.path.unlink(missing_ok=True)
                removed += 1
            else:
                keep.append(seg)
        self._segments = keep
        return removed

    def segments(self) -> list[Segment]:
        return list(self._segments)

    def latest_ms(self) -> int | None:
        return self._segments[-1].end_ms if self._segments else None

    def select(self, start_ms: int, end_ms: int) -> list[Segment]:
        """Segmentos que cobrem [start_ms, end_ms]."""
        return [s for s in self._segments if s.end_ms > start_ms and s.start_ms < end_ms and s.path.exists()]
