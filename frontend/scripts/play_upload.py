"""Google Play Developer API: show the tracks, or upload an AAB to a track and submit it.

    PLAY_KEY=~/.config/vidhisangh/play_service_account.json python scripts/play_upload.py check
    PLAY_KEY=… python scripts/play_upload.py upload <app-release.aab> production "<release notes>"

The service account (project lagat-515414) has release rights on com.vidhisangh.app. Needs httpx and PyJWT
(the backend venv has both). Never prints the key or the access token. First used for 1.0.7, 20 Dec 2026.
"""
import json, os, sys, time
import httpx, jwt

PKG = "com.vidhisangh.app"
API = f"https://androidpublisher.googleapis.com/androidpublisher/v3/applications/{PKG}"
UP = f"https://androidpublisher.googleapis.com/upload/androidpublisher/v3/applications/{PKG}"

key = json.load(open(os.environ["PLAY_KEY"]))
now = int(time.time())
assertion = jwt.encode({"iss": key["client_email"], "scope": "https://www.googleapis.com/auth/androidpublisher",
                        "aud": key["token_uri"], "iat": now, "exp": now + 3600}, key["private_key"], algorithm="RS256")
tok = httpx.post(key["token_uri"], data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion}, timeout=30)
tok.raise_for_status()
H = {"Authorization": f"Bearer {tok.json()['access_token']}"}
c = httpx.Client(headers=H, timeout=600)

def ok(r):
    if r.status_code >= 400:
        print("HTTP", r.status_code, r.text[:600]); sys.exit(1)
    return r.json() if r.content else {}

edit = ok(c.post(f"{API}/edits"))["id"]
try:
    if sys.argv[1] == "check":
        for t in ok(c.get(f"{API}/edits/{edit}/tracks")).get("tracks", []):
            print(t["track"], [(r.get("name"), r.get("versionCodes"), r.get("status"), r.get("userFraction")) for r in t.get("releases", [])])
        c.delete(f"{API}/edits/{edit}")
    elif sys.argv[1] == "upload":
        aab, track, notes = sys.argv[2], sys.argv[3], sys.argv[4]
        with open(aab, "rb") as f:
            b = ok(c.post(f"{UP}/edits/{edit}/bundles", params={"uploadType": "media"},
                          headers={"Content-Type": "application/octet-stream"}, content=f.read()))
        print("uploaded versionCode", b["versionCode"])
        rel = {"name": f"{b['versionCode']} ({sys.argv[5] if len(sys.argv) > 5 else ''})".replace(" ()", ""), "versionCodes": [str(b["versionCode"])], "status": "completed",
               "releaseNotes": [{"language": "en-US", "text": notes}]}
        ok(c.put(f"{API}/edits/{edit}/tracks/{track}", json={"track": track, "releases": [rel]}))
        print("commit:", ok(c.post(f"{API}/edits/{edit}:commit")).get("id"))
except SystemExit:
    c.delete(f"{API}/edits/{edit}"); raise
