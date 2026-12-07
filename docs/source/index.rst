:html_theme.sidebar_secondary.remove:

##############
Autosubmit API
##############

.. toctree::
   :caption: Getting Started
   :maxdepth: 1
   :hidden:

   /installation/index
   /usage/index

.. toctree::
   :caption: Configuration
   :maxdepth: 1
   :hidden:

   /configuration/index

.. toctree::
   :caption: API Reference
   :maxdepth: 1
   :hidden:

   /api/index

.. toctree::
   :caption: Guides
   :maxdepth: 1
   :hidden:

   /guides/index

.. raw:: html

   <div class="row gap-4 mb-4 align-items-center">
      <div class="col d-flex flex-column justify-content-center" style="min-width: 16rem;">
         <img src="_static/Logo.svg" class="logo__image only-light" alt="Autosubmit API" style="max-width: 13rem;"/>
         <img src="_static/Logo.svg" class="logo__image only-dark pst-js-only" alt="Autosubmit API" style="max-width: 13rem;"/>
         <p class="fs-5">
            An open-source Python <strong>REST API</strong> that monitors, analyzes and
            controls workflows managed by
            <a href="https://autosubmit.readthedocs.io/">Autosubmit</a>.
            It exposes experiments, jobs, runs and runners over HTTP.
         </p>
         <div class="px-2 py-1 bg-black text-white font-monospace" style="max-width: 26rem;">$ pip install autosubmit-api</div>
         <div class="mt-3 d-flex gap-2 flex-wrap">
            <a class="btn text-white rounded-pill px-3" style="background-color:#4E8490;" href="usage/index.html">Get started</a>
            <a class="btn text-white rounded-pill px-3" style="background-color:#4E8490;" href="api/index.html">API Reference</a>
            <a class="btn btn-outline-secondary rounded-pill px-3" href="guides/index.html">Guides</a>
         </div>
      </div>
      <div class="col" style="min-width: 16rem;">
         <div class="border rounded p-3 shadow-sm">
            <div class="text-uppercase small fw-semibold mb-2" style="color: var(--pst-color-text-muted);">At a glance</div>
            <ul class="mb-0 ps-3">
               <li>JSON REST API with an OpenAPI specification</li>
               <li>Experiments, jobs, runs, ETA and runners</li>
               <li>CAS, GitHub OAuth2 or OpenID Connect</li>
               <li>Swagger UI and ReDoc on the running server</li>
            </ul>
         </div>
      </div>
   </div>

What the API gives you
======================

.. grid:: 1 2 3 3
   :gutter: 3

   .. grid-item-card:: :octicon:`beaker;1.1em` Experiments
      :class-card: sd-shadow-sm sd-card-hover

      Search, filter and inspect experiments, their runs, wrappers and ETA.

   .. grid-item-card:: :octicon:`list-unordered;1.1em` Jobs
      :class-card: sd-shadow-sm sd-card-hover

      Paginated job lists, job details, parents and children, and the jobs category tree.

   .. grid-item-card:: :octicon:`clock;1.1em` ETA
      :class-card: sd-shadow-sm sd-card-hover

      Remaining time for a chunked section, estimated from the runtime of completed chunks.

   .. grid-item-card:: :octicon:`play;1.1em` Runners
      :class-card: sd-shadow-sm sd-card-hover

      Run, stop and create experiments or set job status through local or SSH runners.

   .. grid-item-card:: :octicon:`shield-lock;1.1em` Authentication
      :class-card: sd-shadow-sm sd-card-hover

      CAS, GitHub OAuth2 and OpenID Connect, with a configurable protection level.

   .. grid-item-card:: :octicon:`graph;1.1em` Performance metrics
      :class-card: sd-shadow-sm sd-card-hover

      SYPD, ASYPD, RSYPD, CHSY and JPSY metrics for experiments and runs.

Quick start
===========

.. grid:: 1 1 2 2
   :gutter: 3

   .. grid-item-card:: 1. Install
      :columns: 12 12 6 6
      :class-card: sd-shadow-sm

      .. code-block:: bash

         pip install autosubmit-api

   .. grid-item-card:: 2. Start
      :columns: 12 12 6 6
      :class-card: sd-shadow-sm

      .. code-block:: bash

         autosubmit_api start

   .. grid-item-card:: 3. Call
      :columns: 12
      :class-card: sd-shadow-sm

      .. code-block:: bash

         curl localhost:8000/v4/experiments

.. note::

   With the default ``PROTECTION_LEVEL=ALL``, add
   ``-H "Authorization: Bearer $TOKEN"`` to every request. See
   :ref:`apiAuthentication` for how to obtain a token.

Common tasks
============

.. list-table::
   :header-rows: 1
   :widths: 30 45 25

   * - Task
     - Endpoint
     - Reference
   * - Search experiments
     - ``GET /v4/experiments``
     - :ref:`Experiments <apiEndpoints-experiments>`
   * - Inspect an experiment
     - ``GET /v4/experiments/{expid}``
     - :ref:`Experiments <apiEndpoints-experiments>`
   * - List the jobs of an experiment
     - ``GET /v4/experiments/{expid}/jobs``
     - :ref:`Jobs <apiEndpoints-jobs>`
   * - Estimate the remaining time
     - ``GET /v4/experiments/{expid}/eta``
     - :ref:`ETA guide <eta>`
   * - Run an experiment
     - ``POST /v4/runners/command/run-experiment``
     - :ref:`Runners <apiEndpoints-runners>`
   * - Log in
     - ``GET /v4/auth/cas/v2/login``
     - :ref:`Authentication <apiAuthentication>`

Explore the documentation
=========================

.. grid:: 1 2 3 3
   :gutter: 3

   .. grid-item-card:: :octicon:`download;1.1em` Installation
      :link: installation/index
      :link-type: doc
      :class-card: sd-shadow-sm sd-card-hover

      Install from PyPI and check that the server starts.

   .. grid-item-card:: :octicon:`gear;1.1em` Configuration
      :link: configuration/index
      :link-type: doc
      :class-card: sd-shadow-sm sd-card-hover

      Environment variables, the YAML configuration file and runner profiles.

   .. grid-item-card:: :octicon:`terminal;1.1em` Usage and CLI
      :link: usage/index
      :link-type: doc
      :class-card: sd-shadow-sm sd-card-hover

      Start the server and review every command-line option.

   .. grid-item-card:: :octicon:`book;1.1em` API Reference
      :link: api/index
      :link-type: doc
      :class-card: sd-shadow-sm sd-card-hover

      Every route, grouped by resource, with parameters and response schemas.

   .. grid-item-card:: :octicon:`tasklist;1.1em` Guides
      :link: guides/index
      :link-type: doc
      :class-card: sd-shadow-sm sd-card-hover

      Authentication setup, ETA, performance metrics, runners and OpenAPI.

   .. grid-item-card:: :octicon:`code;1.1em` Examples
      :link: api/examples
      :link-type: doc
      :class-card: sd-shadow-sm sd-card-hover

      Copy-paste ``curl`` and Python walkthroughs for common workflows.

The Autosubmit ecosystem
========================

.. grid:: 1 1 2 2
   :gutter: 3

   .. grid-item-card:: :octicon:`workflow;1.1em` Autosubmit workflow manager
      :link: https://autosubmit.readthedocs.io/
      :class-card: sd-shadow-sm sd-card-hover

      An open-source Python experiment and workflow manager for Cloud and HPC platforms.

   .. grid-item-card:: :octicon:`browser;1.1em` Autosubmit GUI
      :link: https://autosubmit-gui.readthedocs.io/
      :class-card: sd-shadow-sm sd-card-hover

      A graphical interface for the workflow execution of experiments managed by Autosubmit.

Contact and support
===================

.. grid:: 1 2 3 3
   :gutter: 3

   .. grid-item-card:: :octicon:`repo;1.1em` Source code
      :link: https://github.com/BSC-ES/autosubmit-api
      :class-card: sd-shadow-sm sd-card-hover

      Browse the code, read the changelog, or open a pull request.

   .. grid-item-card:: :octicon:`bug;1.1em` Report a problem
      :link: https://github.com/BSC-ES/autosubmit-api/issues
      :class-card: sd-shadow-sm sd-card-hover

      Found a bug or want to request a feature? Open an issue on the tracker.

   .. grid-item-card:: :octicon:`mail;1.1em` Ask the team
      :link: mailto:support-autosubmit@bsc.es
      :class-card: sd-shadow-sm sd-card-hover

      Questions about running the API at your centre, or anything these docs do not answer.
