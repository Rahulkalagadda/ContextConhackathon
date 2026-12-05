"""Deterministic, explainable signal correlation engine."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta

from app.agents.common import deterministic_id
from app.schemas.contracts import SignalContract
from app.schemas.intelligence import (
    ConfirmedPatternMemoryRecord,
    CorrelationCandidate,
    CorrelationDimension,
    CorrelationResult,
    RawSignalMemoryRecord,
)


@dataclass(frozen=True)
class CorrelationConfig:
    window_minutes: int = 60


def _signal_entities_by_type(
    signal: SignalContract,
) -> tuple[set[str], set[str], set[tuple[str, str]]]:
    devices: set[str] = set()
    ips: set[str] = set()
    other_entities: set[tuple[str, str]] = set()
    for ent in signal.related_entities:
        ent_id = ent.entity_id.strip() if ent.entity_id else ""
        if not ent_id:
            continue
        ent_type = str(ent.entity_type)
        if ent_type == "device":
            devices.add(ent_id)
        elif ent_type == "ip_address":
            ips.add(ent_id)
        elif ent_type != "account":
            other_entities.add((ent_type, ent_id))
    return devices, ips, other_entities


class CorrelationEngine:
    """Correlates signals across account, device, IP, shared entities, and confirmed patterns."""

    def __init__(self, config: CorrelationConfig | None = None) -> None:
        self.config = config or CorrelationConfig()

    def correlate(
        self,
        signals: Sequence[SignalContract],
        confirmed_patterns: Sequence[ConfirmedPatternMemoryRecord] = (),
        raw_signals: Sequence[RawSignalMemoryRecord] = (),
        window_minutes_override: int | None = None,
    ) -> CorrelationResult:
        """Group related signals within a configurable time window idempotently."""
        window_minutes = window_minutes_override or self.config.window_minutes
        max_delta = timedelta(minutes=window_minutes)

        # Deduplicate and sort deterministically so repeated/reordered calls are idempotent.
        unique_map = {sig.signal_id: sig for sig in signals}
        ordered = sorted(
            unique_map.values(),
            key=lambda item: (item.observed_at, item.signal_id),
        )

        if not ordered:
            return CorrelationResult(
                candidates=[],
                uncorrelated_signal_ids=[],
                total_signals_evaluated=0,
                window_minutes=window_minutes,
            )

        extracted = [_signal_entities_by_type(sig) for sig in ordered]
        adjacency: dict[int, set[int]] = defaultdict(set)
        edge_dimensions: dict[tuple[int, int], set[CorrelationDimension]] = defaultdict(set)
        edge_reasons: dict[tuple[int, int], list[str]] = defaultdict(list)

        for i in range(len(ordered)):
            sig_i = ordered[i]
            dev_i, ip_i, other_i = extracted[i]
            for j in range(i + 1, len(ordered)):
                sig_j = ordered[j]
                if sig_j.observed_at - sig_i.observed_at > max_delta:
                    # Ordered by observed_at, so subsequent j are also outside window.
                    break

                dev_j, ip_j, other_j = extracted[j]
                dims: set[CorrelationDimension] = set()
                reasons: list[str] = []

                if sig_i.account_id and sig_i.account_id == sig_j.account_id:
                    dims.add("same_account")
                    reasons.append(f"Shared account_id '{sig_i.account_id}'")

                shared_devices = sorted(dev_i & dev_j)
                if shared_devices:
                    dims.add("same_device")
                    reasons.append(f"Shared device_id(s): {', '.join(shared_devices)}")

                shared_ips = sorted(ip_i & ip_j)
                if shared_ips:
                    dims.add("same_ip")
                    reasons.append(f"Shared ip_address(es): {', '.join(shared_ips)}")

                shared_other = sorted(other_i & other_j)
                if shared_other:
                    dims.add("shared_related_entity")
                    formatted = ", ".join(f"{t}:{eid}" for t, eid in shared_other)
                    reasons.append(f"Shared entity reference(s): {formatted}")

                if dims:
                    adjacency[i].add(j)
                    adjacency[j].add(i)
                    edge_dimensions[(i, j)] = dims
                    edge_reasons[(i, j)] = reasons

        # Connected components via BFS
        visited: set[int] = set()
        components: list[list[int]] = []
        for idx in range(len(ordered)):
            if idx in visited:
                continue
            queue = [idx]
            visited.add(idx)
            comp: list[int] = []
            while queue:
                curr = queue.pop(0)
                comp.append(curr)
                for nxt in sorted(adjacency[curr]):
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
            components.append(sorted(comp))

        candidates: list[CorrelationCandidate] = []
        uncorrelated_ids: list[str] = []

        for comp in components:
            comp_signals = [ordered[idx] for idx in comp]
            comp_accounts = sorted({sig.account_id for sig in comp_signals if sig.account_id})
            comp_devices = sorted({d for idx in comp for d in extracted[idx][0]})
            comp_ips = sorted({ip for idx in comp for ip in extracted[idx][1]})

            matched_patterns = [
                pat
                for pat in confirmed_patterns
                if (set(comp_accounts) & set(pat.related_identifiers.account_ids))
                or (set(comp_devices) & set(pat.related_identifiers.device_ids))
                or (set(comp_ips) & set(pat.related_identifiers.ip_addresses))
            ]

            # Isolated single signal without confirmed-pattern match remains uncorrelated.
            if len(comp) == 1 and not matched_patterns:
                uncorrelated_ids.append(comp_signals[0].signal_id)
                continue

            dims_collected: set[CorrelationDimension] = set()
            reasons_collected: list[str] = []
            for a_pos in range(len(comp)):
                for b_pos in range(a_pos + 1, len(comp)):
                    pair = (comp[a_pos], comp[b_pos])
                    if pair in edge_dimensions:
                        dims_collected.update(edge_dimensions[pair])
                        for reason in edge_reasons[pair]:
                            if reason not in reasons_collected:
                                reasons_collected.append(reason)

            if matched_patterns:
                dims_collected.add("confirmed_pattern_match")
                pat_ids = ", ".join(sorted(pat.pattern_id for pat in matched_patterns))
                reasons_collected.append(f"Matched verified pattern(s): {pat_ids}")

            # Enrich explanation if prior provisional raw memory overlaps identifiers.
            related_raw_count = sum(
                1
                for raw in raw_signals
                if raw.signal_id not in {sig.signal_id for sig in comp_signals}
                and raw.account_id in comp_accounts
            )
            if related_raw_count > 0:
                reasons_collected.append(
                    f"Found {related_raw_count} prior provisional raw signal(s) on account"
                )

            sig_ids = sorted(sig.signal_id for sig in comp_signals)
            evt_ids = list(dict.fromkeys(sig.event_id for sig in comp_signals))
            agent_ids = sorted({str(sig.agent_id) for sig in comp_signals})

            mean_conf = sum(sig.confidence for sig in comp_signals) / len(comp_signals)
            dim_bonus = min(0.20, 0.06 * len(dims_collected))
            corr_conf = round(min(0.98, max(0.20, mean_conf * 0.82 + dim_bonus)), 4)

            candidates.append(
                CorrelationCandidate(
                    correlation_id=deterministic_id("corr", *sig_ids),
                    account_id=comp_accounts[0] if len(comp_accounts) == 1 else None,
                    device_ids=comp_devices,
                    ip_addresses=comp_ips,
                    source_signal_ids=sig_ids,
                    source_event_ids=evt_ids,
                    agent_ids=agent_ids,
                    correlation_dimensions=sorted(dims_collected),
                    correlation_reasons=reasons_collected,
                    matched_pattern_ids=sorted(pat.pattern_id for pat in matched_patterns),
                    correlation_confidence=corr_conf,
                    window_minutes=window_minutes,
                    window_start=comp_signals[0].observed_at,
                    window_end=comp_signals[-1].observed_at,
                    verification_status="unverified",
                )
            )

        return CorrelationResult(
            candidates=candidates,
            uncorrelated_signal_ids=uncorrelated_ids,
            total_signals_evaluated=len(ordered),
            window_minutes=window_minutes,
        )
