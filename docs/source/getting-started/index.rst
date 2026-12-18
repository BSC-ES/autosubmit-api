.. _getting-started:

Getting Started
===============

Autosubmit API is a Python package that serves Autosubmit experiment data over
HTTP. The setup depends on where the API will run:

.. list-table::
   :header-rows: 1
   :widths: 22 39 39

   * - Setup
     - Use it when
     - Key difference
   * - :ref:`Local installation <installationLocal>`
     - You are trying the API, developing against it, or debugging on your own
       machine.
     - Authentication is disabled and the server listens only on
       ``127.0.0.1``.
   * - :ref:`Production installation <installationProduction>`
     - Other users or services will call the API.
     - Authentication is enabled, a unique ``SECRET_KEY`` is required, and the
       API is served over HTTPS.

Both setups install the same package; they differ in the configuration values
and how the server is started. Start with :ref:`installation`, then continue to
:ref:`configuration`.

.. toctree::
   :hidden:
   :maxdepth: 1

   /getting-started/installation
   /getting-started/configuration
