from enum import Enum
from typing import Annotated, Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from autosubmit_api.auth import auth_token_dependency
from autosubmit_api.config.config_file import read_config_file
from autosubmit_api.logger import logger
from autosubmit_api.repositories.runner_processes import (
    create_runner_processes_repository,
)
from autosubmit_api.runners.module_loaders import get_module_loader
from autosubmit_api.runners.runner_config import (
    get_runner_extra_params,
    process_profile,
)
from autosubmit_api.runners.runner_factory import get_runner, get_runner_from_expid

router = APIRouter()


@router.get("/configuration/ssh-public-keys", name="Get SSH public keys of the API")
def get_ssh_public_keys(
    user_id: Optional[str] = Depends(auth_token_dependency()),
) -> List[str]:
    """Get the SSH public keys from the configuration file."""
    config = read_config_file()
    ssh_keys = config.get("RUNNER_CONFIGURATION", {}).get("SSH_PUBLIC_KEYS", [])

    if not isinstance(ssh_keys, list):
        ssh_keys = []

    return ssh_keys


@router.get("/configuration/profiles", name="Get runner configuration profiles")
def get_runner_configuration_profiles(
    user_id: Optional[str] = Depends(auth_token_dependency()),
) -> Dict[str, Any]:
    """Get the runner configuration profiles from the configuration file."""
    config = read_config_file()
    profiles = config.get("RUNNER_CONFIGURATION", {}).get("PROFILES", {})

    if not isinstance(profiles, dict):
        profiles = {}

    return profiles


@router.get("/configuration/endpoints", name="Get runner configuration endpoints")
def get_runner_configuration_endpoints(
    user_id: Optional[str] = Depends(auth_token_dependency()),
) -> Dict[str, Any]:
    """Get the runner configuration endpoints from the configuration file."""
    config = read_config_file()
    endpoints = config.get("RUNNER_CONFIGURATION", {}).get("ENDPOINTS", {})
    if not isinstance(endpoints, dict):
        endpoints = {}

    default_endpoints = {
        "SET_JOB_STATUS": {"ENABLED": True},
        "CREATE_EXPERIMENT": {"ENABLED": True},
        "RUNNER_RUN": {"ENABLED": True},
    }

    merged_endpoints = {}
    for key in set(default_endpoints.keys()):
        merged_endpoints[key] = {**default_endpoints[key], **endpoints.get(key, {})}

    return merged_endpoints


class RunnerEndpointBody(BaseModel):
    profile_name: Annotated[
        str,
        Field(description="Name of the runner profile defined in the configuration."),
    ]
    profile_params: Annotated[
        Optional[Dict[str, Any]],
        Field(description="Parameters that override the selected profile."),
    ] = None
    command_params: Annotated[
        Optional[Dict[str, Any]],
        Field(description="Parameters passed to the runner command."),
    ] = None


class SetJobStatusCmdParams(BaseModel):
    job_names_list: Annotated[
        Optional[list[str]],
        Field(description="Jobs whose status is set. Omit to use the filters."),
    ] = None
    final_status: Annotated[
        Optional[str], Field(description="Status assigned to the selected jobs.")
    ] = None
    filter_chunks: Annotated[Optional[str], Field(description="Chunk filter.")] = None
    filter_status: Annotated[
        Optional[str], Field(description="Current-status filter.")
    ] = None
    filter_type: Annotated[Optional[str], Field(description="Job type filter.")] = None
    filter_type_chunk: Annotated[
        Optional[str], Field(description="Chunk type filter.")
    ] = None
    filter_type_chunk_split: Annotated[
        Optional[str], Field(description="Split type filter.")
    ] = None
    check_wrapper: Annotated[
        bool, Field(description="Check the wrapper status as well.")
    ] = False
    update_version: Annotated[
        bool, Field(description="Update the experiment version after the change.")
    ] = False


class SetJobStatusBody(RunnerEndpointBody):
    expid: Annotated[str, Field(description="Experiment identifier.")]
    command_params: Annotated[  # type: ignore[assignment]
        SetJobStatusCmdParams,
        Field(description="Parameters passed to the runner command."),
    ]


class RunnerEndpointsCategory(str, Enum):
    SET_JOB_STATUS = "SET_JOB_STATUS"
    CREATE_EXPERIMENT = "CREATE_EXPERIMENT"
    RUNNER_RUN = "RUNNER_RUN"
    UPDATE_EXPERIMENT_DETAILS = "UPDATE_EXPERIMENT_DETAILS"


def _endpoint_enabled(endpoint_name: str) -> bool:
    config = read_config_file()
    endpoints = config.get("RUNNER_CONFIGURATION", {}).get("ENDPOINTS", {})
    endpoint_config = endpoints.get(endpoint_name, {})
    return endpoint_config.get("ENABLED", True)


@router.post("/command/set-job-status", name="Set job status for an experiment")
async def set_job_status(
    body: SetJobStatusBody,
    user_id: Optional[str] = Depends(auth_token_dependency()),
) -> Dict[str, Any]:
    """Set the job status for an experiment using the specified runner profile."""
    if not _endpoint_enabled(RunnerEndpointsCategory.SET_JOB_STATUS.value):
        raise HTTPException(
            status_code=403,
            detail="The set-job-status endpoint is currently disabled.",
        )

    expid = body.expid
    command_params = body.command_params

    try:
        profile = process_profile(body.profile_name, body.profile_params)
        logger.debug(
            f"Processing profile: {body.profile_name}. Profile data: {profile}"
        )

        runner_type = profile["RUNNER_TYPE"]
        module_loader_type = profile["MODULE_LOADER_TYPE"]
        modules = profile.get("MODULES")

        runner_extra_params = get_runner_extra_params(profile)

        module_loader = get_module_loader(module_loader_type, modules)
        runner = get_runner(runner_type, module_loader, **runner_extra_params)
        await runner.set_job_status(
            expid,
            **command_params.model_dump(),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to set job status for experiment {expid}: {exc}",
        )

    return {
        "message": f"Job status for experiment {expid} set successfully.",
    }


class RunExperimentBody(RunnerEndpointBody):
    expid: Annotated[str, Field(description="Experiment identifier.")]


@router.post("/command/run-experiment", name="Run an experiment")
async def run_experiment(
    body: RunExperimentBody,
    user_id: Optional[str] = Depends(auth_token_dependency()),
) -> Dict[str, Any]:
    """Run an experiment using the specified runner profile."""
    if not _endpoint_enabled(RunnerEndpointsCategory.RUNNER_RUN.value):
        raise HTTPException(
            status_code=403,
            detail="The run-experiment endpoint is currently disabled.",
        )

    expid = body.expid

    logger.info(f"Starting experiment {expid} using profile {body.profile_name}")

    try:
        profile = process_profile(body.profile_name, body.profile_params)
        logger.debug(
            f"Processing profile: {body.profile_name}. Profile data: {profile}"
        )

        runner_type = profile["RUNNER_TYPE"]
        module_loader_type = profile["MODULE_LOADER_TYPE"]
        modules = profile.get("MODULES")

        runner_extra_params = get_runner_extra_params(profile)

        module_loader = get_module_loader(module_loader_type, modules)
        runner = get_runner(runner_type, module_loader, **runner_extra_params)
        await runner.run(expid)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to run experiment {expid}: {exc}",
        )

    return {
        "message": f"Experiment {expid} started successfully.",
    }


class GetRunnerRunStatusBody(BaseModel):
    expid: Annotated[str, Field(description="Experiment identifier.")]


@router.post(
    "/command/get-runner-run-status", name="Get runner run status for an experiment"
)
async def get_runner_run_status(
    body: GetRunnerRunStatusBody,
    user_id: Optional[str] = Depends(auth_token_dependency()),
) -> Dict[str, Any]:
    """Get the status of the runner run for a given experiment ID."""
    if not _endpoint_enabled(RunnerEndpointsCategory.RUNNER_RUN.value):
        raise HTTPException(
            status_code=403,
            detail="The get-runner-run-status endpoint is currently disabled.",
        )

    expid = body.expid

    logger.info(f"Getting runner run status for experiment {expid}")

    try:
        runner_repo = create_runner_processes_repository()
        last_process = runner_repo.get_last_process_by_expid(expid)
        if not last_process:
            raise ValueError(f"No runner process found for expid: {expid}")
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get status for experiment {expid}: {exc}",
        )

    return {
        "expid": expid,
        "runner_id": last_process.id,
        "runner": last_process.runner,
        "module_loader": last_process.module_loader,
        "modules": last_process.modules,
        "status": last_process.status,
        "pid": last_process.pid,
        "created": last_process.created,
        "modified": last_process.modified,
    }


class StopExperimentBody(BaseModel):
    expid: Annotated[str, Field(description="Experiment identifier.")]


@router.post("/command/stop-experiment", name="Stop an experiment")
async def stop_experiment(
    body: StopExperimentBody,
    user_id: Optional[str] = Depends(auth_token_dependency()),
) -> Dict[str, Any]:
    """Stop an experiment using the specified runner profile."""
    if not _endpoint_enabled(RunnerEndpointsCategory.RUNNER_RUN.value):
        raise HTTPException(
            status_code=403,
            detail="The stop-experiment endpoint is currently disabled.",
        )

    expid = body.expid

    logger.info(f"Stopping experiment {expid}")
    try:
        runner = get_runner_from_expid(expid)
        await runner.stop(expid)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to stop experiment {expid}: {exc}",
        )

    return {"message": f"Experiment {expid} stopped successfully."}


class CreateExperimentCmdParams(BaseModel):
    description: Annotated[
        Optional[str], Field(description="Experiment description.")
    ] = None
    git_repo: Annotated[
        Optional[str], Field(description="Git repository of the experiment.")
    ] = None
    git_branch: Annotated[
        Optional[str], Field(description="Git branch of the experiment.")
    ] = None
    minimal: Annotated[bool, Field(description="Create a minimal experiment.")] = False
    config_path: Annotated[
        Optional[str], Field(description="Path to the experiment configuration.")
    ] = None
    hpc: Annotated[Optional[str], Field(description="HPC platform.")] = None
    use_local_minimal: Annotated[
        bool, Field(description="Use the local minimal configuration.")
    ] = False
    operational: Annotated[
        bool, Field(description="Create an operational experiment.")
    ] = False
    testcase: Annotated[bool, Field(description="Create a test-case experiment.")] = (
        False
    )
    copy: Annotated[
        Optional[str], Field(description="Experiment whose configuration is copied.")
    ] = None  # type: ignore[assignment]


class CreateExperimentBody(RunnerEndpointBody):
    command_params: Annotated[  # type: ignore[assignment]
        CreateExperimentCmdParams,
        Field(description="Parameters passed to the create-experiment command."),
    ]


@router.post("/command/create-experiment", name="Create an experiment")
async def create_experiment(
    body: CreateExperimentBody,
    user_id: Optional[str] = Depends(auth_token_dependency()),
) -> Dict[str, Any]:
    """Create an experiment using the specified runner profile."""
    if not _endpoint_enabled(RunnerEndpointsCategory.CREATE_EXPERIMENT.value):
        raise HTTPException(
            status_code=403,
            detail="The create-experiment endpoint is currently disabled.",
        )

    command_params = body.command_params
    # Check mandatory parameters
    if not command_params.description:
        raise HTTPException(
            status_code=400,
            detail="Description is required to create an experiment.",
        )

    logger.info(f"Creating experiment using profile {body.profile_name}")
    try:
        profile = process_profile(body.profile_name, body.profile_params)
        logger.debug(
            f"Processing profile: {body.profile_name}. Profile data: {profile}"
        )

        runner_type = profile["RUNNER_TYPE"]
        module_loader_type = profile["MODULE_LOADER_TYPE"]
        modules = profile.get("MODULES")

        runner_extra_params = get_runner_extra_params(profile)

        module_loader = get_module_loader(module_loader_type, modules)
        runner = get_runner(runner_type, module_loader, **runner_extra_params)
        expid = await runner.create_experiment(**command_params.model_dump())
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create experiment: {exc}",
        )

    return {
        "expid": expid,
        "message": f"Experiment {expid} created successfully.",
    }


class UpdateExperimentBody(RunnerEndpointBody):
    expid: Annotated[str, Field(description="Experiment identifier.")]
    description: Annotated[str, Field(description="New experiment description.")]


@router.post(
    "/command/update-experiment-description", name="Update experiment description"
)
async def update_experiment_description(
    body: UpdateExperimentBody,
    user_id: Optional[str] = Depends(auth_token_dependency()),
) -> Dict[str, Any]:
    """Update the description of an experiment using the specified runner profile."""
    if not _endpoint_enabled(RunnerEndpointsCategory.UPDATE_EXPERIMENT_DETAILS.value):
        raise HTTPException(
            status_code=403,
            detail="The update-experiment-description endpoint is currently disabled.",
        )

    expid = body.expid
    description = body.description

    logger.info(
        f"Updating description for experiment {expid} using profile {body.profile_name}"
    )

    try:
        profile = process_profile(body.profile_name, body.profile_params)
        logger.debug(
            f"Processing profile: {body.profile_name}. Profile data: {profile}"
        )

        runner_type = profile["RUNNER_TYPE"]
        module_loader_type = profile["MODULE_LOADER_TYPE"]
        modules = profile.get("MODULES")

        runner_extra_params = get_runner_extra_params(profile)

        module_loader = get_module_loader(module_loader_type, modules)
        runner = get_runner(runner_type, module_loader, **runner_extra_params)
        await runner.update_description(expid, description)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to update description for experiment {expid}: {exc}",
        )

    return {
        "message": f"Description for experiment {expid} updated successfully.",
    }
