"""Deterministic EventContract factory using synthetic pseudonymized entities only."""

from __future__ import annotations

import hashlib
import random
from datetime import datetime, timedelta
from typing import Any

from app.schemas.contracts import Channel, EventContract, EventType


def stable_id(
    prefix: str,
    seed: int,
    scenario_id: str,
    account_id: str,
    position: int,
    tag: str = "",
) -> str:
    """Generate a deterministic, collision-resistant ID without global state."""
    raw = f"{seed}|{scenario_id}|{account_id}|{position}|{tag}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{digest}"


def format_utc_z(dt: datetime) -> str:
    """Format a UTC datetime strictly with trailing 'Z'."""
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def make_account_profile(seed: int, account_index: int) -> dict[str, Any]:
    """Build deterministic pseudonymized baseline profile for one synthetic account."""
    rng = random.Random(f"{seed}:acct:{account_index}")
    account_id = f"acct_synth_{account_index:04d}"
    known_device = f"dev_reg_{account_index:04d}_{rng.randint(100, 999)}"
    home_ip = f"198.51.100.{(account_index % 200) + 10}"
    known_beneficiary = f"ben_known_{account_index:04d}_1"
    second_beneficiary = f"ben_known_{account_index:04d}_2"
    baseline_avg = round(rng.uniform(85.0, 320.0), 2)
    balance = round(rng.uniform(4500.0, 18000.0), 2)
    preferred_channel = rng.choice([Channel.WEB, Channel.MOBILE_IOS, Channel.MOBILE_ANDROID])

    return {
        "account_id": account_id,
        "known_device_id": known_device,
        "home_ip": home_ip,
        "known_beneficiaries": [known_beneficiary, second_beneficiary],
        "baseline_avg_amount": baseline_avg,
        "account_balance": balance,
        "preferred_channel": str(preferred_channel),
        "home_asn": "AS64496",
        "home_country": "US",
    }


def make_attacker_infra(seed: int, campaign_index: int) -> dict[str, Any]:
    """Build deterministic synthetic attacker infrastructure for a campaign."""
    rng = random.Random(f"{seed}:camp:{campaign_index}")
    subnet_octet = (campaign_index % 150) + 20
    return {
        "campaign_id": f"camp_synth_{seed}_{campaign_index:03d}",
        "asn": f"AS645{10 + (campaign_index % 80)}",
        "ip_a": f"203.0.113.{subnet_octet}",
        "ip_b": f"203.0.113.{subnet_octet + 1}",
        "device_a": f"dev_emu_{campaign_index:03d}_a_{rng.randint(100, 999)}",
        "device_b": f"dev_emu_{campaign_index:03d}_b_{rng.randint(100, 999)}",
        "device_fingerprint_family": f"fp_headless_kit_{campaign_index % 5}",
        "beneficiary_a": f"ben_ext_camp_{campaign_index:03d}_a",
        "beneficiary_b": f"ben_ext_camp_{campaign_index:03d}_b",
        "beneficiary_cluster": f"cluster_mule_{campaign_index % 4}",
        "recovery_script_signature": f"script_social_v{(campaign_index % 3) + 1}",
        "user_agent_family": f"ua_automated_build_{campaign_index % 4}",
    }


def build_event(
    *,
    seed: int,
    scenario_id: str,
    account_id: str,
    position: int,
    event_type: EventType,
    event_timestamp: datetime,
    channel: Channel | str,
    device_id: str | None,
    ip_address: str | None,
    attributes: dict[str, Any],
    tag: str = "",
) -> EventContract:
    """Create a strictly contract-compliant EventContract instance."""
    event_id = stable_id("evt", seed, scenario_id, account_id, position, tag=tag)
    return EventContract(
        event_id=event_id,
        account_id=account_id,
        event_type=event_type,
        event_timestamp=format_utc_z(event_timestamp),
        channel=channel,
        device_id=device_id,
        ip_address=ip_address,
        attributes=attributes,
    )


def advance_time(base: datetime, *, minutes: int = 0, seconds: int = 0) -> datetime:
    """Return deterministic UTC offset from a base timestamp."""
    return base + timedelta(minutes=minutes, seconds=seconds)
