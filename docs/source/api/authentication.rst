.. _apiAuthentication:

Authentication
==============

Protected endpoints expect a JWT in the ``Authorization`` header using the ``Bearer`` scheme:

.. code-block:: http

   GET /v4/experiments HTTP/1.1
   Authorization: Bearer <jwt>

How to obtain a token
---------------------

Tokens are issued by one of the login endpoints, depending on which identity provider
your deployment has configured:

.. list-table::
   :header-rows: 1
   :widths: 22 38 40

   * - Provider
     - Endpoint
     - Query parameters
   * - CAS
     - ``GET /v4/auth/cas/v2/login``
     - ``service``, ``ticket``
   * - GitHub OAuth2
     - ``GET /v4/auth/oauth2/github/login``
     - ``code``, and ``redirect_uri`` if the client sent one to GitHub
   * - OpenID Connect
     - ``GET /v4/auth/oidc/login``
     - ``code``, ``redirect_uri``

These endpoints are meant to be called by a front end (such as the Autosubmit GUI) as the
last step of the provider's redirect flow. Called without the provider's callback
parameter (``ticket`` for CAS, ``code`` for GitHub OAuth2 and OpenID Connect), they
redirect the browser to the identity provider. The diagram and the server-side setup of
each provider are described in :ref:`authGuide`.

A successful login returns a JSON object with ``authenticated``, ``user`` and ``token``.
The ``token`` value already starts with the ``Bearer`` scheme, so send it unchanged:

.. code-block:: text

   Authorization: <token>

The token is valid for 5 days. Use ``GET /v4/auth/verify-token`` to check whether a token
is still valid.

Service-to-service clients can skip the login flow and use the static
``AS_API_SECRET_TOKEN`` instead. Unlike the login response, the static token has no
scheme, so prepend ``Bearer`` followed by a space. See :ref:`configuration`.

Protection levels
-----------------

The ``PROTECTION_LEVEL`` environment variable controls which endpoints require a token:

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Value
     - Behaviour
   * - ``ALL`` (default)
     - Every protected endpoint requires a valid token.
   * - ``WRITEONLY``
     - Only a subset of the endpoints requires a token.
   * - ``NONE``
     - No endpoint requires a token. Useful for local development only.

See :ref:`configuration` for all authentication variables.

Authentication errors
---------------------

A missing, invalid or expired token returns ``401`` with the standard error body
(see :ref:`apiConventions`). The ``error_message`` is ``Expired token`` when the token has
expired and ``Unauthorized`` otherwise.
