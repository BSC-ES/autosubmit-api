import pytest

from types import SimpleNamespace

from autosubmit_api.exceptions import InternalError
from autosubmit_api.models.experiment import ExperimentRunStatus
from autosubmit_api.models.responses import ExperimentRunsResponse
from autosubmit_api.repositories.experiment_run import ExperimentRunModel
from autosubmit_api.services import experiment_runs
from autosubmit_api.services.experiment_runs import ExperimentRunsService, _run_status

EXPID = "a000"


def make_run(run_id: int = 1, **overrides) -> ExperimentRunModel:
    fields = {
        "run_id": run_id,
        "created": "2026-11-24 00:00:00",
        "modified": None,
        "start": 1712847236,
        "finish": 1712850000,
        "chunk_unit": "month",
        "chunk_size": 4,
        "completed": 8,
        "total": 8,
        "failed": 0,
        "queuing": 0,
        "running": 0,
        "submitted": 0,
        "suspended": 0,
        "metadata": None,
    }
    fields.update(overrides)
    return ExperimentRunModel(**fields)


class MockExperimentRunRepository:
    """Returns a fixed run list and records whether it was read."""

    def __init__(self, runs: list[ExperimentRunModel] = None, error: Exception = None):
        self.runs = runs or []
        self.error = error
        self.reads = 0

    def get_all(self) -> list[ExperimentRunModel]:
        self.reads += 1
        if self.error is not None:
            raise self.error
        return self.runs


@pytest.fixture
def history_exists():
    """Returns a function that always returns True, meaning the experiment has run history."""

    def _history_exists(expid: str) -> bool:
        return True

    return _history_exists


class TestListRuns:
    def test_runs_reported_newest_first(self, history_exists):
        """The runs of an experiment are reported from newest to oldest."""
        runs = [make_run(run_id=3), make_run(run_id=2), make_run(run_id=1)]
        service = ExperimentRunsService(
            expid="a3tb",
            runs_repo=MockExperimentRunRepository(runs),
            history_exists=history_exists,
        )

        response = service.list_runs()

        assert isinstance(response, ExperimentRunsResponse)
        assert [run.run_id for run in response.runs] == [3, 2, 1]

    def test_exp_without_run_history_returns_empty_list(self):
        """An experiment that has never run returns an empty list of runs."""
        repo = MockExperimentRunRepository([make_run()])
        service = ExperimentRunsService(
            expid="EXPID", runs_repo=repo, history_exists=lambda expid: False
        )

        assert service.list_runs().runs == []
        # The historical runs db should not be opened
        assert repo.reads == 0

    def test_history_checked_for_exp(self, history_exists):
        """The service checks whether the experiment has run history."""
        checked: list[str] = []

        def _history_exists(expid: str) -> bool:
            checked.append(expid)
            return True

        service = ExperimentRunsService(
            expid=EXPID,
            runs_repo=MockExperimentRunRepository(),
            history_exists=_history_exists,
        )

        service.list_runs()

        assert checked == [EXPID]

    def test_failing_repo_reported_as_internal_error(self, history_exists):
        """If the repository fails, the service raises an InternalError."""
        service = ExperimentRunsService(
            expid=EXPID,
            runs_repo=MockExperimentRunRepository(
                error=OSError("cannot read the database")
            ),
            history_exists=history_exists,
        )

        with pytest.raises(InternalError) as error:
            service.list_runs()

        assert "Error while reading experiment runs" in str(error.value)

    def test_failing_history_check_reported_as_internal_error(self):
        """If the history check fails, the service raises an InternalError."""

        def _history_exists(expid: str) -> bool:
            raise OSError("cannot check history")

        service = ExperimentRunsService(
            expid=EXPID,
            runs_repo=MockExperimentRunRepository(),
            history_exists=_history_exists,
        )

        with pytest.raises(InternalError):
            service.list_runs()

    def test_metrics_failure_does_not_hide_runs(self, history_exists):
        """If metrics computation fails, the run list is still returned."""
        def failing_job_data_repo_factory(expid: str):
            raise OSError("cannot read completed job data")

        service = ExperimentRunsService(
            expid=EXPID,
            runs_repo=MockExperimentRunRepository([make_run()]),
            history_exists=history_exists,
            job_data_repo_factory=failing_job_data_repo_factory,
        )

        response = service.list_runs()

        assert len(response.runs) == 1
        assert response.runs[0].sypd is None
        assert response.runs[0].asypd is None

    @pytest.mark.parametrize(
        (
            "finish",
            "completed",
            "total",
            "failed",
            "suspended",
            "running",
            "queuing",
            "submitted",
            "expected",
        ),
        [
            (0, 5, 10, 0, 0, 0, 1, 0, ExperimentRunStatus.RUNNING),
            (0, 5, 10, 0, 1, 0, 0, 0, ExperimentRunStatus.SUSPENDED),
            (0, 10, 10, 0, 0, 0, 0, 0, ExperimentRunStatus.COMPLETED),
            (0, 5, 10, 1, 0, 0, 0, 0, ExperimentRunStatus.FAILED),
            (123, 10, 10, 0, 0, 0, 0, 0, ExperimentRunStatus.COMPLETED),
            (123, 9, 10, 1, 0, 0, 0, 0, ExperimentRunStatus.FAILED),
            (123, 28, 55, 0, 3, 0, 0, 0, ExperimentRunStatus.SUSPENDED),
            (123, 5, 10, 0, 0, 0, 0, 0, ExperimentRunStatus.UNKNOWN),
            (123, 7, 8, 1, 0, 1, 0, 0, ExperimentRunStatus.FAILED),
        ],
        ids=[
            "running",
            "suspended",
            "completed",
            "failed",
            "completed with finish timestamp",
            "failed with finish timestamp",
            "suspended with finish timestamp",
            "unknown with finish timestamp",
            "failed with finish timestamp and running jobs",
        ],
    )
    def test_run_status(
        self,
        finish: int | None,
        completed: int | None,
        total: int | None,
        failed: int | None,
        suspended: int | None,
        running: int | None,
        queuing: int | None,
        submitted: int | None,
        expected: ExperimentRunStatus,
    ):
        """The status of a run is computed from its fields."""
        run = make_run(
            finish=finish,
            completed=completed,
            total=total,
            failed=failed,
            suspended=suspended,
            running=running,
            queuing=queuing,
            submitted=submitted,
        )

        assert _run_status(run) == expected
