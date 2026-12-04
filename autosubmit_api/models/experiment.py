from enum import Enum
from typing import Annotated, List, Optional
from pydantic import BaseModel, Field


class ExperimentRunStatus(str, Enum):
    """State of a run, derived from the job counts of the historical database."""

    RUNNING = "RUNNING"
    """The run is not finished and has jobs queuing, running or submitted."""

    COMPLETED = "COMPLETED"
    """Every job of the run is completed."""

    FAILED = "FAILED"
    """There are failed jobs and nothing in progress."""

    SUSPENDED = "SUSPENDED"
    """There are suspended jobs and no in progress or failed jobs."""

    UNKNOWN = "UNKNOWN"
    """Anything else, e.g. a run that was interrupted before finishing."""


class BaseExperimentRun(BaseModel):
    """A run of an experiment, as recorded in its historical database.

    Only per-run data is reported, so the payload stays small regardless of the number
    of runs of the experiment.
    """

    run_id: Annotated[
        int, Field(description="Run ID", json_schema_extra={"example": 1})
    ]
    created: Annotated[
        Optional[str],
        Field(
            description="Creation time of the run",
            json_schema_extra={"example": "2026-12-03T15:21:40+0100"},
        ),
    ]
    start: Annotated[
        Optional[str],
        Field(
            description="Start time of the run. `None` if the run never started",
            json_schema_extra={"example": "2026-12-03T15:21:40+0100"},
        ),
    ]
    finish: Annotated[
        Optional[str],
        Field(
            description="Finish time of the run. `None` if the run has not finished",
            json_schema_extra={"example": "2026-12-03T15:44:38+0100"},
        ),
    ]
    status: Annotated[
        ExperimentRunStatus,
        Field(
            description="State of the run, derived from its job counters",
            json_schema_extra={"example": ExperimentRunStatus.RUNNING.value},
        ),
    ]
    chunk_unit: Annotated[
        Optional[str],
        Field(
            description="Chunking unit of the run",
            json_schema_extra={"example": "month"},
        ),
    ]
    chunk_size: Annotated[
        Optional[int],
        Field(description="Chunk size of the run", json_schema_extra={"example": 4}),
    ]
    queuing: Annotated[
        Optional[int],
        Field(
            description="Number of queuing jobs of the run",
            json_schema_extra={"example": 0},
        ),
    ]
    running: Annotated[
        Optional[int],
        Field(
            description="Number of running jobs of the run",
            json_schema_extra={"example": 0},
        ),
    ]
    submitted: Annotated[
        Optional[int],
        Field(
            description="Number of submitted jobs of the run",
            json_schema_extra={"example": 0},
        ),
    ]
    completed: Annotated[
        Optional[int],
        Field(
            description="Number of completed jobs of the run",
            json_schema_extra={"example": 8},
        ),
    ]
    failed: Annotated[
        Optional[int],
        Field(
            description="Number of failed jobs of the run",
            json_schema_extra={"example": 0},
        ),
    ]
    suspended: Annotated[
        Optional[int],
        Field(
            description="Number of suspended jobs of the run",
            json_schema_extra={"example": 0},
        ),
    ]
    total: Annotated[
        Optional[int],
        Field(
            description="Number of jobs of the run",
            json_schema_extra={"example": 8},
        ),
    ]
    sypd: Annotated[
        Optional[float],
        Field(
            description="SYPD of the run, computed from its completed SIM jobs. `None` if it cannot be computed",
            json_schema_extra={"example": 15.79},
        ),
    ]
    asypd: Annotated[
        Optional[float],
        Field(
            description="ASYPD of the run, computed from its completed SIM and POST jobs. `None` if it cannot be computed",
            json_schema_extra={"example": 12.91},
        ),
    ]


class ExperimentSearchItem(BaseModel):
    id: Annotated[
        int,
        Field(description="Numerical Experiment ID", json_schema_extra={"example": 3}),
    ]
    name: Annotated[
        str,
        Field(
            description="Expid of the experiment", json_schema_extra={"example": "a002"}
        ),
    ]
    user: Annotated[
        Optional[str],
        Field(
            description="User who created the experiment",
            json_schema_extra={"example": "user"},
        ),
    ]
    description: Annotated[
        Optional[str],
        Field(
            description="Description of the experiment",
            json_schema_extra={"example": "Description"},
        ),
    ]
    hpc: Annotated[
        Optional[str],
        Field(
            description="HPC where the experiment was run",
            json_schema_extra={"example": "hpc"},
        ),
    ]
    version: Annotated[
        Optional[str],
        Field(
            description="Version of Autosubmit of this experiment",
            json_schema_extra={"example": "4.1.0"},
        ),
    ]
    created: Annotated[
        Optional[str],
        Field(
            description="Creation time of the experiment",
            json_schema_extra={"example": "2023-10-16 15:21:51"},
        ),
    ]
    modified: Annotated[
        Optional[str],
        Field(
            description="Last modification time of the experiment",
            json_schema_extra={"example": "2024-01-12T16:38:56"},
        ),
    ]
    status: Annotated[
        Optional[str],
        Field(
            description="Status of the experiment",
            json_schema_extra={"example": "RUNNING"},
        ),
    ]
    completed: Annotated[
        Optional[int],
        Field(description="Number of completed jobs", json_schema_extra={"example": 0}),
    ]
    total: Annotated[
        Optional[int],
        Field(description="Total number of jobs", json_schema_extra={"example": 8}),
    ]
    submitted: Annotated[
        Optional[int],
        Field(description="Number of submitted jobs", json_schema_extra={"example": 0}),
    ]
    queuing: Annotated[
        Optional[int],
        Field(
            description="Number of jobs in the queue", json_schema_extra={"example": 0}
        ),
    ]
    running: Annotated[
        Optional[int],
        Field(description="Number of jobs running", json_schema_extra={"example": 0}),
    ]
    failed: Annotated[
        Optional[int],
        Field(description="Number of failed jobs", json_schema_extra={"example": 0}),
    ]
    suspended: Annotated[
        Optional[int],
        Field(description="Number of suspended jobs", json_schema_extra={"example": 0}),
    ]


class BaseExperimentWrapper(BaseModel):
    wrapper_name: Annotated[
        str,
        Field(
            description="Name of the wrapper",
            json_schema_extra={"example": "a6zi_ASThread_17108816522924_528_10"},
        ),
    ]
    job_names: Annotated[List[str], Field(description="List of job names")]
