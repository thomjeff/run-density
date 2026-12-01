"""
Org-level Settings catalog (Issue #966).

Single source of truth for Build/Plan resource types and related org catalogs.
Persists under ``runflow/org/settings.json``. Seed defaults come from
``schema.DEFAULT_PACKAGE_RESOURCES`` and ``constants`` when the file is absent.
"""

from __future__ import annotations

import json
import logging
import re
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence
from zoneinfo import ZoneInfo, available_timezones

from app.core.locations.schema import (
    DEFAULT_PACKAGE_RESOURCES,
    normalize_resource_registry,
)
from app.utils.constants import (
    COURSE_DISTANCE_IDS,
    COURSE_DISTANCES,
    DAY_SHORT_CODES,
    DISPLAY_TIMEZONE,
    FLOW_TYPE_CHOICES,
    LOCATION_TYPE_CHOICES,
    RACE_EVENTS,
    SEGMENT_DIRECTION_CHOICES,
    SEGMENT_SCHEMA_CHOICES,
)
from app.utils.run_id import get_runflow_root

logger = logging.getLogger(__name__)

SETTINGS_FILENAME = "settings.json"
SCHEMA_VERSION = 1

# Event ids are column prefixes and filenames ({id}_from_km, {id}.gpx).
EVENT_ID_RE = re.compile(r"^[a-z0-9_]{1,16}$")
EVENT_ID_MAX_LEN = 16

# Nominal kilometres for pace. Keyed by course distance, not event id.
DISTANCE_KM: Dict[str, float] = {
    "5k": 5.0,
    "10k": 10.0,
    "half": 21.1,
    "full": 42.2,
}

# Preferred zones appear first in the Settings dropdown.
_PREFERRED_TIMEZONES = (
    "America/Halifax",
    "America/Toronto",
    "America/Moncton",
    "America/St_Johns",
    "America/New_York",
    "America/Chicago",
    "America/Denver",
    "America/Los_Angeles",
    "America/Vancouver",
    "UTC",
)


def get_org_settings_path() -> Path:
    return get_runflow_root() / "org" / SETTINGS_FILENAME


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def iana_timezone_choices() -> List[str]:
    """Sorted IANA zone names for Settings dropdown (preferred first)."""
    available = sorted(available_timezones())
    preferred = [tz for tz in _PREFERRED_TIMEZONES if tz in available]
    rest = [tz for tz in available if tz not in preferred]
    return preferred + rest


def normalize_display_timezone(raw: Any) -> str:
    tz = str(raw or "").strip() or DISPLAY_TIMEZONE
    try:
        ZoneInfo(tz)
    except Exception as exc:
        raise ValueError(f"Invalid display_timezone: {tz}") from exc
    if tz not in available_timezones():
        raise ValueError(f"Unknown IANA timezone: {tz}")
    return tz


def is_event_id(event_id: str) -> bool:
    return bool(EVENT_ID_RE.fullmatch(str(event_id or "").strip().lower()))


def seed_events() -> List[Dict[str, Any]]:
    """In-code event catalog used when settings.json has no ``events`` key."""
    out: List[Dict[str, Any]] = []
    for event in RACE_EVENTS:
        label = str(event.get("label") or event["id"])
        out.append(
            {
                "id": event["id"],
                "label": label,
                "long_label": str(event.get("long_label") or label),
                "distance": event["distance"],
                "legacy": bool(event.get("legacy")),
            }
        )
    return out


def _seed_legacy_ids() -> set:
    return {event["id"] for event in seed_events() if event.get("legacy")}


def normalize_events(raw: Any) -> List[Dict[str, Any]]:
    """Validate a Settings event list. New ids are never legacy."""
    if not isinstance(raw, list) or not raw:
        raise ValueError("At least one event is required")
    legacy_ids = _seed_legacy_ids()
    out: List[Dict[str, Any]] = []
    seen: set = set()
    for item in raw:
        if not isinstance(item, Mapping):
            raise ValueError("Each event must be an object")
        eid = str(item.get("id") or "").strip().lower()
        if not EVENT_ID_RE.fullmatch(eid):
            raise ValueError(
                f"Invalid event id '{item.get('id')}': use lowercase letters, "
                f"digits, and underscores (max {EVENT_ID_MAX_LEN})."
            )
        if eid in seen:
            raise ValueError(f"Duplicate event id '{eid}'")
        seen.add(eid)
        label = str(item.get("label") or "").strip()
        if not label:
            raise ValueError(f"Event '{eid}' needs a label")
        long_label = str(item.get("long_label") or "").strip() or label
        distance = str(item.get("distance") or "").strip().lower()
        if distance not in COURSE_DISTANCE_IDS:
            raise ValueError(f"Unknown distance '{distance}' for event '{eid}'")
        out.append(
            {
                "id": eid,
                "label": label,
                "long_label": long_label,
                "distance": distance,
                "legacy": eid in legacy_ids,
            }
        )
    return out


def _event_choices_from_events(
    events: Sequence[Mapping[str, Any]],
) -> List[Dict[str, Any]]:
    return [
        {
            "value": event["id"],
            "label": event.get("label") or event["id"],
            "long_label": event.get("long_label") or event.get("label") or event["id"],
            "distance": event.get("distance") or "",
            "legacy": bool(event.get("legacy")),
        }
        for event in events
    ]


def _choice_dicts(values: Sequence[Any]) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    for item in values:
        if isinstance(item, Mapping):
            value = str(
                item.get("value") or item.get("id") or item.get("code") or ""
            ).strip()
            label = str(item.get("label") or value).strip() or value
            if value:
                out.append({"value": value, "label": label})
            continue
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            value = str(item[0]).strip()
            label = str(item[1]).strip() or value
            if value:
                out.append({"value": value, "label": label})
            continue
        value = str(item).strip()
        if value:
            out.append({"value": value, "label": value})
    return out


def default_org_settings() -> Dict[str, Any]:
    """In-code seed used when settings.json is missing."""
    events = seed_events()
    return {
        "schema_version": SCHEMA_VERSION,
        "updated": None,
        "display_timezone": DISPLAY_TIMEZONE,
        "resources": deepcopy(DEFAULT_PACKAGE_RESOURCES),
        "location_types": [
            {"value": t, "label": str(t).capitalize()} for t in LOCATION_TYPE_CHOICES
        ],
        "events": events,
        "event_choices": _event_choices_from_events(events),
        "distance_choices": [
            {"value": d["id"], "label": d.get("label") or d["id"]}
            for d in COURSE_DISTANCES
        ],
        "day_short_codes": list(DAY_SHORT_CODES),
        "segment_schema_choices": _choice_dicts(SEGMENT_SCHEMA_CHOICES),
        "segment_direction_choices": _choice_dicts(SEGMENT_DIRECTION_CHOICES),
        "flow_type_choices": _choice_dicts(FLOW_TYPE_CHOICES),
    }


def _merge_settings(raw: Mapping[str, Any]) -> Dict[str, Any]:
    base = default_org_settings()
    if not isinstance(raw, Mapping):
        return base
    out = dict(base)
    out["schema_version"] = int(raw.get("schema_version") or SCHEMA_VERSION)
    out["updated"] = raw.get("updated")
    out["display_timezone"] = (
        str(raw.get("display_timezone") or DISPLAY_TIMEZONE).strip() or DISPLAY_TIMEZONE
    )
    out["resources"] = normalize_resource_registry(raw.get("resources"))
    if isinstance(raw.get("events"), list) and raw.get("events"):
        try:
            out["events"] = normalize_events(raw.get("events"))
        except ValueError as exc:
            logger.warning("Ignoring invalid org events; using seed: %s", exc)
            out["events"] = seed_events()
    else:
        out["events"] = seed_events()
    out["event_choices"] = _event_choices_from_events(out["events"])
    for key in (
        "location_types",
        "distance_choices",
        "segment_schema_choices",
        "segment_direction_choices",
        "flow_type_choices",
    ):
        if isinstance(raw.get(key), list) and raw.get(key):
            out[key] = _choice_dicts(raw[key])
    if isinstance(raw.get("day_short_codes"), list) and raw.get("day_short_codes"):
        out["day_short_codes"] = [
            str(x).strip().lower() for x in raw["day_short_codes"] if str(x).strip()
        ]
    return out


def load_org_settings() -> Dict[str, Any]:
    path = get_org_settings_path()
    if not path.is_file():
        return default_org_settings()
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Failed to read org settings %s: %s", path, exc)
        return default_org_settings()
    return _merge_settings(raw if isinstance(raw, dict) else {})


def save_org_settings(patch: Mapping[str, Any]) -> Dict[str, Any]:
    """Merge ``patch`` into current settings and write settings.json."""
    current = load_org_settings()
    merged = dict(current)
    if "resources" in patch:
        merged["resources"] = normalize_resource_registry(patch.get("resources"))
    if "display_timezone" in patch and patch.get("display_timezone") is not None:
        merged["display_timezone"] = normalize_display_timezone(
            patch.get("display_timezone")
        )
    if "events" in patch:
        merged["events"] = normalize_events(patch.get("events"))
    merged["event_choices"] = _event_choices_from_events(merged.get("events") or [])
    for key in (
        "location_types",
        "distance_choices",
        "segment_schema_choices",
        "segment_direction_choices",
        "flow_type_choices",
    ):
        if key in patch and isinstance(patch.get(key), list):
            merged[key] = _choice_dicts(patch[key])
    if "day_short_codes" in patch and isinstance(patch.get("day_short_codes"), list):
        merged["day_short_codes"] = [
            str(x).strip().lower() for x in patch["day_short_codes"] if str(x).strip()
        ]
    merged["schema_version"] = SCHEMA_VERSION
    merged["updated"] = _now_iso()

    path = get_org_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(merged, fh, indent=2)
        fh.write("\n")
    tmp.replace(path)
    logger.info("Saved org settings (%s resource types)", len(merged["resources"]))
    return merged


def org_resource_registry() -> List[Dict[str, str]]:
    return list(load_org_settings().get("resources") or DEFAULT_PACKAGE_RESOURCES)


def org_resource_codes() -> List[str]:
    return [str(r["code"]) for r in org_resource_registry()]


def load_events() -> List[Dict[str, Any]]:
    """Org event catalog. Seed events when settings have not customized them."""
    events = load_org_settings().get("events")
    if not isinstance(events, list) or not events:
        return seed_events()
    return [dict(event) for event in events]


def catalog_event_ids(*, include_legacy: bool = True) -> List[str]:
    events = load_events()
    if include_legacy:
        return [event["id"] for event in events]
    return [event["id"] for event in events if not event.get("legacy")]


def active_event_ids() -> List[str]:
    """Events offered for new packages (legacy elite/open excluded)."""
    return catalog_event_ids(include_legacy=False)


def event_by_id(event_id: str) -> Optional[Dict[str, Any]]:
    key = str(event_id or "").strip().lower()
    if not key:
        return None
    for event in load_events():
        if event["id"] == key:
            return dict(event)
    return None


def event_label(event_id: str, long: bool = False) -> str:
    """Display label for an event id; unknown ids fall back to upper case."""
    event = event_by_id(event_id)
    key = str(event_id or "").strip()
    if not event:
        return key.upper()
    if long:
        return str(event.get("long_label") or event.get("label") or key)
    return str(event.get("label") or key)


def event_distance(event_id: str) -> Optional[str]:
    event = event_by_id(event_id)
    if not event:
        return None
    distance = str(event.get("distance") or "").strip().lower()
    return distance or None


def distance_km(distance_id: str) -> float:
    key = str(distance_id or "").strip().lower()
    if key not in DISTANCE_KM:
        known = ", ".join(DISTANCE_KM)
        raise ValueError(f"Unknown distance '{distance_id}'; known: {known}")
    return float(DISTANCE_KM[key])


def distance_km_for_event(event_id: str) -> float:
    distance = event_distance(event_id)
    if not distance:
        allowed = ", ".join(active_event_ids())
        raise ValueError(f"Unknown or inactive event '{event_id}'; allowed: {allowed}")
    return distance_km(distance)


def event_catalog_snapshot(event_ids: Sequence[str]) -> List[Dict[str, str]]:
    """Package-local copy of the events it selected."""
    by_id = {event["id"]: event for event in load_events()}
    out: List[Dict[str, str]] = []
    for raw in event_ids:
        eid = str(raw or "").strip().lower()
        event = by_id.get(eid)
        if not event:
            continue
        out.append(
            {
                "id": event["id"],
                "label": event["label"],
                "long_label": event.get("long_label") or event["label"],
                "distance": event["distance"],
            }
        )
    return out


def snapshot_event_distance(
    catalog: Optional[Sequence[Mapping[str, Any]]], event_id: str
) -> Optional[str]:
    """Distance recorded on a package snapshot, if that event is present."""
    key = str(event_id or "").strip().lower()
    if not key or not catalog:
        return None
    for event in catalog:
        if not isinstance(event, Mapping):
            continue
        if str(event.get("id") or "").strip().lower() != key:
            continue
        distance = str(event.get("distance") or "").strip().lower()
        return distance or None
    return None


def org_settings_api_payload() -> Dict[str, Any]:
    """Settings document plus dropdown metadata (not persisted)."""
    settings = load_org_settings()
    return {
        "settings": settings,
        "timezone_choices": iana_timezone_choices(),
    }
