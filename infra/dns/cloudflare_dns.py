#!/usr/bin/env python3
"""Move vidhisangh.com DNS to Cloudflare: import the zone file, set every record to DNS-only,
and verify Cloudflare answers exactly what BIND answers today. Standard library only.

    CLOUDFLARE_API_TOKEN=… python3 cloudflare_dns.py status            # zone id, nameservers, record count
    CLOUDFLARE_API_TOKEN=… python3 cloudflare_dns.py import             # upload vidhisangh.com.cloudflare.zone
    CLOUDFLARE_API_TOKEN=… python3 cloudflare_dns.py unproxy            # grey-cloud everything
    python3 cloudflare_dns.py verify <ns1.cloudflare> <ns2.cloudflare>   # compare answers, before switching

The token needs Zone → DNS → Edit (and Zone → Zone → Read) on vidhisangh.com only. Pass it in the
environment, never on the command line. The zone must already exist in the Cloudflare account
(Add a site → Free): creating an account is the owner's step.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.cloudflare.com/client/v4"
ZONE = "vidhisangh.com"
HERE = Path(__file__).resolve().parent
ZONE_FILE = HERE / "vidhisangh.com.cloudflare.zone"

# What must answer the same from Cloudflare as from the current nameserver (name, type).
CHECKS = [
    ("vidhisangh.com", "A"), ("www.vidhisangh.com", "A"), ("admin.vidhisangh.com", "A"),
    ("vidhisangh.com", "MX"), ("vidhisangh.com", "TXT"), ("vidhisangh.com", "CAA"),
    ("_dmarc.vidhisangh.com", "TXT"), ("titan1._domainkey.vidhisangh.com", "TXT"),
    ("brevo1._domainkey.vidhisangh.com", "CNAME"), ("brevo2._domainkey.vidhisangh.com", "CNAME"),
    ("news.vidhisangh.com", "TXT"), ("_dmarc.news.vidhisangh.com", "TXT"),
    ("brevo1._domainkey.news.vidhisangh.com", "CNAME"), ("brevo2._domainkey.news.vidhisangh.com", "CNAME"),
    ("links.vidhisangh.com", "CNAME"), ("img.links.vidhisangh.com", "CNAME"),
]


def _token() -> str:
    token = os.environ.get("CLOUDFLARE_API_TOKEN")
    if not token:
        sys.exit("CLOUDFLARE_API_TOKEN is not set")
    return token


def _call(method: str, path: str, body: bytes | None = None, content_type: str = "application/json") -> dict:
    req = urllib.request.Request(f"{API}{path}", data=body, method=method,
                                 headers={"Authorization": f"Bearer {_token()}", "Content-Type": content_type})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as exc:  # Cloudflare explains itself in the JSON body
        try:
            data = json.load(exc)
        except ValueError:
            data = {"errors": [{"message": f"HTTP {exc.code}"}]}
    if not data.get("success"):
        hint = ""
        if any(e.get("code") == 10000 for e in data.get("errors", [])):
            hint = (" — the token cannot see this zone's records. A token created before the zone was added does not "
                    "cover it: edit the token (Zone Resources → Include → Specific zone → vidhisangh.com) or make a new one.")
        sys.exit(f"Cloudflare error on {method} {path}: {data.get('errors')}{hint}")
    return data


def zone_id() -> tuple[str, list[str]]:
    data = _call("GET", f"/zones?name={ZONE}")
    if not data["result"]:
        sys.exit(f"{ZONE} is not in this Cloudflare account yet: add the site first (Free plan).")
    z = data["result"][0]
    return z["id"], z.get("name_servers", [])


def records(zid: str) -> list[dict]:
    out, page = [], 1
    while True:
        data = _call("GET", f"/zones/{zid}/dns_records?per_page=100&page={page}")
        out += data["result"]
        if page >= data["result_info"]["total_pages"]:
            return out
        page += 1


def cmd_status() -> None:
    zid, ns = zone_id()
    recs = records(zid)
    print(f"zone {zid}\nnameservers {ns}\nrecords {len(recs)} (proxied: {sum(r.get('proxied') for r in recs)})")
    for r in sorted(recs, key=lambda r: (r['type'], r['name'])):
        print(f"  {r['type']:5} {r['name']:45} {'PROXIED ' if r.get('proxied') else ''}{str(r['content'])[:70]}")


def cmd_import() -> None:
    zid, _ = zone_id()
    boundary = "----vidhisangh"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"zone.txt\"\r\n"
            f"Content-Type: text/plain\r\n\r\n{ZONE_FILE.read_text()}\r\n--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"proxied\"\r\n\r\nfalse\r\n--{boundary}--\r\n").encode()
    data = _call("POST", f"/zones/{zid}/dns_records/import", body, f"multipart/form-data; boundary={boundary}")
    print("imported:", data["result"])


def cmd_unproxy() -> None:
    zid, _ = zone_id()
    for r in records(zid):
        if r.get("proxied"):
            _call("PATCH", f"/zones/{zid}/dns_records/{r['id']}", json.dumps({"proxied": False}).encode())
            print("DNS-only now:", r["type"], r["name"])
    print("done")


def _answers(server: str, name: str, rtype: str) -> set[str]:
    """The record set as `dig +short` prints it. BIND on the app server drops queries under load (the
    reason for the move), so a timed-out answer is retried a few times before it counts."""
    import time

    for attempt in range(4):
        out = subprocess.run(["dig", f"@{server}", "+short", "+norecurse", "+time=4", "+tries=1", name, rtype],
                             capture_output=True, text=True, timeout=30)
        lines = [line.strip() for line in out.stdout.splitlines() if line.strip()]
        if not any(line.startswith(";;") for line in lines):
            return {line.rstrip(".").lower() for line in lines}
        time.sleep(1.5 * (attempt + 1))
    return {"<no answer from " + server + ">"}


def cmd_verify(new_servers: list[str]) -> None:
    current = "ns1.vidhisangh.com"
    bad = 0
    for name, rtype in CHECKS:
        want = _answers(current, name, rtype)
        for ns in new_servers:
            got = _answers(ns, name, rtype)
            ok = got == want
            bad += not ok
            print(f"{'ok ' if ok else 'DIFF'} {rtype:5} {name:45} @{ns}" + ("" if ok else f"\n      bind: {sorted(want)}\n      new:  {sorted(got)}"))
    print("all records match" if not bad else f"{bad} differences: fix before changing the nameservers")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "status":
        cmd_status()
    elif cmd == "import":
        cmd_import()
    elif cmd == "unproxy":
        cmd_unproxy()
    elif cmd == "verify" and len(sys.argv) > 2:
        cmd_verify(sys.argv[2:])
    else:
        sys.exit(__doc__)
