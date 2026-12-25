from typing import Any, Optional

import jwt
import requests

from autosubmit_api import config
from autosubmit_api.logger import logger


def oidc_token_exchange(
    code: str, redirect_uri: Optional[str] = None
) -> dict[str, Any]:
    """Exchange an OIDC authorization code for token endpoint data.

    :param code: Authorization code received from the OIDC provider callback.
    :param redirect_uri: Redirect URI used in the authorization request, if any.
    :returns: Token exchange response dictionary, or an empty dictionary if the
        provider response is not a valid JSON object.
    """
    payload: dict[str, Any] = {
        "client_id": config.OIDC_CLIENT_ID,
        "client_secret": config.OIDC_CLIENT_SECRET,
        "code": code,
        "grant_type": "authorization_code",
    }

    if redirect_uri:
        payload["redirect_uri"] = redirect_uri

    response = requests.post(
        config.OIDC_TOKEN_URL,
        data=payload,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )

    try:
        resp_obj = response.json()
    except ValueError as exc:
        logger.warning("Unexpected OIDC token exchange response: %s", exc)
        return {}

    if not isinstance(resp_obj, dict):
        logger.warning(
            "Unexpected OIDC token exchange payload type: %s", type(resp_obj).__name__
        )
        return {}

    return resp_obj


def oidc_resolve_username(
    id_token: Optional[str], access_token: Optional[str]
) -> Optional[str]:
    """Resolve the username claim from the OIDC ``id_token`` or userinfo endpoint.

    :param id_token: Encoded OIDC ID token returned by the token endpoint.
    :param access_token: OAuth2 access token returned by the token endpoint.
    :returns: Resolved username string, or ``None`` if unavailable or invalid.
    """
    # Which claim to use as username
    oidc_username_claim = (
        config.OIDC_USERNAME_CLAIM if config.OIDC_USERNAME_CLAIM else "sub"
    )

    # Get username from id_token or userinfo
    if config.OIDC_USERNAME_SOURCE == "userinfo":
        if not access_token or not isinstance(access_token, str):
            return None

        # Get username from userinfo endpoint
        response = requests.get(
            config.OIDC_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        try:
            user_info = response.json()
        except ValueError as exc:
            logger.warning("Unexpected OIDC userinfo response: %s", exc)
            return None

        if not isinstance(user_info, dict):
            logger.warning(
                "Unexpected OIDC userinfo payload type: %s", type(user_info).__name__
            )
            return None

        username = user_info.get(oidc_username_claim)
    else:
        if not id_token or not isinstance(id_token, str):
            return None

        # Get username from id_token
        try:
            id_token_payload = jwt.decode(
                id_token.encode("utf-8"), options={"verify_signature": False}
            )
        except jwt.PyJWTError as exc:
            logger.warning("Failed to decode OIDC id_token: %s", exc)
            return None

        if not isinstance(id_token_payload, dict):
            logger.warning(
                "Unexpected OIDC id_token payload type: %s",
                type(id_token_payload).__name__,
            )
            return None

        username = id_token_payload.get(oidc_username_claim)

    return username if isinstance(username, str) and username else None
