.. _configuration:

Configuration
=============

Autosubmit API reads its configuration from environment variables, from the Autosubmit
configuration file, and from an optional YAML file. Set the values before starting the
server.

Where to set variables
----------------------

Provide the variables through the process that starts the server, for example:

* an ``EnvironmentFile=`` directive in a systemd unit, or ``-e`` options in a
  container;
* a ``.env`` file in the working directory, which the API loads automatically;
* the shell that starts the server, as shown in :ref:`installationLocal`.

.. note:: A ``.env`` file must be readable only by the service user and must
   never be committed to version control.

General variables
^^^^^^^^^^^^^^^^^

* ``SECRET_KEY``: Secret used to sign the JWT tokens issued by the
  authentication module. The package ships an insecure default. Generate a
  unique value with
  ``python3 -c "import secrets; print(secrets.token_urlsafe(64))"``.
* ``AS_API_ROOT_PATH``: Root path of the API when it is served under a
  sub-path by a reverse proxy. Default is an empty string.
* ``AS_API_CONFIG_FILE``: Path to the API configuration file. Default is
  ``~/.autosubmit_api.yaml``. See `API configuration file`_.

.. important:: Always set ``SECRET_KEY`` when deploying the API in production.

Authentication variables
^^^^^^^^^^^^^^^^^^^^^^^^

* ``PROTECTION_LEVEL``: Controls which requests require a valid token.
  Possible values are ``ALL`` (default), ``WRITEONLY`` and ``NONE``.

  * ``ALL`` protects every endpoint.
  * ``WRITEONLY`` protects only a subset of endpoints.
  * ``NONE`` disables authentication. Use it only for local testing.

* ``AS_API_SECRET_TOKEN``: Optional static bearer token that authenticates
  protected requests as an alternative to JWT tokens. Leave it unset to
  disable it.
* ``CAS_SERVER_URL``: CAS Protocol server base URL to request a ticket and verify it. Used for **/v4** endpoints. ``CAS_LOGIN_URL`` and ``CAS_VERIFY_URL`` can be empty if this variable is set (the API will append the protocol URL subpaths).
* ``CAS_LOGIN_URL``: CAS Protocol URL to request a ticket. Used for **/v3** endpoints.
* ``CAS_VERIFY_URL``: CAS Protocol URL to verify a given ticket. Used for **/v3** endpoints.
* ``GITHUB_OAUTH_CLIENT_ID``: Client ID of the GitHub OAuth app.
* ``GITHUB_OAUTH_CLIENT_SECRET``: Secret key of the GitHub OAuth app.
* ``GITHUB_OAUTH_WHITELIST_ORGANIZATION``: Used to use authorization based on the membership of a GitHub organization.
* ``GITHUB_OAUTH_WHITELIST_TEAM``: Used to use authorization based on the membership of a GitHub team in an organization. ``GITHUB_OAUTH_WHITELIST_ORGANIZATION`` is required.
* ``OIDC_TOKEN_URL``: OpenID Connect token URL.
* ``OIDC_CLIENT_ID``: OpenID Connect client ID.
* ``OIDC_CLIENT_SECRET``: OpenID Connect client secret.
* ``OIDC_USERNAME_SOURCE``: Method to use to get the username. Possible values: ``userinfo`` and ``id_token``. Default is ``id_token``.
* ``OIDC_USERNAME_CLAIM``: Claim to use as username. e.g. ``preferred_username``. Default is ``sub``.
* ``OIDC_USERINFO_URL``: OpenID Connect userinfo URL.

API configuration file
^^^^^^^^^^^^^^^^^^^^^^

The API configuration file is an optional YAML file with more structured
options. Any option that is omitted keeps its default. It can be used to set
the following options:

.. code-block:: yaml

    BACKGROUND_TASKS: # Background tasks configuration
      TASK_STTSUPDTR: # Status update task
        ENABLED: True # Enable or disable the task. Default is True.
        INTERVAL: 5 # in minutes. Default is 5 minutes.
      TASK_POPDET: # Populate details database task
        ENABLED: True # Enable or disable the task. Default is True.
        INTERVAL: 240 # in minutes. Default is 240 minutes.
      TASK_POPGRPH: # Populate graph layout cache task
        ENABLED: True # Enable or disable the task. Default is True.
        INTERVAL: 1440 # in minutes. Default is 1440 minutes.

    RUNNER_CONFIGURATION:
      SSH_PUBLIC_KEYS:
      - MY-SSH-PUBLIC-KEY-1
      - MY-SSH-PUBLIC-KEY-2
      ENDPOINTS: # Enable or disable endpoints for the runner.
        SET_JOB_STATUS:
          ENABLED: True # Default is True.
        CREATE_EXPERIMENT:
          ENABLED: True # Default is True.
        RUNNER_RUN:
          ENABLED: True # Default is True.
      PROFILES:
        MY_RUNNER_PROFILE_1: #User defined profile name
          RUNNER_TYPE: SSH # LOCAL or SSH
          MODULE_LOADER_TYPE: LMOD # CONDA, VENV, LMOD, NO_MODULE
          MODULES: autosubmit
          SSH:
            HOST: autosubmit.example.com
            PORT: 22
            USER: autosubmit_user

Background tasks can also be controlled from the command line:
``autosubmit_api start --disable-bg-tasks`` skips them, and
``--init-bg-tasks`` runs them once at startup.

Autosubmit configuration
************************

The API reads the Autosubmit configuration file (``.autosubmitrc``) to locate the data it
serves. It looks for the file in this order, and uses the first one that exists:

#. the ``AUTOSUBMIT_CONFIGURATION`` environment variable, when it points to a file;
#. ``./.autosubmitrc`` in the working directory of the server;
#. ``~/.autosubmitrc``;
#. ``/etc/autosubmitrc``.

A minimal file for a default Autosubmit installation:

.. code-block:: ini

   [database]
   path = /home/autosubmit/database
   backend = sqlite
   filename = autosubmit.db

   [local]
   path = /home/autosubmit/experiments

   [graph]
   path = /home/autosubmit/metadata/graph

   [statusdb]
   path = /home/autosubmit/metadata/test
   filename = status.db

   [clients]
   authorized = https://myhost.com/

``[database]`` and ``[local]`` tell Autosubmit where the experiment database and the
experiment directories are; the API reuses them to list experiments. ``[graph]`` and
``[statusdb]`` are where the API caches graph layouts and job status data. ``[clients]``
lists the URLs allowed to start a CAS login (see :ref:`authGuide`).

Point the server at a specific file, for example when the service user has no home
directory of its own, with:

.. code-block:: bash

   AUTOSUBMIT_CONFIGURATION=/etc/autosubmitrc autosubmit_api start --bind 127.0.0.1:8000
