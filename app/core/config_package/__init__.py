"""
Race configuration packages under runflow/config/{config_id}/.

Issue #756: UUID config_id + manifest (config.json) + course.json workspace.
Issue #757: load/save course.json via config package APIs.
Issue #758: export segments.csv from course.json into config package.
"""

from app.core.config_package.runner_datasets import (
    assign_runner_dataset,
    assign_runner_dataset_or_delete_package,
    combine_runner_datasets,
    create_runner_dataset,
    create_scenario_dataset,
    dataset_runner_file,
    get_package_runner_assignment,
    list_compatible_runner_datasets,
    list_runner_datasets,
    load_runner_dataset,
)
from app.core.config_package.storage import (
    append_package_index,
    create_config_package,
    default_course_json,
    delete_config_package,
    export_config_package_segments,
    get_config_root,
    import_runner_files_from_package,
    list_config_packages,
    load_config_course,
    load_config_manifest,
    package_readiness,
    resolve_config_package_path,
    save_config_course,
    save_config_manifest,
    save_config_package_resources,
    update_config_package_metadata,
    upload_runner_files_to_package,
    validate_config_course_data,
    validate_config_id,
)

__all__ = [
    "append_package_index",
    "assign_runner_dataset",
    "assign_runner_dataset_or_delete_package",
    "combine_runner_datasets",
    "create_config_package",
    "create_runner_dataset",
    "create_scenario_dataset",
    "dataset_runner_file",
    "get_package_runner_assignment",
    "list_compatible_runner_datasets",
    "list_runner_datasets",
    "load_runner_dataset",
    "default_course_json",
    "delete_config_package",
    "export_config_package_segments",
    "get_config_root",
    "import_runner_files_from_package",
    "list_config_packages",
    "load_config_course",
    "load_config_manifest",
    "package_readiness",
    "resolve_config_package_path",
    "save_config_course",
    "save_config_manifest",
    "save_config_package_resources",
    "update_config_package_metadata",
    "upload_runner_files_to_package",
    "validate_config_course_data",
    "validate_config_id",
]
