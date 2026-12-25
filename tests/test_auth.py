import os
from typing import Any
from unittest.mock import patch
from urllib.parse import parse_qs
from uuid import uuid4

import jwt
import pytest
import requests
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from autosubmit_api import auth, config
from autosubmit_api.auth import ProtectionLevels, auth_token_dependency
from autosubmit_api.auth.oidc import oidc_resolve_username, oidc_token_exchange
from autosubmit_api.auth.utils import generate_jwt_token, validate_client
from autosubmit_api.config.basicConfig import APIBasicConfig
from tests.utils import custom_return_value

TEST_ID_TOKEN_SECRET = "autosubmit-api-test-id-token-secret"


class TestCommonAuth:
    def test_mock_env_protection_level(self):
        assert os.environ.get("PROTECTION_LEVEL") == "NONE"
        assert config.PROTECTION_LEVEL == "NONE"

    def test_levels_enum(self):
        assert ProtectionLevels.ALL > ProtectionLevels.WRITEONLY
        assert ProtectionLevels.WRITEONLY > ProtectionLevels.NONE

    @pytest.mark.asyncio
    async def test_dependency(self, monkeypatch: pytest.MonkeyPatch):
        """Test different authorization levels.

        Setting an AUTHORIZATION_LEVEL=ALL will protect all routes no matter it's protection level.
        If a route is set with level = NONE, will be always protected.
        """
        # Invalid credentials
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer", credentials="invalid_token"
        )

        # Test on AuthorizationLevels.ALL
        monkeypatch.setattr(
            auth,
            "_parse_protection_level_env",
            custom_return_value(ProtectionLevels.ALL),
        )

        with pytest.raises(HTTPException):
            await auth_token_dependency(threshold=ProtectionLevels.ALL)(credentials)

        with pytest.raises(HTTPException):
            await auth_token_dependency(threshold=ProtectionLevels.WRITEONLY)(
                credentials
            )

        with pytest.raises(HTTPException):
            await auth_token_dependency(threshold=ProtectionLevels.NONE)(credentials)

        # Test on AuthorizationLevels.WRITEONLY
        monkeypatch.setattr(
            auth,
            "_parse_protection_level_env",
            custom_return_value(ProtectionLevels.WRITEONLY),
        )

        assert (
            await auth_token_dependency(threshold=ProtectionLevels.ALL)(credentials)
            is None
        )

        with pytest.raises(HTTPException):
            await auth_token_dependency(threshold=ProtectionLevels.WRITEONLY)(
                credentials
            )

        with pytest.raises(HTTPException):
            await auth_token_dependency(threshold=ProtectionLevels.NONE)(credentials)

        # Test on AuthorizationLevels.NONE
        monkeypatch.setattr(
            auth,
            "_parse_protection_level_env",
            custom_return_value(ProtectionLevels.NONE),
        )

        assert (
            await auth_token_dependency(threshold=ProtectionLevels.ALL)(credentials)
            is None
        )

        assert (
            await auth_token_dependency(threshold=ProtectionLevels.WRITEONLY)(
                credentials
            )
            is None
        )

        with pytest.raises(HTTPException):
            await auth_token_dependency(threshold=ProtectionLevels.NONE)(credentials)

    def test_validate_client(
        self, monkeypatch: pytest.MonkeyPatch, fixture_mock_basic_config
    ):
        # No ALLOWED_CLIENTS
        monkeypatch.setattr(APIBasicConfig, "ALLOWED_CLIENTS", [])
        assert validate_client(str(uuid4())) is False

        # Wildcard ALLOWED_CLIENTS
        monkeypatch.setattr(APIBasicConfig, "ALLOWED_CLIENTS", ["*"])
        assert validate_client(str(uuid4())) is True

        # Registered client. The received with longer path
        random_client = str(uuid4())
        monkeypatch.setattr(APIBasicConfig, "ALLOWED_CLIENTS", [random_client])
        assert validate_client(random_client + str(uuid4())) is True


def test_generate_jwt_token():
    token = generate_jwt_token("test_user")

    assert isinstance(token, str)
    assert len(token.split(".")) == 3

    token_content = jwt.decode(token, config.JWT_SECRET, config.JWT_ALGORITHM)
    assert token_content["user_id"] == "test_user"
    assert token_content["sub"] == "test_user"
    assert isinstance(token_content["iat"], int)
    assert isinstance(token_content["exp"], int)
    assert token_content["exp"] > token_content["iat"]


class TestOIDC:
    def test_oidc_token_exchange(self):
        code = "test_code"
        redirect_uri = "http://localhost/callback"

        expected_headers = {
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        }

        with patch("autosubmit_api.auth.oidc.requests.post") as mock_post:
            mock_post.return_value.json.return_value = {"access_token": "test_token"}

            # Call the function
            response = oidc_token_exchange(code, redirect_uri)

            # Assert requests.post was called with the correct arguments
            assert mock_post.call_args.kwargs["headers"] == expected_headers

            called_data = mock_post.call_args.kwargs["data"]
            assert called_data == {
                "client_id": config.OIDC_CLIENT_ID,
                "client_secret": config.OIDC_CLIENT_SECRET,
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
            }

            # Assert the response is as expected
            assert response == {"access_token": "test_token"}

    def test_oidc_token_exchange_encodes_special_characters(self):
        """Ensure form parameters with reserved characters cannot inject extra fields."""
        code = "abc&grant_type=client_credentials"
        redirect_uri = "https://example.com/callback?a=1&b=2"

        with (
            patch("autosubmit_api.auth.oidc.config") as mock_config,
            patch("autosubmit_api.auth.oidc.requests.post") as mock_post,
        ):
            mock_config.OIDC_TOKEN_URL = "https://idp.example/token"
            mock_config.OIDC_CLIENT_ID = "client_1"
            mock_config.OIDC_CLIENT_SECRET = "s3cr3t&x=y+z"
            mock_post.return_value.json.return_value = {"access_token": "test_token"}

            oidc_token_exchange(code, redirect_uri)

            called_data = mock_post.call_args.kwargs["data"]
            prepared = requests.Request(
                "POST", "https://idp.example/token", data=called_data
            ).prepare()
            parsed = parse_qs(prepared.body)

            assert parsed == {
                "client_id": ["client_1"],
                "client_secret": ["s3cr3t&x=y+z"],
                "code": [code],
                "grant_type": ["authorization_code"],
                "redirect_uri": [redirect_uri],
            }

    @pytest.mark.parametrize(
        "side_effect, return_value",
        [
            pytest.param(ValueError("No JSON"), None, id="non_json"),
            pytest.param(None, ["unexpected"], id="non_dict_list"),
            pytest.param(None, None, id="null_json"),
        ],
    )
    def test_oidc_token_exchange_invalid_response(
        self, side_effect: Exception | None, return_value: Any
    ):
        """Return an empty dict when the token endpoint responds with invalid payloads."""
        with patch("autosubmit_api.auth.oidc.requests.post") as mock_post:
            if side_effect is not None:
                mock_post.return_value.json.side_effect = side_effect
            else:
                mock_post.return_value.json.return_value = return_value

            assert oidc_token_exchange("test_code") == {}

    @pytest.mark.parametrize(
        "id_token",
        [
            pytest.param(None, id="none_id_token"),
            pytest.param("", id="empty_id_token"),
            pytest.param("not-a-valid-jwt", id="malformed_id_token"),
        ],
    )
    def test_oidc_resolve_username_missing_or_invalid_id_token(
        self, id_token: str | None
    ):
        """Return None instead of raising when id_token is missing or malformed."""
        with patch("autosubmit_api.auth.oidc.config") as mock_config:
            mock_config.OIDC_USERNAME_SOURCE = "id_token"
            mock_config.OIDC_USERNAME_CLAIM = "sub"

            assert oidc_resolve_username(id_token, "test_access_token") is None

    @pytest.mark.parametrize(
        "access_token",
        [
            pytest.param(None, id="none_access_token"),
            pytest.param("", id="empty_access_token"),
        ],
    )
    def test_oidc_resolve_username_missing_access_token_skips_userinfo(
        self, access_token: str | None
    ):
        """Return None without calling the userinfo endpoint when access_token is missing."""
        with (
            patch("autosubmit_api.auth.oidc.config") as mock_config,
            patch("autosubmit_api.auth.oidc.requests.get") as mock_get,
        ):
            mock_config.OIDC_USERNAME_SOURCE = "userinfo"
            mock_config.OIDC_USERNAME_CLAIM = "sub"

            assert oidc_resolve_username("test_id_token", access_token) is None
            mock_get.assert_not_called()

    @pytest.mark.parametrize(
        "side_effect, return_value",
        [
            pytest.param(ValueError("No JSON"), None, id="non_json"),
            pytest.param(None, ["unexpected"], id="non_dict_list"),
        ],
    )
    def test_oidc_resolve_username_invalid_userinfo_response(
        self, side_effect: Exception | None, return_value: Any
    ):
        """Return None when the userinfo endpoint responds with invalid payloads."""
        with (
            patch("autosubmit_api.auth.oidc.config") as mock_config,
            patch("autosubmit_api.auth.oidc.requests.get") as mock_get,
        ):
            mock_config.OIDC_USERNAME_SOURCE = "userinfo"
            mock_config.OIDC_USERNAME_CLAIM = "sub"
            if side_effect is not None:
                mock_get.return_value.json.side_effect = side_effect
            else:
                mock_get.return_value.json.return_value = return_value

            assert oidc_resolve_username("test_id_token", "test_token") is None

    @pytest.mark.parametrize(
        "id_token_content, oidc_username_claim, expected_username",
        [
            ({"sub": "test_user"}, None, "test_user"),
            ({"sub": "test_user2"}, "sub", "test_user2"),
            ({"email": "test_email"}, "email", "test_email"),
            ({"sub": "test_user"}, "invalid", None),
        ],
    )
    def test_oidc_resolve_username_from_id_token(
        self,
        id_token_content: dict[str, Any],
        oidc_username_claim: str | None,
        expected_username: str | None,
    ):
        """Test OIDC_USERNAME_SOURCE="id_token" with parametrized OIDC_USERNAME_CLAIM."""
        id_token = jwt.encode(id_token_content, TEST_ID_TOKEN_SECRET, algorithm="HS256")

        with patch("autosubmit_api.auth.oidc.config") as mock_config:
            mock_config.OIDC_USERNAME_SOURCE = "id_token"
            mock_config.OIDC_USERNAME_CLAIM = oidc_username_claim

            username = oidc_resolve_username(id_token, "test_access_token")

            assert username == expected_username

    @pytest.mark.parametrize(
        "user_info, oidc_username_claim, expected_username",
        [
            ({"sub": "test_user"}, None, "test_user"),
            ({"sub": "test_user2"}, "sub", "test_user2"),
            ({"email": "test_email"}, "email", "test_email"),
            ({"sub": "test_user"}, "invalid", None),
        ],
    )
    def test_oidc_resolve_username_from_userinfo(
        self,
        user_info: dict[str, Any],
        oidc_username_claim: str | None,
        expected_username: str | None,
    ):
        """Test OIDC_USERNAME_SOURCE="userinfo" with parametrized OIDC_USERNAME_CLAIM."""
        access_token = "test_token"

        with patch("autosubmit_api.auth.oidc.config") as mock_config:
            mock_config.OIDC_USERNAME_SOURCE = "userinfo"
            mock_config.OIDC_USERNAME_CLAIM = oidc_username_claim

            with patch("autosubmit_api.auth.oidc.requests.get") as mock_get:
                mock_get.return_value.json.return_value = user_info

                username = oidc_resolve_username("test_id_token", access_token)

                assert mock_get.call_args[1]["headers"] == {
                    "Authorization": f"Bearer {access_token}"
                }

                assert username == expected_username


@pytest.mark.parametrize(
    "secret_token, input_token, expected_result",
    [
        ("my_secret", "my_secret", True),
        ("my_secret", "wrong_secret", False),
        ("wrong_secret", "my_secret", False),
        ("", "", False),  # Empty secret_token
        (None, "my_secret", False),
        (12345, "my_secret", False),  # Non-string secret_token
        ("my_secret", None, False),  # None input_token
        ("my_secret", 12345, False),  # Non-string input_token
        (12345, 12345, False),  # Both non-string
    ],
)
def test_verify_secret_token(
    secret_token: Any,
    input_token: Any,
    expected_result: bool,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr("autosubmit_api.config.AS_API_SECRET_TOKEN", secret_token)
    assert auth.verify_secret_token(input_token) is expected_result
