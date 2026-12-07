.. _apiReference:

API Reference
=============

The Autosubmit API is a JSON REST API built with `FastAPI <https://fastapi.tiangolo.com/>`_.
It exposes the experiments, jobs, runs and runners managed by an Autosubmit installation.
This section is generated from the API's own OpenAPI specification, so every endpoint,
parameter and response schema shown here matches release |release|.

.. grid:: 1 1 2 2
   :gutter: 3

   .. grid-item-card:: Authentication
      :link: apiAuthentication
      :link-type: ref

      Get a token and send it with every request.

   .. grid-item-card:: Conventions
      :link: apiConventions
      :link-type: ref

      API versions, error format, pagination and reverse-proxy paths.

   .. grid-item-card:: Endpoints
      :link: apiEndpoints
      :link-type: ref

      Every route, grouped by resource, with parameters and responses.

   .. grid-item-card:: Examples
      :link: apiExamples
      :link-type: ref

      Copy-paste ``curl`` and Python walkthroughs.

Quick start
-----------

Start the server (see :ref:`installation`) and call any endpoint. With the default
``PROTECTION_LEVEL=ALL`` a token is required (see :ref:`apiAuthentication`):

.. tab-set::

   .. tab-item:: curl

      .. code-block:: bash

         export AS_API_HOST=localhost:8000
         # The token field returned by the login endpoints, including "Bearer ".
         export TOKEN='Bearer <jwt>'
         curl -H "Authorization: $TOKEN" \
              "http://$AS_API_HOST/v4/experiments?page_size=5"

   .. tab-item:: Python

      .. code-block:: python

         import os

         import requests

         resp = requests.get(
             "http://localhost:8000/v4/experiments",
             params={"page_size": 5},
             headers={"Authorization": os.environ["TOKEN"]},
             timeout=30,
         )
         resp.raise_for_status()
         print(resp.json())

Interactive documentation
-------------------------

A running API also serves its own live documentation, which always reflects the
deployed version:

.. list-table::
   :widths: 25 75
   :header-rows: 1

   * - Path
     - Description
   * - ``GET /openapi.json``
     - OpenAPI specification
   * - ``GET /docs``
     - Swagger UI, with *Try it out*
   * - ``GET /redoc``
     - ReDoc

Prefix the paths with your ``AS_API_ROOT_PATH`` when the API is served behind a reverse
proxy (see :ref:`openapiGuide`). The specification used to build this reference can be
downloaded here: :download:`openapi.json <openapi.json>`.

.. toctree::
   :hidden:
   :maxdepth: 2

   authentication
   conventions
   endpoints/generated/index
   examples
