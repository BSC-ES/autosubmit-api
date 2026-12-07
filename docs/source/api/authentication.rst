.. _apiAuthentication:

Authentication
==============

Protected endpoints expect a JWT in the ``Authorization`` header using the ``Bearer`` scheme:

.. code-block:: http

   GET /v4/experiments HTTP/1.1
   Authorization: Bearer <token>

How to obtain a token
---------------------

Tokens are issued by one of the login endpoints, depending on which identity provider
your deployment has configured:

.. list-table::
   :header-rows: 1
   :widths: 30 40 30

   * - Provider
     - Endpoint
     - Required query parameters
   * - CAS
     - ``GET /v4/auth/cas/v2/login``
     - ``service``, ``ticket``
   * - GitHub OAuth2
     - ``GET /v4/auth/oauth2/github/login``
     - ``code`` (and ``redirect_uri`` if the client sent one to GitHub)
   * - OpenID Connect
     - ``GET /v4/auth/oidc/login``
     - ``code``, ``redirect_uri``

A successful login returns a JSON object with ``authenticated``, ``user`` and ``token``; the token is valid for 5 days. Use
``GET /v4/auth/verify-token`` to check whether a token is still valid.

These endpoints are meant to be called by a front end (such as the Autosubmit GUI) as the
last step of the provider's redirect flow. The diagram and the server-side setup of each
provider are described in :ref:`authGuide`.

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
