"""Runs of an experiment, ready to be serialized by the API."""

from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

from autosubmit_api.common.utils import timestamp_to_datetime_format
from autosubmit_api.config.basicConfig import APIBasicConfig
from autosubmit_api.exceptions import DomainError, InternalError
from autosubmit_api.history.data_classes.experiment_run import ExperimentRun
from autosubmit_api.history.data_classes.job_data import JobData
from autosubmit_api.history.database_managers import database_models as Models
from autosubmit_api.logger import logger
from autosubmit_api.models.experiment import BaseExperimentRun, ExperimentRunStatus
from autosubmit_api.models.responses import ExperimentRunsResponse
from autosubmit_api.persistance.experiment import ExperimentPaths
from autosubmit_api.repositories.experiment import create_experiment_repository
from autosubmit_api.repositories.experiment_run import (
    ExperimentRunModel,
    ExperimentRunRepository,
    create_experiment_run_repository,
)
from autosubmit_api.repositories.job_data import (
    ExperimentJobDataModel,
    ExperimentJobDataRepository,
    create_experiment_job_data_repository,
)


def _has_run_history(expid: str) -> bool:
    """Whether the runs of the experiment can be read from its historical database.

    An experiment that has never run does not have a historical database. This should
    not be treated as an error: it simply has no runs yet.

    The postgres backend has a schema per experiment, created with the experiment.
    The query already returns the right empty result there and only the file of the
    sqlite backend has to be checked.

    :param expid: Experiment identifier.
    :return: ``True`` if the runs of the experiment can be read.
    """
    # TODO: Could change, check when postgres migration finished
    if APIBasicConfig.DATABASE_BACKEND == "postgres":
        return True
    return Path(ExperimentPaths(expid).job_data_db).exists()


def _run_status(run: ExperimentRunModel) -> ExperimentRunStatus:
    """Derive the state of a run from the job counters stored in the historical database.

    The historical database does not store the state of a run, so it is derived from
    the counters it does store:

    - ``RUNNING``: the run is unfinished and has jobs in progress.
    - ``COMPLETED``: every job of the run is completed.
    - ``FAILED``: there are failed jobs and nothing in progress.
    - ``SUSPENDED``: there are suspended jobs and no in progress or failed jobs.
    - ``UNKNOWN``: anything else, e.g. a run that was interrupted before finishing.

    :param run: Run of the historical database.
    :return: State of the run.
    """
    ended = (run.finish or 0) > 0
    total = run.total or 0
    completed = run.completed or 0
    has_pending_jobs = (
        (run.running or 0) > 0 or (run.queuing or 0) > 0 or (run.submitted or 0) > 0
    )
    if total > 0 and completed >= total:
        return ExperimentRunStatus.COMPLETED
    if (run.failed or 0) > 0 and not has_pending_jobs:
        return ExperimentRunStatus.FAILED
    if not ended:
        if (run.suspended or 0) > 0 and not has_pending_jobs:
            return ExperimentRunStatus.SUSPENDED
        return ExperimentRunStatus.RUNNING if total > completed else ExperimentRunStatus.UNKNOWN
    if (run.failed or 0) > 0:
        return ExperimentRunStatus.FAILED
    if (run.suspended or 0) > 0:
        return ExperimentRunStatus.SUSPENDED

    return ExperimentRunStatus.UNKNOWN


def _to_job_data(
    job: ExperimentJobDataModel,
) -> JobData:
    """Convert a job data row into the data class used by the run metrics.

    :param job_data: Job data row of the historical database.
    :return: Job data usable for the performance metrics.
    """
    return JobData.from_model(Models.JobDataRow(**job.model_dump()))


def _compute_run_metrics(
    runs: list[ExperimentRunModel],
    completed_jobs: list[ExperimentJobDataModel],
) -> dict[int, tuple[float | None, float | None]]:
    """Compute SYPD and ASYPD for each run from its completed jobs.

    - ``SYPD``: uses the run time of completed SIM jobs.
    - ``ASYPD``: uses the run time of completed SIM jobs plus the average
      queue and run time of the completed POST jobs.

    Outlier SIM jobs are discarded and teh queue time of a job that shares
    a wrapper considers the whole wrapper.

    :param runs: List of runs.
    :param completed_jobs: List of completed jobs.
    :return: A dictionary with the ``(SYPD, ASYPD)`` of each run, keyed by its run ID.
    """
    sim_jobs: dict[int, list[JobData]] = defaultdict(list)
    post_jobs: dict[int, list[JobData]] = defaultdict(list)
    last_job_by_name: dict[tuple[int, str], JobData] = {}

    for job in completed_jobs:
        job_data = _to_job_data(job)
        if job.section == "SIM" or job.member == "SIM":
            sim_jobs[job.run_id].append(job_data)
        elif job.section == "POST" or job.member == "POST":
            post_jobs[job.run_id].append(job_data)
        last_job_by_name[(job.run_id, job.job_name)] = job_data
    
    # The jobs of a wrapper share its queue time, the whole package is needed
    package_jobs: dict[tuple[int, int], list[JobData]] = defaultdict(list)
    for (run_id, _), job_data in last_job_by_name.items():
        if job_data.wrapper_code:
            package_jobs[(run_id, job_data.wrapper_code)].append(job_data)
    
    metrics: dict[int, tuple[float | None, float | None]] = {}
    for run in runs:
        run_dc = ExperimentRun(
            run_id=run.run_id,
            chunk_unit=run.chunk_unit or "NA",
            chunk_size=run.chunk_size or 0,
        )
        run_sim_jobs = sim_jobs.get(run.run_id, [])
        metrics[run.run_id] = (
            run_dc.getSYPD(run_sim_jobs),
            run_dc.getASYPD(run_sim_jobs, post_jobs.get(run.run_id, []), package_jobs),
        )
    return metrics


def _to_run_item(
    run: ExperimentRunModel,
    metrics: tuple[float | None, float | None],
) -> BaseExperimentRun:
    """Convert a run of the historical database into an API response.

    :param run: Run of the historical database.
    :metrics: ``(SYPD, ASYPD)`` of the run.
    :return: Run ready to be serialized by the API.
    """
    sypd, asypd = metrics
    return BaseExperimentRun(
        run_id=run.run_id,
        # TODO: Normalize string to timestamp with timezone.
        created=run.created,
        start=timestamp_to_datetime_format(run.start),
        finish=timestamp_to_datetime_format(run.finish),
        status=_run_status(run),
        chunk_unit=run.chunk_unit,
        chunk_size=run.chunk_size,
        queuing=run.queuing,
        running=run.running,
        submitted=run.submitted,
        completed=run.completed,
        failed=run.failed,
        suspended=run.suspended,
        total=run.total,
        sypd=sypd,
        asypd=asypd,
    )


class ExperimentRunsService:
    """Lists the runs of an experiment from its historical database.

    The per-run data comes from the runs table, and teh performance metrics
    come from the completed jobs of each run.
    """

    def __init__(
        self,
        expid: str,
        runs_repo: ExperimentRunRepository,
        history_exists: Callable[[str], bool] | None = None,
        job_data_repo_factory: Callable[
            [str], ExperimentJobDataRepository
        ] = create_experiment_job_data_repository
    ):
        self.expid = expid
        self.runs_repo = runs_repo
        self._history_exists = history_exists or _has_run_history
        self._job_data_repo_factory = job_data_repo_factory

    def list_runs(self) -> ExperimentRunsResponse:
        """Runs of the experiment, newest first.

        :return: Runs of the experiment, or no runs if it has never run.
        :raises InternalError: If the runs of the experiment cannot be read
        """
        try:
            if not self._history_exists(self.expid):
                return ExperimentRunsResponse(runs=[])

            runs = self.runs_repo.get_all()
            metrics = self._run_metrics(runs) if runs else {}

            return ExperimentRunsResponse(
                runs=[
                    _to_run_item(run, metrics.get(run.run_id, (None, None)))
                    for run in runs
                ]
            )
        except Exception as exc:
            raise InternalError("Error while reading experiment runs") from exc

    def _run_metrics(
        self, runs: list[ExperimentRunModel]
    ) -> dict[int, tuple[float | None, float | None]]:
        """Compute SYPD and ASYPD for each run from its completed jobs.

        Metrics should be supplementary, so any failure does not propagate
        to the listing of the runs: the metrics are then reported as ``None``.

        :param runs: List of runs.
        :return: A dictionary with the ``(SYPD, ASYPD)`` of each run, keyed by its run ID.
        """
        try:
            job_data_repo = self._job_data_repo_factory(self.expid)
            return _compute_run_metrics(
                runs, job_data_repo.get_job_data_by_status("COMPLETED")
            )
        except Exception as exc:
            logger.warning(
                "COuld not compute the metrics of the runs of experiment %s: %s", self.expid, exc
            )
            return {}


def create_experiment_runs_service(expid: str) -> ExperimentRunsService:
    """Builds the runs service of an experiment.

    :param expid: Experiment identifier.
    :return: Service that lists the runs of the experiment.
    :raises ExperimentNotFoundError: If the experiment does not exist
    :raises InternalError: If the repositories cannot be built
    """
    try:
        # Experiment should exist, whatever the backend is
        create_experiment_repository().get_by_expid(expid)

        return ExperimentRunsService(
            expid=expid, runs_repo=create_experiment_run_repository(expid)
        )
    except DomainError:
        raise
    except Exception as exc:
        raise InternalError("Error while getting experiment runs") from exc
