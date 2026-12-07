import random
import re
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from autosubmit_api import config
from autosubmit_api.common.utils import to_utc_iso
from autosubmit_api.exceptions import InternalError
from autosubmit_api.models.jobs import JobCategoryProperty
from autosubmit_api.models.requests import (
    PAGINATION_LIMIT_DEFAULT,
    PAGINATION_LIMIT_MAX,
)
from autosubmit_api.models.responses import (
    ExperimentJobsCategoryTreeResponse,
    JobDetailResponse,
)
from autosubmit_api.repositories.experiment_run import ExperimentRunModel
from autosubmit_api.repositories.runner_processes import RunnerProcessesDataModel
from tests.utils import custom_return_value

ROUTER = "autosubmit_api.routers.v4.experiments"
SERVICES = "autosubmit_api.services"


class TestCASV2Login:
    endpoint = "/v4/auth/cas/v2/login"

    def test_redirect(
        self, fixture_fastapi_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ):
        random_url = f"https://${uuid4()!s}/"
        monkeypatch.setattr(config, "CAS_SERVER_URL", random_url)
        assert random_url == config.CAS_SERVER_URL

        response = fixture_fastapi_client.get(self.endpoint, follow_redirects=False)

        assert response.status_code in [HTTPStatus.FOUND, HTTPStatus.TEMPORARY_REDIRECT]
        assert response.has_redirect_location
        assert config.CAS_SERVER_URL in response.headers["Location"]

    def test_invalid_client(
        self, fixture_fastapi_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(
            "autosubmit_api.auth.utils.validate_client", custom_return_value(False)
        )
        response = fixture_fastapi_client.get(self.endpoint, params={"service": "asd"})
        assert response.status_code == HTTPStatus.UNAUTHORIZED

    @pytest.mark.parametrize(
        "cas_response, expected_status, expected_user",
        [
            pytest.param(
                b"<cas:serviceResponse xmlns:cas='http://www.yale.edu/tp/cas'>"
                b"<cas:authenticationSuccess><cas:user>jdoe</cas:user>"
                b"</cas:authenticationSuccess></cas:serviceResponse>",
                HTTPStatus.OK,
                "jdoe",
                id="success",
            ),
            pytest.param(
                b"<cas:serviceResponse xmlns:cas='http://www.yale.edu/tp/cas'>"
                b"<cas:authenticationFailure code='INVALID_TICKET'>"
                b"Ticket not recognized</cas:authenticationFailure>"
                b"</cas:serviceResponse>",
                HTTPStatus.UNAUTHORIZED,
                None,
                id="failure",
            ),
            pytest.param(
                b"<html>Service unavailable",
                HTTPStatus.UNAUTHORIZED,
                None,
                id="not_xml",
            ),
            pytest.param(
                b"<cas:serviceResponse xmlns:cas='http://www.yale.edu/tp/cas'>"
                b"</cas:serviceResponse>",
                HTTPStatus.UNAUTHORIZED,
                None,
                id="empty_service_response",
            ),
            pytest.param(
                b"<cas:serviceResponse xmlns:cas='http://www.yale.edu/tp/cas'>"
                b"<cas:authenticationSuccess></cas:authenticationSuccess>"
                b"</cas:serviceResponse>",
                HTTPStatus.UNAUTHORIZED,
                None,
                id="success_without_user",
            ),
            pytest.param(
                b"<serviceResponse><authenticationSuccess><user>jdoe</user>"
                b"</authenticationSuccess></serviceResponse>",
                HTTPStatus.UNAUTHORIZED,
                None,
                id="no_namespace",
            ),
        ],
    )
    def test_ticket_validation(
        self,
        fixture_fastapi_client: TestClient,
        monkeypatch: pytest.MonkeyPatch,
        cas_response: bytes,
        expected_status: HTTPStatus,
        expected_user: str | None,
    ):
        monkeypatch.setattr(
            "cas.CASClientV2.get_verification_response",
            lambda self, ticket: cas_response,
        )
        response = fixture_fastapi_client.get(
            self.endpoint, params={"ticket": "ST-1-test"}
        )
        assert response.status_code == expected_status
        assert response.json()["user"] == expected_user


class TestOIDCLogin:
    endpoint = "/v4/auth/oidc/login"

    def test_no_code(self, fixture_fastapi_client: TestClient):
        resp_obj = fixture_fastapi_client.get(
            self.endpoint, params={"redirect_uri": "foo"}
        ).json()
        assert resp_obj.get("authenticated") is False
        assert resp_obj.get("user") is None
        assert resp_obj.get("token") is None

    def test_valid(
        self, fixture_fastapi_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ):
        username = str(uuid4())
        monkeypatch.setattr(
            "autosubmit_api.auth.oidc.oidc_token_exchange",
            custom_return_value(
                {
                    "access_token": "access",
                    "id_token": "id",
                }
            ),
        )
        monkeypatch.setattr(
            "autosubmit_api.auth.oidc.oidc_resolve_username",
            custom_return_value(username),
        )

        response = fixture_fastapi_client.get(
            self.endpoint,
            params={"code": "123", "redirect_uri": "foo"},
            follow_redirects=False,
        )
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        assert resp_obj.get("authenticated") is True
        assert resp_obj.get("user") == username
        assert resp_obj.get("token") is not None

    def test_no_username(
        self, fixture_fastapi_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(
            "autosubmit_api.auth.oidc.oidc_token_exchange",
            custom_return_value(
                {
                    "access_token": "access",
                    "id_token": "id",
                }
            ),
        )
        monkeypatch.setattr(
            "autosubmit_api.auth.oidc.oidc_resolve_username", custom_return_value(None)
        )

        response = fixture_fastapi_client.get(
            self.endpoint,
            params={"code": "123", "redirect_uri": "foo"},
            follow_redirects=False,
        )
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        assert resp_obj.get("authenticated") is False
        assert resp_obj.get("user") is None
        assert resp_obj.get("token") is None


class TestGitHubOAuth2Login:
    endpoint = "/v4/auth/oauth2/github/login"

    @pytest.fixture
    def mock_github(self, monkeypatch: pytest.MonkeyPatch):
        """Mock GitHub's token exchange (post) and user lookup (get)."""
        monkeypatch.setattr(config, "GITHUB_OAUTH_WHITELIST_ORGANIZATION", None)
        monkeypatch.setattr(config, "GITHUB_OAUTH_WHITELIST_TEAM", None)
        with (
            patch("autosubmit_api.routers.v4.auth.requests.post") as mock_post,
            patch("autosubmit_api.routers.v4.auth.requests.get") as mock_get,
        ):
            yield mock_post, mock_get

    def test_no_code(self, fixture_fastapi_client: TestClient):
        response = fixture_fastapi_client.get(self.endpoint)

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        assert response.json()["authenticated"] is False

    @pytest.mark.parametrize(
        "params",
        [
            {"code": "123"},
            {"code": "123", "redirect_uri": "http://localhost:3000/login"},
        ],
    )
    def test_valid(self, fixture_fastapi_client: TestClient, mock_github, params: dict):
        mock_post, mock_get = mock_github
        mock_post.return_value.json.return_value = {"access_token": "access"}
        mock_get.return_value.json.return_value = {"login": "test_user"}

        response = fixture_fastapi_client.get(self.endpoint, params=params)

        assert response.status_code == HTTPStatus.OK
        assert response.json()["user"] == "test_user"
        # redirect_uri is forwarded to GitHub only when the client sends it
        token_request_data = mock_post.call_args.kwargs["data"]
        assert token_request_data.get("redirect_uri") == params.get("redirect_uri")

    def test_token_exchange_error(
        self, fixture_fastapi_client: TestClient, mock_github
    ):
        mock_post, mock_get = mock_github
        mock_post.return_value.json.return_value = {
            "error": "bad_verification_code",
            "error_description": "The code passed is incorrect or expired.",
        }

        response = fixture_fastapi_client.get(self.endpoint, params={"code": "123"})

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        assert response.json()["message"] == (
            "GitHub token exchange failed: The code passed is incorrect or expired."
        )
        mock_get.assert_not_called()


class TestJWTVerify:
    endpoint = "/v4/auth/verify-token"

    def test_unauthorized_no_token(self, fixture_fastapi_client: TestClient):
        response = fixture_fastapi_client.get(self.endpoint)
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        assert resp_obj.get("authenticated") is False
        assert resp_obj.get("user") is None

    def test_unauthorized_random_token(self, fixture_fastapi_client: TestClient):
        random_token = str(uuid4())
        response = fixture_fastapi_client.get(
            self.endpoint, headers={"Authorization": random_token}
        )
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        assert resp_obj.get("authenticated") is False
        assert resp_obj.get("user") is None

    def test_authorized(self, fixture_fastapi_client: TestClient):
        random_user = str(uuid4())
        payload = {
            "user_id": random_user,
            "sub": random_user,
            "iat": int(datetime.now(tz=timezone.utc).timestamp()),
            "exp": (
                datetime.now(timezone.utc)
                + timedelta(seconds=config.JWT_EXP_DELTA_SECONDS)
            ),
        }
        jwt_token = jwt.encode(payload, config.JWT_SECRET, config.JWT_ALGORITHM)

        response = fixture_fastapi_client.get(
            self.endpoint, headers={"Authorization": "Bearer " + jwt_token}
        )
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        assert resp_obj.get("authenticated") is True
        assert resp_obj.get("user") == random_user


class TestExperimentList:
    endpoint = "/v4/experiments"

    def test_page_size(self, fixture_fastapi_client: TestClient):
        # Default page size
        response = fixture_fastapi_client.get(self.endpoint)
        resp_obj: dict = response.json()
        assert resp_obj["pagination"]["page_size"] == PAGINATION_LIMIT_DEFAULT

        # Any page size
        page_size = random.randint(2, 100)
        response = fixture_fastapi_client.get(
            self.endpoint, params={"page_size": page_size}
        )
        resp_obj: dict = response.json()
        assert resp_obj["pagination"]["page_size"] == page_size

        # Unbounded page size
        response = fixture_fastapi_client.get(self.endpoint, params={"page_size": -1})
        resp_obj: dict = response.json()
        assert resp_obj["pagination"]["page_size"] is None
        assert (
            resp_obj["pagination"]["page_items"]
            == resp_obj["pagination"]["total_items"]
        )
        assert resp_obj["pagination"]["page"] == 1
        assert resp_obj["pagination"]["page"] == resp_obj["pagination"]["total_pages"]


class TestExperimentDetail:
    endpoint = "/v4/experiments/{expid}"

    def test_detail(self, fixture_fastapi_client: TestClient):
        expid = "a003"
        response = fixture_fastapi_client.get(self.endpoint.format(expid=expid))
        resp_obj: dict = response.json()

        assert resp_obj["id"] == 1
        assert resp_obj["name"] == expid
        assert (
            isinstance(resp_obj["description"], str)
            and len(resp_obj["description"]) > 0
        )
        assert (
            isinstance(resp_obj["autosubmit_version"], str)
            and len(resp_obj["autosubmit_version"]) > 0
        )


class TestExperimentEta:
    endpoint = "/v4/experiments/{expid}/eta"

    def test_eta(self, fixture_fastapi_client: TestClient):
        expid = "a003"
        response = fixture_fastapi_client.get(self.endpoint.format(expid=expid))
        resp_obj: dict = response.json()

        assert isinstance(resp_obj, dict)
        assert "eta_seconds" in resp_obj
        assert "chunks_total" in resp_obj
        assert "chunks_remaining" in resp_obj
        assert "avg_runtime_per_chunk_seconds" in resp_obj

    def test_eta_invalid_section(self, fixture_fastapi_client: TestClient):
        """Test that an invalid section returns 400."""
        expid = "a003"
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid),
            params={"section": "__INVALID_SECTION__"},
        )
        assert response.status_code == HTTPStatus.BAD_REQUEST
        assert response.json()["error"] is True

    def test_eta_invalid_experiment(self, fixture_fastapi_client: TestClient):
        """Test that an unknown experiment returns 404."""
        expid = "__INVALID_EXPERIMENT__"
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid),
            params={"section": "SIM"},
        )
        assert response.status_code == HTTPStatus.NOT_FOUND

    def test_eta_section_not_chunked(self, fixture_fastapi_client: TestClient):
        """Test that a section without chunked jobs returns 400."""
        expid = "a003"
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid),
            params={"section": "POST"},
        )
        assert response.status_code == HTTPStatus.BAD_REQUEST

    def test_eta_failing_computation(
        self, fixture_fastapi_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(
            f"{ROUTER}.ExperimentEtaService",
            MagicMock(side_effect=OSError("cannot compute eta")),
        )
        response = fixture_fastapi_client.get("/v4/experiments/a003/eta")

        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR


class TestExperimentJobs:
    endpoint = "/v4/experiments/{expid}/jobs"

    @pytest.mark.parametrize(
        "expid, view, expected_len",
        [
            ("a003", "quick", 8),
            ("a003", "base", 8),
            ("a1x4", "base", 10),
        ],
    )
    def test_jobs_views(
        self,
        fixture_fastapi_client: TestClient,
        expid: str,
        view: str,
        expected_len: int,
    ):
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid),
            params={"view": view},
        )
        assert response.status_code == HTTPStatus.OK
        resp_obj: dict = response.json()

        assert len(resp_obj["jobs"]) == expected_len

        for job in resp_obj["jobs"]:
            if view == "quick":
                assert isinstance(job, dict) and len(job.keys()) == 2
            else:
                assert isinstance(job, dict) and len(job.keys()) > 2
            assert isinstance(job["name"], str) and job["name"].startswith(expid)
            assert isinstance(job["status"], str)

        assert "pagination" in resp_obj
        pagination = resp_obj["pagination"]
        assert pagination["total_items"] == expected_len
        assert pagination["page_size"] is None
        assert pagination["total_pages"] == 1

    @pytest.mark.parametrize("expid", ["a003", "a1x4"])
    def test_jobs_extended_view(self, fixture_fastapi_client: TestClient, expid: str):
        """The extended view locates the job and returns its times."""
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid),
            params={"view": "extended"},
        )
        assert response.status_code == HTTPStatus.OK
        resp_obj: dict = response.json()

        assert len(resp_obj["jobs"]) > 0
        for job in resp_obj["jobs"]:
            assert set(job) == {
                "name",
                "status",
                "section",
                "chunk",
                "submit",
                "start",
                "finish",
            }

    def test_jobs_base_view(self, fixture_fastapi_client: TestClient):
        """The base view returns the content of the job list entry."""
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a007"), params={"view": "base"}
        )
        assert response.status_code == HTTPStatus.OK

        for job in response.json()["jobs"]:
            assert set(job) == {"name", "status"} | {
                "priority",
                "section",
                "date",
                "member",
                "chunk",
                "split",
                "splits",
                "out_path_local",
                "err_path_local",
                "out_path_remote",
                "err_path_remote",
            }

    @pytest.mark.parametrize("view", ["quick", "base"])
    def test_jobs_extended_fields_are_optional(
        self, fixture_fastapi_client: TestClient, view: str
    ):
        """The job times are not returned by the quick and base views."""
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a007"),
            params={"view": view},
        )
        assert response.status_code == HTTPStatus.OK

        for job in response.json()["jobs"]:
            assert "submit" not in job
            assert "start" not in job
            assert "finish" not in job

    def test_jobs_response_echoes_the_applied_filters(
        self, fixture_fastapi_client: TestClient
    ):
        """The filters are reported once per page, not on every job."""
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a003"),
            params={"view": "extended", "date": "2000-01-01", "chunk": "NA"},
        )
        assert response.status_code == HTTPStatus.OK
        resp_obj: dict = response.json()

        # A filter for the jobs without a value is reported as it was asked for,
        # and the filters that were not used are not reported at all
        assert resp_obj["filters"] == {"date": "2000-01-01", "chunk": "NA"}
        for job in resp_obj["jobs"]:
            assert "filters" not in job
            assert "date" not in job

    def test_jobs_response_reports_no_filters_when_none_was_used(
        self, fixture_fastapi_client: TestClient
    ):
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a003"), params={"view": "quick"}
        )
        assert response.status_code == HTTPStatus.OK

        assert response.json()["filters"] == {}

    def test_jobs_extended_view_times(self, fixture_fastapi_client: TestClient):
        """a007 has historical job data matching the job statuses."""
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a007"), params={"view": "extended"}
        )
        assert response.status_code == HTTPStatus.OK

        jobs = response.json()["jobs"]
        assert jobs
        for job in jobs:
            assert job["submit"] is not None
            assert job["start"] is not None
            assert job["finish"] is not None

    def test_repository_failure_returns_500(
        self, fixture_fastapi_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ):
        """A failure on our side is reported with the message of the error."""
        monkeypatch.setattr(
            "autosubmit_api.routers.v4.experiments.create_experiment_jobs_service",
            custom_return_value(
                MagicMock(
                    list_jobs=MagicMock(
                        side_effect=InternalError("Error while reading the job list")
                    )
                )
            ),
        )

        response = fixture_fastapi_client.get(self.endpoint.format(expid="a003"))

        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
        body = response.json()
        assert body["error"] is True
        assert body["error_message"] == "Error while reading the job list"

    @pytest.mark.parametrize(
        "expid, total, page, page_size, expected_items, expected_pages",
        [
            ("a1x4", 10, 1, 3, 3, 4),
            ("a1x4", 10, 4, 3, 1, 4),
            ("a1x4", 10, 1, 10, 10, 1),
            ("a007", 8, 1, 5, 5, 2),
            ("a007", 8, 2, 5, 3, 2),
        ],
    )
    def test_pagination(
        self,
        fixture_fastapi_client: TestClient,
        expid: str,
        total: int,
        page: int,
        page_size: int,
        expected_items: int,
        expected_pages: int,
    ):
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid),
            params={"page": page, "page_size": page_size},
        )
        assert response.status_code == HTTPStatus.OK
        resp_obj = response.json()
        pagination = resp_obj["pagination"]

        assert len(resp_obj["jobs"]) == expected_items
        assert pagination["total_items"] == total
        assert pagination["total_pages"] == expected_pages
        assert pagination["page"] == page
        assert pagination["page_size"] == page_size
        assert pagination["page_items"] == expected_items

    @pytest.mark.parametrize(
        "expid, job_name_filter, expected_count",
        [
            ("a1x4", "SIM", 8),
            ("a1x4", "!SIM", 2),
            ("a1x4", "_1_*SIM", 5),
            ("a007", "SIM", 2),
        ],
    )
    def test_filter_by_job_name(
        self,
        fixture_fastapi_client: TestClient,
        expid: str,
        job_name_filter: str,
        expected_count: int,
    ):
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid),
            params={"job_name": job_name_filter},
        )
        assert response.status_code == HTTPStatus.OK
        resp_obj = response.json()
        assert len(resp_obj["jobs"]) == expected_count
        assert resp_obj["pagination"]["total_items"] == expected_count

    @pytest.mark.parametrize(
        "expid, status_filter, expected_count",
        [
            ("a1x4", "WAITING", 9),
            ("a1x4", "READY", 1),
            ("a007", "COMPLETED", 8),
            ("a3tb", "QUEUING", 4),
            ("a3tb", "COMPLETED", 24),
        ],
    )
    def test_filter_by_status(
        self,
        fixture_fastapi_client: TestClient,
        expid: str,
        status_filter: str,
        expected_count: int,
    ):
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid),
            params={"status": status_filter},
        )
        assert response.status_code == HTTPStatus.OK
        resp_obj = response.json()
        assert len(resp_obj["jobs"]) == expected_count
        assert resp_obj["pagination"]["total_items"] == expected_count
        assert all(job["status"] == status_filter for job in resp_obj["jobs"])

    def test_page_size_without_page(self, fixture_fastapi_client: TestClient):
        """page_size provided without page should default to 1."""
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a1x4"), params={"page_size": 3}
        )
        assert response.status_code == HTTPStatus.OK
        body = response.json()
        assert body["pagination"]["page"] == 1
        assert body["pagination"]["page_size"] == 3
        assert len(body["jobs"]) == 3
        assert body["pagination"]["total_items"] == 10

    @pytest.mark.parametrize("page_size", [0, -1])
    def test_page_size_positive(
        self, fixture_fastapi_client: TestClient, page_size: int
    ):
        """page_size must be positive. 0 and negative are rejected."""
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a1x4"), params={"page_size": page_size}
        )
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        body = response.json()
        assert body["error"] is True
        assert "page_size" in body["error_message"]

    def test_page_size_over_limit_rejected(self, fixture_fastapi_client: TestClient):
        """page_size above the API limit should be rejected."""
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a1x4"),
            params={"page_size": PAGINATION_LIMIT_MAX + 1},
        )
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        body = response.json()
        assert body["error"] is True
        assert "page_size" in body["error_message"]

    def test_invalid_status_rejected(self, fixture_fastapi_client: TestClient):
        """An unknown status value should be rejected instead of returning empty."""
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a1x4"), params={"status": "NOT_A_STATUS"}
        )
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        body = response.json()
        assert body["error"] is True
        assert "Invalid job status" in body["error_message"]

    def test_invalid_page_rejected(self, fixture_fastapi_client: TestClient):
        """A non-integer page should be rejected with the API error envelope."""
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a1x4"), params={"page": "not-a-number"}
        )
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        body = response.json()
        assert body["error"] is True
        assert "page" in body["error_message"]

    def test_empty_paginated_result_reports_total_pages(
        self, fixture_fastapi_client: TestClient
    ):
        """A paginated request with no matches should still return >= 1 total pages."""
        # a1x4 has no FAILED jobs, so the filtered result is empty
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a1x4"),
            params={"page": 1, "page_size": 5, "status": "FAILED"},
        )
        assert response.status_code == HTTPStatus.OK
        body = response.json()
        assert body["jobs"] == []
        assert body["pagination"]["total_items"] == 0
        assert body["pagination"]["total_pages"] >= 1

    def test_unknown_experiment_returns_404(self, fixture_fastapi_client: TestClient):
        """An unknown experiment should return 404 error."""
        response = fixture_fastapi_client.get(self.endpoint.format(expid="test"))
        assert response.status_code == HTTPStatus.NOT_FOUND
        assert response.json()["error"] is True


class TestExperimentJobDetail:
    endpoint = "/v4/experiments/{expid}/jobs/{job_name}"

    def test_job_not_found(self, fixture_fastapi_client: TestClient):
        expid = "a003"
        job_name = "a003_NONEXISTENT_JOB"
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid, job_name=job_name)
        )

        assert response.status_code == HTTPStatus.NOT_FOUND

    def test_job_detail(self, fixture_fastapi_client: TestClient):
        expid = "a003"
        job_name = "a003_LOCAL_SETUP"
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid, job_name=job_name)
        )
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        assert resp_obj["name"] == job_name
        assert isinstance(resp_obj["status"], str)
        for field in JobDetailResponse.model_fields:
            assert field in resp_obj

    @pytest.mark.parametrize(
        "expid, job_name, expected",
        [
            (
                "a003",
                "a003_LOCAL_SETUP",
                {
                    "name": "a003_LOCAL_SETUP",
                    "section": "LOCAL_SETUP",
                    "status": "READY",
                    "member": None,
                    "chunk": None,
                    "split": None,
                    "splits": None,
                    "platform": "LOCAL",
                    "chunk_size": 4,
                    "chunk_unit": "month",
                    "processors": 1,
                    "last_wrapper": None,
                },
            ),
            (
                "a6zj",
                "a6zj_LOCAL_SETUP",
                {
                    "name": "a6zj_LOCAL_SETUP",
                    "section": "LOCAL_SETUP",
                    "status": "READY",
                    "member": None,
                    "chunk": None,
                    "split": None,
                    "splits": None,
                    "platform": "LOCAL",
                    "chunk_size": 4,
                    "chunk_unit": "month",
                    "processors": 1,
                    "last_wrapper": None,
                },
            ),
            (
                "a6zj",
                "a6zj_20000101_fc0_1_SIM",
                {
                    "name": "a6zj_20000101_fc0_1_SIM",
                    "section": "SIM",
                    "status": "WAITING",
                    "member": "fc0",
                    "chunk": 1,
                    "split": None,
                    "splits": None,
                    "date": "20000101",
                    "platform": "MARENOSTRUM4",
                    "wallclock": "00:05",
                    "chunk_size": 4,
                    "chunk_unit": "month",
                    "processors": 1,
                    "last_wrapper": "a6zj_ASThread_17128472368642_1_4",
                },
            ),
            (
                "a6zj",
                "a6zj_20000101_fc0_INI",
                {
                    "name": "a6zj_20000101_fc0_INI",
                    "section": "INI",
                    "status": "WAITING",
                    "member": "fc0",
                    "chunk": None,
                    "split": None,
                    "splits": None,
                    "date": "20000101",
                    "platform": "MARENOSTRUM4",
                    "wallclock": "00:05",
                    "chunk_size": 4,
                    "chunk_unit": "month",
                    "processors": 1,
                    "last_wrapper": None,
                },
            ),
            (
                "a3tb",
                "a3tb_19930101_fc01_1_SIM",
                {
                    "name": "a3tb_19930101_fc01_1_SIM",
                    "section": "SIM",
                    "status": "COMPLETED",
                    "member": "fc01",
                    "chunk": 1,
                    "split": None,
                    "splits": None,
                    "date": "19930101",
                    "remote_id": 21131708,
                    "qos": "debug",
                    "processors": 768,
                    "wallclock": "1:30",
                    "last_wrapper": None,
                },
            ),
            (
                "a1x4",
                "a1x4_20000101_fc0_2_1_SIM",
                {
                    "name": "a1x4_20000101_fc0_2_1_SIM",
                    "section": "SIM",
                    "status": "WAITING",
                    "member": "fc0",
                    "chunk": 2,
                    "split": 1,
                    "splits": 4,
                    "date": "20000101",
                    "platform": "MN5",
                    "wallclock": "00:05",
                    "chunk_size": 4,
                    "chunk_unit": "month",
                    "processors": 1,
                    "last_wrapper": None,
                },
            ),
        ],
    )
    def test_job_detail_fields(
        self,
        fixture_fastapi_client: TestClient,
        expid: str,
        job_name: str,
        expected: dict,
    ):
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid, job_name=job_name)
        )
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        for key, value in expected.items():
            assert key in resp_obj
            assert resp_obj[key] == value

    @pytest.mark.parametrize(
        "expid, job_name, out, err",
        [
            (
                "a3tb",
                "a3tb_19930101_fc01_1_SIM",
                "a3tb/tmp/LOG_a3tb/a3tb_19930101_fc01_1_SIM.20220315153049.out",
                "a3tb/tmp/LOG_a3tb/a3tb_19930101_fc01_1_SIM.20220315153049.err",
            ),
            (
                "a8qc",
                "a8qc_20220630_000_1_CLEAN",
                "a8qc/tmp/LOG_a8qc/a8qc_20220630_000_1_CLEAN.20250312185154.out.xz",
                "a8qc/tmp/LOG_a8qc/a8qc_20220630_000_1_CLEAN.20250312185154.err.gz",
            ),
        ],
    )
    def test_job_detail_paths_local(
        self,
        fixture_fastapi_client: TestClient,
        expid: str,
        job_name: str,
        out: str,
        err: str,
    ):
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid, job_name=job_name)
        )
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        assert isinstance(resp_obj["out_path_local"], str) and resp_obj[
            "out_path_local"
        ].endswith(out)
        assert isinstance(resp_obj["err_path_local"], str) and resp_obj[
            "err_path_local"
        ].endswith(err)

    def test_failing_retrieval_returns_500(
        self, fixture_fastapi_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(
            f"{ROUTER}.JobDetailRetriever",
            MagicMock(side_effect=OSError("cannot read the job")),
        )

        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a003", job_name="a003_LOCAL_SETUP")
        )

        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
        assert response.json()["error_message"] == (
            "Error while retrieving job details"
        )


class TestExperimentJobParents:
    endpoint = "/v4/experiments/{expid}/jobs/{job_name}/parents"

    def test_job_not_found(self, fixture_fastapi_client: TestClient):
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a003", job_name="a003_NONEXISTENT_JOB")
        )
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        assert resp_obj["parents"] == []

    def test_no_parents(self, fixture_fastapi_client: TestClient):
        # LOCAL_SETUP is the root — it has no parents
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a003", job_name="a003_LOCAL_SETUP")
        )
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        assert isinstance(resp_obj["parents"], list)
        assert len(resp_obj["parents"]) == 0

    @pytest.mark.parametrize(
        "expid, job_name, expected_parents",
        [
            ("a003", "a003_REMOTE_SETUP", ["a003_LOCAL_SETUP"]),
            ("a003", "a003_20220401_fc0_INI", ["a003_REMOTE_SETUP"]),
            ("a003", "a003_20220401_fc0_1_SIM", ["a003_20220401_fc0_INI"]),
            ("a6zj", "a6zj_REMOTE_SETUP", ["a6zj_LOCAL_SETUP"]),
            ("a6zj", "a6zj_20000101_fc0_INI", ["a6zj_REMOTE_SETUP"]),
            ("a6zj", "a6zj_20000101_fc0_1_SIM", ["a6zj_20000101_fc0_INI"]),
            (
                "a1x4",
                "a1x4_POST",
                [
                    "a1x4_20000101_fc0_2_1_SIM",
                    "a1x4_20000101_fc0_2_2_SIM",
                    "a1x4_20000101_fc0_2_3_SIM",
                    "a1x4_20000101_fc0_2_4_SIM",
                ],
            ),
        ],
    )
    def test_parents(
        self,
        fixture_fastapi_client: TestClient,
        expid: str,
        job_name: str,
        expected_parents: list,
    ):
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid, job_name=job_name)
        )
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        assert isinstance(resp_obj["parents"], list)
        assert len(resp_obj["parents"]) == len(expected_parents)
        parent_names = [p["job_name"] for p in resp_obj["parents"]]
        assert sorted(parent_names) == sorted(expected_parents)
        for parent in resp_obj["parents"]:
            assert "status" not in parent

    @pytest.mark.parametrize(
        "expid, job_name, expected_parents_with_status",
        [
            ("a003", "a003_REMOTE_SETUP", [("a003_LOCAL_SETUP", "READY")]),
            (
                "a1x4",
                "a1x4_POST",
                [
                    ("a1x4_20000101_fc0_2_1_SIM", "WAITING"),
                    ("a1x4_20000101_fc0_2_2_SIM", "WAITING"),
                    ("a1x4_20000101_fc0_2_3_SIM", "WAITING"),
                    ("a1x4_20000101_fc0_2_4_SIM", "WAITING"),
                ],
            ),
        ],
    )
    def test_parents_with_status(
        self,
        fixture_fastapi_client: TestClient,
        expid: str,
        job_name: str,
        expected_parents_with_status: list,
    ):
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid, job_name=job_name),
            params={"include_status": True},
        )
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        assert len(resp_obj["parents"]) == len(expected_parents_with_status)

        for parent in resp_obj["parents"]:
            assert "status" in parent
            expected_job_name, expected_status = expected_parents_with_status[
                resp_obj["parents"].index(parent)
            ]
            assert parent["job_name"] == expected_job_name
            assert parent["status"] == expected_status


class TestExperimentJobChildren:
    endpoint = "/v4/experiments/{expid}/jobs/{job_name}/children"

    def test_job_not_found(self, fixture_fastapi_client: TestClient):
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a003", job_name="a003_NONEXISTENT_JOB")
        )
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        assert resp_obj["children"] == []

    def test_no_children(self, fixture_fastapi_client: TestClient):
        # TRANSFER is a leaf — it has no children
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid="a003", job_name="a003_20220401_fc0_TRANSFER")
        )
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        assert isinstance(resp_obj["children"], list)
        assert len(resp_obj["children"]) == 0

    @pytest.mark.parametrize(
        "expid, job_name, expected_children",
        [
            ("a003", "a003_LOCAL_SETUP", ["a003_REMOTE_SETUP"]),
            ("a003", "a003_REMOTE_SETUP", ["a003_20220401_fc0_INI"]),
            ("a003", "a003_20220401_fc0_INI", ["a003_20220401_fc0_1_SIM"]),
            ("a6zj", "a6zj_LOCAL_SETUP", ["a6zj_REMOTE_SETUP"]),
            ("a6zj", "a6zj_20000101_fc0_INI", ["a6zj_20000101_fc0_1_SIM"]),
            ("a6zj", "a6zj_20000101_fc0_1_SIM", ["a6zj_20000101_fc0_2_SIM"]),
            (
                "a1x4",
                "a1x4_20000101_fc0_INI",
                [
                    "a1x4_20000101_fc0_1_1_SIM",
                    "a1x4_20000101_fc0_1_2_SIM",
                    "a1x4_20000101_fc0_1_3_SIM",
                    "a1x4_20000101_fc0_1_4_SIM",
                ],
            ),
        ],
    )
    def test_children(
        self,
        fixture_fastapi_client: TestClient,
        expid: str,
        job_name: str,
        expected_children: list,
    ):
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid, job_name=job_name)
        )
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        assert isinstance(resp_obj["children"], list)
        assert len(resp_obj["children"]) == len(expected_children)
        child_names = [c["job_name"] for c in resp_obj["children"]]
        assert sorted(child_names) == sorted(expected_children)
        for child in resp_obj["children"]:
            assert "status" not in child

    @pytest.mark.parametrize(
        "expid, job_name, expected_children_with_status",
        [
            ("a003", "a003_LOCAL_SETUP", [("a003_REMOTE_SETUP", "WAITING")]),
            (
                "a1x4",
                "a1x4_20000101_fc0_INI",
                [
                    ("a1x4_20000101_fc0_1_1_SIM", "WAITING"),
                    ("a1x4_20000101_fc0_1_2_SIM", "WAITING"),
                    ("a1x4_20000101_fc0_1_3_SIM", "WAITING"),
                    ("a1x4_20000101_fc0_1_4_SIM", "WAITING"),
                ],
            ),
        ],
    )
    def test_children_with_status(
        self,
        fixture_fastapi_client: TestClient,
        expid: str,
        job_name: str,
        expected_children_with_status: list,
    ):
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid, job_name=job_name),
            params={"include_status": True},
        )
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        assert len(resp_obj["children"]) == len(expected_children_with_status)
        for child, (expected_name, expected_status) in zip(
            resp_obj["children"], expected_children_with_status
        ):
            assert child["job_name"] == expected_name
            assert "status" in child
            assert child["status"] == expected_status


class TestExperimentJobsCategoryTree:
    endpoint = "/v4/experiments/{expid}/jobs-category-tree"

    def test_the_tree_counters_are_validated(self):
        """The tree is a typed structure: a non-numeric counter is rejected."""
        with pytest.raises(ValidationError):
            ExperimentJobsCategoryTreeResponse(
                properties_hierarchy=[JobCategoryProperty.DATE],
                category_tree={"2000-01-01": "not a count"},
            )

    @pytest.mark.parametrize("expid", ["a003", "a6zj"])
    def test_tree_nested_structure(
        self, fixture_fastapi_client: TestClient, expid: str
    ):
        """Tree should be date -> member -> section -> status -> int count."""
        response = fixture_fastapi_client.get(self.endpoint.format(expid=expid))
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK

        assert "properties_hierarchy" in resp_obj
        assert resp_obj["properties_hierarchy"] == [
            "date",
            "member",
            "section",
            "status",
        ]

        tree = resp_obj["category_tree"]
        assert isinstance(tree, dict)
        assert len(tree) > 0

        date_pattern = re.compile(r"^\d{4}-\d{2}-\d{2}$")
        for date_val, members in tree.items():
            assert isinstance(date_val, str)
            assert date_val == "NA" or date_pattern.match(date_val), (
                f"Unexpected date format: {date_val}"
            )
            assert isinstance(members, dict)
            for member_val, sections in members.items():
                assert isinstance(member_val, str)
                assert isinstance(sections, dict)
                for section_val, statuses in sections.items():
                    assert isinstance(section_val, str)
                    assert isinstance(statuses, dict)
                    for status_val, count in statuses.items():
                        assert isinstance(status_val, str)
                        assert isinstance(count, int) and count > 0

    def test_null_member_becomes_na(self, fixture_fastapi_client: TestClient):
        """Jobs without a member (e.g. LOCAL_SETUP) should appear under 'NA'."""
        response = fixture_fastapi_client.get(self.endpoint.format(expid="a003"))
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        tree = resp_obj["category_tree"]
        # a003 has no date/member
        assert "NA" in tree
        assert "NA" in tree["NA"]

    def test_total_count_matches_jobs(self, fixture_fastapi_client: TestClient):
        """Sum of all leaf counts must equal the total number of jobs."""
        response = fixture_fastapi_client.get(self.endpoint.format(expid="a003"))
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        tree = resp_obj["category_tree"]
        total = sum(
            count
            for members in tree.values()
            for sections in members.values()
            for statuses in sections.values()
            for count in statuses.values()
        )
        # a003 has 8 jobs in its pkl fixture
        assert total == 8

    def test_repo_error_returns_500(
        self, fixture_fastapi_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(
            "autosubmit_api.routers.v4.experiments.create_jobs_repository",
            custom_return_value(
                MagicMock(
                    get_properties_counts=MagicMock(side_effect=Exception("db error"))
                )
            ),
        )
        response = fixture_fastapi_client.get(self.endpoint.format(expid="a003"))

        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR


class TestExperimentWrappers:
    endpoint = "/v4/experiments/{expid}/wrappers"

    @pytest.mark.parametrize(
        "expid, expected_num_wrappers, expected_num_wrapped_jobs",
        [
            ("a6zj", 1, 4),
            ("a1x4", 1, 8),
        ],
    )
    def test_wrappers(
        self,
        fixture_fastapi_client: TestClient,
        expid: str,
        expected_num_wrappers: int,
        expected_num_wrapped_jobs: int,
    ):
        response = fixture_fastapi_client.get(self.endpoint.format(expid=expid))
        resp_obj: dict = response.json()

        assert isinstance(resp_obj, dict)
        assert isinstance(resp_obj["wrappers"], list)
        assert len(resp_obj["wrappers"]) == expected_num_wrappers

        wrapped_jobs = 0

        for wrapper in resp_obj["wrappers"]:
            assert isinstance(wrapper, dict)
            assert isinstance(wrapper["job_names"], list)

            assert isinstance(wrapper["wrapper_name"], str) and wrapper[
                "wrapper_name"
            ].startswith(expid)
            wrapped_jobs += len(wrapper["job_names"])

        assert wrapped_jobs == expected_num_wrapped_jobs


class TestExperimentFSConfig:
    endpoint = "/v4/experiments/{expid}/filesystem-config"

    def test_fs_config(self, fixture_fastapi_client: TestClient):
        expid = "a6zj"
        response = fixture_fastapi_client.get(self.endpoint.format(expid=expid))
        resp_obj: dict = response.json()

        assert isinstance(resp_obj, dict)
        assert isinstance(resp_obj["config"], dict)
        assert (
            isinstance(resp_obj["config"]["contains_nones"], bool)
            and not resp_obj["config"]["contains_nones"]
        )
        assert isinstance(resp_obj["config"]["JOBS"], dict)
        assert isinstance(resp_obj["config"]["WRAPPERS"], dict)
        assert isinstance(resp_obj["config"]["WRAPPERS"]["WRAPPER_V"], dict)

    def test_ruamel_yaml_objects(self, fixture_fastapi_client: TestClient):
        expid = "aa6f"
        response = fixture_fastapi_client.get(self.endpoint.format(expid=expid))
        resp_obj: dict = response.json()

        assert isinstance(resp_obj, dict)
        assert isinstance(resp_obj["config"], dict)
        assert (
            isinstance(resp_obj["config"]["contains_nones"], bool)
            and not resp_obj["config"]["contains_nones"]
        )
        assert isinstance(resp_obj["config"]["METADATA"], dict)
        assert (
            isinstance(resp_obj["config"]["METADATA"]["SCHEDULE"], str)
            and resp_obj["config"]["METADATA"]["SCHEDULE"]
            == "DTSTART:19900101 RRULE:FREQ=YEARLY;UNTIL=20000101\n"
        )

    def test_fs_config_v3_retro(self, fixture_fastapi_client: TestClient):
        expid = "a3tb"
        response = fixture_fastapi_client.get(self.endpoint.format(expid=expid))
        resp_obj: dict = response.json()

        assert isinstance(resp_obj, dict)
        assert isinstance(resp_obj["config"], dict)

        ALLOWED_CONFIG_KEYS = ["conf", "exp", "jobs", "platforms", "proj"]
        assert len(resp_obj["config"].keys()) == len(ALLOWED_CONFIG_KEYS) + 1
        assert (
            isinstance(resp_obj["config"]["contains_nones"], bool)
            and not resp_obj["config"]["contains_nones"]
        )
        for key in ALLOWED_CONFIG_KEYS:
            assert key in resp_obj["config"]
            assert isinstance(resp_obj["config"][key], dict)


class TestExperimentRuns:
    endpoint = "/v4/experiments/{expid}/runs"

    RUN_KEYS = {
        "run_id",
        "created",
        "start",
        "finish",
        "status",
        "chunk_unit",
        "chunk_size",
        "queuing",
        "running",
        "submitted",
        "completed",
        "failed",
        "suspended",
        "total",
        "sypd",
        "asypd",
    }

    @pytest.mark.parametrize("expid, num_runs", [("a6zj", 1), ("a3tb", 51)])
    def test_runs(self, expid: str, num_runs: int, fixture_fastapi_client: TestClient):
        response = fixture_fastapi_client.get(self.endpoint.format(expid=expid))
        resp_obj: dict = response.json()

        assert response.status_code == HTTPStatus.OK
        assert isinstance(resp_obj["runs"], list)
        assert len(resp_obj["runs"]) == num_runs

        for run in resp_obj["runs"]:
            assert isinstance(run, dict)
            assert set(run.keys()) == self.RUN_KEYS
            assert isinstance(run["run_id"], int)
            assert isinstance(run["created"], str) or run["created"] is None
            assert isinstance(run["start"], str) or run["start"] is None
            assert isinstance(run["finish"], str) or run["finish"] is None
            assert run["status"] in {
                "RUNNING",
                "COMPLETED",
                "FAILED",
                "SUSPENDED",
                "UNKNOWN",
            }
            assert isinstance(run["sypd"], float) or run["sypd"] is None
            assert isinstance(run["asypd"], float) or run["asypd"] is None

        # The newest run is reported first
        run_ids = [run["run_id"] for run in resp_obj["runs"]]
        assert run_ids == sorted(run_ids, reverse=True)

    def test_run_values(self, fixture_fastapi_client: TestClient):
        def get_runs(expid: str) -> list[dict]:
            response = fixture_fastapi_client.get(self.endpoint.format(expid=expid))
            assert response.status_code == HTTPStatus.OK
            return response.json()["runs"]

        # Run where every job is completed
        a007_last_run = get_runs("a007")[0]
        assert a007_last_run["run_id"] == 52
        # created is stored as a plain string, so it is reported as is
        assert a007_last_run["created"] == to_utc_iso(datetime(2024, 5, 21, 10, 9, 35))
        # The times are formatted like every other time of the API, in the local
        # time zone, so they are compared as instants instead of literal offsets
        assert datetime.fromisoformat(a007_last_run["start"]) == datetime(
            2024, 5, 21, 8, 9, 35, tzinfo=timezone.utc
        )
        assert datetime.fromisoformat(a007_last_run["finish"]) == datetime(
            2024, 5, 21, 8, 11, 33, tzinfo=timezone.utc
        )
        assert a007_last_run["status"] == "COMPLETED"
        assert a007_last_run["chunk_unit"] == "month"
        assert a007_last_run["chunk_size"] == 4
        assert a007_last_run["completed"] == 8
        assert a007_last_run["total"] == 8
        assert a007_last_run["sypd"] == pytest.approx(5760.0)
        assert a007_last_run["asypd"] == pytest.approx(3840.0)

        # Run that still has jobs in flight
        a3tb_last_run = get_runs("a3tb")[0]
        assert a3tb_last_run["run_id"] == 51
        assert a3tb_last_run["status"] == "SUSPENDED"
        assert a3tb_last_run["queuing"] == 1
        assert a3tb_last_run["completed"] == 28
        assert a3tb_last_run["total"] == 55
        assert a3tb_last_run["sypd"] == pytest.approx(15.79, rel=1e-2)
        assert a3tb_last_run["asypd"] is None

        # Run that never finished: the historical database stores a 0 timestamp
        a6zj_only_run = get_runs("a6zj")[0]
        assert a6zj_only_run["run_id"] == 1
        assert isinstance(a6zj_only_run["start"], str)
        assert a6zj_only_run["finish"] is None
        assert a6zj_only_run["status"] == "RUNNING"
        assert a6zj_only_run["sypd"] is None
        assert a6zj_only_run["asypd"] is None

    @pytest.mark.parametrize(
        ("finish", "queuing", "failed", "expected"),
        [
            # Jobs still pending and the run has not ended: the experiment is running
            (0, 1, 0, "RUNNING"),
            # An ended run with leftover counters is not running anymore
            (1716278975, 2, 0, "UNKNOWN"),
            (1716278975, 0, 1, "FAILED"),
        ],
    )
    def test_run_status(
        self,
        fixture_fastapi_client: TestClient,
        monkeypatch: pytest.MonkeyPatch,
        finish: int,
        queuing: int,
        failed: int,
        expected: str,
    ):
        class FakeRunsRepository:
            def get_all(self):
                return [
                    ExperimentRunModel(
                        run_id=1,
                        created="2024-05-21-10:09:35",
                        modified=None,
                        start=1716278975,
                        finish=finish,
                        chunk_unit="month",
                        chunk_size=4,
                        completed=0,
                        total=55,
                        failed=failed,
                        queuing=queuing,
                        running=0,
                        submitted=0,
                        suspended=0,
                        metadata=None,
                    )
                ]

        monkeypatch.setattr(
            f"{SERVICES}.experiment_runs.create_experiment_run_repository",
            MagicMock(return_value=FakeRunsRepository()),
        )

        response = fixture_fastapi_client.get(self.endpoint.format(expid="a003"))

        assert response.status_code == HTTPStatus.OK
        assert response.json()["runs"][0]["status"] == expected

    def test_unknown_experiment_returns_404(self, fixture_fastapi_client: TestClient):
        response = fixture_fastapi_client.get(self.endpoint.format(expid="aaaa"))

        assert response.status_code == HTTPStatus.NOT_FOUND

    def test_experiment_without_run_history_returns_no_runs(
        self, fixture_fastapi_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ):
        # An experiment that has never run has no historical database, which is not
        # an error: it has no runs
        monkeypatch.setattr(
            f"{SERVICES}.experiment_runs._has_run_history",
            MagicMock(return_value=False),
        )

        response = fixture_fastapi_client.get(self.endpoint.format(expid="a003"))

        assert response.status_code == HTTPStatus.OK
        assert response.json() == {"runs": []}

    def test_a_failing_repository_returns_500(
        self, fixture_fastapi_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(
            f"{SERVICES}.experiment_runs.create_experiment_run_repository",
            MagicMock(side_effect=OSError("cannot open the historical database")),
        )

        response = fixture_fastapi_client.get(self.endpoint.format(expid="a003"))

        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
        body = response.json()
        assert body["error"] is True
        assert body["error_message"] == "Error while getting experiment runs"


class TestExperimentRunConfig:
    endpoint = "/v4/experiments/{expid}/runs/{run_id}/config"

    def test_run_config(self, fixture_fastapi_client: TestClient):
        expid = "a6zj"
        run_id = 1
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid, run_id=run_id)
        )
        resp_obj: dict = response.json()

        assert isinstance(resp_obj, dict)
        assert isinstance(resp_obj["config"], dict)
        assert (
            isinstance(resp_obj["config"]["contains_nones"], bool)
            and not resp_obj["config"]["contains_nones"]
        )
        assert isinstance(resp_obj["config"]["JOBS"], dict)
        assert isinstance(resp_obj["config"]["WRAPPERS"], dict)
        assert isinstance(resp_obj["config"]["WRAPPERS"]["WRAPPER_V"], dict)

    @pytest.mark.parametrize("run_id", [51, 48, 31])
    def test_run_config_v3_retro(self, run_id: int, fixture_fastapi_client: TestClient):
        expid = "a3tb"
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid, run_id=run_id)
        )
        resp_obj: dict = response.json()

        assert isinstance(resp_obj, dict)
        assert isinstance(resp_obj["config"], dict)

        ALLOWED_CONFIG_KEYS = ["conf", "exp", "jobs", "platforms", "proj"]
        assert len(resp_obj["config"].keys()) == len(ALLOWED_CONFIG_KEYS) + 1
        assert (
            isinstance(resp_obj["config"]["contains_nones"], bool)
            and not resp_obj["config"]["contains_nones"]
        )
        for key in ALLOWED_CONFIG_KEYS:
            assert key in resp_obj["config"]
            assert isinstance(resp_obj["config"][key], dict)


class TestUserMetrics:
    endpoint = "/v4/experiments/{expid}/runs/{run_id}/user-metrics"

    @pytest.mark.parametrize(
        "expid, run_id, metrics_len, first_metric",
        [
            (
                "a6zj",
                1,
                1,
                {
                    "job_name": "a6zj_LOCAL_SETUP",
                    "metric_name": "metric1",
                    "metric_value": "123.45",
                },
            ),
            (
                "a6zj",
                3,
                2,
                {
                    "job_name": "a6zj_LOCAL_SETUP",
                    "metric_name": "metric1",
                    "metric_value": "234.56",
                },
            ),
        ],
    )
    def test_user_metrics(
        self,
        fixture_fastapi_client: TestClient,
        expid: str,
        run_id: int,
        metrics_len: int,
        first_metric: dict[str, Any],
    ):
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid, run_id=run_id)
        )
        resp_obj: dict = response.json()

        assert isinstance(resp_obj, dict)
        assert resp_obj["run_id"] == run_id

        assert isinstance(resp_obj["metrics"], list)
        assert len(resp_obj["metrics"]) == metrics_len
        assert isinstance(resp_obj["metrics"][0], dict)
        assert resp_obj["metrics"][0]["job_name"] == first_metric["job_name"]
        assert resp_obj["metrics"][0]["metric_name"] == first_metric["metric_name"]
        assert resp_obj["metrics"][0]["metric_value"] == first_metric["metric_value"]


class TestUserMetricsRuns:
    endpoint = "/v4/experiments/{expid}/user-metrics-runs"

    def test_user_metrics_runs(self, fixture_fastapi_client: TestClient):
        expid = "a6zj"
        response = fixture_fastapi_client.get(
            self.endpoint.format(expid=expid),
        )
        resp_obj: dict = response.json()

        assert isinstance(resp_obj, dict)
        assert isinstance(resp_obj["runs"], list)
        assert len(resp_obj["runs"]) == 2
        assert [obj["run_id"] for obj in resp_obj["runs"]] == [3, 1]


class TestUserPreferences:
    register_endpoint = "/v4/user-settings/preferred-username"
    get_endpoint = "/v4/user-settings/preferred-username"

    def _create_jwt_token(self, user_id: str) -> str:
        """Helper method to create a valid JWT token for testing."""
        payload = {
            "user_id": user_id,
            "sub": user_id,
            "iat": int(datetime.now(tz=timezone.utc).timestamp()),
            "exp": (
                datetime.now(tz=timezone.utc)
                + timedelta(seconds=config.JWT_EXP_DELTA_SECONDS)
            ),
        }
        return jwt.encode(payload, config.JWT_SECRET, config.JWT_ALGORITHM)

    def test_register_preferred_username_unauthorized(
        self, fixture_fastapi_client: TestClient
    ):
        """Test that registering a username without authentication fails."""
        response = fixture_fastapi_client.post(
            self.register_endpoint,
            json={"preferred_username": "test_user"},
        )

        assert response.status_code == HTTPStatus.UNAUTHORIZED

    def test_register_preferred_username_invalid_token(
        self, fixture_fastapi_client: TestClient
    ):
        """Test that registering with an invalid token fails."""
        response = fixture_fastapi_client.post(
            self.register_endpoint,
            json={"preferred_username": "test_user"},
            headers={"Authorization": "Bearer invalid_token"},
        )

        assert response.status_code == HTTPStatus.UNAUTHORIZED

    def test_register_preferred_username_success(
        self, fixture_fastapi_client: TestClient
    ):
        """Test successfully registering a preferred username."""
        user_id = str(uuid4())
        preferred_username = f"linux_user_{uuid4().hex[:8]}"
        jwt_token = self._create_jwt_token(user_id)

        # Test registration
        response = fixture_fastapi_client.post(
            self.register_endpoint,
            json={"preferred_username": preferred_username},
            headers={"Authorization": f"Bearer {jwt_token}"},
        )

        assert response.status_code == HTTPStatus.OK
        resp_obj: dict = response.json()

        assert resp_obj["user_id"] == user_id
        assert resp_obj["preferred_username"] == preferred_username
        assert isinstance(resp_obj["created"], str)
        assert isinstance(resp_obj["modified"], str)

        # Test retrieval
        get_response = fixture_fastapi_client.get(
            self.get_endpoint,
            headers={"Authorization": f"Bearer {jwt_token}"},
        )
        assert get_response.status_code == HTTPStatus.OK
        get_resp_obj: dict = get_response.json()
        assert get_resp_obj["user_id"] == user_id
        assert get_resp_obj["preferred_username"] == preferred_username
        assert isinstance(get_resp_obj["created"], str)
        assert isinstance(get_resp_obj["modified"], str)


class TestRunnerSetJobStatus:
    endpoint = "/v4/runners/command/set-job-status"

    def test_invalid_profile(self, fixture_fastapi_client: TestClient):
        response = fixture_fastapi_client.post(
            self.endpoint,
            json={
                "expid": "test_expid",
                "profile_name": "NON_EXISTENT_PROFILE",
                "command_params": {"final_status": "COMPLETED"},
            },
        )

        assert response.status_code != 200

    def test_disabled_endpoint(self, fixture_fastapi_client: TestClient):
        with patch(
            "autosubmit_api.routers.v4.runners.read_config_file"
        ) as mock_read_config:
            mock_read_config.return_value = {
                "RUNNER_CONFIGURATION": {
                    "PROFILES": {
                        "MY_PROFILE": {
                            "RUNNER_TYPE": "LOCAL",
                            "MODULE_LOADER_TYPE": "NO_MODULE",
                        }
                    },
                    "ENDPOINTS": {"SET_JOB_STATUS": {"ENABLED": False}},
                },
            }

            response = fixture_fastapi_client.post(
                self.endpoint,
                json={
                    "expid": "test_expid",
                    "profile_name": "MY_PROFILE",
                    "command_params": {
                        "final_status": "COMPLETED",
                        "job_names_list": ["JOB1", "JOB2"],
                    },
                },
            )

            assert response.status_code == 403
            assert "disabled" in response.json()["error_message"]

    def test_valid_ssh_request(self, fixture_fastapi_client: TestClient):
        # Mock read_config_file to include SSH_AUTOSUBMIT_DEV profile
        # and get_runner to return a mock runner
        with (
            patch(
                "autosubmit_api.runners.runner_config.read_config_file"
            ) as mock_read_config,
            patch("autosubmit_api.routers.v4.runners.get_runner") as mock_get_runner,
        ):
            mock_read_config.return_value = {
                "RUNNER_CONFIGURATION": {
                    "PROFILES": {
                        "SSH_AUTOSUBMIT_DEV": {
                            "RUNNER_TYPE": "SSH",
                            "MODULE_LOADER_TYPE": "CONDA",
                            "MODULES": ["autosubmit"],
                            "SSH": {
                                "HOST": "bscesautosubmit03.bsc.es",
                                "PORT": 22,
                            },
                        }
                    }
                }
            }

            mock_runner = MagicMock()
            mock_runner.set_job_status = AsyncMock(return_value="None")
            mock_get_runner.return_value = mock_runner

            response = fixture_fastapi_client.post(
                self.endpoint,
                json={
                    "expid": "test_expid",
                    "profile_name": "SSH_AUTOSUBMIT_DEV",
                    "profile_params": {
                        "SSH": {
                            "USERNAME": "test_user",
                        }
                    },
                    "command_params": {
                        "final_status": "COMPLETED",
                        "job_names_list": ["JOB1", "JOB2"],
                    },
                },
            )

            assert response.status_code == 200


class TestRunnerRunExperiment:
    endpoint = "/v4/runners/command/run-experiment"

    def test_disabled_endpoint(self, fixture_fastapi_client: TestClient):
        with patch(
            "autosubmit_api.routers.v4.runners.read_config_file"
        ) as mock_read_config:
            mock_read_config.return_value = {
                "RUNNER_CONFIGURATION": {
                    "ENDPOINTS": {"RUNNER_RUN": {"ENABLED": False}},
                },
            }

            response = fixture_fastapi_client.post(
                self.endpoint,
                json={
                    "expid": "test_expid",
                    "profile_name": "ANY_PROFILE",
                },
            )

            assert response.status_code == 403
            assert "disabled" in response.json()["error_message"]

    def test_valid_ssh_request(self, fixture_fastapi_client: TestClient):
        with (
            patch(
                "autosubmit_api.runners.runner_config.read_config_file"
            ) as mock_read_config,
            patch("autosubmit_api.routers.v4.runners.get_runner") as mock_get_runner,
        ):
            mock_read_config.return_value = {
                "RUNNER_CONFIGURATION": {
                    "PROFILES": {
                        "SSH_AUTOSUBMIT_DEV": {
                            "RUNNER_TYPE": "SSH",
                            "MODULE_LOADER_TYPE": "CONDA",
                            "MODULES": ["autosubmit"],
                            "SSH": {
                                "HOST": "bscesautosubmit03.bsc.es",
                                "PORT": 22,
                            },
                        }
                    }
                }
            }

            mock_runner = MagicMock()
            mock_runner.run = AsyncMock(return_value="None")
            mock_get_runner.return_value = mock_runner

            response = fixture_fastapi_client.post(
                self.endpoint,
                json={
                    "expid": "test_expid",
                    "profile_name": "SSH_AUTOSUBMIT_DEV",
                    "profile_params": {
                        "SSH": {
                            "USERNAME": "test_user",
                        }
                    },
                },
            )
            assert response.status_code == 200


class TestRunnerGetRunnerRunStatus:
    endpoint = "/v4/runners/command/get-runner-run-status"

    def test_disabled_endpoint(self, fixture_fastapi_client: TestClient):
        with patch(
            "autosubmit_api.routers.v4.runners.read_config_file"
        ) as mock_read_config:
            mock_read_config.return_value = {
                "RUNNER_CONFIGURATION": {
                    "ENDPOINTS": {"RUNNER_RUN": {"ENABLED": False}},
                },
            }

            response = fixture_fastapi_client.post(
                self.endpoint,
                json={"expid": "test_expid"},
            )

            assert response.status_code == 403
            assert "disabled" in response.json()["error_message"]

    def test_valid_request(self, fixture_fastapi_client: TestClient):
        with patch(
            "autosubmit_api.routers.v4.runners.create_runner_processes_repository"
        ) as mock_create_repo:
            mock_repo = MagicMock()
            mock_process = RunnerProcessesDataModel(
                id=1,
                expid="test_expid",
                pid=12345,
                status="RUNNING",
                runner="SSH",
                module_loader="CONDA",
                modules="autosubmit",
                created="2026-02-09T10:00:00",
                modified="2026-02-09T10:05:00",
            )

            mock_repo.get_last_process_by_expid.return_value = mock_process
            mock_create_repo.return_value = mock_repo

            response = fixture_fastapi_client.post(
                self.endpoint,
                json={"expid": "test_expid"},
            )

            assert response.status_code == 200
            resp_obj: dict = response.json()

            assert resp_obj["expid"] == mock_process.expid
            assert resp_obj["runner_id"] == mock_process.id
            assert resp_obj["runner"] == mock_process.runner
            assert resp_obj["module_loader"] == mock_process.module_loader
            assert resp_obj["modules"] == mock_process.modules
            assert resp_obj["status"] == mock_process.status
            assert resp_obj["pid"] == mock_process.pid
            assert resp_obj["created"] == mock_process.created
            assert resp_obj["modified"] == mock_process.modified

    def test_no_process_found(self, fixture_fastapi_client: TestClient):
        with patch(
            "autosubmit_api.routers.v4.runners.create_runner_processes_repository"
        ) as mock_create_repo:
            mock_repo = MagicMock()
            mock_repo.get_last_process_by_expid.return_value = None
            mock_create_repo.return_value = mock_repo

            response = fixture_fastapi_client.post(
                self.endpoint,
                json={"expid": "test_expid"},
            )

            assert response.status_code == 500


class TestRunnerStopExperiment:
    endpoint = "/v4/runners/command/stop-experiment"

    def test_disabled_endpoint(self, fixture_fastapi_client: TestClient):
        with patch(
            "autosubmit_api.routers.v4.runners.read_config_file"
        ) as mock_read_config:
            mock_read_config.return_value = {
                "RUNNER_CONFIGURATION": {
                    "ENDPOINTS": {"RUNNER_RUN": {"ENABLED": False}},
                },
            }

            response = fixture_fastapi_client.post(
                self.endpoint,
                json={"expid": "test_expid"},
            )

            assert response.status_code == 403
            assert "disabled" in response.json()["error_message"]

    def test_valid_ssh_request(self, fixture_fastapi_client: TestClient):
        with patch(
            "autosubmit_api.routers.v4.runners.get_runner_from_expid"
        ) as mock_get_runner_from_expid:
            mock_runner = MagicMock()
            mock_runner.stop = AsyncMock(return_value="None")
            mock_get_runner_from_expid.return_value = mock_runner

            response = fixture_fastapi_client.post(
                self.endpoint,
                json={"expid": "test_expid"},
            )

            assert response.status_code == 200
            resp_obj: dict = response.json()
            assert resp_obj["message"] == "Experiment test_expid stopped successfully."

    def test_stop_failure(self, fixture_fastapi_client: TestClient):
        with patch(
            "autosubmit_api.routers.v4.runners.get_runner_from_expid"
        ) as mock_get_runner_from_expid:
            mock_get_runner_from_expid.side_effect = Exception("Runner not found")

            response = fixture_fastapi_client.post(
                self.endpoint,
                json={"expid": "test_expid"},
            )

            assert response.status_code == 500


class TestRunnerCreateExperiment:
    endpoint = "/v4/runners/command/create-experiment"

    def test_disabled_endpoint(self, fixture_fastapi_client: TestClient):
        with patch(
            "autosubmit_api.routers.v4.runners.read_config_file"
        ) as mock_read_config:
            mock_read_config.return_value = {
                "RUNNER_CONFIGURATION": {
                    "ENDPOINTS": {"CREATE_EXPERIMENT": {"ENABLED": False}},
                },
            }

            response = fixture_fastapi_client.post(
                self.endpoint,
                json={
                    "profile_name": "ANY_PROFILE",
                    "command_params": {
                        "description": "Test experiment",
                    },
                },
            )

            assert response.status_code == 403
            assert "disabled" in response.json()["error_message"]

    def test_valid_local_request(self, fixture_fastapi_client: TestClient):
        with (
            patch(
                "autosubmit_api.runners.runner_config.read_config_file"
            ) as mock_read_config,
            patch("autosubmit_api.routers.v4.runners.get_runner") as mock_get_runner,
        ):
            mock_read_config.return_value = {
                "RUNNER_CONFIGURATION": {
                    "PROFILES": {
                        "LOCAL_AUTOSUBMIT_DEV": {
                            "RUNNER_TYPE": "LOCAL",
                            "MODULE_LOADER_TYPE": "CONDA",
                            "MODULES": ["autosubmit"],
                        }
                    }
                }
            }

            mock_runner = MagicMock()
            mock_runner.create_experiment = AsyncMock(return_value="a123")
            mock_get_runner.return_value = mock_runner

            response = fixture_fastapi_client.post(
                self.endpoint,
                json={
                    "profile_name": "LOCAL_AUTOSUBMIT_DEV",
                    "command_params": {
                        "description": "Test experiment",
                    },
                },
            )

            assert response.status_code == 200

    def test_no_description(self, fixture_fastapi_client: TestClient):
        response = fixture_fastapi_client.post(
            self.endpoint,
            json={
                "profile_name": "LOCAL_AUTOSUBMIT_DEV",
                "command_params": {
                    # No description provided
                },
            },
        )

        assert response.status_code != 200


class TestRunnerUpdateExperimentDescription:
    endpoint = "/v4/runners/command/update-experiment-description"

    def test_disabled_endpoint(self, fixture_fastapi_client: TestClient):
        with patch(
            "autosubmit_api.routers.v4.runners.read_config_file"
        ) as mock_read_config:
            mock_read_config.return_value = {
                "RUNNER_CONFIGURATION": {
                    "ENDPOINTS": {"UPDATE_EXPERIMENT_DETAILS": {"ENABLED": False}},
                },
            }

            response = fixture_fastapi_client.post(
                self.endpoint,
                json={
                    "expid": "test_expid",
                    "description": "New description",
                    "profile_name": "ANY_PROFILE",
                },
            )

            assert response.status_code == 403
            assert "disabled" in response.json()["error_message"]

    def test_valid_ssh_request(self, fixture_fastapi_client: TestClient):
        with (
            patch(
                "autosubmit_api.runners.runner_config.read_config_file"
            ) as mock_read_config,
            patch("autosubmit_api.routers.v4.runners.get_runner") as mock_get_runner,
        ):
            mock_read_config.return_value = {
                "RUNNER_CONFIGURATION": {
                    "PROFILES": {
                        "SSH_AUTOSUBMIT_DEV": {
                            "RUNNER_TYPE": "SSH",
                            "MODULE_LOADER_TYPE": "CONDA",
                            "MODULES": ["autosubmit"],
                            "SSH": {
                                "HOST": "bscesautosubmit03.bsc.es",
                                "PORT": 22,
                            },
                        }
                    }
                }
            }

            mock_runner = MagicMock()
            mock_runner.update_description = AsyncMock(return_value=None)
            mock_get_runner.return_value = mock_runner

            response = fixture_fastapi_client.post(
                self.endpoint,
                json={
                    "expid": "test_expid",
                    "description": "New description",
                    "profile_name": "SSH_AUTOSUBMIT_DEV",
                    "profile_params": {
                        "SSH": {
                            "USERNAME": "test_user",
                        }
                    },
                },
            )

            assert response.status_code == 200

    def test_invalid_profile(self, fixture_fastapi_client: TestClient):
        response = fixture_fastapi_client.post(
            self.endpoint,
            json={
                "expid": "test_expid",
                "description": "New description",
                "profile_name": "NON_EXISTENT_PROFILE",
            },
        )

        assert response.status_code != 200

    def test_runner_failure(self, fixture_fastapi_client: TestClient):
        with (
            patch(
                "autosubmit_api.runners.runner_config.read_config_file"
            ) as mock_read_config,
            patch("autosubmit_api.routers.v4.runners.get_runner") as mock_get_runner,
        ):
            mock_read_config.return_value = {
                "RUNNER_CONFIGURATION": {
                    "PROFILES": {
                        "LOCAL_AUTOSUBMIT_DEV": {
                            "RUNNER_TYPE": "LOCAL",
                            "MODULE_LOADER_TYPE": "NO_MODULE",
                        }
                    }
                }
            }

            mock_runner = MagicMock()
            mock_runner.update_description = AsyncMock(
                side_effect=RuntimeError("Update failed")
            )
            mock_get_runner.return_value = mock_runner

            response = fixture_fastapi_client.post(
                self.endpoint,
                json={
                    "expid": "test_expid",
                    "description": "New description",
                    "profile_name": "LOCAL_AUTOSUBMIT_DEV",
                },
            )

            assert response.status_code == 500


class TestRunnerConfigurations:
    @pytest.mark.parametrize(
        "file_content, expected",
        [
            (
                {},
                {
                    "SET_JOB_STATUS": {"ENABLED": True},
                    "RUNNER_RUN": {"ENABLED": True},
                    "CREATE_EXPERIMENT": {"ENABLED": True},
                },
            ),
            (
                {
                    "RUNNER_CONFIGURATION": {
                        "ENDPOINTS": {
                            "SET_JOB_STATUS": {"ENABLED": False},
                            "RUNNER_RUN": {"ENABLED": False},
                            "CREATE_EXPERIMENT": {"ENABLED": False},
                        }
                    }
                },
                {
                    "SET_JOB_STATUS": {"ENABLED": False},
                    "RUNNER_RUN": {"ENABLED": False},
                    "CREATE_EXPERIMENT": {"ENABLED": False},
                },
            ),
            (
                {
                    "RUNNER_CONFIGURATION": {
                        "ENDPOINTS": {
                            "SET_JOB_STATUS": {
                                "ENABLED": False,
                                "EXTRA_KEY": "foo",
                            },
                            "CREATE_EXPERIMENT": {"ENABLED": True},
                        }
                    }
                },
                {
                    "SET_JOB_STATUS": {"ENABLED": False, "EXTRA_KEY": "foo"},
                    "RUNNER_RUN": {"ENABLED": True},
                    "CREATE_EXPERIMENT": {"ENABLED": True},
                },
            ),
            (
                {
                    "RUNNER_CONFIGURATION": {
                        "ENDPOINTS": {
                            "SET_JOB_STATUS": {
                                "EXTRA_KEY": "foo",
                            },
                        }
                    }
                },
                {
                    "SET_JOB_STATUS": {"ENABLED": True, "EXTRA_KEY": "foo"},
                    "RUNNER_RUN": {"ENABLED": True},
                    "CREATE_EXPERIMENT": {"ENABLED": True},
                },
            ),
        ],
    )
    def test_endpoints_configuration(
        self, fixture_fastapi_client: TestClient, file_content: dict, expected: dict
    ):
        endpoint = "/v4/runners/configuration/endpoints"

        with patch(
            "autosubmit_api.routers.v4.runners.read_config_file"
        ) as mock_read_config:
            mock_read_config.return_value = file_content

            response = fixture_fastapi_client.get(
                endpoint,
            )

        resp_obj: dict = response.json()

        assert resp_obj == expected

        # for endpoint_name in ["SET_JOB_STATUS", "RUNNER_RUN", "CREATE_EXPERIMENT"]:
        #     assert endpoint_name in resp_obj
        #     assert "ENABLED" in resp_obj[endpoint_name]
        #     assert (
        #         isinstance(resp_obj[endpoint_name]["ENABLED"], bool)
        #         and resp_obj[endpoint_name]["ENABLED"] is True
        #     )


class TestUnknownExperiment:
    """A missing experiment is a client error, not a server error."""

    @pytest.mark.parametrize(
        "endpoint",
        [
            "/v4/experiments/{expid}/jobs",
            "/v4/experiments/{expid}/jobs-category-tree",
            "/v4/experiments/{expid}/jobs/{job_name}",
            "/v4/experiments/{expid}/jobs/{job_name}/parents",
            "/v4/experiments/{expid}/jobs/{job_name}/children",
            "/v4/experiments/{expid}/eta",
            "/v4/experiments/{expid}/wrappers",
        ],
    )
    def test_not_found(self, fixture_fastapi_client: TestClient, endpoint: str):
        response = fixture_fastapi_client.get(
            endpoint.format(expid="non_existing_exp", job_name="non_existing_job")
        )

        assert response.status_code == HTTPStatus.NOT_FOUND
        body = response.json()
        assert body["error"] is True
        assert "not found" in body["error_message"]
