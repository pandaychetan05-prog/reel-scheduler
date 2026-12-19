# Reel Scheduler

Upload a video, pick a time, and it posts to Instagram as a Reel. Your laptop can be off. It runs entirely on free GitHub features.

- **Dashboard:** a static page on GitHub Pages (`docs/index.html`). Upload, caption, time picker, queue with Cancel and Reschedule.
- **Video hosting:** the videos are served by the same GitHub Pages site. Instagram needs a public link, and this gives it one with the correct video type.
- **Scheduler:** a GitHub Actions job that runs every 5 minutes, finds posts that are due and publishes them through the Instagram Graph API.
- **Queue:** one small JSON file per post in `data/posts/`.

Posts go out within about 5 to 15 minutes of the chosen time, because GitHub's free scheduler can start a few minutes late.

## One-time setup

### 1. Create the repo
1. On GitHub, create a new **public** repository (free Pages and unlimited free Actions minutes need it to be public). Name it, for example, `reel-scheduler`.
2. Upload everything in this folder to it, including the hidden `.github` folder. Easiest way: unzip, then in the repo choose **Add file > Upload files** and drag the contents in. Or use git.

Because the repo is public, anyone could see your queued captions and videos. Your tokens stay private, since they live in GitHub Secrets and in your browser only.

### 2. Turn on Pages
**Settings > Pages**: Source **Deploy from a branch**, branch **main**, folder **/docs**. Save. Your dashboard will be at `https://YOURNAME.github.io/REPO/`.

### 3. Add the Instagram secrets
**Settings > Secrets and variables > Actions > New repository secret**:

| Name | Value |
|---|---|
| `IG_USER_ID` | the numeric Instagram Business account ID |
| `IG_ACCESS_TOKEN` | your access token |

Tips on the token:
- Use a **Page access token** created from a long-lived user token. Those do not expire, so you will not have to refresh anything.
- It needs the `instagram_basic`, `instagram_content_publish` and `pages_read_engagement` permissions.
- If your token is an Instagram Login token instead (it starts the calls at `graph.instagram.com`), add a repository **variable** (same page, Variables tab) named `GRAPH_BASE` with the value `https://graph.instagram.com/v23.0`. Those tokens expire after about 60 days and need refreshing.

### 4. Allow the bot to save status
**Settings > Actions > General > Workflow permissions**: choose **Read and write permissions**. Save.

### 5. Make a dashboard token
**GitHub profile picture > Settings > Developer settings > Personal access tokens > Fine-grained tokens > Generate new token.**
- Repository access: **Only select repositories**, and pick this repo.
- Permissions: **Contents: Read and write**.

Open your dashboard, expand **Settings**, enter `yourname/reel-scheduler` and paste the token. It is saved in that browser only. Do this once per device.

## Test it
1. Make a short test video, 9:16 and under 50 MB.
2. On the dashboard, schedule it 15 minutes from now.
3. Wait. You can also run it by hand: **Actions tab > Post due reels > Run workflow**.
4. The queue item turns **posted** when it is live.

If something fails, the error from Instagram shows under the item in the queue. The full log is in the Actions tab.

## Posting from OpenCode (no dashboard)
From the repo folder:

```
python3 scripts/queue_video.py out/reel1.mp4 --caption "Caption #tags" --at "2026-12-21 18:30"
git add -A && git commit -m "queue reel" && git push
```

Times are read as India time. Use `--tz` for another offset.

## Good to know
- **Video format:** MP4 or MOV, H.264 video with AAC audio, 9:16. Check Meta's current length and size limits for Reels before generating in bulk.
- **File size:** the dashboard allows up to 50 MB per video. Keep the repo under about 1 GB. Delete old videos from `docs/videos/` now and then.
- **Retries:** a post that errors is retried twice more on later runs, then marked **failed**. Use **Reschedule now** to try again.
- **Quiet repos:** GitHub pauses scheduled workflows in a public repo after 60 days with no activity. Any upload counts as activity.
- **Meta Business Suite** can also schedule Reels for free by hand. This project is for when you want videos to flow in without clicking through it.
