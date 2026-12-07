# CHANGELOG

### Unreleased (v4.2.1)

#### New features

* The experiment owner name is read with `pwd.getpwuid` instead of running `id -nu` in a subprocess for every experiment - Issue #397 by @DavidAmsellem
* Refactor `cli.py` to reuse gunicorn functions - Issue #370 by @ntorqulu
* Add extended view to `/v4/experiments/{expid}/jobs` endpoint to support lazy loading and pagination in the tree view - Issue #261 by @ntorqulu
* Substitute if/elif/else chain in `color_status` with a direct lookup - Issue #326 by @agenticsymphony-tech
* `/v4/experiments/{expid}/jobs` orders the jobs by date, member, section, chunk and split instead of by name - Issue #420 by @ntorqulu
* `/v4/experiments/{expid}/runs` lists run entries with its run statuses - Issue #401 by @ntorqulu

#### Bug fixes

* Migrated `setup.py`, `pytest.ini`, `ruff.toml` and `.coveragerc` to `pyproject.toml` to allow Dependabot to discover outdated dependencies - Issue #350 by @ntorqulu
* `/v3/login` answers 401 instead of 500 when the CAS ticket verification response is not valid XML - Issue #383 by @DavidAmsellem
* `/v4/auth/cas/v2/login` returns 401 instead of 500 when the CAS server's ticket validation response is not a valid CAS document - Issue #383 by @DavidAmsellem

### Maintenance

* Tightened `requests` upper bound to `<2.33.0` matching the ceiling imposed by `autosubmit` v4.1.17 dependency (`requests<=2.32.5`) - By @ntorqulu
* Removed deprecation warnings from the test suite by replacing deprecated calls (`Column.copy()`, Pydantic `Field(example=...)`, `testcontainers.postgres`...) - Issue #387 by @ntorqulu
* Added a `mypy` CI job that type-checks the Python files changed in each PR - Issue #427 by @ntorqulu
* Replaced `fastapi[all]` with `fastapi` and only the dependencies the project uses: `uvicorn[standard]` and `httpx2`/`httpx` (required by `fastapi.testclient.TestClient`) moved to the `test`. Unused dependencies that came with `fastapi[all] (`jinja2`, `python-multipart`, `itsdangerous`, `email-validator`, `pydantic-settings`, `pydantic-extra-types`, `fastapi-cli`/`fastar`, and the OpenTelemetry SDK/exporter) are no longer installed #401 by @ntorqulu

### Release v4.2.0 - Release date: 2026-09-28

#### New features

* Support Autosubmit version 4.2.0 new job list database schema #223
* Endpoint `/v4/experiments/{expid}/jobs` now supports pagination #220
* Added endpoint to get eta of remaining chunks based on a given section #297
* Change listed authors in `__init__` to BSC - ES Department #332
* GitHub OAuth2 login accepts an optional `redirect_uri` and forwards it in the token exchange, and reports a failed token exchange instead of a generic error #335

#### Bug fixes

* `order_desc` default value is set to `False` in `/v4/experiments` endpoint #333

### Release v4.1.2 - Release date: 2026-09-21

* Includes all the changes until v4.1.2b6.post1

### Pre-release v4.1.2b6.post1 - Release date: 2026-09-09

#### Bug fixes

* Hotfix: experiment status updates now work on the hubs whose legacy `as_times.db`
  `experiment_status` table lacks a PRIMARY KEY/UNIQUE constraint on `exp_id`.
  Uses `upsert_or_replace`. #329

### Pre-release v4.1.2b6 - Release date: 2026-07-21

#### New features

* Added new v4 endpoints to retrieve details for a single job without loading the full experiment, enabling fast data access for Quick View panels
* The `split` (split index) and `splits` (total splits in group) fields are now included in the responses of `/v3/tree`, `/v3/graph`, `/v4/experiments/{expid}/jobs`, and `/v4/experiments/{expid}/jobs/{jobname}`
* Added a new endpoint to update the description of a experiment with runners
* Updated the API to handle the new wrapper schema structure introduced in Autosubmit 4.1.17
* SYPD and ASYPD metrics now consider the splits of each chunk for individual jobs
* Updated config parser dependency to enable `rt` mode and read special YAML tags
* Minor code improvements and CI updates

#### Bug fixes

* Fixed the modified timestamp in experiment_status that was not timezone-aware, which could cause comparison issues
* Corrected the calculation of estimated core count in the statistics endpoint
* Fixed join repository incorrectly set to read-only

### Pre-release v4.1.2b5 - Release date: 2026-03-31

* Critical quickfix: Bypassed job id validation when reading the job list. It seems that some experiment's jobs might have missing ids due to a bug.

### Pre-release v4.1.2b4 - Release date: 2026-03-30

* Added new runner interactivity endpoints:
  * Run experiment
  * Stop experiment
  * Get runner run status
  * Create experiment
* Added runner configuration options to enable and disable features
* Optimized job list historical data load
* Refactored and cleaned up code in preparation for future changes

### Pre-release v4.1.2b3 - Release date: 2026-01-20

* Redefined the runner permissions system to favor the use of profiles (details can be inspected in the new `/v4/runners/configuration/profiles` endpoint)
* Added an endpoint to share public SSH keys to facilitate API access via SSH in `/v4/runners/configuration/ssh-public-keys`
* Released supported runner endpoint `/v4/runners/command/set-job-status"` to change the job status of the experiments

### Pre-release v4.1.2b2 - Release date: 2025-12-15

* **Added support to Autosubmit >= 4.1.16**
* Support read of compressed logs in xz and gzip format
* Fixed a bug that didn't allow getting the full runs list from `/v3/runs/{expid}.`
* Added CHSY & Parallelization metrics in `/v3/runs/{expid}`
* Updated uvicorn and uvicorn worker dependencies
* Add username preferences endpoints
* Added new alpha SSH Runner
* Updated Runner stop strategy to use `autosubmit stop.`
* Added more operations (create experiment, create job list, set job status) to the alpha API runners
* Minor bug fixes and refactors

### Pre-release v4.1.2b1 - Release date: 2025-07-10

* Added API runners alpha feature. This mechanism allows the API to run Autosubmit commands in a flexible way.
* A single secret token now can be used to access a protected API by adding it in the Authorization headers
* Fixed bug where job queue time is not included in the `/v3/tree/{expid}` endpoint
* Minor bug fixes and increased test coverage

### Release v4.1.1 - Release date: 2025-06-05

* Fixed major bug that didn't allowed using the graph endpoint

### Release v4.1.0 - Release date: 2025-06-04

* Includes all the changes until v4.1.0b1
* Fixed unintended file creation while querying using SQLite
* Minor bug fixes

### Pre-release v4.1.0b1 - Release date: 2025-05-21

* Added OpenID Connect Authentication support
* Added Sustainability and sum of simulated years metrics in `/v3/performance/{expid}`
* Added `workflow_commit` detail in job and experiment level
* Background tasks can be enabled and change their intervals using a configuration file
* Added an endpoint to retrieve log recovery logs
* Populate details background task have been updated to not remove stored fields when they are not reacheable anymore due to `autosubmit archive`
* User-defined metrics related endpoints have been added

### Pre-release v4.0.1b7 - Release date: 2025-03-12

* **Important:** Added support to new job list pkl format introduced in Autosubmit version 4.1.12
* Updated history module DB interactions through SQLAlchemy
* Patched unintended creation of `structure_{expid}.db` file

### Pre-release v4.0.1b6 - Release date: 2025-01-27

* Updated `autosubmit` dependency to handle correctly the pkl file reader
* Updated docker image
* Updated all DB interactions through SQLAlchemy
* Update date strings in responses to follow ISO 8601, if possible
* Update `/v3/expinfo/{expid}` to get all the data it can get without being blocked by an exception
* Updated CLI to have all the `gunicorn` settings that are not fixed by the API

### Pre-release v4.0.1b5 - Release date: 2024-12-10

* Improved search filters
* Fixed `/v3/login` allowed methods which made the legacy GUI doesn't work
* Fixed graph layout DB handler that kept connections open
* Update dependency `autosubmitconfigparser>=1.0.72` to include relevant changes and bugfixes
* Multiple code and security improvements

### Pre-release v4.0.1b4 - Release date: 2024-10-29

* **Major migration: From Flask to FastAPI**
* `/v3` endpoints are now only available with the `/v3` prefix and not at the root
* Now is possible to check the OpenAPI documentation at `/docs` or `/openapi.json`
* Bearer tokens now are returned with its prefix (e.g. `Bearer <token>`) in all the login endpoints
* Now you can define the root path in which you are serving the API by setting `AS_API_ROOT_PATH` environment variable (see more about how it works [here](https://fastapi.tiangolo.com/advanced/behind-a-proxy/))

### Release v4.0.1 - Release date: 2025-05-19

* Last version before Flask to FastAPI migration
* Includes all the changes until v4.0.1b3

### Pre-release v4.0.1b3 - Release date: 2024-10-01

* Added more CLI options related to gunicorn workers
* Fixed inconsistency in performance metrics calculations due to incorrect chunk size
* Added new endpoints: `/v4/experiments/{expid}/filesystem-config`, `/v4/experiments/{expid}/runs`, and `/v4/experiments/{expid}/runs/{run_id}/config`
* Several general code and devops improvements

### Pre-release v4.0.1b2 - Release date: 2024-07-18

* Fix threshold value on outlier detection algorithm.

### Pre-release v4.0.1b1 - Release date: 2024-07-16 (Yanked)

> Yanked reason: Incorrect threshold value on outlier detection algorithm

* Added not considered jobs (outliers) to the `/v3/performance/<expid>` endpoint
* Changed outlier detection method used to calculate the performance metrics from the standard z-score to the modified z-score using the median absolute deviation (MAD).

### Release v4.0.0 - Release date: 2024-07-11

* Included all the changes from v4.0.0b1 to v4.0.0b9

### Pre-release v4.0.0b9 - Release date: 2024-07-03

* Added support to Python 3.12 and dropped support to Python <= 3.8
* Minor bug fixes

### Pre-release v4.0.0b8 - Release date: 2024-05-28

* Fixed major bug: Prevent accidental `job_data_{expid}.db` file creation

### Pre-release v4.0.0b7 - Release date: 2024-05-14

* Reduced writing time in status updater background task
* Improved documentation
* Removed `listexp` view
* Minor fixes

### Pre-release v4.0.0b6 - Release date: 2024-04-19

* Added filter by autosubmit version in `/v4/experiments`
* Fixed bug that affected wrappers information retrieval
* Fixed some connection file handlers
* Added `/v4/experiments/{expid}/wrappers` endpoint

### Pre-release v4.0.0b5 - Release date: 2024-03-18

* Fixed the graph background task to correctly select the active experiments
* Added support to Github Oauth Apps
* Fixed details background task multiple insert
* Included `/v4/experiments/{expid}` and `/v4/experiments/{expid}/jobs` endpoints

### Pre-release v4.0.0b4 - Release date: 2024-02-23

* The background task that updates the experiment status has been refactored. Now, it keeps the records of all the experiments
* **Major change:** Removed `experiment_times` and `job_times` tables and background tasks related to them
* Fixed bug when performance metrics are not calculated when there is only one SIM job
* Multiple tests have been added
* Testing module configuration fixtures have been fixed
* A lot of dead code has been removed
* Fix the decoding issue on graph coordinates generation on the background task

### Pre-release v4.0.0b3 - Release date: 2024-02-09

* Fix HPC value in the running endpoint
* **Major change:** Updated all route names. Versioning path prefix is included:
  * Previous routes have been moved with the prefix `/v3`
  * New routes have been added with prefix `/v4` to better follow the RESTful convention
* `pydantic` have been added to improve data validation
* `SQLAlchemy` have been added to improve SQL interaction
* *New* RESTful endpoint `GET /v4/experiments` added for experiment info search that handles pagination
* Fix `running` in `/v3/expinfo/<expid>` endpoint to return the right value
* Add the `--disable-bg-tasks` on the CLI
* Support new Autosubmit >= 4.1 pickle file
  * Affected endpoints: `/v3/quick/<expid>`, `/v3/expcount/<expid>`, `/v3/summary/<expid>`
  * Affected Background task: `PopulateQueueRuntimes`
* Added chunks to the `/v3/performance/<expid>` endpoint
* Added `/v4/auth/cas/v2/login` endpoint to handle CAS version 2 protocol by giving a whitelisted `service` instead of using the `Referer` header in the request. Also, supports wildcard `*` in the `ALLOWED_CLIENTS` list, and by default gives the API base URL as the `service` for direct authentication.
* Added more tests
* Several dead code was removed

### Pre-release v4.0.0b2 - Release date: 2023-11-20

* Fix bug where API allowed clients aren't read from the autosubmitrc.
* Fixed bug that doesn't show the full config of AS4 in the `/cconfig/<expid>` endpoint.
* Added differences calculation in the `/cconfig/<expid>` endpoint.
* Added job status in the `/quick/<expid>` endpoint.
* Improved security by using protection levels.
* Improved logging and code structure.
* Updated the `Parallelization` metric to consider the platform `PROCESSORS` of the job in the `/performance/<expid>` endpoint.
* Added a Processing Elements (PE) estimation that extends the `Parallelization` logic in the `/performance/<expid>` endpoint which improves the CHSY metric accuracy.
* Fixed bug where jobs don't show the correct platform.
* Fixed error while populating the `experiment_times` table which affected the `/running/` endpoint.

### Pre-release v4.0.0b1 - Release date: 2023-11-02

* Introduced `autosubmit_api` CLI
* Majorly solved compatibility with autosubmit >= 4.0.0
