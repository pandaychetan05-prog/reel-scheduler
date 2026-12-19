#!/usr/bin/env python3
"""Queue a finished video from the command line (handy for OpenCode).

Example:
  python3 scripts/queue_video.py out/reel1.mp4 --caption "Hello #reels" --at "2026-12-21 18:30"

It copies the video into docs/videos and writes data/posts/<id>.json.
Then commit and push, e.g. `git add -A && git commit -m queue && git push`.
Times are read as India time (+05:30) unless you pass --tz.
"""
import argparse
import json
import secrets
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


def parse_tz(text):
    sign = -1 if text.startswith("-") else 1
    hours, minutes = text.lstrip("+-").split(":")
    return timezone(sign * timedelta(hours=int(hours), minutes=int(minutes)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", help="path to the .mp4 or .mov file")
    ap.add_argument("--caption", default="", help="Instagram caption")
    ap.add_argument("--at", required=True, help='local post time, e.g. "2026-12-21 18:30"')
    ap.add_argument("--tz", default="+05:30", help="UTC offset of --at (default +05:30)")
    ap.add_argument("--repo", default=".", help="path to the repo root (default: current folder)")
    args = ap.parse_args()

    video = Path(args.video)
    if not video.is_file():
        sys.exit(f"Video not found: {video}")
    if video.suffix.lower() not in (".mp4", ".mov"):
        sys.exit("Instagram Reels need an .mp4 or .mov file.")

    when = datetime.strptime(args.at, "%Y-%m-%d %H:%M").replace(tzinfo=parse_tz(args.tz))
    post_id = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S") + "-" + secrets.token_hex(2)

    repo = Path(args.repo)
    (repo / "docs" / "videos").mkdir(parents=True, exist_ok=True)
    (repo / "data" / "posts").mkdir(parents=True, exist_ok=True)
    video_path = f"videos/{post_id}{video.suffix.lower()}"
    shutil.copyfile(video, repo / "docs" / video_path)

    post = {
        "id": post_id,
        "video_path": video_path,
        "caption": args.caption,
        "scheduled_at": when.astimezone(timezone.utc).isoformat(timespec="seconds"),
        "status": "scheduled",
        "attempts": 0,
    }
    (repo / "data" / "posts" / f"{post_id}.json").write_text(json.dumps(post, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Queued {post_id} for {args.at} ({args.tz}). Now commit and push.")


if __name__ == "__main__":
    main()
