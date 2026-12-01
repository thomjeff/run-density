"""
Config package storage: runflow/config/{config_id}/ with config.json manifest.

Issue #756: Race Configuration hub — UUID packages + legacy slug directories.
"""

from __future__ import annotations

import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from app.core.config_package.location_ids import assign_unique_location_ids
from app.core.course.export import (
    build_locations_csv,
    build_segments_csv,
    enrich_segments_event_distances,
)
from app.core.locations.schema import (
    ensure_manifest_resources,
    normalize_location_record,
    normalize_resource_registry,
)
from app.io.loader import load_segments
from app.utils.run_id import generate_run_id, get_runflow_root

logger = logging.getLogger(__name__)

# Top-level keys allowed in config package course.json (Issue #757)
_COURSE_LIST_FIELDS = (
    "segments",
    "locations",
    "segment_breaks",
    "turnaround_indices",
    "flow_control_points",
)
_COURSE_DICT_FIELDS = (
    "segment_break_labels",
    "segment_break_descriptions",
    "segment_break_ids",
    "turnaround_descriptions",
)

CONFIG_MANIFEST_NAME = "config.json"
COURSE_WORKSPACE_NAME = "course.json"
INDEX_NAME = "index.json"

PACKAGE_SIGNAL_FILES = (
    "segments.csv",
    "flow.csv",
    "passes.csv",
    "locations.csv",  # legacy signal during cutover
    COURSE_WORKSPACE_NAME,
    CONFIG_MANIFEST_NAME,
)
PACKAGE_SIGNAL_GLOBS = ("*_runners.csv", "*.gpx")


def get_config_root() -> Path:
    """Return runflow/config root directory."""
    return get_runflow_root() / "config"


def validate_config_id(config_id: str) -> str:
    """
    Validate config_id is a single safe path segment (UUID or legacy slug).

    Raises:
        ValueError: If invalid
    """
    if not config_id or not isinstance(config_id, str):
        raise ValueError("config_id is required")
    normalized = config_id.strip()
    if not normalized:
        raise ValueError("config_id must not be empty")
    if normalized in (".", ".."):
        raise ValueError(f"Invalid config_id: {config_id}")
    if Path(normalized).name != normalized or "/" in normalized or "\\" in normalized:
        raise ValueError(f"Invalid config_id: {config_id}")
    if not normalized.replace("_", "").replace("-", "").isalnum():
        raise ValueError(f"Invalid config_id: {config_id}")
    return normalized


def resolve_config_package_path(config_id: str) -> Path:
    """Resolve and verify config package directory exists."""
    cid = validate_config_id(config_id)
    root = get_config_root()
    if not root.is_dir():
        raise FileNotFoundError(f"Config root not found: {root}")
    package_path = root / cid
    if not package_path.exists() or not package_path.is_dir():
        raise FileNotFoundError(f"Config package not found: {cid}")
    return package_path


def _package_has_signal_files(package_path: Path) -> bool:
    for name in PACKAGE_SIGNAL_FILES:
        if (package_path / name).is_file():
            return True
    for pattern in PACKAGE_SIGNAL_GLOBS:
        if any(package_path.glob(pattern)):
            return True
    return False


def package_readiness(package_path: Path) -> Dict[str, Any]:
    """Summarize which standard inputs exist in the package folder."""
    files = sorted(
        p.name
        for p in package_path.iterdir()
        if p.is_file() and not p.name.startswith(".")
    )
    missing = []
    has_passes = (package_path / "passes.csv").is_file() or (
        package_path / "locations.csv"
    ).is_file()
    for required in ("segments.csv", "flow.csv"):
        if not (package_path / required).is_file():
            missing.append(required)
    if not has_passes:
        missing.append("passes.csv")
    has_runners = any(package_path.glob("*_runners.csv"))
    has_gpx = any(package_path.glob("*.gpx"))
    analyze_ready = (
        (package_path / "segments.csv").is_file()
        and (package_path / "flow.csv").is_file()
        and has_passes
        and has_runners
        and has_gpx
    )
    return {
        "files": files,
        "has_runners": has_runners,
        "has_gpx": has_gpx,
        "analyze_ready": analyze_ready,
        "missing": missing,
    }


def validate_config_course_data(course_data: Any, config_id: str) -> Dict[str, Any]:
    """
    Validate course workspace payload before save.

    Raises:
        ValueError: Invalid structure or id mismatch
    """
    cid = validate_config_id(config_id)
    if not isinstance(course_data, dict):
        raise ValueError("course must be a JSON object")

    course_id = course_data.get("id") or course_data.get("config_id")
    if course_id is not None and str(course_id) != cid:
        raise ValueError(f"course id must equal config_id: {cid}")

    for key in _COURSE_LIST_FIELDS:
        value = course_data.get(key)
        if value is not None and not isinstance(value, list):
            raise ValueError(f"course.{key} must be a list")

    for key in _COURSE_DICT_FIELDS:
        value = course_data.get(key)
        if value is not None and not isinstance(value, dict):
            raise ValueError(f"course.{key} must be an object")

    geometry = course_data.get("geometry")
    if geometry is not None:
        if not isinstance(geometry, dict):
            raise ValueError("course.geometry must be an object or null")
        if geometry.get("type") != "LineString":
            raise ValueError("course.geometry.type must be LineString")
        coords = geometry.get("coordinates")
        if coords is not None and not isinstance(coords, list):
            raise ValueError("course.geometry.coordinates must be a list")

    for key in ("name", "description", "start_description", "end_description"):
        value = course_data.get(key)
        if value is not None and not isinstance(value, str):
            raise ValueError(f"course.{key} must be a string")

    return course_data


def load_package_resource_codes(config_id: str) -> List[str]:
    """Return normalized resource code list for a config package."""
    try:
        manifest = load_config_manifest(config_id)
    except FileNotFoundError:
        registry = normalize_resource_registry(None)
    else:
        registry = ensure_manifest_resources(manifest)
    return [r["code"] for r in registry]


def _normalize_course_locations(
    course_data: Dict[str, Any], resource_codes: List[str]
) -> None:
    """Normalize location records for editor round-trip and CSV export."""
    locations = course_data.get("locations")
    if not isinstance(locations, list):
        return
    normalized: List[Dict[str, Any]] = []
    for i, loc in enumerate(locations):
        if isinstance(loc, dict):
            normalized.append(normalize_location_record(loc, resource_codes, index=i))
    assign_unique_location_ids(normalized)
    course_data["locations"] = normalized


def load_config_course(config_id: str) -> Dict[str, Any]:
    """
    Load course.json from runflow/config/{config_id}/.

    Raises:
        FileNotFoundError: Package or course.json missing
        ValueError: Invalid config_id
    """
    package_path = resolve_config_package_path(config_id)
    course_path = package_path / COURSE_WORKSPACE_NAME
    if not course_path.is_file():
        raise FileNotFoundError(
            f"{COURSE_WORKSPACE_NAME} not found in package {config_id}"
        )
    with open(course_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid {COURSE_WORKSPACE_NAME} in package {config_id}")
    data.pop("events", None)
    resource_codes = load_package_resource_codes(config_id)
    _normalize_course_locations(data, resource_codes)
    return data


def _leg_occurrence(seg: Dict[str, Any]) -> int:
    raw = seg.get("leg_occurrence")
    if raw is None or raw == "":
        return 1
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 1


def _preserve_recipe_segment_kms(
    data: Dict[str, Any], existing: Dict[str, Any]
) -> None:
    """
    Recipe-applied segment kms are server-owned.

    A browser tab that loaded the course before a recipe apply can save a stale
    snapshot (old per-event kms, no segment_library_applied flag), silently
    reverting apply results. When the on-disk course is recipe-applied, keep the
    flag and carry over km fields from disk segments matched by seg_id **and**
    the same ``leg_id`` / occurrence.

    Recipe apply itself must pass ``preserve_recipe_kms=False`` on
    ``save_config_course``; otherwise a second apply would copy the previous
    apply's km onto the newly rebuilt rows (same S-numbers, different legs).
    """
    if not existing.get("segment_library_applied"):
        return
    data["segment_library_applied"] = True
    from app.core.config_package.org_settings import catalog_event_ids

    km_keys = ["from_km", "to_km"]
    for eid in catalog_event_ids():
        eid_l = eid.lower()
        km_keys.extend([f"{eid_l}_from_km", f"{eid_l}_to_km"])
    by_seg_id = {
        str(seg["seg_id"]): seg
        for seg in existing.get("segments") or []
        if isinstance(seg, dict) and seg.get("seg_id")
    }
    for seg in data.get("segments") or []:
        if not isinstance(seg, dict):
            continue
        src = by_seg_id.get(str(seg.get("seg_id", "")))
        if not src:
            continue
        src_leg = str(src.get("leg_id") or "").strip()
        seg_leg = str(seg.get("leg_id") or "").strip()
        if src_leg and seg_leg and src_leg != seg_leg:
            continue
        if _leg_occurrence(src) != _leg_occurrence(seg):
            continue
        for key in km_keys:
            if key in src:
                seg[key] = src[key]
        if src.get("leg_id") and not seg.get("leg_id"):
            seg["leg_id"] = src["leg_id"]


def save_config_course(
    config_id: str,
    course_data: Dict[str, Any],
    *,
    preserve_recipe_kms: bool = True,
) -> Path:
    """
    Save course workspace to runflow/config/{config_id}/course.json.

    Raises:
        FileNotFoundError: Package not found
        ValueError: Invalid config_id or course payload
    """
    cid = validate_config_id(config_id)
    package_path = resolve_config_package_path(cid)
    data = validate_config_course_data(course_data, cid)
    resource_codes = load_package_resource_codes(cid)
    _normalize_course_locations(data, resource_codes)

    data = dict(data)
    data["id"] = cid
    data["config_id"] = cid
    data["updated"] = datetime.now(timezone.utc).isoformat()
    data.pop("events", None)
    data.pop("data_dir", None)

    try:
        existing = load_config_course(cid)
    except (FileNotFoundError, ValueError):
        existing = None
    if existing and preserve_recipe_kms:
        _preserve_recipe_segment_kms(data, existing)

    segments = data.get("segments") or []
    # Recipe-built courses already have per-event km from library apply order.
    if segments and not data.get("segment_library_applied"):
        from app.core.config_package.org_settings import catalog_event_ids

        enrich_segments_event_distances(segments, catalog_event_ids())

    course_path = package_path / COURSE_WORKSPACE_NAME
    with open(course_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    logger.info("Saved config package course: %s", course_path)
    return course_path


def default_course_json(config_id: str) -> Dict[str, Any]:
    """Minimal draw-first course workspace for a new package."""
    now = datetime.now(timezone.utc).isoformat()
    return {
        "id": config_id,
        "config_id": config_id,
        "name": "",
        "description": "",
        "created": now,
        "updated": now,
        "segments": [],
        "locations": [],
        "geometry": None,
        "segment_breaks": [],
        "segment_break_labels": {},
        "segment_break_descriptions": {},
        "segment_break_ids": {},
        "turnaround_indices": [],
        "start_description": "",
        "end_description": "",
        "turnaround_descriptions": {},
        "flow_control_points": [],
    }


def _read_manifest(package_path: Path) -> Optional[Dict[str, Any]]:
    manifest_path = package_path / CONFIG_MANIFEST_NAME
    if not manifest_path.is_file():
        return None
    with open(manifest_path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_config_manifest(config_id: str) -> Dict[str, Any]:
    """Load config.json for a package."""
    package_path = resolve_config_package_path(config_id)
    manifest = _read_manifest(package_path)
    if manifest is None:
        raise FileNotFoundError(
            f"{CONFIG_MANIFEST_NAME} not found in package {config_id}"
        )
    ensure_manifest_resources(manifest)
    return manifest


def save_config_package_resources(
    config_id: str, resources: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """Update package resource registry in config.json."""
    cid = validate_config_id(config_id)
    package_path = resolve_config_package_path(cid)
    manifest = load_config_manifest(cid)
    manifest["resources"] = normalize_resource_registry(resources)
    save_config_manifest(package_path, manifest)
    logger.info("Updated resources for config package %s", cid)
    return {
        "config_id": cid,
        "resources": manifest["resources"],
    }


def save_config_manifest(package_path: Path, manifest: Dict[str, Any]) -> None:
    """Write config.json and touch updated timestamp."""
    manifest["updated"] = datetime.now(timezone.utc).isoformat()
    path = package_path / CONFIG_MANIFEST_NAME
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)


def _load_index(root: Path) -> Dict[str, Any]:
    index_path = root / INDEX_NAME
    if not index_path.is_file():
        return {"packages": []}
    with open(index_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        return {"packages": []}
    packages = data.get("packages")
    if not isinstance(packages, list):
        return {"packages": []}
    return data


def _save_index(root: Path, data: Dict[str, Any]) -> None:
    root.mkdir(parents=True, exist_ok=True)
    index_path = root / INDEX_NAME
    with open(index_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def append_package_index(entry: Dict[str, Any]) -> None:
    """Append or update a package entry in config/index.json."""
    root = get_config_root()
    root.mkdir(parents=True, exist_ok=True)
    data = _load_index(root)
    packages: List[Dict[str, Any]] = data["packages"]
    cid = entry.get("config_id")
    packages = [p for p in packages if p.get("config_id") != cid]
    packages.append(entry)
    packages.sort(key=lambda p: (p.get("label") or p.get("config_id") or "").lower())
    data["packages"] = packages
    _save_index(root, data)


def _entry_from_package_dir(package_path: Path) -> Optional[Dict[str, Any]]:
    if not package_path.is_dir():
        return None
    if not _package_has_signal_files(package_path):
        return None

    config_id = package_path.name
    manifest = _read_manifest(package_path)
    if manifest:
        label = (manifest.get("label") or config_id).strip()
        description = (manifest.get("description") or "").strip()
        created = manifest.get("created")
        updated = manifest.get("updated")
        legacy = bool(manifest.get("legacy", False))
    else:
        label = config_id
        description = ""
        created = None
        updated = None
        legacy = True

    readiness = package_readiness(package_path)
    return {
        "config_id": config_id,
        "label": label,
        "description": description,
        "created": created,
        "updated": updated,
        "legacy": legacy,
        "path": str(package_path),
        "readiness": readiness,
    }


def list_config_packages() -> List[Dict[str, Any]]:
    """List all config packages (manifest + legacy slug folders)."""
    root = get_config_root()
    if not root.is_dir():
        return []

    entries: Dict[str, Dict[str, Any]] = {}
    for package_path in root.iterdir():
        if not package_path.is_dir():
            continue
        try:
            validate_config_id(package_path.name)
        except ValueError:
            continue
        entry = _entry_from_package_dir(package_path)
        if entry:
            entries[package_path.name] = entry

    index = _load_index(root)
    for item in index.get("packages", []):
        cid = item.get("config_id")
        if not cid or cid in entries:
            continue
        try:
            package_path = resolve_config_package_path(cid)
            entry = _entry_from_package_dir(package_path)
            if entry:
                entries[cid] = entry
        except FileNotFoundError:
            continue

    result = list(entries.values())
    result.sort(key=lambda p: (p.get("label") or "").lower())
    return result


def normalize_package_events(
    event_ids: Optional[Sequence[str]], *, allow_legacy: bool = True
) -> List[str]:
    """
    Lowercase unique event ids for package configuration.

    Existing packages may keep legacy events; new packages pass
    ``allow_legacy=False`` so only active events can be selected.
    """
    from app.core.config_package.org_settings import load_events

    events = load_events()
    all_ids = [event["id"] for event in events]
    active_ids = [event["id"] for event in events if not event.get("legacy")]
    allowed = list(all_ids if allow_legacy else active_ids)
    out: List[str] = []
    seen: set = set()
    for raw in event_ids or []:
        eid = str(raw).strip().lower()
        if not eid or eid in seen:
            continue
        if eid not in allowed:
            if eid in all_ids:
                raise ValueError(
                    f"Event '{eid}' is legacy and can't be added to a new package"
                )
            raise ValueError(f"Unknown event '{eid}'; allowed: {', '.join(allowed)}")
        seen.add(eid)
        out.append(eid)
    return out


def stored_package_event_ids(event_ids: Optional[Sequence[str]]) -> List[str]:
    """Event ids already stored on a package, including ones removed from Settings."""
    from app.core.config_package.org_settings import is_event_id

    out: List[str] = []
    seen: set = set()
    for raw in event_ids or []:
        eid = str(raw).strip().lower()
        if not eid or eid in seen:
            continue
        if not is_event_id(eid):
            raise ValueError(f"Invalid event id '{raw}'")
        seen.add(eid)
        out.append(eid)
    return out


def _write_event_catalog(manifest: Dict[str, Any], event_ids: Sequence[str]) -> None:
    from app.core.config_package.org_settings import event_catalog_snapshot

    manifest["event_catalog"] = event_catalog_snapshot(event_ids)


def create_config_package(
    label: str,
    description: str = "",
    *,
    event_day: str = "",
    package_events: Optional[Sequence[str]] = None,
    resources: Optional[Sequence[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Create a new config package with UUID config_id.

    Args:
        label: Human-readable package name
        description: Optional package description
        event_day: Race day short code (fri/sat/sun/mon)
        package_events: Event ids configured for this package (e.g. full, half, 10k)

    Returns:
        Dict with config_id, label, path, manifest
    """
    clean_label = (label or "").strip()
    if not clean_label:
        raise ValueError("label is required")
    clean_description = (description or "").strip()
    if len(clean_description) > 255:
        raise ValueError("description must be at most 255 characters")
    clean_event_day = (event_day or "").strip().lower()
    if clean_event_day:
        from app.utils.constants import DAY_SHORT_CODES

        if clean_event_day not in DAY_SHORT_CODES:
            raise ValueError(f"event_day must be one of: {', '.join(DAY_SHORT_CODES)}")
    clean_events = normalize_package_events(package_events, allow_legacy=False)
    if not clean_events:
        raise ValueError("Select at least one event for this configuration")

    config_id = generate_run_id()
    root = get_config_root()
    root.mkdir(parents=True, exist_ok=True)
    package_path = root / config_id
    if package_path.exists():
        raise FileExistsError(f"Config package path already exists: {config_id}")

    if resources is None:
        from app.core.config_package.org_settings import org_resource_registry

        resource_registry = org_resource_registry()
    else:
        resource_registry = normalize_resource_registry(resources)
    now = datetime.now(timezone.utc).isoformat()
    manifest = {
        "config_id": config_id,
        "label": clean_label,
        "description": clean_description,
        "event_day": clean_event_day,
        "package_events": clean_events,
        "event_catalog": [],
        "created": now,
        "updated": now,
        "legacy": False,
        "resources": resource_registry,
    }
    _write_event_catalog(manifest, clean_events)
    package_path.mkdir(parents=True, exist_ok=False)
    save_config_manifest(package_path, manifest)

    course_path = package_path / COURSE_WORKSPACE_NAME
    course_data = default_course_json(config_id)
    course_data["name"] = clean_label
    course_data["description"] = clean_description
    with open(course_path, "w", encoding="utf-8") as f:
        json.dump(course_data, f, indent=2)

    append_package_index(
        {
            "config_id": config_id,
            "label": clean_label,
            "description": clean_description,
            "created": now,
            "updated": now,
            "legacy": False,
        }
    )

    from app.core.config_package.segment_recipes import (
        _default_manifest,
        save_package_segment_manifest,
    )

    save_package_segment_manifest(config_id, _default_manifest(clean_events))

    logger.info("Created config package %s (%s)", config_id, clean_label)
    return {
        "config_id": config_id,
        "label": clean_label,
        "description": clean_description,
        "path": str(package_path),
        "manifest": manifest,
        "readiness": package_readiness(package_path),
    }


def update_config_package_metadata(
    config_id: str,
    label: str,
    description: str = "",
    event_day: str = "",
    *,
    package_events: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """
    Update package name, description, event day, and optional events in config.json
    (and course.json when present).

    Raises:
        FileNotFoundError: Package or config.json missing
        ValueError: Invalid label/description/event_day/package_events
    """
    cid = validate_config_id(config_id)
    clean_label = (label or "").strip()
    if not clean_label:
        raise ValueError("label is required")
    clean_description = (description or "").strip()
    if len(clean_description) > 255:
        raise ValueError("description must be at most 255 characters")
    clean_event_day = (event_day or "").strip().lower()
    if clean_event_day:
        from app.utils.constants import DAY_SHORT_CODES

        if clean_event_day not in DAY_SHORT_CODES:
            raise ValueError(f"event_day must be one of: {', '.join(DAY_SHORT_CODES)}")
    clean_events: Optional[List[str]] = None
    if package_events is not None:
        clean_events = normalize_package_events(package_events, allow_legacy=False)
        if not clean_events:
            raise ValueError("Select at least one event for this configuration")

    package_path = resolve_config_package_path(cid)
    manifest_path = package_path / CONFIG_MANIFEST_NAME
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"{CONFIG_MANIFEST_NAME} not found in package {cid}; cannot edit metadata"
        )

    manifest = _read_manifest(package_path) or {}
    manifest["config_id"] = cid
    manifest["label"] = clean_label
    manifest["description"] = clean_description
    manifest["event_day"] = clean_event_day
    if clean_events is not None:
        manifest["package_events"] = clean_events
        _write_event_catalog(manifest, clean_events)
    save_config_manifest(package_path, manifest)

    course_path = package_path / COURSE_WORKSPACE_NAME
    if course_path.is_file():
        with open(course_path, "r", encoding="utf-8") as f:
            course_data = json.load(f)
        course_data["name"] = clean_label
        course_data["description"] = clean_description
        course_data["updated"] = manifest["updated"]
        with open(course_path, "w", encoding="utf-8") as f:
            json.dump(course_data, f, indent=2)

    append_package_index(
        {
            "config_id": cid,
            "label": clean_label,
            "description": clean_description,
            "created": manifest.get("created"),
            "updated": manifest["updated"],
            "legacy": bool(manifest.get("legacy", False)),
        }
    )

    logger.info("Updated config package metadata %s (%s)", cid, clean_label)
    return {
        "config_id": cid,
        "label": clean_label,
        "description": clean_description,
        "path": str(package_path),
        "manifest": manifest,
        "readiness": package_readiness(package_path),
    }


def delete_config_package(config_id: str) -> Dict[str, Any]:
    """
    Permanently remove a config package directory and its index entry.

    Raises:
        FileNotFoundError: Package directory missing
        ValueError: Invalid config_id
    """
    package_path = resolve_config_package_path(config_id)
    shutil.rmtree(package_path)

    root = get_config_root()
    if root.is_dir():
        data = _load_index(root)
        packages: List[Dict[str, Any]] = data["packages"]
        data["packages"] = [p for p in packages if p.get("config_id") != config_id]
        _save_index(root, data)

    logger.info("Deleted config package %s", config_id)
    return {"config_id": config_id, "deleted": True}


def import_runner_files_from_package(
    target_config_id: str,
    source_config_id: str,
    filenames: Optional[Sequence[str]] = None,
) -> List[str]:
    """
    Copy ``*_runners.csv`` files from source package into target package.

    When ``filenames`` is provided, only those files are copied (must exist in source).

    Raises:
        ValueError: Same package or no runner files in source
        FileNotFoundError: Package not found
    """
    target_id = validate_config_id(target_config_id)
    source_id = validate_config_id(source_config_id)
    if target_id == source_id:
        raise ValueError("Source and target package must be different")

    target_path = resolve_config_package_path(target_id)
    source_path = resolve_config_package_path(source_id)

    allowed_names: Optional[set[str]] = None
    if filenames:
        allowed_names = {
            Path(str(name)).name for name in filenames if str(name).strip()
        }
        if not allowed_names:
            raise ValueError("At least one runner filename is required")

    copied: List[str] = []
    for src in sorted(source_path.glob("*_runners.csv")):
        if not src.is_file():
            continue
        if allowed_names is not None and src.name not in allowed_names:
            continue
        dest = target_path / src.name
        shutil.copy2(src, dest)
        copied.append(src.name)

    if allowed_names is not None:
        missing = sorted(allowed_names - set(copied))
        if missing:
            raise ValueError(
                f"Runner file(s) not found in source package '{source_id}': {', '.join(missing)}"
            )

    if not copied:
        raise ValueError(
            f"No *_runners.csv files found in source package '{source_id}'"
        )

    logger.info(
        "Copied %s runner file(s) from %s into %s",
        len(copied),
        source_id,
        target_id,
    )
    return copied


def upload_runner_files_to_package(
    config_id: str,
    uploads: Sequence[tuple],
) -> List[str]:
    """
    Save uploaded ``*_runners.csv`` files into a config package (validated).

    uploads: sequence of (filename, bytes). Validates each CSV and
    cross-file ``runner_id`` uniqueness against the resulting package set
    (Issue #852) before writing.
    """
    from app.core.config_package.runner_files import (
        event_id_from_runners_filename,
        ordered_dataset_events,
        prepare_runner_csv_uploads,
        validate_runner_csv_set,
    )

    cid = validate_config_id(config_id)
    package_path = resolve_config_package_path(cid)
    incoming: List[tuple] = []
    for name, data in uploads:
        safe = Path(str(name or "")).name
        if not safe:
            raise ValueError("Upload filename is required")
        incoming.append((safe, data))

    if not incoming:
        raise ValueError("No runner files uploaded")

    incoming_by_event, _, _, _notes = prepare_runner_csv_uploads(incoming)
    combined: List[tuple] = []
    for existing in sorted(package_path.glob("*_runners.csv")):
        if not existing.is_file():
            continue
        try:
            event = event_id_from_runners_filename(existing.name)
        except ValueError:
            event = ""
        if event in incoming_by_event:
            continue
        combined.append((existing.name, existing.read_bytes()))
    combined.extend(
        (f"{event}_runners.csv", incoming_by_event[event])
        for event in incoming_by_event
    )
    validate_runner_csv_set(combined)

    saved: List[str] = []
    for event in ordered_dataset_events(incoming_by_event.keys()):
        filename = f"{event}_runners.csv"
        dest = package_path / filename
        dest.write_bytes(incoming_by_event[event])
        saved.append(filename)

    logger.info("Uploaded %s runner file(s) to %s", len(saved), cid)
    return saved


def _validate_exported_segments_file(segments_path: Path) -> None:
    """Fail-fast checks so exported segments.csv is loadable by the pipeline."""
    if not segments_path.is_file():
        raise FileNotFoundError(f"segments.csv not written: {segments_path}")
    df = load_segments(str(segments_path))
    if df.empty:
        raise ValueError("segments.csv must contain at least one row")
    if "seg_id" not in df.columns:
        raise ValueError("segments.csv missing seg_id column")
    if df["seg_id"].duplicated().any():
        dupes = df[df.duplicated(subset=["seg_id"], keep=False)]["seg_id"].tolist()
        raise ValueError(f"Duplicate seg_id values: {dupes}")
    for col in ("width_m", "schema", "direction"):
        if col not in df.columns:
            raise ValueError(f"segments.csv missing required column: {col}")
    from app.core.config_package.org_settings import catalog_event_ids

    for eid in catalog_event_ids():
        if eid not in df.columns:
            raise ValueError(f"segments.csv missing event column: {eid}")
        from_col = f"{eid}_from_km"
        to_col = f"{eid}_to_km"
        if from_col not in df.columns or to_col not in df.columns:
            raise ValueError(f"segments.csv missing km columns for {eid}")


def export_config_package_segments(config_id: str) -> Dict[str, Any]:
    """
    Export segments.csv from package course.json into runflow/config/{config_id}/.

    Backs up existing segments.csv to segments.csv.bak.{timestamp} when present.

    Raises:
        FileNotFoundError: Package or course.json missing
        ValueError: No segments or validation failed
    """
    cid = validate_config_id(config_id)
    package_path = resolve_config_package_path(cid)
    from app.core.config_package.legs import sync_leg_metadata_into_course

    sync_leg_metadata_into_course(cid)
    course = load_config_course(cid)
    segments = course.get("segments") or []
    if not segments:
        raise ValueError("Course has no segments; add segment pins before export")

    if not course.get("segment_library_applied"):
        from app.core.config_package.org_settings import catalog_event_ids

        enrich_segments_event_distances(segments, catalog_event_ids())

    from app.core.config_package.legs import (
        package_event_day,
        refresh_location_seg_ids_from_segments,
        stamp_locations_with_package_day,
        validate_locations_for_export,
    )
    from app.core.locations.identity import stamp_pass_identity

    locations = course.get("locations") or []
    day_stamped = stamp_locations_with_package_day(locations, package_event_day(cid))
    stamp_pass_identity(locations)
    seg_refreshed = refresh_location_seg_ids_from_segments(locations, segments)
    course["locations"] = locations
    if day_stamped or seg_refreshed:
        save_config_course(cid, course)
    else:
        # Always persist pass identity fields when stamped
        save_config_course(cid, course)

    loc_errors = validate_locations_for_export(course)
    if loc_errors:
        detail = "; ".join(loc_errors[:8])
        if len(loc_errors) > 8:
            detail += f" (+{len(loc_errors) - 8} more)"
        raise ValueError(f"Cannot export locations.csv: {detail}")

    csv_content = build_segments_csv(course, fmt="pipeline")

    target = package_path / "segments.csv"
    backup_path: Optional[Path] = None
    if target.is_file():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = package_path / f"segments.csv.bak.{stamp}"
        shutil.copy2(target, backup_path)

    target.write_text(csv_content, encoding="utf-8")
    _validate_exported_segments_file(target)

    locations_target = package_path / "passes.csv"
    locations_backup_path: Optional[Path] = None
    locations = course.get("locations") or []
    resource_codes = load_package_resource_codes(cid)
    locations_csv = build_locations_csv(course, resource_codes=resource_codes)
    if locations_target.is_file():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        locations_backup_path = package_path / f"passes.csv.bak.{stamp}"
        shutil.copy2(locations_target, locations_backup_path)
    # Migrate legacy locations.csv → passes.csv once
    legacy_locations = package_path / "locations.csv"
    if legacy_locations.is_file() and not locations_target.is_file():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        legacy_locations.rename(package_path / f"locations.csv.bak.{stamp}")
    elif legacy_locations.is_file():
        # Keep a backup of the old name for operators; canonical file is passes.csv
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        shutil.copy2(legacy_locations, package_path / f"locations.csv.bak.{stamp}")
        legacy_locations.unlink()
    locations_target.write_text(locations_csv, encoding="utf-8")

    from app.core.config_package.segment_recipes import (
        export_package_flow_and_gpx_files,
    )

    flow_gpx = export_package_flow_and_gpx_files(cid)

    logger.info(
        "Exported segments.csv (%s rows) and passes.csv (%s rows) for config package %s",
        len(segments),
        len(locations),
        cid,
    )
    return {
        "config_id": cid,
        "path": str(target),
        "backup_path": str(backup_path) if backup_path else None,
        "segments_backup_path": str(backup_path) if backup_path else None,
        "segment_count": len(segments),
        "locations_path": str(locations_target),
        "passes_path": str(locations_target),
        "locations_backup_path": (
            str(locations_backup_path) if locations_backup_path else None
        ),
        "location_count": len(locations),
        "flow_gpx": flow_gpx,
        "flow_path": flow_gpx.get("flow_path"),
        "gpx_files": flow_gpx.get("gpx_files") or [],
        "readiness": flow_gpx.get("readiness") or package_readiness(package_path),
    }
