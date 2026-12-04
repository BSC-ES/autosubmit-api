import datetime
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import create_engine

from autosubmit_api.common.utils import Status
from autosubmit_api.exceptions import ExperimentNotFoundError
from autosubmit_api.models.jobs import (
    JOBS_CATEGORY_HIERARCHY,
    JOBS_WRAPPER_HIERARCHY,
    UNSET,
)
from autosubmit_api.models.pagination import Page
from autosubmit_api.models.requests import ExperimentsSearchRequest
from autosubmit_api.repositories.experiment import create_experiment_repository
from autosubmit_api.repositories.experiment_status import (
    create_experiment_status_repository,
)
from autosubmit_api.repositories.graph_layout import create_exp_graph_layout_repository
from autosubmit_api.repositories.job_data import (
    ExperimentJobDataModel,
    create_experiment_job_data_repository,
)
from autosubmit_api.repositories.job_packages import (
    JobPackagesSQLRepository,
    create_job_packages_repository,
    get_wrapper_jobs_table,
)
from autosubmit_api.repositories.jobs import (
    JobRow,
    JobsPklRepository,
    JobsSQLRepository,
    _order_key,
    create_jobs_repository,
)
from autosubmit_api.repositories.join.experiment_join import (
    create_experiment_join_repository,
    generate_query_listexp_extended,
)
from autosubmit_api.repositories.runner_processes import (
    create_runner_processes_repository,
)

BASE_FROM = (
    "FROM experiment LEFT OUTER JOIN details ON experiment.id = details.exp_id "
    "LEFT OUTER JOIN experiment_status ON experiment.id = experiment_status.exp_id"
)


def test_experiments_search_defaults_to_ascending_order():
    assert ExperimentsSearchRequest().order_desc is False


@pytest.mark.parametrize(
    "query_args, expected_in_query, expected_params",
    [
        # Test the basic query generation
        ({}, [BASE_FROM], {}),
        # Test the query generation with a search query
        (
            {"query": "test"},
            [
                BASE_FROM,
                "experiment.name LIKE :name_1",
                "experiment.description LIKE :description_1",
                'details."user" LIKE :user_1',
            ],
            {"name_1": "%test%", "description_1": "%test%", "user_1": "%test%"},
        ),
        # Test the query generation with active filter
        (
            {"only_active": True},
            [BASE_FROM, "experiment_status.status = :status_1"],
            {"status_1": "RUNNING"},
        ),
        # Test the query generation with owner filter
        (
            {"owner": "test"},
            [BASE_FROM, 'details."user" LIKE :user_1'],
            {"user_1": "test"},
        ),
        # Test the query generation with experiment type filter
        (
            {"exp_type": "test"},
            [BASE_FROM, "experiment.name LIKE :name_1"],
            {"name_1": "t%"},
        ),
        (
            {"exp_type": "operational"},
            [BASE_FROM, "experiment.name LIKE :name_1"],
            {"name_1": "o%"},
        ),
        (
            {"exp_type": "experiment"},
            [
                BASE_FROM,
                "experiment.name NOT LIKE :name_1",
                "experiment.name NOT LIKE :name_2",
            ],
            {"name_1": "t%", "name_2": "o%"},
        ),
        # Test the query generation with autosubmit version filter
        (
            {"autosubmit_version": "1.0"},
            [BASE_FROM, "experiment.autosubmit_version LIKE :autosubmit_version_1"],
            {"autosubmit_version_1": "1.0"},
        ),
        # Test the query generation with hpc filter
        (
            {"hpc": "MN5"},
            [BASE_FROM, "details.hpc LIKE :hpc_1"],
            {"hpc_1": "MN5"},
        ),
        # Test the query generation with order by
        (
            {"order_by": "expid"},
            [BASE_FROM, "ORDER BY experiment.name"],
            {},
        ),
        (
            {"order_by": "expid", "order_desc": True},
            [BASE_FROM, "ORDER BY experiment.name DESC"],
            {},
        ),
        # Test wildcard search query
        (
            {"owner": "foo*bar"},
            [BASE_FROM, 'details."user" LIKE :user_1'],
            {"user_1": "foo%bar"},
        ),
        (
            {"owner": "!foo*bar*baz"},
            [BASE_FROM, 'details."user" NOT LIKE :user_1'],
            {"user_1": "foo%bar%baz"},
        ),
        (
            {"autosubmit_version": "3.*.0"},
            [BASE_FROM, "experiment.autosubmit_version LIKE :autosubmit_version_1"],
            {"autosubmit_version_1": "3.%.0"},
        ),
        (
            {"autosubmit_version": "!3.*.0"},
            [BASE_FROM, "experiment.autosubmit_version NOT LIKE :autosubmit_version_1"],
            {"autosubmit_version_1": "3.%.0"},
        ),
        (
            {"owner": "!foo*bar*baz", "autosubmit_version": "3.*.0", "hpc": "MN*"},
            [
                BASE_FROM,
                'details."user" NOT LIKE :user_1',
                "experiment.autosubmit_version LIKE :autosubmit_version_1",
                "details.hpc LIKE :hpc_1",
            ],
            {"user_1": "foo%bar%baz", "autosubmit_version_1": "3.%.0", "hpc_1": "MN%"},
        ),
    ],
)
def test_experiment_search_query_generator(
    query_args: dict[str, Any],
    expected_in_query: list[str],
    expected_params: dict[str, str],
):
    query = generate_query_listexp_extended(**query_args)

    for expected in expected_in_query:
        assert expected in str(query)

    query_params = query.compile().params

    for param, value in expected_params.items():
        assert query_params[param] == value


class TestExperimentRepository:
    def test_operations(self, fixture_mock_basic_config):
        experiment_db = create_experiment_repository()

        EXPIDS = ["a003", "a007", "a3tb", "a6zj"]

        # Check get_all
        rows = experiment_db.get_all()
        assert len(rows) >= 4
        for expid in EXPIDS:
            assert expid in [row.name for row in rows]

        # Check get_by_expid
        for expid in EXPIDS:
            row = experiment_db.get_by_expid(expid)
            assert row.name == expid

    def test_get_by_expid_not_found(self, fixture_mock_basic_config):
        """Non-existing experiment should raise ExperimentNotFoundError."""
        experiment_db = create_experiment_repository()
        with pytest.raises(ExperimentNotFoundError):
            experiment_db.get_by_expid("test")


class TestExperimentStatusRepository:
    def test_operations(self, fixture_mock_basic_config):
        experiment_status_db = create_experiment_status_repository()

        experiment_status_db.delete_all()
        assert experiment_status_db.get_all() == []

        # Insert data
        experiment_status_db.upsert_status(1, "a003", "RUNNING")
        experiment_status_db.upsert_status(2, "a007", "NOT_RUNNING")
        experiment_status_db.upsert_status(3, "a3tb", "RUNNING")

        data = experiment_status_db.get_all()
        assert len(data) == 3

        experiment_status_db.upsert_status(1, "a003", "NOT_RUNNING")
        data = experiment_status_db.get_all()
        assert len(data) == 3

        # Assert only_running
        only_running = experiment_status_db.get_only_running_expids()
        assert set(only_running) == {"a3tb"}


class TestExpGraphLayoutRepository:
    def test_operations(self, fixture_mock_basic_config):
        expid = "g001"
        graph_draw_db = create_exp_graph_layout_repository(expid)

        # Table exists and is empty
        assert graph_draw_db.get_all() == []

        # Insert data
        data = [
            {"id": 1, "job_name": "job1", "x": 1, "y": 2},
            {"id": 2, "job_name": "job2", "x": 2, "y": 3},
        ]
        assert graph_draw_db.insert_many(data) == len(data)

        # Get data
        graph_data = [x.model_dump() for x in graph_draw_db.get_all()]
        assert graph_data == data

        # Delete data
        assert graph_draw_db.delete_all() == len(data)

        # Table is empty
        graph_data = [x.model_dump() for x in graph_draw_db.get_all()]
        assert graph_data == []


class TestExperimentRunnerRepository:
    def test_runner_repository(self, fixture_mock_basic_config):
        runner_repo = create_runner_processes_repository()

        TEST_EXPID = str(uuid4())

        # Insert a new process
        inserted_runner = runner_repo.insert_process(
            expid=TEST_EXPID,
            pid=1234,
            status="ACTIVE",
            runner="LOCAL",
            module_loader="no_module",
            modules="",
        )

        # Check if the process was inserted correctly
        active_runners = runner_repo.get_active_processes_by_expid(TEST_EXPID)
        assert len(active_runners) == 1
        assert active_runners[0].id == inserted_runner.id
        assert active_runners[0].expid == TEST_EXPID
        assert active_runners[0].status == "ACTIVE"

        # Update the process status
        runner_repo.update_process_status(id=inserted_runner.id, status="COMPLETED")

        # Check if there is no active process
        active_runners = runner_repo.get_active_processes_by_expid(TEST_EXPID)
        assert len(active_runners) == 0

        # Check if is the last process
        last_process = runner_repo.get_last_process_by_expid(TEST_EXPID)
        assert last_process.id == inserted_runner.id
        assert last_process.expid == TEST_EXPID
        assert last_process.status == "COMPLETED"


class TestExperimentJoinRepository:
    def test_drop_status_from_deleted_experiments(self, fixture_mock_basic_config):
        experiment_join_repo = create_experiment_join_repository()
        experiment_status_repo = create_experiment_status_repository()

        # Get initial count of status records
        initial_statuses = experiment_status_repo.get_all()
        initial_count = len(initial_statuses)

        # Insert some status records, some with existing exp_id and some with non-existing exp_id
        EXP_TO_ADD = [
            {"exp_id": 9999, "name": "non_existing_exp", "status": "RUNNING"},
            {"exp_id": 10000, "name": "another_non_existing_exp", "status": "RUNNING"},
        ]
        for record in EXP_TO_ADD:
            experiment_status_repo.upsert_status(
                record["exp_id"], record["name"], record["status"]
            )

        # Assert that the records were added
        statuses_after_insert = experiment_status_repo.get_all()
        assert len(statuses_after_insert) == initial_count + len(EXP_TO_ADD)

        # Call the method to drop status from deleted experiments
        deleted_count = experiment_join_repo.drop_status_from_deleted_experiments()

        # Assert that the correct number of records were deleted
        assert deleted_count == len(EXP_TO_ADD)

        # Assert that there are no status records left
        remaining_statuses = experiment_status_repo.get_all()
        assert len(remaining_statuses) == initial_count


class TestJobsRepository:
    @pytest.mark.parametrize("expid, jobs_len", [("a1x4", 10), ("a007", 8)])
    def test_job_from_db(self, fixture_mock_basic_config, expid: str, jobs_len: int):
        job_list_repo = create_jobs_repository(expid)

        # Get all jobs
        all_jobs = job_list_repo.get_all()
        assert len(all_jobs) == jobs_len

        # Check if each job has the required fields
        for job in all_jobs:
            assert isinstance(job.name, str) and job.name.startswith(expid)
            assert isinstance(job.status, int)

    def test_get_by_names(self, fixture_mock_basic_config):
        job_list_repo = create_jobs_repository("a1x4")
        expected = [job.name for job in job_list_repo.get_all()][:3]

        jobs = job_list_repo.get_by_names(expected + ["a1x4_missing_1"])

        assert sorted(job.name for job in jobs) == sorted(expected)

    def test_get_by_names_over_the_query_parameter_limit(
        self, fixture_mock_basic_config
    ):
        """Names are chunked, so lookups bigger than the backend limit work."""
        job_list_repo = create_jobs_repository("a1x4")
        names = [f"a1x4_missing_{number}" for number in range(2500)]

        assert job_list_repo.get_by_names(names) == []


class TestExperimentJobDataModel:
    """Tests of the job data rows read from the database."""

    @staticmethod
    def _get_record() -> ExperimentJobDataModel:
        repo = create_experiment_job_data_repository("a003")
        records = repo.get_last_job_data_by_name_list(["a003_20220401_fc0_1_SIM"])
        assert records
        return records[0]

    def test_status_is_stored_as_its_name(self, fixture_mock_basic_config):
        """Unlike the jobs repository, the job data database stores the name."""
        record = self._get_record()

        assert record.status == "COMPLETED"

    def test_times_are_integers(self, fixture_mock_basic_config):
        record = self._get_record()

        for value in (record.submit, record.start, record.finish):
            assert isinstance(value, int)

    def test_numeric_status_is_normalized_to_its_name(self, fixture_mock_basic_config):
        """A row storing the code instead of the name stays comparable."""
        record = self._get_record()

        revalidated = ExperimentJobDataModel.model_validate(
            {**record.model_dump(), "status": Status.COMPLETED}
        )

        assert revalidated.status == "COMPLETED"

    def test_missing_times_are_zero(self, fixture_mock_basic_config):
        """Rows without times report 0, which means "no timestamp"."""
        record = self._get_record()

        revalidated = ExperimentJobDataModel.model_validate(
            {**record.model_dump(), "submit": None, "start": None, "finish": None}
        )

        assert (revalidated.submit, revalidated.start, revalidated.finish) == (0, 0, 0)


@pytest.mark.parametrize(
    "expression,value,expected",
    [
        # No expression matches everything
        (None, "foobar", True),
        ("", "foobar", True),
        # Simple match
        ("foo", "foo", True),
        ("foo", "foobar", True),
        # Wildcard at end
        ("foo*", "foobar", True),
        ("foo*", "fo", False),
        # Wildcard at start
        ("*bar", "foobar", True),
        ("*bar", "barfoo", True),
        # Wildcard at both ends
        ("*foo*", "barfoo", True),
        ("*foo*", "bar", False),
        # Negation
        ("!foo*", "foobar", False),
        ("!foo*", "barfoo", False),
        # Edge cases
        ("*", "foobar", True),
        ("!*", "foobar", False),
        # Wildcard in the middle
        ("foo*bar", "foobazbar", True),
        ("foo*bar", "foobaz", False),
    ],
)
def test_wildcard_compare(expression: str, value: str, expected: bool):
    assert JobsPklRepository._wildcard_compare(expression, value) == expected


@pytest.mark.parametrize(
    "expression, expected_negated, expected_pattern",
    [
        # Plain literal — wrapped with % on both sides for contains search
        ("foo", False, "%foo%"),
        # Wildcard at end
        ("foo*", False, "%foo%%"),
        # Wildcard at start
        ("*foo", False, "%%foo%"),
        # Wildcard in the middle
        ("foo*bar", False, "%foo%bar%"),
        # Negation prefix
        ("!foo*", True, "%foo%%"),
        ("!*bar", True, "%%bar%"),
        # SQL special chars are escaped
        ("foo%bar", False, "%foo\\%bar%"),
        ("foo_bar", False, "%foo\\_bar%"),
        # Multiple wildcards
        ("foo*bar*baz", False, "%foo%bar%baz%"),
        # Negation with SQL special chars
        ("!foo_bar%", True, "%foo\\_bar\\%%"),
    ],
)
def test_wildcard_to_sql_like(
    expression: str, expected_negated: bool, expected_pattern: str
):
    negated, pattern = JobsSQLRepository._wildcard_to_sql_like(expression)
    assert negated == expected_negated
    assert pattern == expected_pattern


class TestJobsRepositorySearch:
    @pytest.mark.parametrize("expid, total", [("a007", 8), ("a1x4", 10)])
    def test_search_no_filters_returns_all(
        self, fixture_mock_basic_config, expid: str, total: int
    ):
        repo = create_jobs_repository(expid)
        jobs, count = repo.search()
        assert count == total
        assert len(jobs) == total

    @pytest.mark.parametrize("expid, total", [("a007", 8), ("a1x4", 10)])
    def test_search_by_job_name_unset_does_not_filter(
        self, fixture_mock_basic_config, expid: str, total: int
    ):
        """The name filter has no empty state: ``UNSET`` is its way of not filtering."""
        repo = create_jobs_repository(expid)
        jobs, count = repo.search(job_name=UNSET)
        assert count == total
        assert len(jobs) == total

    @pytest.mark.parametrize(
        "expid, job_name_filter, expected_count",
        [
            # PKL backend — contains search on a007
            ("a007", "*SIM", 2),
            ("a007", "a007_20000101*", 4),
            ("a007", "!*SIM", 6),
            # SQL backend — contains search on a1x4
            ("a1x4", "*SIM", 8),
            ("a1x4", "a1x4_20000101_fc0_1*", 4),
            ("a1x4", "!*SIM", 2),
        ],
    )
    def test_search_by_job_name(
        self,
        fixture_mock_basic_config,
        expid: str,
        job_name_filter: str,
        expected_count: int,
    ):
        repo = create_jobs_repository(expid)
        jobs, count = repo.search(job_name=job_name_filter)
        assert count == expected_count
        assert len(jobs) == expected_count

    @pytest.mark.parametrize(
        "expid, status_filter, expected_count",
        [
            ("a007", "COMPLETED", 8),
            ("a1x4", "READY", 1),
            ("a1x4", "WAITING", 9),
        ],
    )
    def test_search_by_status(
        self,
        fixture_mock_basic_config,
        expid: str,
        status_filter: str,
        expected_count: int,
    ):
        repo = create_jobs_repository(expid)
        jobs, count = repo.search(status=status_filter)
        assert count == expected_count
        assert len(jobs) == expected_count

    @pytest.mark.parametrize("expid, total", [("a007", 8), ("a1x4", 10)])
    def test_search_pagination_count_is_total(
        self, fixture_mock_basic_config, expid: str, total: int
    ):
        """The count returned always reflects total matching items, not the page size."""
        repo = create_jobs_repository(expid)
        jobs, count = repo.search(page=Page(limit=3))
        assert count == total
        assert len(jobs) == 3

    @pytest.mark.parametrize("expid, total", [("a007", 8), ("a1x4", 10)])
    def test_search_pagination_last_page(
        self, fixture_mock_basic_config, expid: str, total: int
    ):
        repo = create_jobs_repository(expid)
        jobs, count = repo.search(page=Page(limit=3, offset=total - 1))
        assert count == total
        assert len(jobs) == 1

    @pytest.mark.parametrize("expid, total", [("a007", 8), ("a1x4", 10)])
    def test_search_pagination_offset_beyond_total(
        self, fixture_mock_basic_config, expid: str, total: int
    ):
        repo = create_jobs_repository(expid)
        jobs, count = repo.search(page=Page(limit=5, offset=total))
        assert count == total
        assert len(jobs) == 0

    @pytest.mark.parametrize("expid, total", [("a007", 8), ("a1x4", 10)])
    def test_search_combined_filter_and_pagination(
        self, fixture_mock_basic_config, expid: str, total: int
    ):
        """Combined job_name filter + pagination: count reflects filtered total."""
        repo = create_jobs_repository(expid)
        _, full_count = repo.search(job_name="*SIM")
        jobs, count = repo.search(job_name="*SIM", page=Page(limit=1))
        assert count == full_count
        assert len(jobs) == 1

    @pytest.mark.parametrize(
        "expid, pattern", [("a007", "*SIM"), ("a1x4", "*SIM")], ids=["pkl", "sql"]
    )
    def test_search_case_insensitive(
        self, fixture_mock_basic_config, expid: str, pattern: str
    ):
        """Search should be case-insensitive on both backends."""
        repo = create_jobs_repository(expid)
        upper, upper_count = repo.search(job_name=pattern)
        lower, lower_count = repo.search(job_name=pattern.lower())
        assert lower == upper
        assert lower_count == upper_count
        assert len(upper) > 0

    @pytest.mark.parametrize("expid", ["a007", "a1x4"])
    def test_search_order_deterministic_across_backends(
        self, fixture_mock_basic_config, expid: str
    ):
        """Search results should follow ``_order_key``."""
        repo = create_jobs_repository(expid)
        jobs, _ = repo.search()
        assert [job.name for job in jobs] == [
            job.name for job in sorted(jobs, key=_order_key)
        ]


class TestJobsOrder:
    @staticmethod
    def _row(name: str, chunk: int | None, split: int | None = None) -> JobRow:
        return JobRow(
            id=None,
            name=name,
            status=Status.COMPLETED,
            priority=0,
            section="SIM",
            date=datetime.datetime(2025, 1, 1),
            member="fc0",
            chunk=chunk,
            split=split,
            splits=None,
            out_path_local=None,
            err_path_local=None,
            out_path_remote=None,
            err_path_remote=None,
        )

    def test_order_key_sorts_chunks_splits_numerically(self):
        """The order key should sort by chunk and split numerically, not lexicographically."""
        chunks = [
            self._row(f"a000_20250101_fc0_{chunk}_SIM", chunk)
            for chunk in (10, 2, 12, 1)
        ]
        assert [row.chunk for row in sorted(chunks, key=_order_key)] == [1, 2, 10, 12]

        splits = [
            self._row("a000_20250101_fc0_1_SIM", 1, split) for split in (10, 1, 2)
        ]
        assert [row.split for row in sorted(splits, key=_order_key)] == [1, 2, 10]

    def test_order_key_puts_jobs_without_chunk_last(self):
        """Jobs without a chunk should be ordered after those with a chunk."""
        rows = [
            self._row("a000_20250101_fc0_NO_CHUNK", None),
            self._row("a000_20250101_fc0_1_SIM", 1),
        ]
        assert [row.name for row in sorted(rows, key=_order_key)] == [
            "a000_20250101_fc0_1_SIM",
            "a000_20250101_fc0_NO_CHUNK",
        ]


class TestJobsRepositoryWrapperFilter:
    """Wrapper filtering on both backends, read from the packaging database."""

    A6ZJ_WRAPPER = "a6zj_ASThread_17128472368642_1_4"

    def test_pkl_search_by_wrapper_selects_the_packaged_jobs(
        self, fixture_mock_basic_config
    ):
        """The wrapper filter keeps the jobs of that wrapper and reports it."""
        repo = create_jobs_repository("a6zj")
        assert isinstance(repo, JobsPklRepository)

        jobs, count = repo.search(wrapper=self.A6ZJ_WRAPPER, with_wrapper=True)

        assert count == 4
        assert [job.name for job in jobs] == [
            "a6zj_20000101_fc0_1_SIM",
            "a6zj_20000101_fc0_2_SIM",
            "a6zj_20000101_fc0_3_SIM",
            "a6zj_20000101_fc0_4_SIM",
        ]
        assert all(job.wrapper == self.A6ZJ_WRAPPER for job in jobs)

    def test_pkl_search_by_unknown_wrapper_selects_nothing(
        self, fixture_mock_basic_config
    ):
        repo = create_jobs_repository("a6zj")
        assert isinstance(repo, JobsPklRepository)

        assert repo.search(wrapper="a6zj_missing_wrapper") == ([], 0)

    def test_sql_search_by_wrapper_selects_the_jobs_that_report_it(
        self, fixture_mock_basic_config
    ):
        """The SQL wrapper filter agrees with the wrapper the jobs report."""
        repo = create_jobs_repository("a1x4")
        assert isinstance(repo, JobsSQLRepository)

        all_jobs, _ = repo.search(with_wrapper=True)
        packaged = [job for job in all_jobs if job.wrapper is not None]
        wrappers = {job.wrapper for job in packaged}
        assert len(wrappers) == 1
        wrapper = wrappers.pop()

        jobs, count = repo.search(wrapper=wrapper)

        assert count == len(packaged)
        assert [job.name for job in jobs] == [job.name for job in packaged]

    def test_sql_search_by_unknown_wrapper_selects_nothing(
        self, fixture_mock_basic_config
    ):
        repo = create_jobs_repository("a1x4")
        assert isinstance(repo, JobsSQLRepository)

        assert repo.search(wrapper="a1x4_missing_wrapper") == ([], 0)

    def test_sql_wrapper_is_the_latest_run(self, fixture_mock_basic_config):
        """The wrapper reported by the jobs is the latest run of that wrapper."""
        repo = create_jobs_repository("a1x4")
        assert isinstance(repo, JobsSQLRepository)

        jobs, _ = repo.search(with_wrapper=True)
        packaged_names = [job.name for job in jobs if job.wrapper is not None]
        assert packaged_names

        # Latest run is the one with highest run id, not the one with highest package_id
        expected = create_job_packages_repository("a1x4", preview=True).get_wrapper_map(
            packaged_names
        )
        assert set(expected.values()) == {"a1x4_ASThread_SIM_17858477032499_1_8"}
        assert [job.wrapper for job in jobs] == [expected.get(job.name) for job in jobs]

    @pytest.mark.parametrize(
        "wrapper, expected_total",
        [("any-wrapper", 0), ("NA", 10)],
        ids=["wrapper", "none"],
    )
    def test_sql_search_without_packaging(
        self, fixture_mock_basic_config, wrapper: str, expected_total: int
    ):
        """Without a packaging table every job is outside a wrapper."""
        repo = create_jobs_repository("a1x4")
        assert isinstance(repo, JobsSQLRepository)
        no_packaging = JobsSQLRepository(
            repo.expid, repo.engine, repo.table, wrapper_table=None
        )

        _, total = no_packaging.search(wrapper=wrapper)

        assert total == expected_total

    def test_pkl_search_without_packaging_returns_every_job(
        self, fixture_mock_basic_config
    ):
        """Without a packaging table every job is outside a wrapper."""
        repo = create_jobs_repository("a007")
        assert isinstance(repo, JobsPklRepository)

        _, total = repo.search()
        _, without_wrapper = repo.search(wrapper="NA")

        assert total > 0
        assert without_wrapper == total

    def test_wrappers_jobs_table_is_none_without_packaging(self):
        """An experiment whose database has no packaging table should report none."""
        engine = create_engine("sqlite:///:memory:")

        assert get_wrapper_jobs_table("a007", engine) is None

    def test_job_packages_repository_requires_a_table(self):
        """A packaging repository needs a table to read in order to be built."""
        with pytest.raises(ValueError):
            JobPackagesSQLRepository("a007", create_engine("sqlite:///:memory:"), [])

    def test_sql_grouping_by_wrapper_without_packaging_counts_as_na(
        self, fixture_mock_basic_config
    ):
        """The legacy wrapper table keeps only one wrapper per job, even if there are multiple runs."""
        repo = create_jobs_repository("a1x4")
        assert isinstance(repo, JobsSQLRepository)

        no_packaging = JobsSQLRepository(
            repo.expid, repo.engine, repo.table, wrapper_table=None
        )

        [counts] = no_packaging.get_properties_counts([JOBS_WRAPPER_HIERARCHY])
        _, total = no_packaging.search()

        assert sum(counts.values()) == total
        assert {key[0] for key in counts} == {"NA"}


class TestJobsCategoryCounts:

    @pytest.mark.parametrize("expid", ["a007", "a8qc", "a6zj", "a1x4"])
    @pytest.mark.parametrize(
        "hierarchy",
        [JOBS_CATEGORY_HIERARCHY, JOBS_WRAPPER_HIERARCHY],
        ids=["section", "wrapper"],
    )
    def test_every_leaf_counts_the_jobs_of_its_filters(
        self, fixture_mock_basic_config, expid: str, hierarchy: tuple
    ):
        """The counts of the leaves of the hierarchy should match the number of jobs."""
        repo = create_jobs_repository(expid)
        [counts] = repo.get_properties_counts([hierarchy])

        _, total = repo.search()

        assert sum(counts.values()) == total
        for key, count in counts.items():
            filters = dict(zip([prop.value for prop in hierarchy], key))
            _, filtered = repo.search(**filters)
            assert filtered == count, (key, filters)

    @pytest.mark.parametrize("expid", ["a007", "a6zj", "a1x4"])
    def test_groupings_are_counted_together(
        self, fixture_mock_basic_config, expid: str
    ):
        """One call should return one mapping per grouping, in the same order."""
        repo = create_jobs_repository(expid)

        [category_counts, wrapper_counts] = repo.get_properties_counts(
            [JOBS_CATEGORY_HIERARCHY, JOBS_WRAPPER_HIERARCHY]
        )

        assert category_counts == repo.get_properties_counts(
            [JOBS_CATEGORY_HIERARCHY]
        )[0]
        assert wrapper_counts == repo.get_properties_counts(
            [JOBS_WRAPPER_HIERARCHY]
        )[0]


class TestJobsRepositoryPages:

    @pytest.mark.parametrize("expid", ["a007", "a8qc", "a1x4"])
    @pytest.mark.parametrize(
        "limit, offset", [(1, 0), (3, 2), (5, 0), (2, 100), (3, 1000)]
    )
    def test_a_page_is_a_slice_of_the_whole_list(
        self, fixture_mock_basic_config, expid: str, limit: int, offset: int
    ):
        """Pages should be slices of the whole list, and the total count should match."""
        repo = create_jobs_repository(expid)
        everything, total = repo.search()

        page, page_total = repo.search(page=Page(limit=limit, offset=offset))

        assert page_total == total
        expected = everything[offset : offset + limit]
        assert [job.name for job in page] == [job.name for job in expected]
