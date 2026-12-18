.. _eta:

Understanding the Experiment ETA
================================

The ETA (Estimated Time of Arrival) endpoint predicts how much time
remains for an experiment section to finish. It is available at:

.. code-block:: bash

   GET /v4/experiments/{expid}/eta?section=SIM

The ``section`` query parameter is optional and defaults to ``SIM``.

How the estimation works
------------------------

The ETA is based on the average runtime of already completed chunks:

#. Jobs are grouped in chunks.
#. For each chunk where all the jobs are completed, the chunk runtime
   is calculated as the difference between the latest finish time and
   the earliest start time of its jobs.
#. These runtimes of all completed chunks are averaged.
#. The result is multiplied by the number of remaining chunks.

.. code-block:: text

    For each completed chunk:
      runtime = max(finish) - min(start)

    avg_runtime = average(runtime of all completed chunks)
    remaining   = total_chunks - completed_chunks

    eta = avg_runtime × remaining

Requisites
----------

The requested section must have job data and be configured with ``RUNNING: chunk``.
Otherwise the request fails before any estimation runs:

- ``400`` when no job matches the requested section (the default is ``SIM``).
- ``400`` when the section has jobs but none of them is chunked.

When the section is chunked, the request succeeds even if no chunk has finished yet: the
response reports ``chunks_total`` and ``chunks_remaining``, while ``eta_seconds`` is
``null`` because there is no runtime to average. ``eta_seconds`` is also ``null`` when the
completed chunks have no usable start and finish timestamps;
``avg_runtime_per_chunk_seconds`` is ``null`` in both cases.

Example
-------

An experiment with 5 SIM chunks configured with ``RUNNING: chunk``::

    exp:
      SIM:
        RUNNING: chunk
        NUMCHUNKS: 5
        CHUNKSIZE: 1
        CHUNKSIZEUNIT: year

After some time running, 2 chunks are completed, each taking about
2400 seconds to finish. The ETA would be:

.. code-block:: text

    avg_runtime = (2400 + 2400) / 2 = 2400 seconds
    remaining   = 5 - 2 = 3 chunks
    eta         = 2400 × 3 = 7200 seconds (2 hours)

API response:

.. code-block:: json

    {
      "eta_seconds": 7200.0,
      "chunks_total": 5,
      "chunks_remaining": 3,
      "avg_runtime_per_chunk_seconds": 2400.0
    }
