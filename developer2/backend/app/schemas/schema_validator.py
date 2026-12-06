"""Shared JSON Schema Draft 2020-12 loader and validator for frozen contracts."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from jsonschema import Draft202012Validator, FormatChecker

from app.core.config import DEFAULT_CONTRACTS_DIR

ContractName = Literal["event", "signal", "investigation", "audit", "benchmark"]

CONTRACT_SCHEMA_FILES: dict[ContractName, str] = {
    "event": "event.schema.json",
    "signal": "signal.schema.json",
    "investigation": "investigation.schema.json",
    "audit": "audit.schema.json",
    "benchmark": "benchmark.schema.json",
}


@lru_cache(maxsize=16)
def load_contract_schema(
    contract_name: ContractName,
    contracts_dir: Path = DEFAULT_CONTRACTS_DIR,
) -> dict[str, Any]:
    """Load and check a canonical JSON Schema file from `/contracts/`."""
    filename = CONTRACT_SCHEMA_FILES[contract_name]
    schema_path = contracts_dir / filename
    if not schema_path.exists():
        raise FileNotFoundError(f"Canonical contract schema not found: {schema_path}")
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema


def validate_against_contract_schema(
    contract_name: ContractName,
    payload: dict[str, Any],
    contracts_dir: Path = DEFAULT_CONTRACTS_DIR,
) -> None:
    """Validate a JSON-compatible dict against the canonical JSON Schema Draft 2020-12."""
    schema = load_contract_schema(contract_name, contracts_dir=contracts_dir)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    validator.validate(payload)


def validate_contract_roundtrip(
    contract_name: ContractName,
    model_instance: Any,
    contracts_dir: Path = DEFAULT_CONTRACTS_DIR,
) -> dict[str, Any]:
    """Serialize a contract model to JSON-compatible dict and validate against JSON Schema."""
    payload: dict[str, Any] = model_instance.model_dump(mode="json")
    validate_against_contract_schema(contract_name, payload, contracts_dir=contracts_dir)
    return payload
