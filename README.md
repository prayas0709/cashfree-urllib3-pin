# cashfree-pg 6.0.7 pins urllib3 below 2.1.0, so every install ships a library with 16 open advisories and cannot be upgraded

A reproducible dependency defect in `cashfree-pg` 6.0.7 (PyPI) and the SDK's `main` branch, with a fix and tests.

## The gap

`setup.py` and `requirements.txt` both cap the HTTP library:

```
urllib3 >= 1.25.3, < 2.1.0
```

So `pip install cashfree_pg` resolves urllib3 **2.0.7** today, and a merchant who wants a patched urllib3 cannot have one:

```
$ pip install cashfree_pg 'urllib3==2.8.0'
ERROR: Cannot install cashfree-pg==3.0.1, ... cashfree-pg==6.0.7 and urllib3==2.8.0
because these package versions have conflicting dependencies.
ERROR: ResolutionImpossible
```

That cap is the only thing holding the version down. The same repository's `pyproject.toml` declares `urllib3 = ">= 1.25.3"` with no upper bound, so the two packaging files disagree about the same dependency, and `setup.py` is the one pip obeys.

Every Python merchant using Cashfree PG inherits an HTTP client with eight known CVEs, including a `Proxy-Authorization` header leak across cross-origin redirects (CVE-2024-37891) and a decompression-bomb bypass (CVE-2026-21441). The cost is not hypothetical: a merchant running a dependency scanner sees a failing build on a payments library they cannot patch, and a merchant who forces the upgrade gets a resolver conflict instead of a warning.

## Evidence

`check_pin.py` reads the installed metadata and asks osv.dev about the version that resolves:

```
$ python check_pin.py --osv
cashfree-pg 6.0.7
declares: urllib3<2.1.0,>=1.25.3
installs urllib3 2.0.7
advisories for urllib3 2.0.7: 16
```

The 16 advisories cover eight distinct CVEs: CVE-2024-37891, CVE-2025-50181, CVE-2025-66418, CVE-2025-66471, CVE-2026-21441, CVE-2026-44431, CVE-2026-97687, CVE-2026-97689. urllib3's current release, 2.8.0, has none.

Both numbers came from a clean `python3 -m venv` and `pip install cashfree_pg`, run twice on separate environments with the same result.

## The fix

`dependency-cap.patch` raises the cap in all three packaging files:

```diff
--- a/setup.py
+++ b/setup.py
-    "urllib3 >= 1.25.3, < 2.1.0",
+    "urllib3 >= 1.25.3, < 3",
```

The same one-line change goes into `requirements.txt`, and `pyproject.toml` gets the matching bound so the two files stop disagreeing. A `< 3` ceiling still keeps urllib3 3.0 out of a payment SDK without freezing merchants on a version with open CVEs.

After the patch, in the same clean environment:

```
$ python check_pin.py --osv
cashfree-pg 6.0.7
declares: urllib3<3,>=1.25.3
installs urllib3 2.8.0
advisories for urllib3 2.8.0: 0
```

## Tests

The cap only earns its keep if the SDK breaks on newer urllib3. It does not.

`test_transport_urllib3.py` starts a local HTTP server and drives the SDK's own `RESTClientObject` through it: GET with a body to parse, a query string passed through untouched, a POST whose JSON body arrives byte-identical, a 400 mapped to `BadRequestException` with the right status, and 20 requests through the same connection pool.

```
$ pytest -q test_transport_urllib3.py     # urllib3 2.8.0
6 passed
$ pytest -q test_transport_urllib3.py     # urllib3 2.0.7, the pinned version
6 passed
```

The SDK's own generated suite behaves identically on both versions:

```
$ pytest -q test --continue-on-collection-errors    # urllib3 2.8.0
360 passed, 47 errors
$ pytest -q test --continue-on-collection-errors    # urllib3 2.0.7
360 passed, 47 errors
```

## Limits

- I tested the transport layer, not every code path. Multipart uploads and the proxy/TLS options in `rest.py` were not exercised, and I did not call Cashfree's live API.
- The 47 collection errors are pre-existing and unrelated: those generated tests import model modules that are not in the package (`cashfree_pg.models.create_order_request_order_meta`, and 46 others). I left them alone and ran the suite with `--continue-on-collection-errors` so the comparison is like for like.
- Whether 2.1.0 broke something for Cashfree is not recorded anywhere I could see. If it did, the fix is a pin at the specific broken version with a comment, not a cap that blocks every later security release.
- I did not test urllib3 1.26, the oldest version the requirement still allows.

## Reproduce

```
python3 -m venv /tmp/cf && /tmp/cf/bin/pip install cashfree_pg
/tmp/cf/bin/python check_pin.py --osv

# with the patch applied to a checkout
/tmp/cf/bin/pip install -e . && /tmp/cf/bin/python check_pin.py --osv
/tmp/cf/bin/python -m pytest -q test_transport_urllib3.py
```

Apache 2.0, same as the SDK.
