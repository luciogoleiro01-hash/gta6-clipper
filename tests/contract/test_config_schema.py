"""T020 (parcial): o exemplo de configuração versionado precisa validar contra o esquema."""

import json
from pathlib import Path

import jsonschema
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "specs/001-clipador-mvp/contracts/config.schema.json"
EXAMPLE = ROOT / "config/clipper.example.yaml"


def test_example_config_is_valid() -> None:
    schema = json.loads(SCHEMA.read_text())
    config = yaml.safe_load(EXAMPLE.read_text())
    jsonschema.validate(config, schema)


def test_threshold_out_of_range_is_rejected() -> None:
    schema = json.loads(SCHEMA.read_text())
    config = yaml.safe_load(EXAMPLE.read_text())
    config["detector"]["threshold"] = 1.5
    try:
        jsonschema.validate(config, schema)
    except jsonschema.ValidationError:
        return
    raise AssertionError("limiar > 1 deveria ser rejeitado")


def test_meta_schema_is_valid_json_schema() -> None:
    meta = json.loads((ROOT / "specs/001-clipador-mvp/contracts/clip-meta.schema.json").read_text())
    jsonschema.Draft202012Validator.check_schema(meta)
