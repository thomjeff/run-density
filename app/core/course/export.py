"""
Course Mapping export: generate segments.csv, flow.csv, locations.csv, course.gpx, and course.json.

Issue #732: Pipeline-compatible CSV/GPX for the current course.
"""

import csv
import io
import json
import xml.etree.ElementTree as ET
import zipfile
from typing import Any, Dict, List, Optional, Sequence

# GPX 1.1 namespace
GPX_NS = "http://www.topografix.com/GPX/1/1"
# Match segment_library EVENT_KM_DECIMALS (1 m along-course).
KM_DECIMALS = 3


def _event_id(e: Any) -> str:
    if isinstance(e, dict):
        return str(e.get("id", e.get("name", "")))
    return str(e)


def _pin_label(course: Dict[str, Any], index: int, coords_len: int, role: str) -> str:
    """Label for segment boundary: 'Start' at index 0, 'Finish' at last index, else segment_break_labels."""
    if role == "start" and index <= 0:
        return "Start"
    if role == "end" and coords_len and index >= coords_len - 1:
        return "Finish"
    labels = course.get("segment_break_labels") or {}
    if not isinstance(labels, dict):
        return ""
    return (labels.get(index) or labels.get(str(index)) or "").strip()


def _segment_display_id(segment_index: int) -> str:
    """Return segment ID as sequential number (1, 2, 3, ...) for legacy export."""
    return str(segment_index + 1)


def _format_km_pipeline(value: float) -> str:
    """Format km for pipeline segments.csv (trim trailing zeros; up to 3 decimals)."""
    v = round(float(value), KM_DECIMALS)
    if v == int(v):
        return str(int(v))
    text = format(v, f".{KM_DECIMALS}f")
    return text.rstrip("0").rstrip(".")


def _leg_letter_from_break_id(raw: Any, leg_order: List[str]) -> str:
    """Map segment_break_ids value to leg letter A, B, C, …"""
    key = str(raw).strip()
    if not key:
        return "A"
    if len(key) == 1 and key.isalpha():
        return key.upper()
    if key not in leg_order:
        leg_order.append(key)
    idx = leg_order.index(key)
    if idx < 26:
        return chr(ord("A") + idx)
    return f"L{idx + 1}"


def _resolve_pipeline_seg_id(
    course: Dict[str, Any],
    seg: Dict[str, Any],
    segment_index: int,
    leg_order: List[str],
    leg_counters: Dict[str, int],
    prev_leg: Optional[str],
) -> tuple:
    """
    Resolve 2026-style seg_id (e.g. A1, B1). Returns (seg_id, leg_letter).
    """
    stored = (seg.get("seg_id") or "").strip()
    if stored:
        leg = stored[0].upper() if stored[0].isalpha() else (prev_leg or "A")
        return stored, leg

    break_ids = course.get("segment_break_ids") or {}
    start_idx = seg.get("start_index", 0)
    raw_leg = break_ids.get(start_idx)
    if raw_leg is None:
        raw_leg = break_ids.get(str(start_idx))

    if raw_leg is not None and str(raw_leg).strip():
        leg = _leg_letter_from_break_id(raw_leg, leg_order)
    elif prev_leg:
        leg = prev_leg
    else:
        leg = "A"

    leg_counters[leg] = leg_counters.get(leg, 0) + 1
    return f"{leg}{leg_counters[leg]}", leg


def _segment_events_set(seg: Dict[str, Any], event_ids: List[str]) -> set:
    """Normalize segment 'events' to a set of lowercase strings for reliable membership checks."""
    raw = seg.get("events")
    if raw is None:
        return set(event_ids)
    if isinstance(raw, (list, tuple)):
        return set(str(x).strip().lower() for x in raw if x)
    if isinstance(raw, str):
        return set(raw.strip().lower().split()) if raw.strip() else set(event_ids)
    return set(event_ids)


def _format_km(value: float) -> str:
    """Format a distance value to fixed decimals for CSV output (1 m resolution)."""
    return format(round(float(value), KM_DECIMALS), f".{KM_DECIMALS}f")


def _stored_event_kms(
    segments: List[Dict], eid: str, event_ids_lower: List[str]
) -> Optional[List[tuple]]:
    """
    Stored {eid}_from_km/{eid}_to_km for recipe-built (leg_id) segments.

    Recipe-built courses compute per-event kms in recipe traversal order, which
    can differ from the segment list order (the list follows the first event's
    recipe; another event may visit shared legs at a different point in its
    course). Returns None unless every segment bearing the event is recipe-built
    with stored kms — in that case list-order accumulation would corrupt them.
    """
    vals: List[tuple] = []
    for seg in segments:
        if eid not in _segment_events_set(seg, event_ids_lower):
            vals.append((0.0, 0.0))
            continue
        from_key, to_key = f"{eid}_from_km", f"{eid}_to_km"
        if not seg.get("leg_id") or from_key not in seg or to_key not in seg:
            return None
        vals.append((float(seg[from_key] or 0), float(seg[to_key] or 0)))
    return vals


def _event_cumulative_distances(
    segments: List[Dict], event_ids: List[str]
) -> List[Dict[str, tuple]]:
    """
    For each event, compute per-segment from_km/to_km as cumulative distance along
    only the segments that include that event (so half skips segments 2/3, etc.).
    Recipe-built segments keep their stored per-event kms (recipe traversal order);
    other segments accumulate in list order.
    Returns list of dicts: result[i][eid] = (from_km, to_km) for segment i and event eid.
    Accumulated values are rounded to KM_DECIMALS to avoid float drift.
    """
    n = len(segments)
    result = [{} for _ in range(n)]
    event_ids_lower = [e.lower() for e in event_ids]
    for ei, eid in enumerate(event_ids_lower):
        stored = _stored_event_kms(segments, eid, event_ids_lower)
        if stored is not None:
            for i, pair in enumerate(stored):
                result[i][eid] = pair
            continue
        accumulated = 0.0
        for i, seg in enumerate(segments):
            seg_events = _segment_events_set(seg, event_ids_lower)
            if eid not in seg_events:
                result[i][eid] = (0.0, 0.0)
                continue
            from_km = float(seg.get("from_km") or 0)
            to_km = float(seg.get("to_km") or 0)
            seg_len = round(to_km - from_km, KM_DECIMALS)
            from_accum = round(accumulated, KM_DECIMALS)
            to_accum = round(accumulated + seg_len, KM_DECIMALS)
            result[i][eid] = (from_accum, to_accum)
            accumulated = to_accum
    return result


def enrich_segments_event_distances(
    segments: List[Dict], event_ids: List[str] = None
) -> None:
    """
    Mutate each segment to add per-event from_km/to_km (e.g. full_from_km, full_to_km, 10k_from_km, 10k_to_km).
    Uses cumulative distance along only segments that include that event. Events not on the segment get 0, 0.
    Called before saving course.json so persisted data has per-event distances for the UI and CSV.
    """
    if not segments:
        return
    if not event_ids:
        from app.core.config_package.org_settings import catalog_event_ids

        event_ids = catalog_event_ids()
    event_ids_lower = [e.lower() for e in event_ids]
    distances = _event_cumulative_distances(segments, event_ids)
    for i, seg in enumerate(segments):
        for ei, eid in enumerate(event_ids_lower):
            from_km, to_km = distances[i].get(eid, (0.0, 0.0))
            seg[f"{eid}_from_km"] = round(float(from_km), KM_DECIMALS)
            seg[f"{eid}_to_km"] = round(float(to_km), KM_DECIMALS)


def build_segments_csv(course: Dict[str, Any], fmt: str = "pipeline") -> str:
    """
    Build segments.csv from course.segments.

    Args:
        course: Course workspace dict (course.json).
        fmt: ``pipeline`` (2026-style: leg seg_id, no pin columns) or ``legacy`` (pins + sequential ids).

    Event-specific from_km/to_km are cumulative along only segments that use that event.
    """
    segments = course.get("segments") or []
    from app.core.config_package.org_settings import catalog_event_ids

    event_ids = catalog_event_ids()
    coords = (course.get("geometry") or {}).get("coordinates") or []
    coords_len = len(coords)
    use_pipeline = fmt != "legacy"
    km_fmt = _format_km_pipeline if use_pipeline else _format_km

    event_distances = _event_cumulative_distances(segments, event_ids)

    out = io.StringIO()
    event_cols = []
    for eid in event_ids:
        event_cols.extend([f"{eid}_from_km", f"{eid}_to_km"])
    length_cols = [f"{eid}_length" for eid in event_ids]
    if use_pipeline:
        header = (
            ["seg_id", "seg_label", "width_m", "schema", "direction"]
            + event_ids
            + event_cols
            + length_cols
            + ["description"]
        )
    else:
        header = (
            [
                "seg_id",
                "seg_label",
                "pin_start_label",
                "pin_end_label",
                "width_m",
                "schema",
                "direction",
            ]
            + event_ids
            + event_cols
            + length_cols
            + ["description"]
        )
    w = csv.writer(out)
    w.writerow(header)

    leg_order: List[str] = []
    leg_counters: Dict[str, int] = {}
    prev_leg: Optional[str] = None

    for i, seg in enumerate(segments):
        if use_pipeline:
            seg_id, prev_leg = _resolve_pipeline_seg_id(
                course, seg, i, leg_order, leg_counters, prev_leg
            )
        else:
            seg_id = _segment_display_id(i)
        seg_label = seg.get("seg_label", "")
        start_idx = seg.get("start_index", 0)
        end_idx = seg.get("end_index", coords_len - 1 if coords_len else 0)
        pin_start = _pin_label(course, start_idx, coords_len, "start")
        pin_end = _pin_label(course, end_idx, coords_len, "end")
        width_m = seg.get("width_m", 0)
        schema = seg.get("schema", "on_course_open")
        direction = seg.get("direction", "uni")
        from_km = float(seg.get("from_km") or 0)
        to_km = float(seg.get("to_km") or 0)
        seg_events = _segment_events_set(seg, event_ids)
        yn = ["y" if eid.lower() in seg_events else "n" for eid in event_ids]
        event_km = []
        for eid in event_ids:
            eid_lower = eid.lower()
            ev_from = seg.get(f"{eid_lower}_from_km")
            ev_to = seg.get(f"{eid_lower}_to_km")
            if ev_from is not None and ev_to is not None:
                event_km.extend([km_fmt(ev_from), km_fmt(ev_to)])
            else:
                ev_from, ev_to = event_distances[i].get(eid_lower, (0.0, 0.0))
                event_km.extend([km_fmt(ev_from), km_fmt(ev_to)])
        seg_len = round(to_km - from_km, KM_DECIMALS)
        zero_km = km_fmt(0.0) if use_pipeline else _format_km(0.0)
        lengths = [
            km_fmt(seg_len) if eid.lower() in seg_events else zero_km
            for eid in event_ids
        ]
        description = seg.get("description", "")
        if use_pipeline:
            row = (
                [seg_id, seg_label, width_m, schema, direction]
                + yn
                + event_km
                + lengths
                + [description]
            )
        else:
            row = (
                [seg_id, seg_label, pin_start, pin_end, width_m, schema, direction]
                + yn
                + event_km
                + lengths
                + [description]
            )
        w.writerow(row)
    return out.getvalue()


def build_flow_csv(course: Dict[str, Any]) -> str:
    """Build minimal flow.csv from course.segments (one row per segment with default flow_type).
    Uses sequential segment IDs (1, 2, 3, ...) for pipeline compatibility.
    """
    segments = course.get("segments") or []
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(
        [
            "seg_id",
            "seg_label",
            "event_a",
            "event_b",
            "from_km_a",
            "to_km_a",
            "from_km_b",
            "to_km_b",
            "flow_type",
            "direction",
            "notes",
        ]
    )
    for i, seg in enumerate(segments):
        seg_id = _segment_display_id(i)
        seg_label = seg.get("seg_label", "")
        from_km = seg.get("from_km", 0)
        to_km = seg.get("to_km", 0)
        events = seg.get("events") or ["full"]
        event_a = events[0] if events else "full"
        event_b = event_a
        w.writerow(
            [
                seg_id,
                seg_label,
                event_a,
                event_b,
                from_km,
                to_km,
                from_km,
                to_km,
                "overtake",
                seg.get("direction", "uni"),
                "",
            ]
        )
    return out.getvalue()


def build_locations_csv(
    course: Dict[str, Any],
    resource_codes: Optional[List[str]] = None,
) -> str:
    """Build passes.csv content from course.locations (2027 pass-level schema)."""
    from app.core.locations.identity import stamp_pass_identity
    from app.core.locations.schema import (
        location_to_csv_row,
        locations_csv_columns,
        normalize_resource_code,
        normalize_resource_registry,
    )

    registry = resource_codes
    if registry is None:
        codes = [
            normalize_resource_code(r["code"])
            for r in normalize_resource_registry(None)
        ]
    else:
        codes = [normalize_resource_code(c) for c in registry]

    locations = [
        loc for loc in (course.get("locations") or []) if isinstance(loc, dict)
    ]
    stamp_pass_identity(locations)
    course["locations"] = locations

    columns = locations_csv_columns(codes)
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=columns, extrasaction="ignore")
    w.writeheader()
    for i, loc in enumerate(locations):
        w.writerow(location_to_csv_row(loc, codes))
    return out.getvalue()


def _gpx_tag(name: str) -> str:
    return f"{{{GPX_NS}}}{name}"


def build_gpx_line_coordinates(
    coordinates: Sequence[Sequence[float]],
    track_name: str = "Leg",
) -> str:
    """Build GPX 1.1 with one track from [[lon, lat], ...] coordinates."""
    root = ET.Element(
        _gpx_tag("gpx"), version="1.1", creator="Run-Density Course Mapping"
    )
    root.set("xmlns", GPX_NS)
    if len(coordinates) < 2:
        return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
            root, encoding="unicode"
        )
    trk = ET.SubElement(root, _gpx_tag("trk"))
    name_el = ET.SubElement(trk, _gpx_tag("name"))
    name_el.text = track_name or "Leg"
    trkseg = ET.SubElement(trk, _gpx_tag("trkseg"))
    for pt in coordinates:
        if not isinstance(pt, (list, tuple)) or len(pt) < 2:
            continue
        lon, lat = float(pt[0]), float(pt[1])
        ET.SubElement(trkseg, _gpx_tag("trkpt"), lat=str(lat), lon=str(lon))
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
        root, encoding="unicode"
    )


def build_gpx(course: Dict[str, Any], course_name: str = "") -> str:
    """Build GPX 1.1 with one track from course.geometry (LineString)."""
    root = ET.Element(
        _gpx_tag("gpx"), version="1.1", creator="Run-Density Course Mapping"
    )
    root.set("xmlns", GPX_NS)

    geometry = course.get("geometry")
    if not geometry or geometry.get("type") != "LineString":
        return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
            root, encoding="unicode"
        )

    coords = geometry.get("coordinates") or []
    if len(coords) < 2:
        return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
            root, encoding="unicode"
        )

    trk = ET.SubElement(root, _gpx_tag("trk"))
    name_el = ET.SubElement(trk, _gpx_tag("name"))
    name_el.text = course_name or course.get("name") or course.get("id", "course")
    trkseg = ET.SubElement(trk, _gpx_tag("trkseg"))
    for lon, lat in coords:
        ET.SubElement(trkseg, _gpx_tag("trkpt"), lat=str(lat), lon=str(lon))
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
        root, encoding="unicode"
    )


def build_course_json(course: Dict[str, Any]) -> str:
    """Serialize course dict to JSON string for export."""
    return json.dumps(course, indent=2, ensure_ascii=False)


def export_course_zip(
    course: Dict[str, Any], course_id: str, course_name: str = ""
) -> bytes:
    """Build a zip with segments.csv, flow.csv, locations.csv, course.gpx, and course.json."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("segments.csv", build_segments_csv(course))
        zf.writestr("flow.csv", build_flow_csv(course))
        zf.writestr("locations.csv", build_locations_csv(course))
        zf.writestr("course.gpx", build_gpx(course, course_name))
        zf.writestr("course.json", build_course_json(course))
    return buf.getvalue()
