"""Shows the urllib3 version a plain install of cashfree_pg ends up with.

    python check_pin.py            # reads the installed package metadata
    python check_pin.py --osv      # also asks osv.dev how many advisories that version carries
"""

import importlib.metadata as metadata
import json
import sys
import urllib.request

DIST = "cashfree-pg"
PACKAGE = "urllib3"


def requirement():
    dist = metadata.distribution(DIST)
    for line in dist.requires or []:
        if line.split()[0].lower().startswith(PACKAGE):
            return line, dist.version
    return None, dist.version


def installed_version():
    return metadata.version(PACKAGE)


def osv_count(version):
    payload = json.dumps({"package": {"name": PACKAGE, "ecosystem": "PyPI"}, "version": version}).encode()
    request = urllib.request.Request(
        "https://api.osv.dev/v1/query", data=payload, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return len(json.load(response).get("vulns", []))


def main():
    req, version = requirement()
    installed = installed_version()
    print("{} {}".format(DIST, version))
    print("declares: {}".format(req))
    print("installs {} {}".format(PACKAGE, installed))
    if "--osv" in sys.argv:
        print("advisories for {} {}: {}".format(PACKAGE, installed, osv_count(installed)))


if __name__ == "__main__":
    main()
