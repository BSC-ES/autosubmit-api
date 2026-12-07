.. _apiConventions:

Conventions
===========

Versions
--------

Routes are prefixed with the API generation they belong to:

.. list-table::
   :header-rows: 1
   :widths: 15 85

   * - Prefix
     - Notes
   * - ``/v4``
     - Current API. Use this for new integrations.
   * - ``/v3``
     - First-generation routes, kept for existing clients such as the Autosubmit GUI.
   * - ``/v4alpha``
     - Experimental routes. They may change without notice.

``GET /v4`` returns the list of routes of the v4 router.

Base URL and reverse proxies
----------------------------

All paths in this reference are relative to the server root. If the API is served under a
sub-path by a reverse proxy, set ``AS_API_ROOT_PATH`` (see :ref:`configuration`) and prefix
every path with it, for example ``https://example.org/autosubmitapi/v4/experiments``.

Requests and responses
----------------------

* Request and response bodies are JSON (``Content-Type: application/json``).
* Path parameters such as ``{expid}`` identify the experiment (for example ``a001``).
* List endpoints that paginate (for example ``GET /v4/experiments``) accept ``page`` and
  ``page_size`` and return a ``pagination`` object next to the items.

Errors
------

Errors share one JSON shape:

.. code-block:: json

   {
     "error": true,
     "error_message": "Experiment a999 not found."
   }

.. list-table::
   :header-rows: 1
   :widths: 15 85

   * - Status
     - Meaning
   * - ``400``
     - The request is well formed but a value is not acceptable.
   * - ``401``
     - Missing, invalid or expired token (see :ref:`apiAuthentication`).
   * - ``404``
     - The experiment or resource does not exist.
   * - ``422``
     - A parameter or body field failed validation. ``error_message`` names each invalid
       field, for example ``Invalid value for 'page_size': ...``.
   * - ``500``
     - The operation failed on the server. When it fails inside Autosubmit, ``error_message``
       carries the reason; unhandled errors return ``An unexpected error occurred.`` and the
       traceback is written to the API log.

.. note::

   The interactive Swagger UI and the generated endpoint reference (:ref:`apiEndpoints`)
   describe ``422`` responses with FastAPI's default ``detail`` list. The API itself returns
   the ``error`` / ``error_message`` body shown above.
