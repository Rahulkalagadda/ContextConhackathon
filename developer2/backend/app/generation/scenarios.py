"""Deterministic scenario builders for Phase 4 synthetic dataset generation.

Produces EventContract sequences alongside independent GroundTruthScenarioRecord
objects without importing or calling any detection agent.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.generation.config import ScenarioType
from app.generation.event_factory import (
    advance_time,
    build_event,
    make_attacker_infra,
    stable_id,
)
from app.generation.ground_truth import GroundTruthScenarioRecord
from app.schemas.contracts import Channel, EventContract, EventType


@dataclass(frozen=True)
class GeneratedScenarioBundle:
    """Pair of contract-compliant events and independent ground-truth records."""

    events: list[EventContract]
    ground_truth_records: list[GroundTruthScenarioRecord]
    summary_description: str


def build_legitimate_baseline(
    *,
    seed: int,
    scenario_index: int,
    account_profile: dict[str, Any],
    start_time: datetime,
    variant_index: int,
) -> GeneratedScenarioBundle:
    """Build one of 6 legitimate account activity variants (`is_attack: false`)."""
    rng = random.Random(f"{seed}:legit:{scenario_index}")
    scenario_id = f"scn_legit_{scenario_index:04d}"
    acct = account_profile["account_id"]
    dev = account_profile["known_device_id"]
    ip = account_profile["home_ip"]
    ch = account_profile["preferred_channel"]
    ben = account_profile["known_beneficiaries"][0]
    avg_amt = float(account_profile["baseline_avg_amount"])
    balance = float(account_profile["account_balance"])

    events: list[EventContract] = []
    variant = variant_index % 6

    if variant == 0:
        # Normal login + known-beneficiary transaction
        events.append(
            build_event(
                seed=seed,
                scenario_id=scenario_id,
                account_id=acct,
                position=0,
                event_type=EventType.LOGIN_ATTEMPT,
                event_timestamp=start_time,
                channel=ch,
                device_id=dev,
                ip_address=ip,
                attributes={"success": True, "auth_method": "password_mfa", "country": "US"},
            )
        )
        events.append(
            build_event(
                seed=seed,
                scenario_id=scenario_id,
                account_id=acct,
                position=1,
                event_type=EventType.TRANSACTION_INITIATED,
                event_timestamp=advance_time(start_time, minutes=6),
                channel=ch,
                device_id=dev,
                ip_address=ip,
                attributes={
                    "amount": round(avg_amt * rng.uniform(0.7, 1.25), 2),
                    "currency": "USD",
                    "beneficiary_id": ben,
                    "transaction_id": stable_id("tx", seed, scenario_id, acct, 1),
                    "transaction_status": "completed",
                    "account_balance": balance,
                },
            )
        )
        desc = "Normal login followed by regular known-beneficiary transaction."
    elif variant == 1:
        # Regular repeated small transactions spaced outside velocity burst
        for idx in range(3):
            events.append(
                build_event(
                    seed=seed,
                    scenario_id=scenario_id,
                    account_id=acct,
                    position=idx,
                    event_type=EventType.TRANSACTION_INITIATED,
                    event_timestamp=advance_time(start_time, minutes=idx * 45),
                    channel=ch,
                    device_id=dev,
                    ip_address=ip,
                    attributes={
                        "amount": round(rng.uniform(12.0, 55.0), 2),
                        "currency": "USD",
                        "beneficiary_id": account_profile["known_beneficiaries"][idx % 2],
                        "transaction_id": stable_id("tx", seed, scenario_id, acct, idx),
                        "transaction_status": "completed",
                        "account_balance": balance,
                    },
                )
            )
        desc = "Regular spaced small transactions to known beneficiaries."
    elif variant == 2:
        # Known beneficiary recurring payment
        events.append(
            build_event(
                seed=seed,
                scenario_id=scenario_id,
                account_id=acct,
                position=0,
                event_type=EventType.TRANSACTION_INITIATED,
                event_timestamp=start_time,
                channel=ch,
                device_id=dev,
                ip_address=ip,
                attributes={
                    "amount": round(avg_amt, 2),
                    "currency": "USD",
                    "beneficiary_id": account_profile["known_beneficiaries"][1],
                    "transaction_id": stable_id("tx", seed, scenario_id, acct, 0),
                    "transaction_status": "completed",
                    "account_balance": balance,
                },
            )
        )
        desc = "Known-beneficiary bill payment within historical baseline."
    elif variant == 3:
        # Normal support ticket inquiry
        events.append(
            build_event(
                seed=seed,
                scenario_id=scenario_id,
                account_id=acct,
                position=0,
                event_type=EventType.SUPPORT_TICKET,
                event_timestamp=start_time,
                channel=Channel.SUPPORT_PORTAL,
                device_id=dev,
                ip_address=ip,
                attributes={
                    "support_ticket_id": stable_id("tkt", seed, scenario_id, acct, 0),
                    "support_channel": "support_portal",
                    "request_type": "statement_inquiry",
                    "identity_verification_failed": False,
                    "bypass_mfa_requested": False,
                    "urgent_access_request": False,
                },
            )
        )
        desc = "Normal customer support statement inquiry from known device."
    elif variant == 4:
        # Successful MFA challenge + login
        events.append(
            build_event(
                seed=seed,
                scenario_id=scenario_id,
                account_id=acct,
                position=0,
                event_type=EventType.MFA_CHALLENGE,
                event_timestamp=start_time,
                channel=ch,
                device_id=dev,
                ip_address=ip,
                attributes={"mfa_challenge_result": "approved", "reported_mfa_fatigue": False},
            )
        )
        events.append(
            build_event(
                seed=seed,
                scenario_id=scenario_id,
                account_id=acct,
                position=1,
                event_type=EventType.LOGIN_ATTEMPT,
                event_timestamp=advance_time(start_time, minutes=1),
                channel=ch,
                device_id=dev,
                ip_address=ip,
                attributes={"success": True, "auth_method": "mfa", "country": "US"},
            )
        )
        desc = "Successful single MFA challenge followed by normal login."
    else:
        # Legitimate password reset from known device + normal transaction much later
        events.append(
            build_event(
                seed=seed,
                scenario_id=scenario_id,
                account_id=acct,
                position=0,
                event_type=EventType.PASSWORD_RESET,
                event_timestamp=start_time,
                channel=ch,
                device_id=dev,
                ip_address=ip,
                attributes={"recovery_method": "self_service_known_device", "success": True},
            )
        )
        events.append(
            build_event(
                seed=seed,
                scenario_id=scenario_id,
                account_id=acct,
                position=1,
                event_type=EventType.LOGIN_ATTEMPT,
                event_timestamp=advance_time(start_time, minutes=15),
                channel=ch,
                device_id=dev,
                ip_address=ip,
                attributes={"success": True, "auth_method": "password_mfa", "country": "US"},
            )
        )
        events.append(
            build_event(
                seed=seed,
                scenario_id=scenario_id,
                account_id=acct,
                position=2,
                event_type=EventType.TRANSACTION_INITIATED,
                event_timestamp=advance_time(start_time, minutes=150),
                channel=ch,
                device_id=dev,
                ip_address=ip,
                attributes={
                    "amount": round(avg_amt * 0.85, 2),
                    "currency": "USD",
                    "beneficiary_id": ben,
                    "transaction_id": stable_id("tx", seed, scenario_id, acct, 2),
                    "transaction_status": "completed",
                    "account_balance": balance,
                },
            )
        )
        desc = "Legitimate self-service password reset followed by delayed normal activity."

    gt = GroundTruthScenarioRecord(
        scenario_id=scenario_id,
        scenario_type=str(ScenarioType.LEGITIMATE_BASELINE),
        account_id=acct,
        is_attack=False,
        attack_family=None,
        event_ids=[e.event_id for e in events],
        malicious_event_ids=[],
        attack_start_timestamp=None,
        attack_end_timestamp=None,
        expected_outcome="benign_allow",
    )
    return GeneratedScenarioBundle(
        events=events,
        ground_truth_records=[gt],
        summary_description=desc,
    )


def build_benign_cross_account_control(
    *,
    seed: int,
    scenario_index: int,
    profile_a: dict[str, Any],
    profile_b: dict[str, Any],
    start_time: datetime,
) -> GeneratedScenarioBundle:
    """Control scenario: two legitimate accounts sharing harmless corporate NAT IP/ASN."""
    shared_corp_ip = "198.51.100.250"
    shared_asn = "AS64496"
    scn_a = f"scn_ctrl_{scenario_index:04d}_a"
    scn_b = f"scn_ctrl_{scenario_index:04d}_b"

    events_a = [
        build_event(
            seed=seed,
            scenario_id=scn_a,
            account_id=profile_a["account_id"],
            position=0,
            event_type=EventType.LOGIN_ATTEMPT,
            event_timestamp=start_time,
            channel=Channel.WEB,
            device_id=profile_a["known_device_id"],
            ip_address=shared_corp_ip,
            attributes={"success": True, "asn": shared_asn, "corp_vpn": True, "country": "US"},
        ),
        build_event(
            seed=seed,
            scenario_id=scn_a,
            account_id=profile_a["account_id"],
            position=1,
            event_type=EventType.TRANSACTION_INITIATED,
            event_timestamp=advance_time(start_time, minutes=12),
            channel=Channel.WEB,
            device_id=profile_a["known_device_id"],
            ip_address=shared_corp_ip,
            attributes={
                "amount": round(float(profile_a["baseline_avg_amount"]), 2),
                "currency": "USD",
                "beneficiary_id": profile_a["known_beneficiaries"][0],
                "asn": shared_asn,
                "transaction_status": "completed",
            },
        ),
    ]
    events_b = [
        build_event(
            seed=seed,
            scenario_id=scn_b,
            account_id=profile_b["account_id"],
            position=0,
            event_type=EventType.LOGIN_ATTEMPT,
            event_timestamp=advance_time(start_time, minutes=20),
            channel=Channel.WEB,
            device_id=profile_b["known_device_id"],
            ip_address=shared_corp_ip,
            attributes={"success": True, "asn": shared_asn, "corp_vpn": True, "country": "US"},
        ),
        build_event(
            seed=seed,
            scenario_id=scn_b,
            account_id=profile_b["account_id"],
            position=1,
            event_type=EventType.TRANSACTION_INITIATED,
            event_timestamp=advance_time(start_time, minutes=35),
            channel=Channel.WEB,
            device_id=profile_b["known_device_id"],
            ip_address=shared_corp_ip,
            attributes={
                "amount": round(float(profile_b["baseline_avg_amount"]) * 0.9, 2),
                "currency": "USD",
                "beneficiary_id": profile_b["known_beneficiaries"][0],
                "asn": shared_asn,
                "transaction_status": "completed",
            },
        ),
    ]

    gt_a = GroundTruthScenarioRecord(
        scenario_id=scn_a,
        scenario_type=str(ScenarioType.BENIGN_CROSS_ACCOUNT_CONTROL),
        account_id=profile_a["account_id"],
        is_attack=False,
        attack_family=None,
        event_ids=[e.event_id for e in events_a],
        malicious_event_ids=[],
        expected_outcome="benign_allow",
        campaign_id=None,
        campaign_role="benign_control",
    )
    gt_b = GroundTruthScenarioRecord(
        scenario_id=scn_b,
        scenario_type=str(ScenarioType.BENIGN_CROSS_ACCOUNT_CONTROL),
        account_id=profile_b["account_id"],
        is_attack=False,
        attack_family=None,
        event_ids=[e.event_id for e in events_b],
        malicious_event_ids=[],
        expected_outcome="benign_allow",
        campaign_id=None,
        campaign_role="benign_control",
    )
    return GeneratedScenarioBundle(
        events=[*events_a, *events_b],
        ground_truth_records=[gt_a, gt_b],
        summary_description=(
            "Benign cross-account control sharing harmless corporate NAT IP and ASN."
        ),
    )


def build_credential_probing_ato(
    *,
    seed: int,
    scenario_index: int,
    account_profile: dict[str, Any],
    start_time: datetime,
) -> GeneratedScenarioBundle:
    """Scenario 1: Failed logins -> new device -> password reset -> MFA -> new ben -> high tx."""
    scenario_id = f"scn_cred_{scenario_index:04d}"
    acct = account_profile["account_id"]
    atk_ip = f"203.0.113.{(scenario_index % 200) + 10}"
    atk_dev = f"dev_atk_cred_{scenario_index:04d}"
    new_ben = f"ben_ext_cred_{scenario_index:04d}"

    # Precursor legitimate activity (not malicious)
    precursor = build_event(
        seed=seed,
        scenario_id=scenario_id,
        account_id=acct,
        position=0,
        event_type=EventType.LOGIN_ATTEMPT,
        event_timestamp=start_time,
        channel=account_profile["preferred_channel"],
        device_id=account_profile["known_device_id"],
        ip_address=account_profile["home_ip"],
        attributes={"success": True, "auth_method": "password_mfa", "country": "US"},
        tag="precursor",
    )

    malicious: list[EventContract] = []
    # 3 failed logins
    for i in range(3):
        malicious.append(
            build_event(
                seed=seed,
                scenario_id=scenario_id,
                account_id=acct,
                position=1 + i,
                event_type=EventType.LOGIN_ATTEMPT,
                event_timestamp=advance_time(start_time, minutes=60 + i * 2),
                channel=Channel.WEB,
                device_id=atk_dev,
                ip_address=atk_ip,
                attributes={
                    "success": False,
                    "failure_reason": "invalid_password",
                    "country": "NL",
                },
            )
        )
    # Device change + successful login
    malicious.append(
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=4,
            event_type=EventType.DEVICE_CHANGE,
            event_timestamp=advance_time(start_time, minutes=67),
            channel=Channel.WEB,
            device_id=atk_dev,
            ip_address=atk_ip,
            attributes={"action": "new_device_registered", "device_fingerprint": "fp_headless_01"},
        )
    )
    malicious.append(
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=5,
            event_type=EventType.LOGIN_ATTEMPT,
            event_timestamp=advance_time(start_time, minutes=68),
            channel=Channel.WEB,
            device_id=atk_dev,
            ip_address=atk_ip,
            attributes={"success": True, "auth_method": "password", "country": "NL"},
        )
    )
    # Password reset + MFA recovery
    malicious.append(
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=6,
            event_type=EventType.PASSWORD_RESET,
            event_timestamp=advance_time(start_time, minutes=72),
            channel=Channel.WEB,
            device_id=atk_dev,
            ip_address=atk_ip,
            attributes={"recovery_method": "email_link", "request_type": "password_reset"},
        )
    )
    malicious.append(
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=7,
            event_type=EventType.MFA_CHALLENGE,
            event_timestamp=advance_time(start_time, minutes=74),
            channel=Channel.WEB,
            device_id=atk_dev,
            ip_address=atk_ip,
            attributes={
                "mfa_challenge_result": "bypassed_via_recovery",
                "recovery_code_requested": True,
            },
        )
    )
    # High-value transaction to new beneficiary
    malicious.append(
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=8,
            event_type=EventType.TRANSACTION_INITIATED,
            event_timestamp=advance_time(start_time, minutes=80),
            channel=Channel.WEB,
            device_id=atk_dev,
            ip_address=atk_ip,
            attributes={
                "amount": 4850.0,
                "currency": "USD",
                "beneficiary_id": new_ben,
                "is_new_beneficiary": True,
                "transaction_id": stable_id("tx", seed, scenario_id, acct, 8),
                "transaction_status": "initiated",
                "account_balance": float(account_profile["account_balance"]),
            },
        )
    )

    all_events = [precursor, *malicious]
    gt = GroundTruthScenarioRecord(
        scenario_id=scenario_id,
        scenario_type=str(ScenarioType.CREDENTIAL_PROBING_ATO),
        account_id=acct,
        is_attack=True,
        attack_family="credential_probing_ato",
        event_ids=[e.event_id for e in all_events],
        malicious_event_ids=[e.event_id for e in malicious],
        attack_start_timestamp=malicious[0].event_timestamp,
        attack_end_timestamp=malicious[-1].event_timestamp,
        expected_outcome="fraudulent_transfer_attempted",
    )
    return GeneratedScenarioBundle(
        events=all_events,
        ground_truth_records=[gt],
        summary_description=(
            "Credential probing followed by new device takeover and high-value payout."
        ),
    )


def build_support_social_engineering(
    *,
    seed: int,
    scenario_index: int,
    account_profile: dict[str, Any],
    start_time: datetime,
) -> GeneratedScenarioBundle:
    """Scenario 2: Social engineering support ticket -> failed verif -> reset -> payout."""
    scenario_id = f"scn_soc_{scenario_index:04d}"
    acct = account_profile["account_id"]
    atk_ip = f"203.0.113.{(scenario_index % 180) + 30}"
    atk_dev = f"dev_atk_soc_{scenario_index:04d}"
    new_ben = f"ben_ext_soc_{scenario_index:04d}"
    tkt_id = stable_id("tkt", seed, scenario_id, acct, 1)

    precursor = build_event(
        seed=seed,
        scenario_id=scenario_id,
        account_id=acct,
        position=0,
        event_type=EventType.LOGIN_ATTEMPT,
        event_timestamp=start_time,
        channel=account_profile["preferred_channel"],
        device_id=account_profile["known_device_id"],
        ip_address=account_profile["home_ip"],
        attributes={"success": True, "country": "US"},
        tag="precursor",
    )

    malicious = [
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=1,
            event_type=EventType.SUPPORT_TICKET,
            event_timestamp=advance_time(start_time, minutes=40),
            channel=Channel.SUPPORT_PORTAL,
            device_id=atk_dev,
            ip_address=atk_ip,
            attributes={
                "support_ticket_id": tkt_id,
                "support_channel": "phone_ivrs",
                "request_type": "account_recovery",
                "urgent_access_request": True,
                "bypass_mfa_requested": True,
                "identity_verification_failed": False,
            },
        ),
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=2,
            event_type=EventType.SUPPORT_TICKET,
            event_timestamp=advance_time(start_time, minutes=46),
            channel=Channel.SUPPORT_PORTAL,
            device_id=atk_dev,
            ip_address=atk_ip,
            attributes={
                "support_ticket_id": tkt_id,
                "support_channel": "phone_ivrs",
                "request_type": "sim_swap_recovery",
                "identity_verification_failed": True,
                "recovery_code_requested": True,
            },
        ),
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=3,
            event_type=EventType.PASSWORD_RESET,
            event_timestamp=advance_time(start_time, minutes=52),
            channel=Channel.SUPPORT_PORTAL,
            device_id=atk_dev,
            ip_address=atk_ip,
            attributes={"recovery_method": "agent_assisted", "request_type": "password_reset"},
        ),
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=4,
            event_type=EventType.TRANSACTION_INITIATED,
            event_timestamp=advance_time(start_time, minutes=60),
            channel=Channel.WEB,
            device_id=atk_dev,
            ip_address=atk_ip,
            attributes={
                "amount": 5400.0,
                "currency": "USD",
                "beneficiary_id": new_ben,
                "is_new_beneficiary": True,
                "transaction_id": stable_id("tx", seed, scenario_id, acct, 4),
                "transaction_status": "initiated",
                "account_balance": float(account_profile["account_balance"]),
            },
        ),
    ]

    all_events = [precursor, *malicious]
    gt = GroundTruthScenarioRecord(
        scenario_id=scenario_id,
        scenario_type=str(ScenarioType.SUPPORT_SOCIAL_ENGINEERING),
        account_id=acct,
        is_attack=True,
        attack_family="support_social_engineering",
        event_ids=[e.event_id for e in all_events],
        malicious_event_ids=[e.event_id for e in malicious],
        attack_start_timestamp=malicious[0].event_timestamp,
        attack_end_timestamp=malicious[-1].event_timestamp,
        expected_outcome="fraudulent_transfer_attempted",
    )
    return GeneratedScenarioBundle(
        events=all_events,
        ground_truth_records=[gt],
        summary_description="Support-assisted social engineering leading to reset and payout.",
    )


def build_mfa_fatigue_ato(
    *,
    seed: int,
    scenario_index: int,
    account_profile: dict[str, Any],
    start_time: datetime,
) -> GeneratedScenarioBundle:
    """Scenario 3: Rapid repeated MFA challenges + fatigue -> suspicious access -> new ben tx."""
    scenario_id = f"scn_mfa_{scenario_index:04d}"
    acct = account_profile["account_id"]
    atk_ip = f"192.0.2.{(scenario_index % 200) + 10}"
    atk_dev = f"dev_atk_mfa_{scenario_index:04d}"
    new_ben = f"ben_ext_mfa_{scenario_index:04d}"

    precursor = build_event(
        seed=seed,
        scenario_id=scenario_id,
        account_id=acct,
        position=0,
        event_type=EventType.LOGIN_ATTEMPT,
        event_timestamp=start_time,
        channel=account_profile["preferred_channel"],
        device_id=account_profile["known_device_id"],
        ip_address=account_profile["home_ip"],
        attributes={"success": True, "country": "US"},
        tag="precursor",
    )

    malicious: list[EventContract] = []
    for idx in range(5):
        malicious.append(
            build_event(
                seed=seed,
                scenario_id=scenario_id,
                account_id=acct,
                position=1 + idx,
                event_type=EventType.MFA_CHALLENGE,
                event_timestamp=advance_time(start_time, minutes=30 + idx),
                channel=Channel.MOBILE_IOS,
                device_id=atk_dev,
                ip_address=atk_ip,
                attributes={
                    "mfa_challenge_result": "approved" if idx == 4 else "denied",
                    "reported_mfa_fatigue": idx == 4,
                },
            )
        )
    malicious.append(
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=6,
            event_type=EventType.LOGIN_ATTEMPT,
            event_timestamp=advance_time(start_time, minutes=36),
            channel=Channel.WEB,
            device_id=atk_dev,
            ip_address=atk_ip,
            attributes={"success": True, "auth_method": "mfa_push", "country": "DE"},
        )
    )
    malicious.append(
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=7,
            event_type=EventType.TRANSACTION_INITIATED,
            event_timestamp=advance_time(start_time, minutes=40),
            channel=Channel.WEB,
            device_id=atk_dev,
            ip_address=atk_ip,
            attributes={
                "amount": 2950.0,
                "currency": "USD",
                "beneficiary_id": new_ben,
                "is_new_beneficiary": True,
                "transaction_id": stable_id("tx", seed, scenario_id, acct, 7),
                "transaction_status": "initiated",
                "account_balance": float(account_profile["account_balance"]),
            },
        )
    )

    all_events = [precursor, *malicious]
    gt = GroundTruthScenarioRecord(
        scenario_id=scenario_id,
        scenario_type=str(ScenarioType.MFA_FATIGUE_ATO),
        account_id=acct,
        is_attack=True,
        attack_family="mfa_fatigue_ato",
        event_ids=[e.event_id for e in all_events],
        malicious_event_ids=[e.event_id for e in malicious],
        attack_start_timestamp=malicious[0].event_timestamp,
        attack_end_timestamp=malicious[-1].event_timestamp,
        expected_outcome="account_takeover_prevented",
    )
    return GeneratedScenarioBundle(
        events=all_events,
        ground_truth_records=[gt],
        summary_description=(
            "MFA push-bombing fatigue followed by unauthorized access and transfer."
        ),
    )


def build_transaction_velocity_attack(
    *,
    seed: int,
    scenario_index: int,
    account_profile: dict[str, Any],
    start_time: datetime,
) -> GeneratedScenarioBundle:
    """Scenario 4: New device login -> small test txs -> rapid velocity -> new ben -> large tx."""
    scenario_id = f"scn_vel_{scenario_index:04d}"
    acct = account_profile["account_id"]
    atk_ip = f"198.51.100.{(scenario_index % 120) + 120}"
    atk_dev = f"dev_atk_vel_{scenario_index:04d}"
    new_ben = f"ben_ext_vel_{scenario_index:04d}"

    precursor = build_event(
        seed=seed,
        scenario_id=scenario_id,
        account_id=acct,
        position=0,
        event_type=EventType.LOGIN_ATTEMPT,
        event_timestamp=start_time,
        channel=account_profile["preferred_channel"],
        device_id=account_profile["known_device_id"],
        ip_address=account_profile["home_ip"],
        attributes={"success": True, "country": "US"},
        tag="precursor",
    )

    malicious: list[EventContract] = [
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=1,
            event_type=EventType.LOGIN_ATTEMPT,
            event_timestamp=advance_time(start_time, minutes=50),
            channel=Channel.API,
            device_id=atk_dev,
            ip_address=atk_ip,
            attributes={"success": True, "auth_method": "token", "country": "GB"},
        ),
    ]
    test_amounts = [1.50, 5.00, 12.00]
    for i, amt in enumerate(test_amounts):
        malicious.append(
            build_event(
                seed=seed,
                scenario_id=scenario_id,
                account_id=acct,
                position=2 + i,
                event_type=EventType.TRANSACTION_INITIATED,
                event_timestamp=advance_time(start_time, minutes=52 + i * 2),
                channel=Channel.API,
                device_id=atk_dev,
                ip_address=atk_ip,
                attributes={
                    "amount": amt,
                    "currency": "USD",
                    "beneficiary_id": new_ben,
                    "is_new_beneficiary": True,
                    "transaction_id": stable_id("tx", seed, scenario_id, acct, 2 + i),
                    "transaction_status": "completed",
                },
            )
        )
    malicious.append(
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=5,
            event_type=EventType.TRANSACTION_INITIATED,
            event_timestamp=advance_time(start_time, minutes=59),
            channel=Channel.API,
            device_id=atk_dev,
            ip_address=atk_ip,
            attributes={
                "amount": 3900.0,
                "currency": "USD",
                "beneficiary_id": new_ben,
                "is_new_beneficiary": True,
                "transaction_id": stable_id("tx", seed, scenario_id, acct, 5),
                "transaction_status": "initiated",
                "account_balance": float(account_profile["account_balance"]),
            },
        )
    )

    all_events = [precursor, *malicious]
    gt = GroundTruthScenarioRecord(
        scenario_id=scenario_id,
        scenario_type=str(ScenarioType.TRANSACTION_VELOCITY_ATTACK),
        account_id=acct,
        is_attack=True,
        attack_family="transaction_velocity_attack",
        event_ids=[e.event_id for e in all_events],
        malicious_event_ids=[e.event_id for e in malicious],
        attack_start_timestamp=malicious[0].event_timestamp,
        attack_end_timestamp=malicious[-1].event_timestamp,
        expected_outcome="fraudulent_transfer_attempted",
    )
    return GeneratedScenarioBundle(
        events=all_events,
        ground_truth_records=[gt],
        summary_description=(
            "Small test probing transactions followed by rapid burst and large payout."
        ),
    )


def build_distributed_campaign_ato(
    *,
    seed: int,
    scenario_index: int,
    profile_a: dict[str, Any],
    profile_b: dict[str, Any],
    start_time: datetime,
    campaign_variant: int,
) -> GeneratedScenarioBundle:
    """Scenario 5: Two-stage cross-account campaign (Attack A seed -> Attack B target)."""
    infra = make_attacker_infra(seed, scenario_index)
    campaign_id = infra["campaign_id"]
    scn_a = f"scn_camp_{scenario_index:04d}_a"
    scn_b = f"scn_camp_{scenario_index:04d}_b"

    pre_a = build_event(
        seed=seed,
        scenario_id=scn_a,
        account_id=profile_a["account_id"],
        position=0,
        event_type=EventType.LOGIN_ATTEMPT,
        event_timestamp=start_time,
        channel=profile_a["preferred_channel"],
        device_id=profile_a["known_device_id"],
        ip_address=profile_a["home_ip"],
        attributes={"success": True, "country": "US"},
        tag="precursor_a",
    )

    # Attack A establishes behavioral pattern (ASN, device fingerprint family, recovery script)
    mal_a: list[EventContract] = [
        build_event(
            seed=seed,
            scenario_id=scn_a,
            account_id=profile_a["account_id"],
            position=1,
            event_type=EventType.LOGIN_ATTEMPT,
            event_timestamp=advance_time(start_time, minutes=20),
            channel=Channel.WEB,
            device_id=infra["device_a"],
            ip_address=infra["ip_a"],
            attributes={
                "success": False,
                "asn": infra["asn"],
                "device_fingerprint": infra["device_fingerprint_family"],
                "user_agent_family": infra["user_agent_family"],
                "country": "RO",
            },
        ),
        build_event(
            seed=seed,
            scenario_id=scn_a,
            account_id=profile_a["account_id"],
            position=2,
            event_type=EventType.DEVICE_CHANGE,
            event_timestamp=advance_time(start_time, minutes=24),
            channel=Channel.WEB,
            device_id=infra["device_a"],
            ip_address=infra["ip_a"],
            attributes={
                "action": "new_device_registered",
                "asn": infra["asn"],
                "device_fingerprint": infra["device_fingerprint_family"],
            },
        ),
        build_event(
            seed=seed,
            scenario_id=scn_a,
            account_id=profile_a["account_id"],
            position=3,
            event_type=EventType.SUPPORT_TICKET,
            event_timestamp=advance_time(start_time, minutes=28),
            channel=Channel.SUPPORT_PORTAL,
            device_id=infra["device_a"],
            ip_address=infra["ip_a"],
            attributes={
                "support_ticket_id": stable_id("tkt", seed, scn_a, profile_a["account_id"], 3),
                "support_channel": "chat_web",
                "request_type": "sim_swap_recovery",
                "recovery_script_signature": infra["recovery_script_signature"],
                "bypass_mfa_requested": True,
                "identity_verification_failed": True,
                "asn": infra["asn"],
            },
        ),
    ]
    # Variant 0 stops before financial loss; Variant 1 attempts a transaction on A too
    if campaign_variant % 2 == 1:
        mal_a.append(
            build_event(
                seed=seed,
                scenario_id=scn_a,
                account_id=profile_a["account_id"],
                position=4,
                event_type=EventType.TRANSACTION_INITIATED,
                event_timestamp=advance_time(start_time, minutes=34),
                channel=Channel.WEB,
                device_id=infra["device_a"],
                ip_address=infra["ip_a"],
                attributes={
                    "amount": 1800.0,
                    "currency": "USD",
                    "beneficiary_id": infra["beneficiary_a"],
                    "beneficiary_cluster": infra["beneficiary_cluster"],
                    "is_new_beneficiary": True,
                    "asn": infra["asn"],
                    "transaction_status": "initiated",
                },
            )
        )
        outcome_a = "account_takeover_detected"
    else:
        outcome_a = "pre_loss_probe_detected"

    # Attack B occurs chronologically AFTER Attack A completes (+90 minutes later)
    b_base = advance_time(start_time, minutes=120)
    pre_b = build_event(
        seed=seed,
        scenario_id=scn_b,
        account_id=profile_b["account_id"],
        position=0,
        event_type=EventType.LOGIN_ATTEMPT,
        event_timestamp=advance_time(start_time, minutes=5),
        channel=profile_b["preferred_channel"],
        device_id=profile_b["known_device_id"],
        ip_address=profile_b["home_ip"],
        attributes={"success": True, "country": "US"},
        tag="precursor_b",
    )

    # Account B events are individually milder (different IP/device/beneficiary)
    # but share behavioral similarities (ASN, fingerprint family, recovery script, ben cluster)
    mal_b: list[EventContract] = [
        build_event(
            seed=seed,
            scenario_id=scn_b,
            account_id=profile_b["account_id"],
            position=1,
            event_type=EventType.LOGIN_ATTEMPT,
            event_timestamp=b_base,
            channel=Channel.WEB,
            device_id=infra["device_b"],
            ip_address=infra["ip_b"],
            attributes={
                "success": True,
                "asn": infra["asn"],
                "device_fingerprint": infra["device_fingerprint_family"],
                "user_agent_family": infra["user_agent_family"],
                "country": "RO",
            },
        ),
        build_event(
            seed=seed,
            scenario_id=scn_b,
            account_id=profile_b["account_id"],
            position=2,
            event_type=EventType.SUPPORT_TICKET,
            event_timestamp=advance_time(b_base, minutes=8),
            channel=Channel.SUPPORT_PORTAL,
            device_id=infra["device_b"],
            ip_address=infra["ip_b"],
            attributes={
                "support_ticket_id": stable_id("tkt", seed, scn_b, profile_b["account_id"], 2),
                "support_channel": "chat_web",
                "request_type": "account_recovery",
                "recovery_script_signature": infra["recovery_script_signature"],
                "urgent_access_request": True,
                "asn": infra["asn"],
            },
        ),
        build_event(
            seed=seed,
            scenario_id=scn_b,
            account_id=profile_b["account_id"],
            position=3,
            event_type=EventType.TRANSACTION_INITIATED,
            event_timestamp=advance_time(b_base, minutes=16),
            channel=Channel.WEB,
            device_id=infra["device_b"],
            ip_address=infra["ip_b"],
            attributes={
                "amount": 4950.0 if campaign_variant % 2 == 1 else 1650.0,
                "currency": "USD",
                "beneficiary_id": infra["beneficiary_b"],
                "beneficiary_cluster": infra["beneficiary_cluster"],
                "is_new_beneficiary": True,
                "asn": infra["asn"],
                "device_fingerprint": infra["device_fingerprint_family"],
                "transaction_status": "initiated",
                "account_balance": float(profile_b["account_balance"]),
            },
        ),
    ]

    outcome_b = (
        "critical_account_takeover_drain"
        if campaign_variant % 2 == 1
        else "fraudulent_transfer_attempted"
    )

    gt_a = GroundTruthScenarioRecord(
        scenario_id=scn_a,
        scenario_type=str(ScenarioType.DISTRIBUTED_CAMPAIGN_ATO),
        account_id=profile_a["account_id"],
        is_attack=True,
        attack_family="distributed_campaign_ato",
        event_ids=[pre_a.event_id, *[e.event_id for e in mal_a]],
        malicious_event_ids=[e.event_id for e in mal_a],
        attack_start_timestamp=mal_a[0].event_timestamp,
        attack_end_timestamp=mal_a[-1].event_timestamp,
        expected_outcome=outcome_a,
        campaign_id=campaign_id,
        campaign_role="attack_a_seed",
    )
    gt_b = GroundTruthScenarioRecord(
        scenario_id=scn_b,
        scenario_type=str(ScenarioType.DISTRIBUTED_CAMPAIGN_ATO),
        account_id=profile_b["account_id"],
        is_attack=True,
        attack_family="distributed_campaign_ato",
        event_ids=[pre_b.event_id, *[e.event_id for e in mal_b]],
        malicious_event_ids=[e.event_id for e in mal_b],
        attack_start_timestamp=mal_b[0].event_timestamp,
        attack_end_timestamp=mal_b[-1].event_timestamp,
        expected_outcome=outcome_b,
        campaign_id=campaign_id,
        campaign_role="attack_b_target",
    )

    return GeneratedScenarioBundle(
        events=[pre_a, *mal_a, pre_b, *mal_b],
        ground_truth_records=[gt_a, gt_b],
        summary_description=(
            f"Distributed campaign ({campaign_id}): Attack A seed followed chronologically "
            "by Attack B with shared behavioral indicators."
        ),
    )


def build_benign_looking_multistage(
    *,
    seed: int,
    scenario_index: int,
    account_profile: dict[str, Any],
    start_time: datetime,
) -> GeneratedScenarioBundle:
    """Scenario 6: Individually low-severity events forming a delayed malicious takeover."""
    scenario_id = f"scn_slow_{scenario_index:04d}"
    acct = account_profile["account_id"]
    atk_ip = f"198.51.100.{(scenario_index % 60) + 180}"
    atk_dev = f"dev_slow_{scenario_index:04d}"
    new_ben = f"ben_ext_slow_{scenario_index:04d}"

    precursor = build_event(
        seed=seed,
        scenario_id=scenario_id,
        account_id=acct,
        position=0,
        event_type=EventType.LOGIN_ATTEMPT,
        event_timestamp=start_time,
        channel=account_profile["preferred_channel"],
        device_id=account_profile["known_device_id"],
        ip_address=account_profile["home_ip"],
        attributes={"success": True, "country": "US"},
        tag="precursor",
    )

    malicious = [
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=1,
            event_type=EventType.LOGIN_ATTEMPT,
            event_timestamp=advance_time(start_time, minutes=30),
            channel=Channel.WEB,
            device_id=account_profile["known_device_id"],
            ip_address=atk_ip,
            attributes={"success": True, "auth_method": "password", "country": "US"},
        ),
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=2,
            event_type=EventType.DEVICE_CHANGE,
            event_timestamp=advance_time(start_time, minutes=120),
            channel=Channel.WEB,
            device_id=atk_dev,
            ip_address=atk_ip,
            attributes={"action": "secondary_device_added"},
        ),
        build_event(
            seed=seed,
            scenario_id=scenario_id,
            account_id=acct,
            position=3,
            event_type=EventType.TRANSACTION_INITIATED,
            event_timestamp=advance_time(start_time, minutes=240),
            channel=Channel.WEB,
            device_id=atk_dev,
            ip_address=atk_ip,
            attributes={
                "amount": 920.0,
                "currency": "USD",
                "beneficiary_id": new_ben,
                "is_new_beneficiary": True,
                "transaction_status": "initiated",
            },
        ),
    ]

    all_events = [precursor, *malicious]
    gt = GroundTruthScenarioRecord(
        scenario_id=scenario_id,
        scenario_type=str(ScenarioType.BENIGN_LOOKING_MULTISTAGE),
        account_id=acct,
        is_attack=True,
        attack_family="benign_looking_multistage",
        event_ids=[e.event_id for e in all_events],
        malicious_event_ids=[e.event_id for e in malicious],
        attack_start_timestamp=malicious[0].event_timestamp,
        attack_end_timestamp=malicious[-1].event_timestamp,
        expected_outcome="multi_stage_ato_detected",
    )
    return GeneratedScenarioBundle(
        events=all_events,
        ground_truth_records=[gt],
        summary_description=(
            "Low-and-slow multi-stage sequence whose individual events appear mild."
        ),
    )


def extract_chronological_context(
    target_event: EventContract,
    all_events_sorted: list[EventContract],
    account_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Derive strictly prior same-account context without future or ground-truth leakage."""
    prior_same_account = [
        evt
        for evt in all_events_sorted
        if evt.account_id == target_event.account_id
        and evt.event_id != target_event.event_id
        and evt.event_timestamp <= target_event.event_timestamp
    ]
    recent_transactions = [
        evt
        for evt in prior_same_account
        if str(evt.event_type) == str(EventType.TRANSACTION_INITIATED)
    ]
    recent_support = [
        evt
        for evt in prior_same_account
        if str(evt.event_type) in {str(EventType.SUPPORT_TICKET), str(EventType.PASSWORD_RESET)}
    ]
    recent_mfa = [
        evt for evt in prior_same_account if str(evt.event_type) == str(EventType.MFA_CHALLENGE)
    ]

    return {
        "baseline_avg_amount": (
            account_profile.get("baseline_avg_amount") if account_profile else None
        ),
        "known_beneficiaries": (
            account_profile.get("known_beneficiaries") if account_profile else None
        ),
        "established_support_channels": (
            ["support_portal", account_profile["preferred_channel"]]
            if account_profile
            else None
        ),
        "known_device_ids": [account_profile["known_device_id"]] if account_profile else None,
        "known_ip_addresses": [account_profile["home_ip"]] if account_profile else None,
        "recent_transactions": recent_transactions,
        "recent_events": prior_same_account,
        "recent_support_events": recent_support,
        "recent_mfa_events": recent_mfa,
    }
