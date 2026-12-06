"""Configuration models and deterministic distribution logic for Phase 4 generation."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.contracts import UTCDatetime

GENERATOR_VERSION = "dev2-synth-v1.0"


class ScenarioType(StrEnum):
    """Canonical synthetic scenario families for TrailGuard evaluation."""

    LEGITIMATE_BASELINE = "legitimate_baseline"
    BENIGN_CROSS_ACCOUNT_CONTROL = "benign_cross_account_control"
    CREDENTIAL_PROBING_ATO = "credential_probing_ato"
    SUPPORT_SOCIAL_ENGINEERING = "support_social_engineering"
    MFA_FATIGUE_ATO = "mfa_fatigue_ato"
    TRANSACTION_VELOCITY_ATTACK = "transaction_velocity_attack"
    DISTRIBUTED_CAMPAIGN_ATO = "distributed_campaign_ato"
    BENIGN_LOOKING_MULTISTAGE = "benign_looking_multistage"


ATTACK_SCENARIO_TYPES: tuple[ScenarioType, ...] = (
    ScenarioType.CREDENTIAL_PROBING_ATO,
    ScenarioType.SUPPORT_SOCIAL_ENGINEERING,
    ScenarioType.MFA_FATIGUE_ATO,
    ScenarioType.TRANSACTION_VELOCITY_ATTACK,
    ScenarioType.DISTRIBUTED_CAMPAIGN_ATO,
    ScenarioType.BENIGN_LOOKING_MULTISTAGE,
)


class DatasetGenerationConfig(BaseModel):
    """Validated configuration for reproducible synthetic dataset generation."""

    model_config = ConfigDict(extra="forbid")

    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    num_accounts: int = Field(default=20, ge=2, le=10_000)
    num_scenarios: int = Field(default=30, ge=1, le=50_000)
    events_per_account_min: int = Field(default=3, ge=1, le=200)
    events_per_account_max: int = Field(default=8, ge=1, le=200)
    start_timestamp: UTCDatetime = Field(
        default_factory=lambda: datetime(2026, 12, 1, 8, 0, 0, tzinfo=UTC)
    )
    legitimate_ratio: float = Field(default=0.5, ge=0.0, le=1.0)
    include_noise_events: bool = True
    noise_events_per_account: int = Field(default=1, ge=0, le=20)
    scenario_weights: dict[str, float] | None = None

    @model_validator(mode="after")
    def validate_bounds(self) -> DatasetGenerationConfig:
        if self.events_per_account_max < self.events_per_account_min:
            raise ValueError("events_per_account_max must be >= events_per_account_min.")
        if self.scenario_weights is not None:
            allowed = {str(st) for st in ATTACK_SCENARIO_TYPES}
            for key, weight in self.scenario_weights.items():
                if key not in allowed:
                    raise ValueError(
                        f"Unknown attack scenario '{key}' in scenario_weights. "
                        f"Allowed: {sorted(allowed)}"
                    )
                if weight < 0.0:
                    raise ValueError(f"scenario_weights['{key}'] must be >= 0.0.")
            if sum(self.scenario_weights.values()) <= 0.0:
                raise ValueError("scenario_weights must have a positive sum.")
        return self
