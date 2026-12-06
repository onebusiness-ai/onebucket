"""Small helpers shared by the tests."""
import hashlib
import os
import time

import pytest
from botocore.exceptions import ClientError


def data(size, seed=None):
    """Deterministic pseudo-random bytes when a seed is given, random otherwise."""
    if seed is None:
        return os.urandom(size)
    out, counter = bytearray(), 0
    while len(out) < size:
        out += hashlib.sha256(("%s-%d" % (seed, counter)).encode()).digest()
        counter += 1
    return bytes(out[:size])


def md5hex(b):
    return hashlib.md5(b).hexdigest()


def wait_for(fn, timeout=60, interval=1.0, what="condition"):
    """Call fn until it returns a truthy value; fail the test after timeout seconds."""
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            last = fn()
            if last:
                return last
        except Exception as e:  # keep polling
            last = e
        time.sleep(interval)
    pytest.fail("timed out after %ds waiting for %s (last: %r)" % (timeout, what, last))


class expect_error:
    """Context manager asserting that an S3 call fails with one of the given codes."""

    def __init__(self, *codes, status=None):
        self.codes, self.status, self.error = codes, status, None

    def __enter__(self):
        return self

    def __exit__(self, etype, exc, tb):
        if exc is None:
            pytest.fail("expected error %s, but the call succeeded" % (self.codes or self.status,))
        if not isinstance(exc, ClientError):
            return False
        self.error = exc
        code = exc.response.get("Error", {}).get("Code", "")
        http = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if self.codes and code not in self.codes:
            pytest.fail("expected error %s, got %s (HTTP %s): %s" % (self.codes, code, http, exc))
        if self.status and http != self.status:
            pytest.fail("expected HTTP %s, got %s (%s)" % (self.status, http, code))
        return True
