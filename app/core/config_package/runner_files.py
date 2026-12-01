"""
Shared runner CSV filename and uniqueness helpers.

Issue #879 / #852: one stored file per event, named ``{event}_runners.csv``.
Issue #975: a CSV whose ``event`` column lists several events is split, and
blank rows are dropped before that file is stored.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import pandas as pd

from app.core.baseline.validation import validate_runner_csv_bytes
from app.core.v2.validation import ValidationError, assert_unique_runner_ids

RUNNERS_FILENAME_SUFFIX = "_runners.csv"


def event_id_from_runners_filename(filename: str) -> str:
    """Parse ``{event}_runners.csv`` into a known event id."""
    name = Path(str(filename or "")).name
    if not name:
        raise ValueError("Runner filename is required")
    lower = name.lower()
    if not lower.endswith(RUNNERS_FILENAME_SUFFIX):
        raise ValueError(
            f"Runner file must be named {{event}}{RUNNERS_FILENAME_SUFFIX} (got {name})"
        )
    from app.core.config_package.org_settings import catalog_event_ids

    event = lower[: -len(RUNNERS_FILENAME_SUFFIX)]
    allowed = set(catalog_event_ids())
    if event not in allowed:
        raise ValueError(
            f"Unknown event '{event}' in {name}; allowed: {', '.join(sorted(allowed))}"
        )
    return event


def _raise_uniqueness(exc: ValidationError) -> None:
    raise ValueError(exc.message) from exc


def _catalog_ids() -> set:
    from app.core.config_package.org_settings import catalog_event_ids

    return set(catalog_event_ids())


def _require_runners_csv_name(filename: str) -> str:
    name = Path(str(filename or "")).name
    if not name.lower().endswith(RUNNERS_FILENAME_SUFFIX):
        raise ValueError(
            f"Runner file must be named {{event}}{RUNNERS_FILENAME_SUFFIX} "
            f"(got {name or 'empty'})"
        )
    return name


def _filename_event(filename: str, allowed: set) -> str | None:
    event = filename.lower()[: -len(RUNNERS_FILENAME_SUFFIX)]
    if event in allowed:
        return event
    return None


def _blank_row_mask(df: pd.DataFrame) -> pd.Series:
    mask = pd.Series(True, index=df.index)
    for col in df.columns:
        series = df[col]
        if pd.api.types.is_numeric_dtype(series):
            empty = series.isna()
        else:
            text = series.astype("string").str.strip()
            empty = text.isna() | text.eq("")
        mask = mask & empty
    return mask


def _event_values(df: pd.DataFrame) -> List[str]:
    values: List[str] = []
    seen = set()
    for raw in df["event"].tolist():
        event = str(raw or "").strip().lower()
        if not event or event in seen or event == "<na>":
            continue
        seen.add(event)
        values.append(event)
    return values


def _reject_unknown_events(filename: str, events: Sequence[str], allowed: set) -> None:
    unknown = [event for event in events if event not in allowed]
    if not unknown:
        return
    raise ValueError(
        f"Unknown event '{unknown[0]}' in {filename}; "
        f"allowed: {', '.join(sorted(allowed))}"
    )


def _normalize_notes(
    filename: str,
    events: Sequence[str],
    named: str | None,
    blank_count: int,
) -> List[str]:
    notes: List[str] = []
    if blank_count:
        noun = "row" if blank_count == 1 else "rows"
        notes.append(f"{filename}: skipped {blank_count} blank {noun}.")
    if len(events) > 1:
        written = ", ".join(f"{event}{RUNNERS_FILENAME_SUFFIX}" for event in events)
        notes.append(f"{filename}: split into {written}.")
    elif named is None and events:
        notes.append(f"{filename}: stored as {events[0]}{RUNNERS_FILENAME_SUFFIX}.")
    return notes


def _piece_bytes(
    frame: pd.DataFrame,
    event: str,
    *,
    original: bytes,
    keep_original: bool,
) -> bytes:
    if keep_original:
        return original
    stored = frame.copy()
    stored["event"] = event
    return stored.to_csv(index=False).encode("utf-8")


def _normalize_one_upload(
    filename: str,
    data: bytes,
    allowed: set,
) -> Tuple[Dict[str, Tuple[bytes, pd.DataFrame]], List[str]]:
    name = _require_runners_csv_name(filename)
    if not data or not data.strip():
        raise ValueError(f"{name}: file is empty")
    try:
        df = pd.read_csv(BytesIO(data), dtype={"runner_id": "string"})
    except Exception as exc:
        raise ValueError(f"{name}: failed to read CSV: {exc}") from exc
    missing = {"event", "runner_id", "pace", "distance"} - set(df.columns)
    if missing:
        raise ValueError(f"{name}: missing required columns: {sorted(missing)}")
    blanks = _blank_row_mask(df)
    blank_count = int(blanks.sum())
    kept = df.loc[~blanks].copy()
    if kept.empty:
        raise ValueError(f"{name}: file has no runner rows")
    events = ordered_dataset_events(_event_values(kept))
    if not events:
        raise ValueError(f"{name}: event column is empty")
    _reject_unknown_events(name, events, allowed)
    named = _filename_event(name, allowed)
    if named and len(events) == 1 and events[0] != named:
        raise ValueError(f"{name}: event column must be '{named}' (found {events[0]})")
    keep_original = named == events[0] and len(events) == 1 and blank_count == 0
    pieces: Dict[str, Tuple[bytes, pd.DataFrame]] = {}
    normalized = kept["event"].astype("string").str.strip().str.lower()
    for event in events:
        part = kept.loc[normalized == event].copy()
        payload = _piece_bytes(part, event, original=data, keep_original=keep_original)
        validate_runner_csv_bytes(payload, f"{event}{RUNNERS_FILENAME_SUFFIX}")
        pieces[event] = (payload, part if keep_original else part.assign(event=event))
    notes = _normalize_notes(name, events, named, blank_count)
    return pieces, notes


def prepare_runner_csv_uploads(
    uploads: Sequence[Tuple[str, bytes]],
) -> Tuple[Dict[str, bytes], List[Tuple[str, pd.DataFrame]], Dict[str, str], List[str]]:
    """
    Turn uploads into one ``{event}_runners.csv`` per event.

    Drops fully blank rows. A file whose ``event`` column lists more than one
    event is split. Does not check ``runner_id`` uniqueness across events.
    """
    if not uploads:
        raise ValueError("At least one runner CSV is required")

    allowed = _catalog_ids()
    by_event: Dict[str, bytes] = {}
    frames: List[Tuple[str, pd.DataFrame]] = []
    file_names: Dict[str, str] = {}
    notes: List[str] = []

    for raw_name, data in uploads:
        pieces, file_notes = _normalize_one_upload(raw_name, data, allowed)
        notes.extend(file_notes)
        for event, (payload, frame) in pieces.items():
            if event in by_event:
                raise ValueError(f"Duplicate runner file for event '{event}'")
            by_event[event] = payload
            frames.append((event, frame))
            file_names[event] = f"{event}{RUNNERS_FILENAME_SUFFIX}"

    return by_event, frames, file_names, notes


def validate_runner_csv_set(
    uploads: Sequence[Tuple[str, bytes]],
) -> Tuple[Dict[str, bytes], List[Tuple[str, pd.DataFrame]], Dict[str, str], List[str]]:
    """
    Validate each CSV and cross-file ``runner_id`` uniqueness.

    Returns (event -> csv bytes, event frames, event -> filename, notes).
    Does not write files. A duplicate ``runner_id`` across events fails.
    """
    by_event, frames, file_names, notes = prepare_runner_csv_uploads(uploads)
    try:
        assert_unique_runner_ids(frames, file_names=file_names)
    except ValidationError as exc:
        _raise_uniqueness(exc)
    return by_event, frames, file_names, notes


def ordered_dataset_events(events: Sequence[str]) -> List[str]:
    """Stable event order from the org catalog, then any extras."""
    from app.core.config_package.org_settings import catalog_event_ids

    found = {str(e).strip().lower() for e in events if str(e).strip()}
    ordered = [e for e in catalog_event_ids() if e in found]
    extras = sorted(found - set(ordered))
    return ordered + extras


def dataset_files_map(events: Sequence[str]) -> Dict[str, str]:
    return {event: f"{event}{RUNNERS_FILENAME_SUFFIX}" for event in events}


def _quantile_float(value: Any) -> float:
    return round(float(value), 2)


def summarize_runner_frames(
    frames: Sequence[Tuple[str, pd.DataFrame]],
) -> Dict[str, Any]:
    """Participant counts and pace percentiles (min/km) per event."""
    from app.core.baseline.calculator import calculate_baseline_metrics

    summary: Dict[str, Any] = {}
    for event, df in frames:
        entry: Dict[str, Any] = {"participants": int(len(df))}
        try:
            metrics = calculate_baseline_metrics(df)
            entry["p00"] = _quantile_float(metrics["base_p00"])
            entry["p05"] = _quantile_float(metrics["base_p05"])
            entry["p25"] = _quantile_float(metrics["base_p25"])
            entry["p50"] = _quantile_float(metrics["base_p50"])
            entry["p75"] = _quantile_float(metrics["base_p75"])
            entry["p95"] = _quantile_float(metrics["base_p95"])
            entry["p100"] = _quantile_float(metrics["base_p100"])
        except (ValueError, KeyError, TypeError):
            pass
        summary[event] = entry
    return summary
