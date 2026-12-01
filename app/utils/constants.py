"""
Application Constants

This module contains all application-wide constants to avoid magic numbers
and improve maintainability.

Issue #798 Phase 8: race-specific schedules/hotspots/map center come from
``app.core.race_templates`` (not treated as universal algorithm law).
"""

from app.core.race_templates import (
    get_hotspot_segments,
    get_map_center,
    get_v1_event_duration_minutes,
)

# Time conversion constants
SECONDS_PER_MINUTE = 60.0
SECONDS_PER_HOUR = 3600.0
MINUTES_PER_HOUR = 60

# Default analysis parameters
DEFAULT_STEP_KM = 0.03
DEFAULT_TIME_WINDOW_SECONDS = 300
DEFAULT_MIN_OVERLAP_DURATION = 5.0
DEFAULT_CONFLICT_LENGTH_METERS = 100.0
DEFAULT_CONVERGENCE_STEP_KM = 0.01

# Tolerance values
TEMPORAL_OVERLAP_TOLERANCE_SECONDS = 5.0
TRUE_PASS_DETECTION_TOLERANCE_SECONDS = 2.0  # Reduced tolerance for true pass detection
DENSITY_EPSILON = 1e-6

# Dynamic conflict length thresholds
CONFLICT_LENGTH_SHORT_SEGMENT_M = 100.0  # For segments <= 1.0km
CONFLICT_LENGTH_MEDIUM_SEGMENT_M = 150.0  # For segments 1.0-2.0km
CONFLICT_LENGTH_LONG_SEGMENT_M = 200.0  # For segments > 2.0km
SEGMENT_LENGTH_MEDIUM_THRESHOLD_KM = 1.0
SEGMENT_LENGTH_LONG_THRESHOLD_KM = 2.0

# Distance conversion
METERS_PER_KM = 1000.0

# Density analysis thresholds
DENSITY_AREAL_COMFORTABLE_THRESHOLD = 1.0
DENSITY_AREAL_BUSY_THRESHOLD = 1.8
DENSITY_CROWD_LOW_THRESHOLD = 1.5
DENSITY_CROWD_MEDIUM_THRESHOLD = 3.0

# Pace analysis thresholds
PACE_SIMILAR_THRESHOLD = 1.0  # minutes per km
PACE_MODERATE_DIFFERENCE_THRESHOLD = 2.0  # minutes per km

# Time formatting
TIME_FORMAT_HOURS = "%02d:%02d:%02d"
TIME_FORMAT_MINUTES = "%02d:%02d"

# Issue #868: run-history / UI timestamps (IANA zone; Atlantic Daylight is GMT-3).
DISPLAY_TIMEZONE = "America/Halifax"
DISPLAY_DATETIME_FMT = "%m-%d %H:%M"

# Sample sizes for reporting
MAX_SAMPLE_SIZE = 10

# TOT (Time Over Threshold) analysis
DEFAULT_TOT_THRESHOLDS = [10, 20, 50, 100]
DEFAULT_TIME_BIN_SECONDS = 30

# Narrative smoothing
MIN_SUSTAINED_PERIOD_MINUTES = 2.0

# Binning thresholds for flow analysis
TEMPORAL_BINNING_THRESHOLD_MINUTES = 10.0  # Use time bins if overlap > 10 minutes
SPATIAL_BINNING_THRESHOLD_METERS = 100.0  # Use distance bins if conflict zone > 100m
SUSPICIOUS_OVERTAKING_RATE_THRESHOLD = 0.5  # Flag overtaking rates > 50% as suspicious

# E2E Testing URLs
CLOUD_RUN_URL = "https://run-density-ln4r3sfkha-uc.a.run.app"
LOCAL_RUN_URL = "http://localhost:8080"
TEST_SERVER_URL = "http://localhost:8080"

# Fraction validation and clamping
MIN_NORMALIZED_FRACTION = 0.0
MAX_NORMALIZED_FRACTION = 1.0
FRACTION_CLAMP_REASON_OUTSIDE_RANGE = "outside_A_range_normalized"
FRACTION_CLAMP_REASON_NEGATIVE = "negative_fraction_clamped"
FRACTION_CLAMP_REASON_EXCEEDS_ONE = "fraction_exceeds_one_clamped"

# Convergence point analysis
CONVERGENCE_POINT_TOLERANCE_KM = 0.1  # 100m tolerance around convergence points
DISTANCE_BIN_SIZE_KM = 0.1  # 100m distance bins

# Day short codes for v2 (Issue #495)
DAY_SHORT_CODES = ["fri", "sat", "sun", "mon"]

# Issue #798 Phase 8: race-specific durations live in race templates (v1 adapter only).
EVENT_DURATION_MINUTES = dict(get_v1_event_duration_minutes())

# Mapping event names to day of the week (REMOVED - Issue #553 Phase 4.1)
# v2 uses Event.day property and analysis.json instead of these constants.
# Removed per Issue #553: Event configuration now comes from analysis.json.

# Event groups by day (REMOVED - Issue #553 Phase 4.1)
# v2 uses Event filtering and analysis.json instead of these constants.
# Removed per Issue #553: Event configuration now comes from analysis.json.

# Map configuration
# DEFAULT_PACE_CSV and DEFAULT_SEGMENTS_CSV removed (Issue #553 Phase 6.1)
# File paths now come from API request via analysis.json per Issue #553
# DEFAULT_START_TIMES removed (Issue #512) - Start times must come from API request, not constants

# Bin dataset configuration (Issue #198) - ChatGPT PR1 fixes
DEFAULT_BIN_SIZE_KM = 0.1  # 100m bins per ChatGPT recommendation
FALLBACK_BIN_SIZE_KM = 0.2  # Fallback for performance issues
MAX_BIN_DATASET_SIZE_MB = 15  # File size limit per ChatGPT
BIN_MAX_FEATURES = 10000  # Feature count limit per ChatGPT
BIN_MAX_GEOJSON_MB_GZ = 15  # Compressed GeoJSON size limit
DEFAULT_BIN_TIME_WINDOW_SECONDS = 60  # 1-minute analysis windows per ChatGPT
MAX_BIN_GENERATION_TIME_SECONDS = (
    120  # P95 target per ChatGPT performance plan (relaxed for initial deployment)
)
BIN_HARD_LIMIT_SECONDS = 180  # Absolute ceiling before failover per ChatGPT
BIN_SCHEMA_VERSION = "1.0.0"  # Schema version for validation (updated per ChatGPT)

# Issue #798 Phase 8: hotspot IDs + map center from active race template (not universal law).
HOTSPOT_SEGMENTS = get_hotspot_segments()
MAP_CENTER_LAT, MAP_CENTER_LON = get_map_center()
MAP_DEFAULT_ZOOM = 14

# Map tile provider (OSM leftover; live street maps use CARTO via carto_basemaps.py, Issue #908)
MAP_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
MAP_TILE_ATTRIBUTION = "&copy; OpenStreetMap contributors"
MAP_MAX_ZOOM = 20

# Issue #702 / #908: one-pager and segment PNG snapshots use Carto Light + CARTO_BASEMAP_KEY
LOCATION_MAP_RADIUS_M = 400
LOCATION_MAP_TILE_URL = "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png"
LOCATION_MAP_TILE_SUBDOMAINS = ["a", "b", "c", "d"]

# Default segment properties
DEFAULT_SEGMENT_WIDTH_M = 5.0
DEFAULT_FLOW_TYPE = "none"
DEFAULT_ZONE = "green"

# Flow types for legs / flow.csv (Issue #759; must match preflight flow.csv validation)
FLOW_TYPE_CHOICES = [
    {"value": "overtake", "label": "Overtake"},
    {"value": "merge", "label": "Merge"},
    {"value": "counterflow", "label": "Counterflow"},
    {"value": "parallel", "label": "Parallel"},
    {"value": "none", "label": "None"},
]
FLOW_TYPE_VALUES = [c["value"] for c in FLOW_TYPE_CHOICES]

# Map density thresholds for zone determination (frontend)
MAP_DENSITY_THRESHOLDS = {"green": 0.36, "yellow": 0.54, "orange": 0.72, "red": 1.08}

# Map zone colors
MAP_ZONE_COLORS = {
    "green": "#4CAF50",
    "yellow": "#FFC107",
    "orange": "#FF9800",
    "red": "#F44336",
    "dark-red": "#B71C1C",
}

# Storage Configuration (Issue #452)
# GCS bucket names (configurable via environment variables)
GCS_BUCKET_RUNFLOW = "runflow"  # New UUID-based structure

# Storage root directories (Issue #798 Phase 4: env-backed; no machine-specific defaults)
# Prefer app.utils.path_mapper.resolve_runflow_root / to_runtime_path for new code.
from app.utils.path_mapper import (
    DEFAULT_RUNFLOW_ROOT,
    DEFAULT_RUNFLOW_ROOT_CONTAINER,
    get_container_runflow_root,
    get_host_runflow_root,
)

RUNFLOW_ROOT_LOCAL = str(get_host_runflow_root())
RUNFLOW_ROOT_CONTAINER = str(get_container_runflow_root())
# Re-export defaults for docs/tests
_RUNFLOW_ROOT_DEFAULT = DEFAULT_RUNFLOW_ROOT
_RUNFLOW_ROOT_CONTAINER_DEFAULT = DEFAULT_RUNFLOW_ROOT_CONTAINER

# Reports subdirectories
REPORTS_OVERLAPS_DIRNAME = "overlaps"
REPORTS_OVERLAPS_SUMMARY_FILENAME = "overlaps_summary.json"

# Flow consolidation (#845): additive segment-parent summary; does not replace flow_segments.json
FLOW_SEGMENT_SUMMARY_FILENAME = "flow_segments_by_seg.json"
FLOW_SEGMENT_SUMMARY_SCHEMA = "0.1.0-draft"

# Runflow motion clock (#850 Child A): persisted segment-mapped samples
MOTION_DIRNAME = "motion"
MOTION_SAMPLES_FILENAME = "samples.parquet"
MOTION_METADATA_FILENAME = "metadata.json"
MOTION_RUNNERS_SNAPSHOT_FILENAME = "runners_snapshot.parquet"
MOTION_SAMPLE_INTERVAL_SEC = (
    5  # global ticks from local midnight; never hardcode in engines
)
MOTION_SCHEMA_VERSION = "1.0.0"
MOTION_MODEL_VERSION = "constant_pace_v1"
MOTION_TIME_SOURCE = "modeled_constant_pace"
MOTION_POSITION_SOURCE = "course_geometry_interpolated"
# Child B: along-course place zone half-width (metres) when caller omits buffer.
MOTION_DEFAULT_PLACE_BUFFER_M = 30.0
# Motion Stream Passage (#855): midnight-aligned time bins for pin enter/exit tables.
MOTION_STREAM_WINDOW_SEC = 300  # 5 minutes; never hardcode in engines
# Heuristic gap for grouping visit episodes into distinct course passages.
# Product rule: separate materially distinct passages — tune via this constant.
MOTION_VISIT_KM_GAP = 0.5
# Motion movement Q×Q (#856): max |Δt| for nearest same-window partner pairing.
# Default equals the reporting window so any co-binned enters can match.
MOTION_QUINTILE_PARTNER_DWELL_SEC = MOTION_STREAM_WINDOW_SEC

# Plan Progression map (#864): downsample event GPX for the browser interpolator.
PROGRESSION_POLYLINE_MAX_POINTS = 400
# Unknown event ids use the fallback in app.core.progression.payload.event_color.
PROGRESSION_EVENT_COLORS = {
    "full": "#1a5276",
    "half": "#c0392b",
    "10k": "#1e8449",
    "5k": "#2471a3",
    "elite": "#6c3483",
    "open": "#b9770e",
}

# Data directory path (Issue #596)
DATA_DIR = "data"

# Run metadata
RUN_ID_MIN_LENGTH = 10

# Location Report Configuration (Issue #277)
LOCATION_SNAP_THRESHOLD_M = 50.0  # Maximum distance for snapping location to segment
LOCATION_SETUP_BUFFER_MINUTES = 45  # Minutes before earliest runner start for loc_start
# Issue #785 follow-up: locations pinned at segment boundaries (turnarounds,
# corridor junctions) project a few metres past the segment's km range and were
# falling back to the segment midpoint. Projections within this distance of a
# segment end are clamped to the boundary and accepted.
LOCATION_SEGMENT_CLAMP_M = 50.0

# Junction Flow authoring (Issue #817): segment start/end within this distance
# of a junction pin is treated as meeting at the junction.
JUNCTION_SEGMENT_PROXIMITY_M = 20.0

# Course Mapping location types (Issue #732 / #747) — alphabetical for UI dropdown
LOCATION_TYPE_CHOICES = [
    "aid",
    "extract",
    "official",
    "traffic",
    "water",
]

# Leg / course map placement (Issue #751, #948). Rules live in
# app/core/locations/loc_types.py:
# - traffic: placement "along" is on course (snaps, seg_id timing);
#   placement "off" is off course (click position, proxy timing).
#   Legacy loc_type "course" is on-course traffic.
# - extract: always off course with proxy timing.
# - water, official: on-course pin with seg_id.
# - aid: free placement on the leg map, seg_id timing.
# Types whose proxy timing applies when off course.
OFF_COURSE_LOCATION_TYPES = ["traffic", "extract"]
# Legs tab map: types that never snap to the purple route.
LEG_MAP_NO_SNAP_LOCATION_TYPES = ["extract", "aid"]

LOCATION_PLACEMENT_CHOICES = ["along", "off", "start", "end"]

# Distances and events (Issue #955, #973). A course belongs to a distance; a
# package runs events, and each event has a distance. Event ids prefix
# per-event columns ({event}_from_km) and runner files ({event}_runners.csv),
# so they must stay lowercase letters, digits, and underscores. This list is
# the seed for Build → Settings. The live catalog is runflow/org/settings.json.
# Legacy events still load in existing packages but are not offered for new
# packages. Execute keeps a historical label fallback in execute_constants.py.
COURSE_DISTANCES = [
    {"id": "5k", "label": "5K"},
    {"id": "10k", "label": "10K"},
    {"id": "half", "label": "Half"},
    {"id": "full", "label": "Full"},
]
COURSE_DISTANCE_IDS = [d["id"] for d in COURSE_DISTANCES]

RACE_EVENTS = [
    {"id": "full", "label": "Full", "long_label": "Full Marathon", "distance": "full"},
    {"id": "half", "label": "Half", "long_label": "Half Marathon", "distance": "half"},
    {"id": "10k", "label": "10K", "long_label": "10K", "distance": "10k"},
    {"id": "5k", "label": "5K", "long_label": "5K", "distance": "5k"},
    {
        "id": "elite",
        "label": "5K Elite",
        "long_label": "5K Elite",
        "distance": "5k",
        "legacy": True,
    },
    {
        "id": "open",
        "label": "5K Open",
        "long_label": "5K Open",
        "distance": "5k",
        "legacy": True,
    },
]

# Every known event id, in display order (loading, CSV columns, validation).
COURSE_EVENT_IDS = [e["id"] for e in RACE_EVENTS]
# Events offered when creating a package.
ACTIVE_EVENT_IDS = [e["id"] for e in RACE_EVENTS if not e.get("legacy")]
EVENT_LABELS = {e["id"]: e["label"] for e in RACE_EVENTS}
EVENT_LONG_LABELS = {e["id"]: e["long_label"] for e in RACE_EVENTS}
EVENT_DISTANCES = {e["id"]: e["distance"] for e in RACE_EVENTS}


def event_label(event_id: str, long: bool = False) -> str:
    """Display label for an event id; unknown ids fall back to upper case."""
    key = str(event_id or "").strip().lower()
    labels = EVENT_LONG_LABELS if long else EVENT_LABELS
    return labels.get(key) or key.upper()


# Segment schema keys (density rulebook + analysis pipeline; config/density_rulebook.yml schemas)
SEGMENT_SCHEMA_CHOICES = [
    {"value": "on_course_narrow", "label": "Narrow"},
    {"value": "on_course_open", "label": "Open"},
    {"value": "start_corral", "label": "Corral"},
]

# Segment travel direction (uni = one-way, bi = bidirectional counterflow)
SEGMENT_DIRECTION_CHOICES = [
    {"value": "uni", "label": "Uni"},
    {"value": "bi", "label": "Bi"},
]

SEGMENT_SCHEMA_VALUES = [c["value"] for c in SEGMENT_SCHEMA_CHOICES]
SEGMENT_DIRECTION_VALUES = [c["value"] for c in SEGMENT_DIRECTION_CHOICES]

# RES (Runner Experience Score) thresholds and weights (Issue #573)
RES_HIGH_DENSITY_THRESHOLD = 0.72  # LOS D threshold (p/m²) - configurable
RES_HIGH_FLOW_THRESHOLD = 90.0  # runners/min/m - configurable
RES_FLOW_PENALTY_WEIGHT = 2.0  # Flow penalty weight
RES_DENSITY_PENALTY_WEIGHT = 1.5  # Density penalty weight
