"""Deterministic Login Agent evaluating authentication telemetry against configurable rules."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta

from app.agents.common import build_signal, dedupe_signals_for_event
from app.schemas.contracts import (
    AgentId,
    EventContract,
    SignalContract,
    SignalEvidence,
)


@dataclass(frozen=True)
class LoginAgentConfig:
    failed_login_threshold: int = 3
    failed_window_minutes: int = 15
    geo_window_minutes: int = 120
    min_history_for_time_baseline: int = 4
    unusual_hour_margin_hours: int = 4


def _login_outcome(event: EventContract) -> str:
    raw = str(event.attributes.get("outcome", "")).strip().lower()
    if raw in {"fail", "failed", "failure", "denied", "invalid"}:
        return "failure"
    if raw in {"success", "succeeded", "passed", "ok"}:
        return "success"
    return "unknown"


def _reliable_location(event: EventContract) -> tuple[str, str] | None:
    if event.attributes.get("location_reliable") is False:
        return None
    country = event.attributes.get("geo_country")
    region = event.attributes.get("geo_region")
    city = event.attributes.get("geo_city")
    if isinstance(country, str) and country.strip():
        sub = str(region or city or "").strip()
        return (country.strip().upper(), sub.lower())
    return None


def _circular_hour_distance(hour_a: int, hour_b: int) -> int:
    diff = abs(hour_a - hour_b)
    return min(diff, 24 - diff)


class LoginAgent:
    """Deterministic authentication anomaly detector emitting contract-valid Signal objects."""

    AGENT_ID = AgentId.LOGIN_AGENT

    def __init__(self, config: LoginAgentConfig | None = None) -> None:
        self.config = config or LoginAgentConfig()

    def analyze(
        self,
        event: EventContract,
        history: Sequence[EventContract] = (),
        existing_signals: Sequence[SignalContract] = (),
    ) -> list[SignalContract]:
        """Evaluate a single canonical Event against historical login context."""
        if str(event.event_type) != "login_attempt":
            return []

        prior_logins = sorted(
            [
                item
                for item in history
                if item.account_id == event.account_id
                and item.event_id != event.event_id
                and str(item.event_type) == "login_attempt"
                and item.event_timestamp <= event.event_timestamp
            ],
            key=lambda item: (item.event_timestamp, item.event_id),
        )

        outcome = _login_outcome(event)
        emitted: list[SignalContract] = []

        # Rule 1 & Rule 2: Failed login bursts & success following failures
        failed_cutoff = event.event_timestamp - timedelta(
            minutes=self.config.failed_window_minutes
        )
        recent_failures = [
            item
            for item in prior_logins
            if item.event_timestamp >= failed_cutoff and _login_outcome(item) == "failure"
        ]

        if outcome == "failure":
            total_failures = len(recent_failures) + 1
            if total_failures >= self.config.failed_login_threshold:
                excess = total_failures - self.config.failed_login_threshold
                severity = (
                    "high"
                    if total_failures >= self.config.failed_login_threshold + 1
                    else "medium"
                )
                action = (
                    "temporary_lock"
                    if total_failures >= self.config.failed_login_threshold + 2
                    else "step_up_mfa"
                )
                confidence = min(0.95, 0.72 + 0.07 * excess)
                related_evt_ids = ",".join(
                    [*(item.event_id for item in recent_failures), event.event_id]
                )
                emitted.append(
                    build_signal(
                        agent_id=self.AGENT_ID,
                        event=event,
                        signal_type="multiple_failed_login_attempts",
                        severity=severity,
                        confidence=confidence,
                        recommended_action=action,
                        evidence=[
                            SignalEvidence(
                                key="failed_attempts_in_window",
                                value=total_failures,
                                description=(
                                    f"Observed {total_failures} failed login attempts within "
                                    f"{self.config.failed_window_minutes} minutes "
                                    f"(threshold={self.config.failed_login_threshold})."
                                ),
                            ),
                            SignalEvidence(
                                key="source_event_ids",
                                value=related_evt_ids,
                                description="Event IDs contributing to failed-login sequence.",
                            ),
                        ],
                    )
                )

        if outcome == "success" and len(recent_failures) >= self.config.failed_login_threshold:
            excess = len(recent_failures) - self.config.failed_login_threshold
            confidence = min(0.96, 0.80 + 0.05 * excess)
            emitted.append(
                build_signal(
                    agent_id=self.AGENT_ID,
                    event=event,
                    signal_type="login_success_after_failures",
                    severity="high",
                    confidence=confidence,
                    recommended_action="step_up_mfa",
                    evidence=[
                        SignalEvidence(
                            key="preceding_failed_attempts",
                            value=len(recent_failures),
                            description=(
                                f"Successful login occurred immediately after "
                                f"{len(recent_failures)} failed attempts within "
                                f"{self.config.failed_window_minutes} minutes."
                            ),
                        ),
                        SignalEvidence(
                            key="preceding_event_ids",
                            value=",".join(item.event_id for item in recent_failures),
                            description="Prior failed login event IDs for this account.",
                        ),
                    ],
                )
            )

        # Rule 3: Unfamiliar IP (low-severity informational signal only when baseline exists)
        known_ips = {item.ip_address for item in prior_logins if item.ip_address}
        if event.ip_address and known_ips and event.ip_address not in known_ips:
            emitted.append(
                build_signal(
                    agent_id=self.AGENT_ID,
                    event=event,
                    signal_type="login_unfamiliar_ip",
                    severity="low",
                    confidence=0.45,
                    recommended_action="monitor",
                    evidence=[
                        SignalEvidence(
                            key="ip_novelty",
                            value=True,
                            description=(
                                f"IP {event.ip_address} is not in account baseline "
                                f"({len(known_ips)} known IPs); new IP alone is low risk."
                            ),
                        )
                    ],
                )
            )

        # Rule 4: Unfamiliar device on login (when baseline devices exist)
        known_devices = {item.device_id for item in prior_logins if item.device_id}
        if event.device_id and known_devices and event.device_id not in known_devices:
            emitted.append(
                build_signal(
                    agent_id=self.AGENT_ID,
                    event=event,
                    signal_type="login_unfamiliar_device",
                    severity="low",
                    confidence=0.48,
                    recommended_action="monitor",
                    evidence=[
                        SignalEvidence(
                            key="device_novelty",
                            value=True,
                            description=(
                                f"Device {event.device_id} not seen in prior login baseline "
                                f"({len(known_devices)} known devices)."
                            ),
                        )
                    ],
                )
            )

        # Rule 5: Geographically inconsistent login (only with explicit reliable location metadata)
        current_loc = _reliable_location(event)
        if current_loc is not None:
            geo_cutoff = event.event_timestamp - timedelta(
                minutes=self.config.geo_window_minutes
            )
            for prior in reversed(prior_logins):
                if prior.event_timestamp < geo_cutoff:
                    continue
                prior_loc = _reliable_location(prior)
                if prior_loc is None:
                    continue
                if prior_loc[0] != current_loc[0]:
                    elapsed_min = round(
                        (event.event_timestamp - prior.event_timestamp).total_seconds() / 60.0,
                        1,
                    )
                    emitted.append(
                        build_signal(
                            agent_id=self.AGENT_ID,
                            event=event,
                            signal_type="login_geo_inconsistency",
                            severity="high",
                            confidence=0.86,
                            recommended_action="step_up_mfa",
                            evidence=[
                                SignalEvidence(
                                    key="country_transition",
                                    value=f"{prior_loc[0]}->{current_loc[0]}",
                                    description=(
                                        f"Reliable location shifted from {prior_loc[0]} to "
                                        f"{current_loc[0]} in {elapsed_min} minutes."
                                    ),
                                ),
                                SignalEvidence(
                                    key="prior_event_id",
                                    value=prior.event_id,
                                    description="Preceding login event carrying reliable location.",
                                ),
                            ],
                        )
                    )
                    break

        # Rule 6: Unusual login time vs established historical hours
        successful_hours = [
            item.event_timestamp.hour
            for item in prior_logins
            if _login_outcome(item) == "success"
        ]
        if len(successful_hours) >= self.config.min_history_for_time_baseline:
            current_hour = event.event_timestamp.hour
            min_dist = min(
                _circular_hour_distance(current_hour, hist_hr)
                for hist_hr in successful_hours
            )
            if min_dist >= self.config.unusual_hour_margin_hours:
                emitted.append(
                    build_signal(
                        agent_id=self.AGENT_ID,
                        event=event,
                        signal_type="login_unusual_hour",
                        severity="low",
                        confidence=0.42,
                        recommended_action="monitor",
                        evidence=[
                            SignalEvidence(
                                key="utc_hour_deviation",
                                value=min_dist,
                                description=(
                                    f"Login at {current_hour:02d}:00 UTC deviates by "
                                    f"{min_dist}h from established login hours."
                                ),
                            )
                        ],
                    )
                )

        return dedupe_signals_for_event(emitted, existing_signals)

    def analyze_batch(
        self,
        events: Sequence[EventContract],
        history: Sequence[EventContract] = (),
        existing_signals: Sequence[SignalContract] = (),
    ) -> list[SignalContract]:
        """Process events chronologically, accumulating prior context deterministically."""
        ordered = sorted(events, key=lambda item: (item.event_timestamp, item.event_id))
        rolling_history = list(history)
        accumulated_signals = list(existing_signals)
        new_signals: list[SignalContract] = []

        for evt in ordered:
            generated = self.analyze(
                evt,
                history=rolling_history,
                existing_signals=accumulated_signals,
            )
            new_signals.extend(generated)
            accumulated_signals.extend(generated)
            rolling_history.append(evt)

        return new_signals
