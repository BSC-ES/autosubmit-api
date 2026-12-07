.. _apiExamples:

Examples
========

All examples assume:

.. code-block:: bash

   export AS_API_HOST=localhost:8000
   # The token field returned by the login endpoints, including its "Bearer " prefix.
   export TOKEN='Bearer <jwt>'

Search experiments
------------------

.. tab-set::

   .. tab-item:: curl

      .. code-block:: bash

         curl -H "Authorization: $TOKEN" \
              "http://$AS_API_HOST/v4/experiments?query=a0&only_active=true&page_size=10"

   .. tab-item:: Python

      .. code-block:: python

         import os

         import requests

         resp = requests.get(
             "http://localhost:8000/v4/experiments",
             params={"query": "a0", "only_active": True, "page_size": 10},
             headers={"Authorization": os.environ["TOKEN"]},
             timeout=30,
         )
         print(resp.json())

List the jobs of an experiment
------------------------------

.. code-block:: bash

   curl -H "Authorization: $TOKEN" \
        "http://$AS_API_HOST/v4/experiments/a001/jobs"

Get the estimated time of arrival
---------------------------------

.. code-block:: bash

   curl -H "Authorization: $TOKEN" \
        "http://$AS_API_HOST/v4/experiments/a001/eta?section=SIM"

How the estimate is computed is explained in :ref:`eta`.

Run an experiment through a runner
----------------------------------

.. code-block:: bash

   curl -X POST "http://$AS_API_HOST/v4/runners/command/run-experiment" \
        -H "Authorization: $TOKEN" \
        -H "Content-Type: application/json" \
        --data-raw '{"expid": "a001", "profile_name": "MY_RUNNER_PROFILE_1"}'

More runner examples (status, stop, set job status, create) are in :ref:`runnersGuide`.
