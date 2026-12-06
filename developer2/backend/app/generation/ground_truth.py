"""Independent ground-truth data models and serialization helpers.

CRITICAL ISOLATION INVARIANT:
This module must NEVER import any agent (`transaction_agent`, `support_agent`)
and must NEVER inspect agent signals, risk scores, or recommendations.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.contracts import UTCDatetime

FORBIDDEN_EVENT_GROUND_TRUTH_KEYS: frozenset[str] = frozenset(
    {
        "is_fraud",
        "is_attack",
        "attack_type",
        "attack_family",
        "malicious_event_ids",
        "expected_outcome",
        "ground_truth",
        "campaign_role",
    }
)


class GroundTruthScenarioRecord(BaseModel):
    """Evaluation-only ground-truth record for one account-level scenario."""

    model_config = ConfigDict(extra="forbid")

    scenario_id: str = Field(min_length=1)
    scenario_type: str = Field(min_length=1)
    account_id: str = Field(min_length=1)
    is_attack: bool
    attack_family: str | None = None
    event_ids: list[str] = Field(default_factory=list)
    malicious_event_ids: list[str] = Field(default_factory=list)
    attack_start_timestamp: UTCDatetime | None = None
    attack_end_timestamp: UTCDatetime | None = None
    expected_outcome: str = Field(min_length=1)
    campaign_id: str | None = None
    campaign_role: str | None = None

    @model_validator(mode="after")
    def validate_label_semantics(self) -> GroundTruthScenarioRecord:
        event_id_set = set(self.event_ids)
        for mal_id in self.malicious_event_ids:
            if mal_id not in event_id_set:
                raise ValueError(
                    f"malicious_event_id '{mal_id}' is not present in "
                    f"scenario '{self.scenario_id}'."
                )

        if self.is_attack:
            if not self.malicious_event_ids:
                raise ValueError(
                    f"Attack scenario '{self.scenario_id}' must have >= 1 malicious_event_ids."
                )
            if not self.attack_family:
                raise ValueError(
                    f"Attack scenario '{self.scenario_id}' must define attack_family."
                )
            if self.attack_start_timestamp is None or self.attack_end_timestamp is None:
                raise ValueError(
                    f"Attack scenario '{self.scenario_id}' must define attack timestamps."
                )
            if self.attack_end_timestamp < self.attack_start_timestamp:
                raise ValueError(
                    f"Attack scenario '{self.scenario_id}' has end timestamp before start."
                )
        else:
            if self.malicious_event_ids:
                raise ValueError(
                    f"Legitimate scenario '{self.scenario_id}' must have empty "
                    "malicious_event_ids."
                )
        return self


class GroundTruthDataset(BaseModel):
    """Complete evaluation-only ground truth serialized separately from events."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(min_length=1)
    seed: int
    generator_version: str = Field(min_length=1)
    scenarios: list[GroundTruthScenarioRecord]

    def malicious_event_id_set(self) -> set[str]:
        """Return set of all malicious event IDs across all scenarios."""
        return {
            eid
            for scenario in self.scenarios
            for eid in scenario.malicious_event_ids
        }

    def scenario_for_event(self, event_id: str) -> GroundTruthScenarioRecord | None:
        """Join an evaluation event_id back to its scenario without mutating events."""
        for scenario in self.scenarios:
            if event_id in scenario.event_ids:
                return scenario
        return None


def serialize_ground_truth(gt: GroundTruthDataset) -> str:
    """Serialize GroundTruthDataset deterministically as formatted JSON."""
    ordered_scenarios = sorted(gt.scenarios, key=lambda s: s.scenario_id)
    normalized = GroundTruthDataset(
        dataset_id=gt.dataset_id,
        seed=gt.seed,
        generator_version=gt.generator_version,
        scenarios=[
            s.model_copy(
                update={
                    "event_ids": list(s.event_ids),
                    "malicious_event_ids": sorted(s.malicious_event_ids),
                }
            )
            for s in ordered_scenarios
        ],
    )
    return json.dumps(normalized.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"


def load_ground_truth(path: Path) -> GroundTruthDataset:
    """Load and validate an evaluation-only ground_truth.json file."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return GroundTruthDataset.model_validate(raw)
