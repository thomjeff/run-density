"""
API routes for Race Configuration packages (config_id).

Issue #756: List, create, and resolve packages under runflow/config/{config_id}/.
Issue #757: GET/PUT course.json workspace per config_id.
Issue #758: Export segments.csv from course.json into config package.
"""

import logging
from typing import Any, Dict, List, Optional, Union

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from app.core.config_package import (
    assign_runner_dataset,
    assign_runner_dataset_or_delete_package,
    combine_runner_datasets,
    create_config_package,
    create_runner_dataset,
    create_scenario_dataset,
    dataset_runner_file,
    delete_config_package,
    export_config_package_segments,
    get_package_runner_assignment,
    import_runner_files_from_package,
    list_config_packages,
    list_runner_datasets,
    load_config_course,
    load_config_manifest,
    load_runner_dataset,
    package_readiness,
    resolve_config_package_path,
    save_config_course,
    save_config_package_resources,
    update_config_package_metadata,
    upload_runner_files_to_package,
)
from app.core.config_package.legs import (
    create_package_leg,
    delete_package_leg,
    export_all_package_legs_zip,
    export_package_leg_zip,
    get_all_package_leg_line_geojson,
    get_leg_line_geojson,
    reconcile_leg_locations_to_course,
    remove_leg_location_from_manifest,
    sync_leg_metadata_into_course,
    update_package_leg,
    update_package_leg_geometry,
)
from app.core.config_package.org_leg_library import (
    copy_org_leg,
    copy_org_leg_locations,
    copy_split_org_leg,
    create_org_leg,
    create_org_leg_from_coordinates,
    delete_org_leg,
    get_all_org_leg_line_geojson,
    get_org_leg_library_state,
    get_org_leg_line_geojson,
    import_gpx_files_to_org_library,
    import_org_leg_to_package,
    list_org_legs,
    move_org_leg_location,
    publish_package_leg_to_org_library,
    update_org_leg,
    update_org_leg_geometry,
)
from app.core.config_package.runner_datasets import (
    create_raceroster_dataset,
    delete_runner_dataset,
    packages_using_dataset,
    preview_raceroster_import,
    preview_scenario_dataset,
    set_runner_dataset_archived,
    update_runner_dataset_metadata,
)
from app.core.config_package.saved_courses import (
    build_package_race_exports,
    delete_org_course,
    get_org_course_route_preview,
    get_package_course_assignments,
    list_org_courses,
    save_org_course,
    set_package_course_assignments,
    update_org_course,
)
from app.core.config_package.segment_recipes import (
    apply_package_recipes,
    get_event_route_preview,
    get_package_segment_library_state,
    import_gpx_files_to_library,
    save_package_recipes,
    seed_reference_segment_library,
)
from app.core.locations.suggest_events import suggest_location_events
from app.core.v2.start_time import START_TIME_MAX_MINUTES, START_TIME_MIN_MINUTES
from app.utils.auth import require_auth

logger = logging.getLogger(__name__)

router = APIRouter(tags=["config-packages"])


class PackageResourceEntry(BaseModel):
    code: str = Field(..., min_length=1, max_length=16)
    label: str = Field(..., min_length=1, max_length=64)


class CreateConfigPackageRequest(BaseModel):
    label: str = Field(..., min_length=1, max_length=120)
    description: str = Field("", max_length=255)
    event_day: str = Field("", max_length=16)
    package_events: List[str] = Field(
        ...,
        min_length=1,
        description="Event ids for this package (e.g. full, half, 10k)",
    )
    resources: Optional[List[PackageResourceEntry]] = None
    runners_dataset_id: Optional[str] = Field(
        default=None,
        description="Optional org runner dataset to freeze into the new package",
    )


class UpdateConfigPackageRequest(BaseModel):
    label: str = Field(..., min_length=1, max_length=120)
    description: str = Field("", max_length=255)
    event_day: str = Field("", max_length=16)
    package_events: Optional[List[str]] = Field(
        default=None,
        description="Event ids for this package (e.g. full, half, 10k); omit to leave unchanged",
    )


class ImportRunnersRequest(BaseModel):
    source_config_id: str = Field(..., min_length=1)
    files: List[str] = Field(
        default_factory=list,
        description="Optional runner filenames to copy; empty copies all *_runners.csv",
    )


class AssignRunnerDatasetRequest(BaseModel):
    dataset_id: str = Field(..., min_length=10, max_length=64)


class CreateRunnerScenarioRequest(BaseModel):
    label: str = Field(..., min_length=1, max_length=120)
    description: str = Field("", max_length=255)
    control_variables: Dict[str, Dict[str, Any]]


class PreviewRunnerScenarioRequest(BaseModel):
    control_variables: Dict[str, Dict[str, Any]]


class UpdateRunnerDatasetRequest(BaseModel):
    label: Optional[str] = Field(None, min_length=1, max_length=120)
    description: Optional[str] = Field(None, max_length=255)


class ArchiveRunnerDatasetRequest(BaseModel):
    archived: bool = True


class CombineRunnerDatasetsRequest(BaseModel):
    label: str = Field(..., min_length=1, max_length=120)
    description: str = Field("", max_length=255)
    dataset_ids: List[str] = Field(..., min_length=2)


class SaveConfigCourseRequest(BaseModel):
    course: Dict[str, Any]


class SaveConfigJunctionsRequest(BaseModel):
    """Issue #817: package junctions.json document."""

    junctions: Optional[List[Dict[str, Any]]] = None
    version: Optional[int] = 1
    # Allow full document or {junctions: [...]}
    updated: Optional[str] = None


class JunctionNearbyRequest(BaseModel):
    lat: float
    lon: float
    radius_m: Optional[float] = None


class SavePackageResourcesRequest(BaseModel):
    resources: List[PackageResourceEntry]


class OrgEventEntry(BaseModel):
    id: str = Field(..., min_length=1, max_length=16)
    label: str = Field(..., min_length=1, max_length=64)
    long_label: Optional[str] = Field(None, max_length=64)
    distance: str = Field(..., min_length=1, max_length=16)
    legacy: Optional[bool] = None


class OrgSettingsPatchRequest(BaseModel):
    resources: Optional[List[PackageResourceEntry]] = None
    display_timezone: Optional[str] = None
    events: Optional[List[OrgEventEntry]] = None


class SuggestLocationEventsRequest(BaseModel):
    location_index: Optional[int] = Field(None, ge=0)
    location: Optional[Dict[str, Any]] = None


class UpdateLegRequest(BaseModel):
    leg_label: Optional[str] = None
    start_label: Optional[str] = None
    end_label: Optional[str] = None
    width_m: Optional[float] = None
    schema: Optional[str] = None
    direction: Optional[str] = None
    flow_type: Optional[str] = None
    flow_notes: Optional[str] = None
    paired_with: Optional[str] = None
    description: Optional[str] = None
    locations: Optional[List[Dict[str, Any]]] = None


class UpdateLegGeometryRequest(BaseModel):
    coordinates: List[List[float]] = Field(
        ...,
        min_length=2,
        description="Track vertices as [lon, lat] in order",
    )


class RemoveLegLocationRequest(BaseModel):
    leg_loc_key: str = Field(
        ..., min_length=3, description="Leg location key, e.g. 01:0"
    )


class SaveSegmentRecipesRequest(BaseModel):
    order_by_event: Dict[str, Dict[str, Optional[Union[int, str]]]] = Field(
        default_factory=dict,
        description=(
            "Per event, leg id -> 1-based order slot or comma-separated slots "
            "(e.g. 7,16) to reuse a leg; omit or null if unused"
        ),
    )
    export_csv: bool = Field(
        True,
        description="After save, apply recipes to course.json and write segments.csv",
    )


class SaveNamedCourseRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    distance: str = Field(..., min_length=1, max_length=16)
    recipe: List[str] = Field(..., min_length=1)
    course_id: Optional[str] = Field(
        None,
        max_length=64,
        description="Optional slug; default is {distance}-{name}",
    )
    overwrite: bool = Field(
        False,
        description="Replace an existing course with the same course_id",
    )


class UpdateOrgCourseRequest(BaseModel):
    recipe: List[str] = Field(..., min_length=1)
    name: Optional[str] = Field(None, min_length=1, max_length=120)


class AssignPackageCoursesRequest(BaseModel):
    assigned_courses: Dict[str, str] = Field(
        default_factory=dict,
        description="Map of distance -> org course_id (e.g. 10k -> 10k-university)",
    )


class RunPackageAnalysisEventSchedule(BaseModel):
    name: str = Field(..., min_length=1)
    start_time: int = Field(..., ge=START_TIME_MIN_MINUTES, le=START_TIME_MAX_MINUTES)
    event_duration_minutes: int = Field(..., ge=1, le=500)
    day: Optional[str] = Field(None, min_length=3, max_length=3)


class RunPackageAnalysisRequest(BaseModel):
    description: Optional[str] = Field(None, max_length=254)
    enable_audit: str = Field("n", pattern="^[yn]$")
    events: List[RunPackageAnalysisEventSchedule] = Field(
        ...,
        min_length=1,
        description="Start time and duration for each package event",
    )


@router.get("/api/config/packages")
async def api_list_config_packages(request: Request) -> JSONResponse:
    """List race config packages (UUID + legacy slug folders)."""
    require_auth(request)
    try:
        packages = list_config_packages()
        return JSONResponse(content={"packages": packages})
    except Exception as e:
        logger.exception("Failed to list config packages")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list config packages: {e}",
        )


@router.post("/api/config/packages")
async def api_create_config_package(
    request: Request,
    body: CreateConfigPackageRequest,
) -> JSONResponse:
    """Create a new config package (UUID directory + config.json + course.json)."""
    require_auth(request)
    try:
        resource_payload = (
            [r.model_dump() for r in body.resources] if body.resources else None
        )
        result = create_config_package(
            body.label,
            body.description,
            event_day=body.event_day,
            package_events=body.package_events,
            resources=resource_payload,
        )
        dataset_id = (body.runners_dataset_id or "").strip() or None
        if dataset_id:
            assigned = assign_runner_dataset_or_delete_package(
                result["config_id"], dataset_id
            )
            result["manifest"] = assigned.get("manifest") or result.get("manifest")
            result["runners_dataset_id"] = assigned["runners_dataset_id"]
            result["copied_files"] = assigned.get("copied_files") or []
        return JSONResponse(
            status_code=status.HTTP_201_CREATED,
            content={"ok": True, **result},
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except FileExistsError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except Exception as e:
        logger.exception("Failed to create config package")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create config package: {e}",
        )


@router.get("/api/config/packages/{config_id}")
async def api_get_config_package(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """Get package manifest and readiness."""
    require_auth(request)
    try:
        package_path = resolve_config_package_path(config_id)
        try:
            manifest = load_config_manifest(config_id)
        except FileNotFoundError:
            manifest = {
                "config_id": config_id,
                "label": config_id,
                "legacy": True,
            }
        manifest_editable = (package_path / "config.json").is_file()
        return JSONResponse(
            content={
                "ok": True,
                "config_id": config_id,
                "manifest": manifest,
                "manifest_editable": manifest_editable,
                "path": str(package_path),
                "readiness": package_readiness(package_path),
            }
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.patch("/api/config/packages/{config_id}")
async def api_update_config_package(
    request: Request,
    config_id: str,
    body: UpdateConfigPackageRequest,
) -> JSONResponse:
    """Update package name and description in config.json."""
    require_auth(request)
    try:
        result = update_config_package_metadata(
            config_id,
            body.label,
            body.description,
            body.event_day,
            package_events=body.package_events,
        )
        return JSONResponse(content={"ok": True, **result})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to update config package")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update config package: {e}",
        )


@router.delete("/api/config/packages/{config_id}")
async def api_delete_config_package(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """Permanently delete a config package directory."""
    require_auth(request)
    try:
        result = delete_config_package(config_id)
        return JSONResponse(content={"ok": True, **result})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to delete config package")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete config package: {e}",
        )


@router.get("/api/config/packages/{config_id}/course")
async def api_load_config_course(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """Load draw-first course workspace (course.json) for a config package."""
    require_auth(request)
    try:
        reconcile_leg_locations_to_course(config_id)
        sync_leg_metadata_into_course(config_id)
        course = load_config_course(config_id)
        return JSONResponse(
            content={"ok": True, "config_id": config_id, "course": course}
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/api/config/packages/{config_id}/course")
async def api_save_config_course(
    request: Request,
    config_id: str,
    body: SaveConfigCourseRequest,
) -> JSONResponse:
    """Save course.json for a config package (validated workspace schema)."""
    require_auth(request)
    try:
        from app.core.config_package.legs import sync_leg_location_metadata_from_course

        save_config_course(config_id, body.course)
        sync_leg_metadata_into_course(config_id)
        sync_leg_location_metadata_from_course(config_id)
        reconcile_leg_locations_to_course(config_id)
        sync_leg_metadata_into_course(config_id)
        course = load_config_course(config_id)
        return JSONResponse(
            content={"ok": True, "config_id": config_id, "course": course}
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to save config package course")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save course: {e}",
        )


@router.get("/api/config/packages/{config_id}/clearance-rules")
async def api_load_clearance_rules(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """Load clearance_rules.json for a config package (Issue #832)."""
    require_auth(request)
    try:
        from app.core.config_package.clearance_rules import load_config_clearance_rules

        doc = load_config_clearance_rules(config_id)
        return JSONResponse(content={"ok": True, "config_id": config_id, **doc})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to load clearance rules")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to load clearance rules: {e}",
        )


@router.put("/api/config/packages/{config_id}/clearance-rules")
async def api_save_clearance_rules(
    request: Request,
    config_id: str,
    body: Dict[str, Any],
) -> JSONResponse:
    """Save clearance_rules.json for a config package (Issue #832)."""
    require_auth(request)
    try:
        from app.core.config_package.clearance_rules import (
            load_config_clearance_rules,
            save_config_clearance_rules,
        )

        payload = {
            "version": body.get("version"),
            "assets": body.get("assets") or [],
            "rules": body.get("rules") or [],
        }
        save_config_clearance_rules(config_id, payload)
        doc = load_config_clearance_rules(config_id)
        return JSONResponse(content={"ok": True, "config_id": config_id, **doc})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to save clearance rules")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save clearance rules: {e}",
        )


@router.get("/api/config/packages/{config_id}/clearance/playbook")
async def api_clearance_playbook(
    request: Request,
    config_id: str,
    run_id: Optional[str] = Query(None),
    day: Optional[str] = Query(None),
) -> JSONResponse:
    """Static clearance playbook using Locations last_runner (Issue #832)."""
    require_auth(request)
    try:
        from app.core.clearance.playbook import build_static_playbook
        from app.core.config_package.clearance_rules import load_config_clearance_rules
        from app.core.config_package.storage import load_config_manifest
        from app.core.locations.report_json import locations_report_relpath
        from app.utils.run_id import get_runflow_root

        doc = load_config_clearance_rules(config_id)
        rid = (run_id or "").strip()
        day_code = (day or "").strip().lower()
        if not day_code:
            manifest = load_config_manifest(config_id)
            day_code = str(manifest.get("event_day") or "").strip().lower()
        if not rid or not day_code:
            return JSONResponse(
                content={
                    "ok": True,
                    "config_id": config_id,
                    "run_id": rid or None,
                    "day": day_code or None,
                    "steps": [],
                    "message": "Provide run_id and day (or package event_day) to preview timings.",
                    "rule_count": len(doc.get("rules") or []),
                    "rules": doc.get("rules") or [],
                }
            )
        report_path = (
            get_runflow_root() / "runs" / rid / locations_report_relpath(day_code)
        )
        rows: List[Dict[str, Any]] = []
        if report_path.is_file():
            import json as _json

            payload = _json.loads(report_path.read_text(encoding="utf-8"))
            rows = list(payload.get("locations") or [])
        playbook = build_static_playbook(doc, rows)
        playbook["config_id"] = config_id
        playbook["run_id"] = rid
        playbook["day"] = day_code
        playbook["report_found"] = report_path.is_file()
        return JSONResponse(content=playbook)
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to build clearance playbook")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to build playbook: {e}",
        )


@router.get("/api/config/packages/{config_id}/junctions")
async def api_load_config_junctions(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """Load junctions.json for a config package (Issue #817)."""
    require_auth(request)
    try:
        from app.core.config_package.junctions import load_config_junctions
        from app.utils.constants import JUNCTION_SEGMENT_PROXIMITY_M

        doc = load_config_junctions(config_id)
        return JSONResponse(
            content={
                "ok": True,
                "config_id": config_id,
                "proximity_m": JUNCTION_SEGMENT_PROXIMITY_M,
                **doc,
            }
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/api/config/packages/{config_id}/junctions")
async def api_save_config_junctions(
    request: Request,
    config_id: str,
    body: SaveConfigJunctionsRequest,
) -> JSONResponse:
    """Save junctions.json for a config package (Issue #817)."""
    require_auth(request)
    try:
        from app.core.config_package.junctions import (
            load_config_junctions,
            save_config_junctions,
        )

        payload = {
            "version": body.version or 1,
            "junctions": body.junctions or [],
            "updated": body.updated,
        }
        save_config_junctions(config_id, payload)
        doc = load_config_junctions(config_id)
        return JSONResponse(content={"ok": True, "config_id": config_id, **doc})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to save config package junctions")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save junctions: {e}",
        )


@router.post("/api/config/packages/{config_id}/junctions/nearby")
async def api_junction_nearby_segments(
    request: Request,
    config_id: str,
    body: JunctionNearbyRequest,
) -> JSONResponse:
    """List course segments whose start/end is within proximity of a pin (#817)."""
    require_auth(request)
    try:
        from app.core.config_package.junctions import find_nearby_segments
        from app.utils.constants import JUNCTION_SEGMENT_PROXIMITY_M

        nearby = find_nearby_segments(
            config_id, body.lat, body.lon, radius_m=body.radius_m
        )
        return JSONResponse(
            content={
                "ok": True,
                "config_id": config_id,
                "lat": body.lat,
                "lon": body.lon,
                "radius_m": (
                    body.radius_m
                    if body.radius_m is not None
                    else JUNCTION_SEGMENT_PROXIMITY_M
                ),
                "segments": nearby,
            }
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/api/config/packages/{config_id}/junctions/map-segments")
async def api_junction_map_segments(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """GeoJSON features for course segment legs (Junctions map, Issue #817)."""
    require_auth(request)
    try:
        from app.core.config_package.junctions import course_segment_line_features

        features = course_segment_line_features(config_id)
        return JSONResponse(
            content={
                "ok": True,
                "config_id": config_id,
                "type": "FeatureCollection",
                "features": features,
            }
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/api/config/packages/{config_id}/segment-library")
async def api_get_segment_library(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """Load segment library legs, recipes, and per-event km totals."""
    require_auth(request)
    try:
        state = get_package_segment_library_state(config_id)
        return JSONResponse(content={"ok": True, **state})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    """Load segment library legs, recipes, and per-event km totals."""
    require_auth(request)
    try:
        state = get_package_segment_library_state(config_id)
        return JSONResponse(content={"ok": True, **state})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/api/config/packages/{config_id}/segment-library/legs")
async def api_create_package_leg(
    request: Request,
    config_id: str,
    file: UploadFile = File(...),
    leg_label: str = Form(""),
    start_label: str = Form(""),
    end_label: str = Form(""),
    width_m: float = Form(3.0),
    schema: str = Form("on_course_open"),
    direction: str = Form("uni"),
    flow_type: str = Form("none"),
    flow_notes: str = Form(""),
    description: str = Form(""),
) -> JSONResponse:
    """Create a course leg from an uploaded GPX file."""
    require_auth(request)
    try:
        data = await file.read()
        if not data:
            raise ValueError("GPX file is empty")
        state = create_package_leg(
            config_id,
            data,
            file.filename or "leg.gpx",
            leg_label=leg_label,
            start_label=start_label,
            end_label=end_label,
            width_m=width_m,
            schema=schema,
            direction=direction,
            flow_type=flow_type,
            flow_notes=flow_notes,
            description=description,
        )
        return JSONResponse(content={"ok": True, **state})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/api/config/packages/{config_id}/segment-library/legs/{leg_id}/geometry")
async def api_update_package_leg_geometry(
    request: Request,
    config_id: str,
    leg_id: str,
    body: UpdateLegGeometryRequest,
) -> JSONResponse:
    """Save reshaped leg route (GPX track from edited coordinates)."""
    require_auth(request)
    try:
        state = update_package_leg_geometry(config_id, leg_id, body.coordinates)
        return JSONResponse(content={"ok": True, **state})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/api/config/packages/{config_id}/segment-library/export-legs")
async def api_export_all_package_legs(
    request: Request,
    config_id: str,
) -> Response:
    """Download a zip with every leg GPX track and JSON metadata."""
    require_auth(request)
    try:
        zip_bytes, filename = export_all_package_legs_zip(config_id)
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/api/config/packages/{config_id}/segment-library/legs/{leg_id}/export")
async def api_export_package_leg(
    request: Request,
    config_id: str,
    leg_id: str,
) -> Response:
    """Download a zip with the leg GPX track and JSON metadata (including locations)."""
    require_auth(request)
    try:
        zip_bytes, filename = export_package_leg_zip(config_id, leg_id)
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/api/config/packages/{config_id}/segment-library/legs/{leg_id}/geometry")
async def api_get_package_leg_geometry(
    request: Request,
    config_id: str,
    leg_id: str,
) -> JSONResponse:
    """GeoJSON LineString for one leg (map display)."""
    require_auth(request)
    try:
        from app.core.config_package.leg_library_resolver import (
            LEG_SOURCE_ORG,
            effective_leg_source,
        )
        from app.core.config_package.segment_recipes import (
            load_package_segment_manifest,
        )

        if (
            effective_leg_source(load_package_segment_manifest(config_id))
            == LEG_SOURCE_ORG
        ):
            feature = get_org_leg_line_geojson(leg_id)
        else:
            feature = get_leg_line_geojson(config_id, leg_id)
        return JSONResponse(content={"ok": True, "feature": feature})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/api/config/packages/{config_id}/segment-library/leg-geometries")
async def api_get_package_leg_geometries(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """GeoJSON FeatureCollection of all leg routes (legs map background layer)."""
    require_auth(request)
    try:
        from app.core.config_package.leg_library_resolver import (
            LEG_SOURCE_ORG,
            effective_leg_source,
        )
        from app.core.config_package.segment_recipes import (
            load_package_segment_manifest,
        )

        manifest = load_package_segment_manifest(config_id)
        if effective_leg_source(manifest) == LEG_SOURCE_ORG:
            features = get_all_org_leg_line_geojson()
        else:
            features = get_all_package_leg_line_geojson(config_id)
        return JSONResponse(
            content={"ok": True, "type": "FeatureCollection", "features": features}
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/api/config/packages/{config_id}/segment-library/sync-leg-locations")
async def api_sync_leg_locations_to_course(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """Merge leg map placements into course.json."""
    require_auth(request)
    try:
        from app.core.config_package.legs import merge_leg_locations_into_course

        merge_leg_locations_into_course(config_id)
        synced = True
        course = load_config_course(config_id)
        return JSONResponse(
            content={
                "ok": True,
                "synced": synced,
                "config_id": config_id,
                "course": course,
            }
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/api/config/packages/{config_id}/segment-library/leg-locations/remove")
async def api_remove_leg_location_from_manifest(
    request: Request,
    config_id: str,
    body: RemoveLegLocationRequest,
) -> JSONResponse:
    """Remove a leg placement from the library when deleted on the Course tab."""
    require_auth(request)
    try:
        remove_leg_location_from_manifest(config_id, body.leg_loc_key)
        reconcile_leg_locations_to_course(config_id)
        course = load_config_course(config_id)
        state = get_package_segment_library_state(config_id)
        return JSONResponse(
            content={
                "ok": True,
                "config_id": config_id,
                "course": course,
                "library": state,
            }
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/api/config/packages/{config_id}/segment-library/legs/{leg_id}")
async def api_update_package_leg(
    request: Request,
    config_id: str,
    leg_id: str,
    body: UpdateLegRequest,
) -> JSONResponse:
    """Update leg metadata and optional locations."""
    require_auth(request)
    try:
        fields = body.model_dump(exclude_unset=True)
        if "leg_label" in fields and fields["leg_label"] is not None:
            fields["seg_label"] = fields.pop("leg_label")
        state = update_package_leg(config_id, leg_id, fields)
        return JSONResponse(content={"ok": True, **state})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/api/config/packages/{config_id}/segment-library/legs/{leg_id}/gpx")
async def api_replace_package_leg_gpx(
    request: Request,
    config_id: str,
    leg_id: str,
    file: UploadFile = File(...),
) -> JSONResponse:
    """Replace GPX geometry for an existing leg."""
    require_auth(request)
    try:
        data = await file.read()
        if not data:
            raise ValueError("GPX file is empty")
        state = update_package_leg(
            config_id,
            leg_id,
            {},
            gpx_bytes=data,
            gpx_filename=file.filename or "leg.gpx",
        )
        return JSONResponse(content={"ok": True, **state})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/api/config/packages/{config_id}/segment-library/legs/{leg_id}")
async def api_delete_package_leg(
    request: Request,
    config_id: str,
    leg_id: str,
) -> JSONResponse:
    """Delete a leg and remove it from recipes."""
    require_auth(request)
    try:
        state = delete_package_leg(config_id, leg_id)
        return JSONResponse(content={"ok": True, **state})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/api/org/legs")
async def api_list_org_legs(request: Request) -> JSONResponse:
    """List legs in the org-level library (runflow/org/legs/)."""
    require_auth(request)
    try:
        legs = list_org_legs()
        return JSONResponse(content={"ok": True, "legs": legs, "leg_source": "org"})
    except Exception as e:
        logger.exception("Failed to list org legs")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list org legs: {e}",
        )


@router.get("/api/org/legs/state")
async def api_org_legs_state(request: Request) -> JSONResponse:
    """Full org leg library state for the global Legs hub UI."""
    require_auth(request)
    try:
        state = get_org_leg_library_state()
        return JSONResponse(content={"ok": True, **state})
    except Exception as e:
        logger.exception("Failed to load org leg library state")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to load org legs: {e}",
        )


@router.get("/api/org/legs/geometries")
async def api_org_legs_geometries(request: Request) -> JSONResponse:
    """GeoJSON features for every org leg (map background layer)."""
    require_auth(request)
    try:
        features = get_all_org_leg_line_geojson()
        return JSONResponse(content={"ok": True, "features": features})
    except Exception as e:
        logger.exception("Failed to load org leg geometries")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to load geometries: {e}",
        )


@router.get("/api/org/courses")
async def api_list_org_courses(
    request: Request,
    distance: Optional[str] = Query(None),
) -> JSONResponse:
    """List global named courses (runflow/org/courses/)."""
    require_auth(request)
    try:
        courses = list_org_courses(distance=distance)
        return JSONResponse(content={"ok": True, "courses": courses})
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/api/org/runners")
async def api_list_org_runners(request: Request) -> JSONResponse:
    """List immutable runner datasets (runflow/org/runners/)."""
    require_auth(request)
    try:
        datasets = list_runner_datasets()
        return JSONResponse(content={"ok": True, "datasets": datasets})
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/api/org/runners/events")
async def api_list_runner_import_events(request: Request) -> JSONResponse:
    """Active event catalog for Race Roster sheet mapping (Issue #957)."""
    require_auth(request)
    from app.core.baseline.raceroster_runners import active_event_choices

    return JSONResponse(content={"ok": True, "events": active_event_choices()})


@router.post("/api/org/runners/raceroster/inspect")
async def api_inspect_raceroster_workbook(
    request: Request,
    files: List[UploadFile] = File(...),
) -> JSONResponse:
    """List workbook sheets and suggested event mappings (Issue #957)."""
    require_auth(request)
    from app.core.baseline.raceroster_runners import (
        active_event_choices,
        list_workbook_sheets,
    )

    try:
        workbooks = []
        for upload in files:
            data = await upload.read()
            if not data:
                continue
            name = upload.filename or "results.xlsx"
            sheets = list_workbook_sheets(data)
            workbooks.append({"filename": name, "sheets": sheets})
        if not workbooks:
            raise ValueError("Upload at least one Race Roster .xlsx workbook")
        return JSONResponse(
            content={
                "ok": True,
                "workbooks": workbooks,
                "events": active_event_choices(),
            }
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to inspect Race Roster workbook")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to inspect workbook: {e}",
        )


@router.post("/api/org/runners/raceroster/preview")
async def api_preview_raceroster_import(
    request: Request,
    sheet_event_map: str = Form(...),
    files: List[UploadFile] = File(...),
) -> JSONResponse:
    """Preview Race Roster → runner conversion without writing (Issue #957)."""
    require_auth(request)
    import json as _json

    try:
        try:
            mapping = _json.loads(sheet_event_map)
        except _json.JSONDecodeError as exc:
            raise ValueError(f"sheet_event_map must be JSON: {exc}") from exc
        if not isinstance(mapping, dict):
            raise ValueError("sheet_event_map must be a JSON object")
        workbooks = []
        for upload in files:
            data = await upload.read()
            if not data:
                continue
            workbooks.append((upload.filename or "results.xlsx", data))
        preview = preview_raceroster_import(workbooks, mapping)
        return JSONResponse(content={"ok": True, **preview})
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to preview Race Roster import")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to preview Race Roster import: {e}",
        )


@router.post("/api/org/runners/raceroster")
async def api_create_raceroster_dataset(
    request: Request,
    label: str = Form(...),
    description: str = Form(""),
    sheet_event_map: str = Form(...),
    files: List[UploadFile] = File(...),
) -> JSONResponse:
    """Create a runner dataset from Race Roster workbooks (Issue #957)."""
    require_auth(request)
    import json as _json

    try:
        try:
            mapping = _json.loads(sheet_event_map)
        except _json.JSONDecodeError as exc:
            raise ValueError(f"sheet_event_map must be JSON: {exc}") from exc
        if not isinstance(mapping, dict):
            raise ValueError("sheet_event_map must be a JSON object")
        workbooks = []
        for upload in files:
            data = await upload.read()
            if not data:
                continue
            workbooks.append((upload.filename or "results.xlsx", data))
        dataset = create_raceroster_dataset(
            label, workbooks, mapping, description=description
        )
        return JSONResponse(content={"ok": True, "dataset": dataset})
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to create Race Roster dataset")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create Race Roster dataset: {e}",
        )


@router.post("/api/org/runners")
async def api_create_org_runner_dataset(
    request: Request,
    label: str = Form(...),
    description: str = Form(""),
    files: List[UploadFile] = File(...),
) -> JSONResponse:
    """Import actuals as a new immutable runner dataset (CSV upload)."""
    require_auth(request)
    try:
        uploads = []
        for upload in files:
            data = await upload.read()
            if not data:
                continue
            uploads.append((upload.filename or "runners.csv", data))
        dataset = create_runner_dataset(label, uploads, description=description)
        return JSONResponse(content={"ok": True, "dataset": dataset})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to create runner dataset")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create runner dataset: {e}",
        )


@router.post("/api/org/runners/combine")
async def api_combine_org_runner_datasets(
    request: Request,
    body: CombineRunnerDatasetsRequest,
) -> JSONResponse:
    """Copy event files from two or more datasets into a new dataset (Issue #975)."""
    require_auth(request)
    try:
        dataset = combine_runner_datasets(
            body.label,
            body.dataset_ids,
            description=body.description,
        )
        return JSONResponse(content={"ok": True, "dataset": dataset})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to combine runner datasets")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to combine runner datasets: {e}",
        )


@router.get("/api/org/runners/{dataset_id}")
async def api_get_org_runner_dataset(
    request: Request,
    dataset_id: str,
) -> JSONResponse:
    """Load one runner dataset."""
    require_auth(request)
    try:
        dataset = load_runner_dataset(dataset_id)
        dataset["used_by"] = packages_using_dataset(dataset_id)
        return JSONResponse(content={"ok": True, "dataset": dataset})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/api/org/runners/{dataset_id}/files/{filename}")
async def api_download_org_runner_file(
    request: Request,
    dataset_id: str,
    filename: str,
) -> FileResponse:
    """Download one stored ``{event}_runners.csv`` from a dataset (Issue #977)."""
    require_auth(request)
    try:
        path = dataset_runner_file(dataset_id, filename)
        return FileResponse(path, filename=path.name, media_type="text/csv")
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.patch("/api/org/runners/{dataset_id}")
async def api_update_org_runner_dataset(
    request: Request,
    dataset_id: str,
    body: UpdateRunnerDatasetRequest,
) -> JSONResponse:
    """Update dataset label/description (Issue #958)."""
    require_auth(request)
    try:
        if body.label is None and body.description is None:
            raise ValueError("Provide label and/or description")
        dataset = update_runner_dataset_metadata(
            dataset_id, label=body.label, description=body.description
        )
        return JSONResponse(content={"ok": True, "dataset": dataset})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/api/org/runners/{dataset_id}/archive")
async def api_archive_org_runner_dataset(
    request: Request,
    dataset_id: str,
    body: ArchiveRunnerDatasetRequest,
) -> JSONResponse:
    """Archive or restore a runner dataset (Issue #958)."""
    require_auth(request)
    try:
        dataset = set_runner_dataset_archived(dataset_id, body.archived)
        return JSONResponse(content={"ok": True, "dataset": dataset})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/api/org/runners/{dataset_id}")
async def api_delete_org_runner_dataset(
    request: Request,
    dataset_id: str,
) -> JSONResponse:
    """Delete a runner dataset when unused (Issue #958)."""
    require_auth(request)
    try:
        result = delete_runner_dataset(dataset_id)
        return JSONResponse(content={"ok": True, **result})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/api/org/runners/{dataset_id}/scenarios/preview")
async def api_preview_org_runner_scenario(
    request: Request,
    dataset_id: str,
    body: PreviewRunnerScenarioRequest,
) -> JSONResponse:
    """Dry-run scenario generation (Issue #958)."""
    require_auth(request)
    try:
        preview = preview_scenario_dataset(
            dataset_id, control_variables=body.control_variables
        )
        return JSONResponse(content={"ok": True, **preview})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to preview runner scenario")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to preview runner scenario: {e}",
        )


@router.post("/api/org/runners/{dataset_id}/scenarios")
async def api_create_org_runner_scenario(
    request: Request,
    dataset_id: str,
    body: CreateRunnerScenarioRequest,
) -> JSONResponse:
    """Create a new dataset by applying control variables to a source dataset."""
    require_auth(request)
    try:
        dataset = create_scenario_dataset(
            dataset_id,
            label=body.label,
            description=body.description,
            control_variables=body.control_variables,
        )
        return JSONResponse(content={"ok": True, "dataset": dataset})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to create runner scenario dataset")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create runner scenario: {e}",
        )


@router.post("/api/org/courses")
async def api_save_org_course(
    request: Request,
    body: SaveNamedCourseRequest,
) -> JSONResponse:
    """Save a global named course (snapshot org legs + frozen exports)."""
    require_auth(request)
    try:
        result = save_org_course(
            name=body.name,
            distance=body.distance,
            recipe=body.recipe,
            course_id=body.course_id,
            overwrite=body.overwrite,
        )
        return JSONResponse(content=result)
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to save org course")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save course: {e}",
        )


@router.put("/api/org/courses/{course_id}")
async def api_update_org_course(
    request: Request,
    course_id: str,
    body: UpdateOrgCourseRequest,
) -> JSONResponse:
    """Update a saved org course recipe and rebuild frozen exports."""
    require_auth(request)
    try:
        result = update_org_course(
            course_id,
            recipe=body.recipe,
            name=body.name,
        )
        return JSONResponse(content=result)
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to update org course")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update course: {e}",
        )


@router.delete("/api/org/courses/{course_id}")
async def api_delete_org_course(request: Request, course_id: str) -> JSONResponse:
    """Delete a global named course."""
    require_auth(request)
    try:
        result = delete_org_course(course_id)
        return JSONResponse(content=result)
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/api/org/courses/{course_id}/preview")
async def api_org_course_route_preview(
    request: Request,
    course_id: str,
) -> JSONResponse:
    """Stitched GPX route for a saved org course (Courses hub map preview)."""
    require_auth(request)
    try:
        preview = get_org_course_route_preview(course_id)
        return JSONResponse(content={"ok": True, **preview})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to load org course route preview")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to load course preview: {e}",
        )


@router.post("/api/org/legs/upload")
async def api_upload_org_legs(
    request: Request,
    files: List[UploadFile] = File(...),
) -> JSONResponse:
    """Import GPX (+ optional leg export JSON) into the org leg library."""
    require_auth(request)
    try:
        uploads = []
        for f in files:
            data = await f.read()
            if data:
                uploads.append((f.filename or "leg.gpx", data))
        state = import_gpx_files_to_org_library(uploads)
        return JSONResponse(content={"ok": True, **state})
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/api/org/legs")
async def api_create_org_leg(
    request: Request,
    file: UploadFile = File(...),
    leg_label: str = Form(""),
    start_label: str = Form(""),
    end_label: str = Form(""),
    width_m: float = Form(3.0),
    schema: str = Form("on_course_open"),
    direction: str = Form("uni"),
    flow_type: str = Form("none"),
    flow_notes: str = Form(""),
    description: str = Form(""),
) -> JSONResponse:
    """Create an org library leg from uploaded GPX."""
    require_auth(request)
    try:
        data = await file.read()
        if not data:
            raise ValueError("GPX file is empty")
        state = create_org_leg(
            data,
            file.filename or "leg.gpx",
            leg_label=leg_label,
            start_label=start_label,
            end_label=end_label,
            width_m=width_m,
            schema=schema,
            direction=direction,
            flow_type=flow_type,
            flow_notes=flow_notes,
            description=description,
        )
        return JSONResponse(content={"ok": True, **state})
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


class CreateDrawnLegRequest(BaseModel):
    """Issue #789: create a leg from coordinates drawn on the map."""

    coordinates: List[List[float]] = Field(
        ...,
        min_length=2,
        description="Drawn vertices as [lon, lat] in order",
    )
    leg_label: str = ""
    start_label: str = ""
    end_label: str = ""
    width_m: float = 3.0
    schema: str = "on_course_open"
    direction: str = "uni"
    flow_type: str = "none"
    flow_notes: str = ""
    description: str = ""


@router.post("/api/org/legs/draw")
async def api_create_org_leg_from_draw(
    request: Request,
    body: CreateDrawnLegRequest,
) -> JSONResponse:
    """Create an org library leg from a route drawn on the map (Issue #789)."""
    require_auth(request)
    try:
        state = create_org_leg_from_coordinates(
            body.coordinates,
            leg_label=body.leg_label,
            start_label=body.start_label,
            end_label=body.end_label,
            width_m=body.width_m,
            schema=body.schema,
            direction=body.direction,
            flow_type=body.flow_type,
            flow_notes=body.flow_notes,
            description=body.description,
        )
        return JSONResponse(content={"ok": True, **state})
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


class CopyOrgLegRequest(BaseModel):
    """Optional overrides when duplicating an org leg."""

    leg_label: str = ""
    reverse: bool = False


class CopySplitOrgLegRequest(BaseModel):
    """Split point on the source route for copy/split."""

    lat: float
    lon: float


class CopyOrgLegLocationsRequest(BaseModel):
    """Copy location pins from another org leg."""

    source_leg_id: str
    replace: bool = True


class MoveOrgLegLocationRequest(BaseModel):
    """Move one location pin onto another org leg."""

    target_leg_id: str


@router.post("/api/org/legs/{leg_id}/copy")
async def api_copy_org_leg(
    request: Request,
    leg_id: str,
    body: CopyOrgLegRequest = CopyOrgLegRequest(),
) -> JSONResponse:
    """Duplicate an org library leg (GPX, metadata, and locations) with a new id."""
    require_auth(request)
    try:
        payload = body
        state = copy_org_leg(
            leg_id, leg_label=payload.leg_label, reverse=payload.reverse
        )
        return JSONResponse(content={"ok": True, **state})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/api/org/legs/{leg_id}/copy-split")
async def api_copy_split_org_leg(
    request: Request,
    leg_id: str,
    body: CopySplitOrgLegRequest,
) -> JSONResponse:
    """Copy an org leg and split the copy at a chosen route point. Source is unchanged."""
    require_auth(request)
    try:
        state = copy_split_org_leg(leg_id, split_lat=body.lat, split_lon=body.lon)
        return JSONResponse(content={"ok": True, **state})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/api/org/legs/{leg_id}/copy-locations")
async def api_copy_org_leg_locations(
    request: Request,
    leg_id: str,
    body: CopyOrgLegLocationsRequest,
) -> JSONResponse:
    """Copy location pins from another org library leg onto this leg."""
    require_auth(request)
    try:
        state = copy_org_leg_locations(
            leg_id,
            body.source_leg_id,
            replace=body.replace,
        )
        return JSONResponse(content={"ok": True, **state})
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/api/org/legs/{leg_id}/locations/{loc_index}/move")
async def api_move_org_leg_location(
    request: Request,
    leg_id: str,
    loc_index: int,
    body: MoveOrgLegLocationRequest,
) -> JSONResponse:
    """Move one location pin from this org leg onto another org leg."""
    require_auth(request)
    try:
        state = move_org_leg_location(leg_id, loc_index, body.target_leg_id)
        return JSONResponse(content={"ok": True, **state})
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/api/org/legs/{leg_id}")
async def api_update_org_leg(
    request: Request,
    leg_id: str,
    body: UpdateLegRequest,
) -> JSONResponse:
    """Update org leg metadata and locations."""
    require_auth(request)
    try:
        fields = body.model_dump(exclude_unset=True)
        if "leg_label" in fields and fields["leg_label"] is not None:
            fields["seg_label"] = fields.pop("leg_label")
        state = update_org_leg(leg_id, fields)
        return JSONResponse(content={"ok": True, **state})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/api/org/legs/{leg_id}")
async def api_delete_org_leg(request: Request, leg_id: str) -> JSONResponse:
    """Delete one leg from the org library."""
    require_auth(request)
    try:
        state = delete_org_leg(leg_id)
        return JSONResponse(content={"ok": True, **state})
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/api/org/legs/{leg_id}/gpx")
async def api_replace_org_leg_gpx(
    request: Request,
    leg_id: str,
    file: UploadFile = File(...),
) -> JSONResponse:
    """Replace GPX geometry for an org library leg."""
    require_auth(request)
    try:
        data = await file.read()
        if not data:
            raise ValueError("GPX file is empty")
        state = update_org_leg(
            leg_id, {}, gpx_bytes=data, gpx_filename=file.filename or "leg.gpx"
        )
        return JSONResponse(content={"ok": True, **state})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/api/org/legs/{leg_id}/geometry")
async def api_org_leg_geometry(request: Request, leg_id: str) -> JSONResponse:
    """GeoJSON LineString for one org leg."""
    require_auth(request)
    try:
        feature = get_org_leg_line_geojson(leg_id)
        return JSONResponse(content={"ok": True, "feature": feature})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/api/org/legs/{leg_id}/geometry")
async def api_update_org_leg_geometry(
    request: Request,
    leg_id: str,
    body: UpdateLegGeometryRequest,
) -> JSONResponse:
    """Save reshaped or trimmed org leg route (GPX track from edited coordinates)."""
    require_auth(request)
    try:
        state = update_org_leg_geometry(leg_id, body.coordinates)
        return JSONResponse(content={"ok": True, **state})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/api/config/packages/{config_id}/segment-library/legs/{leg_id}/publish-to-org"
)
async def api_publish_leg_to_org_library(
    request: Request,
    config_id: str,
    leg_id: str,
) -> JSONResponse:
    """Publish one package leg to the org-level leg library."""
    require_auth(request)
    try:
        result = publish_package_leg_to_org_library(config_id, leg_id)
        return JSONResponse(content={"ok": True, **result})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/api/config/packages/{config_id}/segment-library/import-org-leg/{org_leg_id}"
)
async def api_import_org_leg(
    request: Request,
    config_id: str,
    org_leg_id: str,
) -> JSONResponse:
    """Copy one org-library leg into the package segment library."""
    require_auth(request)
    try:
        state = import_org_leg_to_package(config_id, org_leg_id)
        return JSONResponse(content={"ok": True, **state})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/api/config/packages/{config_id}/segment-library/seed-reference")
async def api_seed_reference_segment_library(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """Copy built-in reference leg library into the package (dev / bootstrap)."""
    require_auth(request)
    try:
        state = seed_reference_segment_library(config_id)
        return JSONResponse(content={"ok": True, **state})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/api/config/packages/{config_id}/segment-library/upload")
async def api_upload_segment_library_gpx(
    request: Request,
    config_id: str,
    files: List[UploadFile] = File(...),
) -> JSONResponse:
    """Upload GPX files and optional runflow leg export JSON (locations + metadata)."""
    require_auth(request)
    try:
        uploads = []
        for uf in files:
            data = await uf.read()
            uploads.append((uf.filename or "leg.gpx", data))
        state = import_gpx_files_to_library(config_id, uploads)
        return JSONResponse(content={"ok": True, **state})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/api/config/packages/{config_id}/segment-library/recipes")
async def api_save_segment_recipes(
    request: Request,
    config_id: str,
    body: SaveSegmentRecipesRequest,
) -> JSONResponse:
    """Save recipe order grid; optionally apply to course and export segments.csv."""
    require_auth(request)
    try:
        state = save_package_recipes(config_id, {}, order_by_event=body.order_by_event)
        result: Dict[str, Any] = {"ok": True, "library": state}
        if body.export_csv:
            apply_result = apply_package_recipes(config_id, export_csv=True)
            result["apply"] = apply_result
            course = load_config_course(config_id)
            result["course"] = course
        return JSONResponse(content=result)
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to save segment recipes")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save recipes: {e}",
        )


@router.post("/api/config/packages/{config_id}/segment-library/apply")
async def api_apply_segment_recipes(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """Apply saved recipes to course.json and export segments.csv."""
    require_auth(request)
    try:
        result = apply_package_recipes(config_id, export_csv=True)
        course = load_config_course(config_id)
        return JSONResponse(content={"ok": True, **result, "course": course})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to apply segment recipes")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to apply recipes: {e}",
        )


@router.get("/api/config/packages/{config_id}/assigned-courses")
async def api_get_package_assigned_courses(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """Get which global courses are assigned to each package distance."""
    require_auth(request)
    try:
        result = get_package_course_assignments(config_id)
        return JSONResponse(content={"ok": True, **result})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/api/config/packages/{config_id}/assigned-courses")
async def api_set_package_assigned_courses(
    request: Request,
    config_id: str,
    body: AssignPackageCoursesRequest,
) -> JSONResponse:
    """Assign one global course per distance for this race configuration."""
    require_auth(request)
    try:
        result = set_package_course_assignments(config_id, body.assigned_courses)
        return JSONResponse(content={"ok": True, **result})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/api/config/packages/{config_id}/build-race-exports")
async def api_build_package_race_exports(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """
    Build multi-distance package-root exports from assigned global courses
    (segments.csv, flow.csv, locations.csv, event GPX) for v2 analyze.
    """
    require_auth(request)
    try:
        result = build_package_race_exports(config_id)
        return JSONResponse(content=result)
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to build race exports")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to build race exports: {e}",
        )


@router.get("/api/config/packages/{config_id}/analyze-setup")
async def api_get_package_analyze_setup(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """Package events and suggested start times for the run-analysis dialog."""
    require_auth(request)
    from app.core.config_package.package_analysis import get_package_analyze_setup

    try:
        setup = get_package_analyze_setup(config_id)
        return JSONResponse(content={"ok": True, **setup})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/api/config/packages/{config_id}/run-analysis")
async def api_run_package_analysis(
    request: Request,
    config_id: str,
    background_tasks: BackgroundTasks,
    body: RunPackageAnalysisRequest,
) -> JSONResponse:
    """
    Start v2 analysis using this package folder as data_dir.

    Requires explicit start times and durations for every package event.
    """
    require_auth(request)
    from app.core.config_package.package_analysis import build_package_analyze_payload
    from app.core.v2.analysis_submit import submit_v2_analysis

    try:
        event_schedules = [ev.model_dump() for ev in body.events]
        payload = build_package_analyze_payload(
            config_id,
            event_schedules=event_schedules,
            description=body.description,
            enable_audit=body.enable_audit,
        )
        result = submit_v2_analysis(payload, background_tasks)
        if isinstance(result, JSONResponse):
            return result
        return JSONResponse(
            content={"ok": True, **result.model_dump(), "payload": payload}
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to start package analysis")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start analysis: {e}",
        )


@router.get(
    "/api/config/packages/{config_id}/segment-library/events/{event_id}/preview"
)
async def api_event_route_preview(
    request: Request,
    config_id: str,
    event_id: str,
) -> JSONResponse:
    """Stitched GPX route for one event (Course tab map preview)."""
    require_auth(request)
    try:
        preview = get_event_route_preview(config_id, event_id)
        return JSONResponse(content={"ok": True, **preview})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to load event route preview")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to load route preview: {e}",
        )


@router.post("/api/config/packages/{config_id}/export/segments")
async def api_export_config_package_segments(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """Export segments.csv, locations.csv, flow.csv, and per-event GPX from package."""
    require_auth(request)
    try:
        result = export_config_package_segments(config_id)
        return JSONResponse(content={"ok": True, **result})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to export config package segments")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to export segments: {e}",
        )


@router.get("/api/org/settings")
async def api_get_org_settings(request: Request) -> JSONResponse:
    """Org Settings catalog SSOT for Build/Plan (Issue #966)."""
    require_auth(request)
    from app.core.config_package.org_settings import org_settings_api_payload

    return JSONResponse(content={"ok": True, **org_settings_api_payload()})


@router.patch("/api/org/settings")
async def api_patch_org_settings(
    request: Request,
    body: OrgSettingsPatchRequest,
) -> JSONResponse:
    """Update org Settings (resource types, timezone). Packages assemble-only."""
    require_auth(request)
    from app.core.config_package.org_settings import (
        org_settings_api_payload,
        save_org_settings,
    )

    try:
        patch: Dict[str, Any] = {}
        if body.resources is not None:
            patch["resources"] = [r.model_dump() for r in body.resources]
        if body.display_timezone is not None:
            patch["display_timezone"] = body.display_timezone
        if body.events is not None:
            patch["events"] = [event.model_dump() for event in body.events]
        save_org_settings(patch)
        return JSONResponse(content={"ok": True, **org_settings_api_payload()})
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to save org settings")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save org settings: {e}",
        )


@router.put("/api/config/packages/{config_id}/resources")
async def api_save_package_resources(
    request: Request,
    config_id: str,
    body: SavePackageResourcesRequest,
) -> JSONResponse:
    """Deprecated: resource types are org Settings (#966). Kept for legacy packages."""
    require_auth(request)
    try:
        payload = [r.model_dump() for r in body.resources]
        result = save_config_package_resources(config_id, payload)
        return JSONResponse(content={"ok": True, **result})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to save package resources")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save resources: {e}",
        )


@router.post("/api/config/packages/{config_id}/locations/suggest-events")
async def api_suggest_location_events(
    request: Request,
    config_id: str,
    body: SuggestLocationEventsRequest,
) -> JSONResponse:
    """Suggest full/half/10k/elite/open flags from seg_id and course segments."""
    require_auth(request)
    try:
        course = load_config_course(config_id)
        segments = course.get("segments") or []
        loc: Optional[Dict[str, Any]] = body.location
        if loc is None:
            if body.location_index is None:
                raise ValueError("location_index or location is required")
            locations = course.get("locations") or []
            if body.location_index >= len(locations):
                raise ValueError("location_index out of range")
            loc = locations[body.location_index]
        flags, rationale = suggest_location_events(loc, segments)
        return JSONResponse(
            content={
                "ok": True,
                "events": flags,
                "rationale": rationale,
            }
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to suggest location events")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to suggest events: {e}",
        )


@router.get("/api/config/packages/{config_id}/files")
async def api_list_package_files(
    request: Request,
    config_id: str,
    extension: Optional[str] = Query(None),
) -> JSONResponse:
    """List files in a config package (for Runners tab, etc.)."""
    require_auth(request)
    try:
        package_path = resolve_config_package_path(config_id)
        files: List[str] = []
        for path in sorted(package_path.iterdir()):
            if not path.is_file():
                continue
            if extension:
                ext = extension.lower().lstrip(".")
                if path.suffix.lower() != f".{ext}":
                    continue
            files.append(path.name)
        return JSONResponse(
            content={"ok": True, "config_id": config_id, "files": files}
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/api/config/packages/{config_id}/runner-datasets")
async def api_get_package_runner_datasets(
    request: Request,
    config_id: str,
) -> JSONResponse:
    """Compatible runner datasets plus current package assignment."""
    require_auth(request)
    try:
        assignment = get_package_runner_assignment(config_id)
        return JSONResponse(content={"ok": True, **assignment})
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/api/config/packages/{config_id}/runner-dataset")
async def api_assign_package_runner_dataset(
    request: Request,
    config_id: str,
    body: AssignRunnerDatasetRequest,
) -> JSONResponse:
    """Atomically assign a compatible runner dataset and freeze required CSVs."""
    require_auth(request)
    try:
        result = assign_runner_dataset(config_id, body.dataset_id)
        package_path = resolve_config_package_path(config_id)
        return JSONResponse(
            content={
                "ok": True,
                **result,
                "readiness": package_readiness(package_path),
            }
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to assign runner dataset")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to assign runner dataset: {e}",
        )


@router.post("/api/config/packages/{config_id}/import-runners")
async def api_import_runners(
    request: Request,
    config_id: str,
    body: ImportRunnersRequest,
) -> JSONResponse:
    """Copy *_runners.csv files from another config package into this package."""
    require_auth(request)
    try:
        copied = import_runner_files_from_package(
            config_id,
            body.source_config_id,
            body.files or None,
        )
        package_path = resolve_config_package_path(config_id)
        return JSONResponse(
            content={
                "ok": True,
                "config_id": config_id,
                "source_config_id": body.source_config_id.strip(),
                "copied_files": copied,
                "readiness": package_readiness(package_path),
            }
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to import runner files")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to import runner files: {e}",
        )


@router.post("/api/config/packages/{config_id}/upload-runners")
async def api_upload_runners(
    request: Request,
    config_id: str,
    files: List[UploadFile] = File(...),
) -> JSONResponse:
    """Upload validated ``*_runners.csv`` files into this config package."""
    require_auth(request)
    try:
        uploads = []
        for upload in files:
            data = await upload.read()
            if not data:
                continue
            uploads.append((upload.filename or "runners.csv", data))
        saved = upload_runner_files_to_package(config_id, uploads)
        package_path = resolve_config_package_path(config_id)
        return JSONResponse(
            content={
                "ok": True,
                "config_id": config_id,
                "saved_files": saved,
                "readiness": package_readiness(package_path),
            }
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to upload runner files")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to upload runner files: {e}",
        )
