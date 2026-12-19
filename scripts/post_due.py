#!/usr/bin/env python3
"""Post every due Reel in data/posts/*.json to Instagram (Graph API).

Runs on a GitHub Actions cron. Standard library only, so no installs.

Per post: create a REELS container -> wait until FINISHED -> publish.
State is saved in the post's JSON file after each step, so a run that gets
cut off picks up from the saved container on the next run instead of
posting twice.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

POSTS_DIR = Path(os.environ.get("POSTS_DIR") or "data/posts")
GRAPH_VERSION = os.environ.get("GRAPH_VERSION") or "v23.0"
GRAPH = (os.environ.get("GRAPH_BASE") or f"https://graph.facebook.com/{GRAPH_VERSION}").rstrip("/")
IG_USER_ID = os.environ.get("IG_USER_ID", "")
TOKEN = os.environ.get("IG_ACCESS_TOKEN", "")
DRY_RUN = os.environ.get("DRY_RUN") == "1"
MAX_PER_RUN = int(os.environ.get("MAX_PER_RUN") or "5")
MAX_ATTEMPTS = int(os.environ.get("MAX_ATTEMPTS") or "3")
POLL_SECONDS = float(os.environ.get("POLL_SECONDS") or "15")
POLL_MAX = int(os.environ.get("POLL_MAX") or "20")  # 20 x 15s = 5 minutes


def log(msg):
    print(msg, flush=True)


def scrub(text):
    """Never let the access token reach the logs or the committed JSON."""
    text = str(text)
    return text.replace(TOKEN, "***") if TOKEN else text


def site_base():
    override = os.environ.get("SITE_BASE_URL")
    if override:
        return override.rstrip("/")
    owner, name = os.environ["GITHUB_REPOSITORY"].split("/")
    host = f"https://{owner.lower()}.github.io"
    if name.lower() == f"{owner.lower()}.github.io":
        return host
    return f"{host}/{name}"


def http(method, url, form=None):
    data = urllib.parse.urlencode(form).encode() if form is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = resp.read() or b"{}"
            return resp.status, json.loads(body)
    except urllib.error.HTTPError as err:
        raw = err.read().decode(errors="replace")
        try:
            return err.code, json.loads(raw)
        except ValueError:
            return err.code, {"raw": raw[:300]}


def graph_error(payload):
    err = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(err, dict):
        return err.get("error_user_msg") or err.get("message") or json.dumps(err)
    return json.dumps(payload)[:300]


def video_is_live(url):
    req = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status == 200
    except (urllib.error.URLError, TimeoutError):
        return False


def parse_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def save(path, post):
    path.write_text(json.dumps(post, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def retry_or_fail(path, post, message, drop_container):
    post["attempts"] = post.get("attempts", 0) + 1
    post["error"] = scrub(message)[:500]
    if drop_container:
        post.pop("container_id", None)
    post["status"] = "failed" if post["attempts"] >= MAX_ATTEMPTS else "scheduled"
    save(path, post)
    log(f"  ! {post['id']}: {post['error']} (attempt {post['attempts']}/{MAX_ATTEMPTS}, now '{post['status']}')")


def process(path, post):
    video_url = f"{site_base()}/{post['video_path']}"
    log(f"- {post['id']} (due {post['scheduled_at']})")

    if DRY_RUN:
        log(f"  [dry run] would post {video_url}")
        return

    # Pages needs a minute or two after the upload commit before the file exists.
    if not video_is_live(video_url):
        log("  video not published on Pages yet, will retry next run")
        return

    if not post.get("container_id"):
        status, payload = http("POST", f"{GRAPH}/{IG_USER_ID}/media", {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": post.get("caption", ""),
            "share_to_feed": "true",
            "access_token": TOKEN,
        })
        if status != 200 or "id" not in payload:
            retry_or_fail(path, post, f"create container: {graph_error(payload)}", drop_container=True)
            return
        post["container_id"] = payload["id"]
        post["status"] = "posting"
        save(path, post)
        log(f"  container {post['container_id']} created")

    # Wait for Instagram to finish processing the video.
    for _ in range(POLL_MAX):
        query = urllib.parse.urlencode({"fields": "status_code,status", "access_token": TOKEN})
        status, payload = http("GET", f"{GRAPH}/{post['container_id']}?{query}")
        code = payload.get("status_code") if status == 200 else None
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            detail = payload.get("status", code)
            retry_or_fail(path, post, f"processing {code}: {detail}", drop_container=True)
            return
        if status != 200:
            retry_or_fail(path, post, f"status check: {graph_error(payload)}", drop_container=False)
            return
        time.sleep(POLL_SECONDS)
    else:
        log("  still processing, will check again next run")
        return

    status, payload = http("POST", f"{GRAPH}/{IG_USER_ID}/media_publish", {
        "creation_id": post["container_id"],
        "access_token": TOKEN,
    })
    if status != 200 or "id" not in payload:
        retry_or_fail(path, post, f"publish: {graph_error(payload)}", drop_container=False)
        return

    post["status"] = "posted"
    post["ig_media_id"] = payload["id"]
    post["posted_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    post.pop("error", None)
    save(path, post)
    log(f"  posted, media id {post['ig_media_id']}")


def main():
    now = datetime.now(timezone.utc)
    due = []
    for path in sorted(POSTS_DIR.glob("*.json")):
        try:
            post = json.loads(path.read_text(encoding="utf-8"))
            if post.get("status") in ("scheduled", "posting") and parse_time(post["scheduled_at"]) <= now:
                due.append((path, post))
        except (ValueError, KeyError) as err:
            log(f"skipping {path.name}: {err}")

    if not due:
        log("Nothing due.")
        return 0

    if not DRY_RUN and not (IG_USER_ID and TOKEN):
        log("Posts are due but the IG_USER_ID / IG_ACCESS_TOKEN secrets are not set.")
        return 1

    due.sort(key=lambda item: item[1]["scheduled_at"])
    log(f"{len(due)} post(s) due, handling up to {MAX_PER_RUN}.")
    for path, post in due[:MAX_PER_RUN]:
        try:
            process(path, post)
        except Exception as err:  # keep going with the other posts
            retry_or_fail(path, post, f"unexpected error: {err}", drop_container=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
