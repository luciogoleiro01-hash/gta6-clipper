"""T200 — contrato do `config/marca.yaml`: o arquivo versionado é válido e valores ruins viram padrão com aviso."""

from __future__ import annotations

from pathlib import Path

import yaml

from clipper.postprocess.style import DEFAULT_PATH, Style, ass_color, load_style, parse_style


def test_versioned_file_is_valid_and_complete() -> None:
    data = yaml.safe_load(DEFAULT_PATH.read_text(encoding="utf-8"))
    style = load_style(DEFAULT_PATH)
    assert style.avisos == ()
    known = {f for f in Style.__dataclass_fields__ if f != "avisos"}
    assert set(data) == known  # o arquivo documenta todas as opções


def test_bad_values_fall_back_with_warnings() -> None:
    s = parse_style({"legenda_tamanho": 999, "legenda_cor": "amarelo", "emojis": "sim", "xyz": 1,
                     "duracao_min": 50, "duracao_max": 20})
    assert s.legenda_tamanho == Style().legenda_tamanho
    assert s.legenda_cor == Style().legenda_cor
    assert s.emojis is True
    assert (s.duracao_min, s.duracao_max) == (Style().duracao_min, Style().duracao_max)
    assert len(s.avisos) == 5


def test_missing_file_and_colors(tmp_path: Path) -> None:
    assert load_style(tmp_path / "nao_existe.yaml") == Style()
    assert parse_style({"legenda_cor": "ff0000"}).legenda_cor == "#FF0000"
    assert ass_color("#FFE600") == "&H0000E6FF"
    assert ass_color("#112233", alpha=0x80) == "&H80332211"
