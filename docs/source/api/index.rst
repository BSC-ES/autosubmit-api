.. _apiReference:

API Reference
=============

The Autosubmit API is a JSON REST API built with `FastAPI <https://fastapi.tiangolo.com/>`_.
It exposes the experiments, jobs, runs and runners managed by an Autosubmit installation.
The endpoint reference is generated from the API's own OpenAPI specification, so every
route, parameter and response schema matches release |release|.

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

Live documentation
------------------

A running API also serves the same documentation, generated from the deployed code so it
always matches the installed version. See :ref:`openapiGuide`.

The specification used to build this reference can be downloaded here:
:download:`openapi.json <openapi.json>`.

.. toctree::
   :hidden:
   :maxdepth: 2

   authentication
   conventions
   endpoints/generated/index
   examples
