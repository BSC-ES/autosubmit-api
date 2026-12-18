from typing import Annotated, Literal

from pydantic import BaseModel, Field, RootModel

from autosubmit_api.models.experiment import (
    BaseExperimentRun,
    BaseExperimentWrapper,
    ExperimentSearchItem,
)
from autosubmit_api.models.jobs import JobCategoryProperty
from autosubmit_api.models.misc import RouteInfo
from autosubmit_api.models.pagination import PaginationInfo


class AuthResponse(BaseModel):
    authenticated: Annotated[
        bool, Field(description="Whether the request carries a valid token.")
    ]
    user: Annotated[
        str | None, Field(description="Identifier of the authenticated user, if any.")
    ]


class LoginResponse(AuthResponse):
    token: Annotated[
        str | None,
        Field(description="JWT to send in the ``Authorization`` header."),
    ]
    message: Annotated[
        str | None, Field(description="Human-readable result of the login.")
    ]


class ExperimentRunsResponse(BaseModel):
    runs: Annotated[
        list[BaseExperimentRun], Field(description="Runs of the experiment.")
    ]


class RoutesResponse(BaseModel):
    routes: Annotated[list[RouteInfo], Field(description="Routes of the router.")]


class ExperimentsSearchResponse(BaseModel):
    experiments: Annotated[
        list[ExperimentSearchItem],
        Field(description="Experiments matching the search."),
    ]
    pagination: Annotated[
        PaginationInfo, Field(description="Pagination of the result set.")
    ]


class ExperimentJobItem(BaseModel):
    """A job of the job list.

    Depending on the view, it contains different information about the job.
    """

    # ``quick`` view: minimum content of the job list
    name: Annotated[str, Field(description="Job name.")]
    status: Annotated[str, Field(description="Job status.")]
    # ``base`` view: content of the job list entry
    priority: Annotated[int | None, Field(description="Queue priority.")] = None
    section: Annotated[str | None, Field(description="Job section.")] = None
    date: Annotated[str | None, Field(description="Job date (``YYYY-MM-DD``).")] = None
    member: Annotated[str | None, Field(description="Job member.")] = None
    chunk: Annotated[int | None, Field(description="Chunk number.")] = None
    split: Annotated[int | None, Field(description="Split number.")] = None
    splits: Annotated[int | None, Field(description="Number of splits.")] = None
    out_path_local: Annotated[
        str | None, Field(description="Standard-output path on the local filesystem.")
    ] = None
    err_path_local: Annotated[
        str | None, Field(description="Standard-error path on the local filesystem.")
    ] = None
    out_path_remote: Annotated[
        str | None, Field(description="Standard-output path on the remote platform.")
    ] = None
    err_path_remote: Annotated[
        str | None, Field(description="Standard-error path on the remote platform.")
    ] = None
    # ``extended`` view: execution times of the job
    submit: Annotated[str | None, Field(description="Submission time.")] = None
    start: Annotated[str | None, Field(description="Start time.")] = None
    finish: Annotated[str | None, Field(description="Finish time.")] = None


class ExperimentJobsFilters(BaseModel):
    """Filters applied to the job list."""

    job_name: Annotated[str | None, Field(description="Job name filter.")] = None
    status: Annotated[str | None, Field(description="Job status filter.")] = None
    date: Annotated[str | None, Field(description="Job date filter.")] = None
    member: Annotated[str | None, Field(description="Job member filter.")] = None
    section: Annotated[str | None, Field(description="Job section filter.")] = None
    chunk: Annotated[
        int | Literal["NA"] | None, Field(description="Job chunk filter.")
    ] = None


class ExperimentJobsResponse(BaseModel):
    jobs: Annotated[list[ExperimentJobItem], Field(description="Jobs of the page.")]
    filters: Annotated[
        ExperimentJobsFilters, Field(description="Filters that produced this page.")
    ]
    pagination: Annotated[
        PaginationInfo, Field(description="Pagination of the result set.")
    ]


class ExperimentFSConfigResponse(BaseModel):
    config: Annotated[
        dict, Field(description="Experiment configuration as a JSON object.")
    ]


class ExperimentRunConfigResponse(BaseModel):
    run_id: Annotated[int | None, Field(description="Run ID.")]
    config: Annotated[dict, Field(description="Run configuration as a JSON object.")]


class ExperimentWrappersResponse(BaseModel):
    wrappers: Annotated[
        list[BaseExperimentWrapper], Field(description="Wrappers of the experiment.")
    ]


class ExperimentEtaResponse(BaseModel):
    eta_seconds: Annotated[
        float | None, Field(description="Estimated remaining time, in seconds.")
    ]
    chunks_total: Annotated[int | None, Field(description="Total number of chunks.")]
    chunks_remaining: Annotated[
        int | None, Field(description="Number of chunks that have not finished.")
    ]
    avg_runtime_per_chunk_seconds: Annotated[
        float | None, Field(description="Mean runtime of a chunk, in seconds.")
    ]


class PreferredUsernameResponse(BaseModel):
    user_id: Annotated[str, Field(description="User identifier.")]
    preferred_username: Annotated[str, Field(description="Preferred username.")]
    created: Annotated[str, Field(description="Creation time.")]
    modified: Annotated[str, Field(description="Last modification time.")]


class JobDetailResponse(BaseModel):
    # From pkl
    name: Annotated[str, Field(description="Job name.")]
    status: Annotated[str, Field(description="Job status.")]
    section: Annotated[str | None, Field(description="Job section.")] = None
    date: Annotated[str | None, Field(description="Job date (``YYYY-MM-DD``).")] = None
    member: Annotated[str | None, Field(description="Job member.")] = None
    chunk: Annotated[int | None, Field(description="Chunk number.")] = None
    split: Annotated[int | None, Field(description="Split number.")] = None
    splits: Annotated[int | None, Field(description="Number of splits.")] = None
    out_path_local: Annotated[
        str | None, Field(description="Standard-output path on the local filesystem.")
    ] = None
    err_path_local: Annotated[
        str | None, Field(description="Standard-error path on the local filesystem.")
    ] = None
    # From config
    chunk_size: Annotated[int | None, Field(description="Chunk size.")] = None
    chunk_unit: Annotated[str | None, Field(description="Chunk size unit.")] = None
    platform: Annotated[str | None, Field(description="Platform name.")] = None
    # From historical DB
    remote_id: Annotated[
        int | None, Field(description="Job identifier on the remote platform.")
    ] = None
    qos: Annotated[str | None, Field(description="Quality of service.")] = None
    workflow_commit: Annotated[
        str | None, Field(description="Commit of the workflow.")
    ] = None
    processors: Annotated[
        int | None, Field(description="Requested number of CPUs.")
    ] = None
    submit: Annotated[str | None, Field(description="Submission time.")] = None
    start: Annotated[str | None, Field(description="Start time.")] = None
    finish: Annotated[str | None, Field(description="Finish time.")] = None
    wallclock: Annotated[str | None, Field(description="Requested wallclock time.")] = (
        None
    )
    # Wrapper data
    last_wrapper: Annotated[
        str | None, Field(description="Name of the last wrapper.")
    ] = None


class ExperimentJobsCategoryTree(
    RootModel[dict[str, "ExperimentJobsCategoryTree | int"]]
):
    """Counters of the jobs category tree, nested one level per filtered property."""


class ExperimentJobsCategoryTreeResponse(BaseModel):
    """The jobs category tree, with the counters of the jobs in each category."""

    properties_hierarchy: Annotated[
        list[JobCategoryProperty],
        Field(description="Properties used to group the jobs, outermost first."),
    ]
    category_tree: Annotated[
        ExperimentJobsCategoryTree,
        Field(description="Counters nested by property, following the hierarchy."),
    ]
