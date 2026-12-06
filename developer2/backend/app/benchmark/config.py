"""Configuration and versioning constants for Phase 6 benchmark replay."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.contracts import MemoryNamespace

REPLAY_ENGINE_VERSION = "dev2-replay-v1.0"
MEMORY_ADAPTER_VERSION = "dev2-mem-v1.0"
AGENT_CONFIG_VERSION = "dev2-agents-v1.0"


class ReplayConfig(BaseModel):
    """Deterministic configuration governing a single or paired benchmark replay."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(default="generated", min_length=1)
    require_all_agents: bool = False
    max_retrieval_results: int = Field(default=10, ge=1, le=50)
    allowed_namespaces: tuple[MemoryNamespace, ...] = (
        MemoryNamespace.RAW_SIGNALS,
        MemoryNamespace.CONFIRMED_PATTERNS,
    )
    trusted_patterns_fixture_id: str | None = None
