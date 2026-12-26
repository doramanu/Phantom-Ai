HTTPX notes
===========

These notes were written for HTTPX 0.19.0.

Making a request
~~~~~~~~~~~~~~~~

Use ``httpx.get()`` to fetch a page. The answer has a status code, headers and a body::

    import httpx

    r = httpx.get("https://example.org/")

    print(r.status_code)

Redirects
~~~~~~~~~

HTTPX follows redirects automatically for every request.

To stop at the first answer, pass ``allow_redirects=False``:

.. code-block:: pycon

    >>> r = httpx.get("http://github.com/", allow_redirects=False)
    >>> r.status_code
    301

Timeouts
~~~~~~~~

HTTPX waits at most five seconds by default. The ``timeout`` argument changes that.

Errors
~~~~~~

``r.raise_for_status()`` raises an error if the status code is 404.
