"""Deterministic Device Agent evaluating device fingerprints, reuse, and switching."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta

from app.agents.common import build_signal, dedupe_signals_for_event
from app.schemas.contracts import (
    AgentId,
    EventContract,
    RelatedEntity,
    SignalContract,
    SignalEvidence,
)
from app.schemas.intelligence import ConfirmedPatternMemoryRecord

_ELIGIBLE_EVENT_TYPES = frozenset(
    {
        "login_attempt",
        "device_change",
        "mfa_challenge",
        "password_reset",
        "transaction_initiated",
    }
)


@dataclass(frozen=True)
class DeviceAgentConfig:
    multi_account_threshold: int = 2
    rapid_device_change_threshold: int = 2
    rapid_device_window_minutes: int = 30


def extract_device_identifier(event: EventContract) -> str | None:
    """Return stable device_id or fallback device_fingerprint when present."""
    if event.device_id and event.device_id.strip():
        return event.device_id.strip()
    fp = event.attributes.get("device_fingerprint")
    if isinstance(fp, str) and fp.strip():
        return fp.strip()
    return None


def _extract_fingerprint(event: EventContract) -> str | None:
    fp = event.attributes.get("device_fingerprint")
    if isinstance(fp, str) and fp.strip():
        return fp.strip()
    return None


class DeviceAgent:
    """Deterministic device intelligence detector emitting contract-valid Signal objects."""

    AGENT_ID = AgentId.DEVICE_AGENT

    def __init__(self, config: DeviceAgentConfig | None = None) -> None:
        self.config = config or DeviceAgentConfig()

    def analyze(
        self,
        event: EventContract,
        account_history: Sequence[EventContract] = (),
        global_history: Sequence[EventContract] = (),
        confirmed_patterns: Sequence[ConfirmedPatternMemoryRecord] = (),
        prior_suspicious_signals: Sequence[SignalContract] = (),
        existing_signals: Sequence[SignalContract] = (),
    ) -> list[SignalContract]:
        """Evaluate a canonical Event against account, global device, and pattern history."""
        if str(event.event_type) not in _ELIGIBLE_EVENT_TYPES:
            return []

        device_key = extract_device_identifier(event)
        if device_key is None:
            return []

        combined_history = {item.event_id: item for item in (*account_history, *global_history)}
        prior_account_events = sorted(
            [
                item
                for item in combined_history.values()
                if item.account_id == event.account_id
                and item.event_id != event.event_id
                and item.event_timestamp <= event.event_timestamp
            ],
            key=lambda item: (item.event_timestamp, item.event_id),
        )
        prior_device_events = [
            item
            for item in combined_history.values()
            if item.event_id != event.event_id
            and item.event_timestamp <= event.event_timestamp
            and extract_device_identifier(item) == device_key
        ]

        emitted: list[SignalContract] = []

        # Rule 1: First-seen device for account (low-severity informational signal)
        prior_account_devices = {
            d for d in (extract_device_identifier(item) for item in prior_account_events) if d
        }
        explicit_unregistered = (
            str(event.event_type) == "device_change"
            or str(event.attributes.get("device_trust_state", "")).lower() == "unregistered"
        )
        if device_key not in prior_account_devices and (
            len(prior_account_devices) > 0 or explicit_unregistered
        ):
            emitted.append(
                build_signal(
                    agent_id=self.AGENT_ID,
                    event=event,
                    signal_type="device_first_seen",
                    severity="low",
                    confidence=0.42,
                    recommended_action="monitor",
                    evidence=[
                        SignalEvidence(
                            key="first_seen_device_for_account",
                            value=device_key,
                            description=(
                                f"Device '{device_key}' has not been observed previously for "
                                f"account {event.account_id}; new devices alone are non-malicious."
                            ),
                        )
                    ],
                )
            )

        # Rule 2: Device fingerprint mismatch on an existing device_id
        current_fp = _extract_fingerprint(event)
        if event.device_id and current_fp:
            prior_fps = {
                fp
                for fp in (
                    _extract_fingerprint(item)
                    for item in prior_device_events
                    if item.device_id == event.device_id
                )
                if fp
            }
            if prior_fps and current_fp not in prior_fps:
                emitted.append(
                    build_signal(
                        agent_id=self.AGENT_ID,
                        event=event,
                        signal_type="device_fingerprint_mismatch",
                        severity="high",
                        confidence=0.84,
                        recommended_action="step_up_mfa",
                        evidence=[
                            SignalEvidence(
                                key="fingerprint_drift",
                                value=f"{sorted(prior_fps)[0]}->{current_fp}",
                                description=(
                                    f"Fingerprint changed on device '{event.device_id}' "
                                    f"from baseline {sorted(prior_fps)[0]} to {current_fp}."
                                ),
                            )
                        ],
                    )
                )

        # Rule 3: Multiple accounts associated with one device
        linked_accounts = sorted(
            {item.account_id for item in prior_device_events} | {event.account_id}
        )
        if len(linked_accounts) >= self.config.multi_account_threshold:
            extra_accounts = [
                RelatedEntity(
                    entity_type="account",
                    entity_id=acct,
                    relationship="shared_device_account",
                )
                for acct in linked_accounts
                if acct != event.account_id
            ]
            is_severe = len(linked_accounts) >= self.config.multi_account_threshold + 1
            emitted.append(
                build_signal(
                    agent_id=self.AGENT_ID,
                    event=event,
                    signal_type="device_multi_account_reuse",
                    severity="critical" if is_severe else "high",
                    confidence=min(
                        0.95,
                        0.76 + 0.07 * (len(linked_accounts) - self.config.multi_account_threshold),
                    ),
                    recommended_action="escalate_review" if is_severe else "step_up_mfa",
                    extra_entities=extra_accounts,
                    evidence=[
                        SignalEvidence(
                            key="distinct_accounts_on_device",
                            value=len(linked_accounts),
                            description=(
                                f"Device '{device_key}' observed across {len(linked_accounts)} "
                                f"accounts ({', '.join(linked_accounts)})."
                            ),
                        )
                    ],
                )
            )

        # Rule 4: Device reuse across prior suspicious activity
        suspicious_prior_sigs = [
            sig
            for sig in prior_suspicious_signals
            if sig.event_id != event.event_id
            and str(sig.severity) in {"high", "critical"}
            and any(
                str(ent.entity_type) == "device" and ent.entity_id == device_key
                for ent in sig.related_entities
            )
        ]
        if suspicious_prior_sigs:
            emitted.append(
                build_signal(
                    agent_id=self.AGENT_ID,
                    event=event,
                    signal_type="device_suspicious_reuse",
                    severity="high",
                    confidence=0.85,
                    recommended_action="escalate_review",
                    evidence=[
                        SignalEvidence(
                            key="prior_suspicious_signal_count",
                            value=len(suspicious_prior_sigs),
                            description=(
                                f"Device '{device_key}' is linked to "
                                f"{len(suspicious_prior_sigs)} prior high/critical signals."
                            ),
                        ),
                        SignalEvidence(
                            key="prior_signal_ids",
                            value=",".join(sig.signal_id for sig in suspicious_prior_sigs),
                            description="Prior suspicious signals sharing this device.",
                        ),
                    ],
                )
            )

        # Rule 5: Rapid device changes within configurable time window
        window_cutoff = event.event_timestamp - timedelta(
            minutes=self.config.rapid_device_window_minutes
        )
        recent_account_events = [
            item for item in prior_account_events if item.event_timestamp >= window_cutoff
        ] + [event]
        recent_device_changes = [
            item for item in recent_account_events if str(item.event_type) == "device_change"
        ]
        recent_distinct_devices = {
            d for d in (extract_device_identifier(item) for item in recent_account_events) if d
        }
        if (
            len(recent_device_changes) >= self.config.rapid_device_change_threshold
            or len(recent_distinct_devices) >= self.config.rapid_device_change_threshold + 1
        ):
            emitted.append(
                build_signal(
                    agent_id=self.AGENT_ID,
                    event=event,
                    signal_type="rapid_device_switching",
                    severity="high",
                    confidence=0.81,
                    recommended_action="step_up_mfa",
                    evidence=[
                        SignalEvidence(
                            key="distinct_devices_in_window",
                            value=len(recent_distinct_devices),
                            description=(
                                f"Observed {len(recent_distinct_devices)} distinct devices and "
                                f"{len(recent_device_changes)} device_change events within "
                                f"{self.config.rapid_device_window_minutes} minutes."
                            ),
                        )
                    ],
                )
            )

        # Rule 6: Device associated with previously verified confirmed patterns
        matching_patterns = [
            pat
            for pat in confirmed_patterns
            if device_key in pat.related_identifiers.device_ids
        ]
        if matching_patterns:
            top_pattern = max(matching_patterns, key=lambda item: item.confidence)
            emitted.append(
                build_signal(
                    agent_id=self.AGENT_ID,
                    event=event,
                    signal_type="device_confirmed_pattern_match",
                    severity="critical",
                    confidence=max(0.85, top_pattern.confidence),
                    recommended_action="temporary_lock",
                    evidence=[
                        SignalEvidence(
                            key="matched_pattern_ids",
                            value=",".join(pat.pattern_id for pat in matching_patterns),
                            description=(
                                f"Device '{device_key}' matches verified pattern "
                                f"'{top_pattern.pattern_id}' ({top_pattern.pattern_type})."
                            ),
                        )
                    ],
                )
            )

        return dedupe_signals_for_event(emitted, existing_signals)

    def analyze_batch(
        self,
        events: Sequence[EventContract],
        account_history: Sequence[EventContract] = (),
        global_history: Sequence[EventContract] = (),
        confirmed_patterns: Sequence[ConfirmedPatternMemoryRecord] = (),
        prior_suspicious_signals: Sequence[SignalContract] = (),
        existing_signals: Sequence[SignalContract] = (),
    ) -> list[SignalContract]:
        """Evaluate events chronologically with accumulating device context."""
        ordered = sorted(events, key=lambda item: (item.event_timestamp, item.event_id))
        rolling_global = list(global_history)
        rolling_account = list(account_history)
        accumulated_signals = list(existing_signals)
        accumulated_suspicious = list(prior_suspicious_signals)
        new_signals: list[SignalContract] = []

        for evt in ordered:
            generated = self.analyze(
                evt,
                account_history=rolling_account,
                global_history=rolling_global,
                confirmed_patterns=confirmed_patterns,
                prior_suspicious_signals=accumulated_suspicious,
                existing_signals=accumulated_signals,
            )
            new_signals.extend(generated)
            accumulated_signals.extend(generated)
            accumulated_suspicious.extend(
                [sig for sig in generated if str(sig.severity) in {"high", "critical"}]
            )
            rolling_global.append(evt)
            rolling_account.append(evt)

        return new_signals
