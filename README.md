# ConceptReel

**ConceptReel** makes short visual explainer videos for **Tech Yatra**, free:
3D "story" explainers that teach one concept step by step, plus one-screen
animated cheat sheets and "spotlight" lists, for **programming, AI, DevOps and
cloud** concepts. It can just make the videos
for you to post yourself, or run the full daily pipeline that uploads to
YouTube and cross-posts to LinkedIn, Facebook and Instagram.

Everything it uses is free: Gemini's free API tier for the writing, HTML and
SVG animations plus a three.js 3D stage rendered by Playwright and ffmpeg, a
generated music bed, and GitHub Actions minutes (free for a public repo). The
one paid part is the voice: your own ElevenLabs clone, about 850 characters a
Short.

**Audience:** Hindi-speaking B.Tech, BCA and MCA students, freshers looking
for their first developer job, and junior developers in India. Each video is
one concept, in English by default (Hinglish is an option).

## The board (one web page for everything)

`docs/index.html` is the **ConceptReel board**: make videos (topic, how
many, start date), see the upload queue in posting order, watch, re-date,
remake or remove queued videos, follow runs in progress, publish or keep
private uploaded Shorts, and add or remove feedback notes. It runs in your
browser and talks to GitHub directly; there is no server and nothing to pay for.

Set it up once:

1. **Turn on GitHub Pages:** repo **Settings → Pages → Build and deployment →
   Deploy from a branch**, branch `main`, folder `/docs`, Save. After a minute
   the board is at `https://<owner>.github.io/<repo>/`.
2. **Make a key for it:** your picture → Settings → Developer settings →
   Personal access tokens → **Fine-grained tokens** → Generate new token. Only
   this repository; repository permissions **Actions**, **Contents** and
   **Issues** set to Read and write. Paste it into the board's Settings tab.
   It is kept in that browser only.

Open `docs/index.html?demo=1` to try the board with sample data.

## Make videos now (no YouTube setup needed)

It needs the Gemini key (step 1 of Setup below) and the two ElevenLabs secrets,
`ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID`.

**On GitHub:** Actions → **Make videos (no upload)** → Run workflow (GitHub lists it
once this code is on the `main` branch). Pick a
subject, a format and how many, or type your own topic. When it finishes,
download the `videos-…` artifact: each folder has `video.mp4`, `poster.png`
(thumbnail), `spec.json` (what is on screen) and `youtube.txt` (title,
description and tags to paste). This workflow never uploads or posts; with
**Add to the upload queue** ticked, the videos also wait in the queue for the
daily run (see below).

**On your own computer:**

```
pip install -r requirements.txt
playwright install chromium
set GEMINI_API_KEY=your-key            (Windows; use export on Mac/Linux)
set ELEVENLABS_API_KEY=your-key
set ELEVENLABS_VOICE_ID=your-voice-id
python main.py make                                         # Gemini picks subject, format and topic
python main.py make --subject devops --format grid --count 3
python main.py make --subject ai --format spotlight --topic "How RAG works"
python main.py make --format story --topic "Stack vs heap in C#"   # 3D story, English
python main.py make --language hinglish --no-voice          # music-only test render, never queued
python main.py make --spec my_sheet.json                    # your own content, no Gemini at all
```

For `--spec`, copy any sample from `scripts/sample_cheatsheets.py` into a JSON
file and change the words. Videos land in `output/made/`.

### Subjects

| Subject | Example grids | Example spotlights |
|---|---|---|
| `programming` | SQL and LINQ in motion, Git commands, HTTP codes, data structures | SQL execution order, DI lifetimes |
| `ai` | LLM, token, prompt, embedding, RAG, agent | How ChatGPT answers, how RAG works |
| `devops` | CI/CD, Docker, Kubernetes, load balancer, health check | CI/CD step by step, deploying to Kubernetes |
| `cloud` | IaaS/PaaS/SaaS, autoscaling, CDN, serverless, IAM | IaaS vs PaaS vs SaaS, request path in the cloud |

The topic pools live in `config/niches.json` under `hinglish_dev.subjects`; add
lines there to steer Gemini. The daily run rotates subjects by the weights in
`config/settings.example.json` → `subjects` and never picks the same subject
twice in a row.

**Language:** English by default, set by `language` in
`config/settings.example.json`, the `--language english|hinglish` flag, or the
workflow's `language` input.

## Long videos (16:9)

Actions → **Make a long video (16:9)** → Run workflow. Give a topic (or leave it empty to use a phrase people
searched on your channel) and a length. The run writes the script, compiles and runs the C# it shows, renders
the video in your voice with a thumbnail, and saves everything in a draft release (`video.mp4`, `thumbnail.png`,
`captions.srt`, `youtube.txt`, `script.json`). With **upload** ticked it also goes to YouTube as private; if the
AI review doubts something, it is not uploaded and the release notes say why. The review can miss mistakes, so
watch every video before you publish it. Untick **clone_voice** to test without using ElevenLabs credits.

## Length and voice

Every Short is **50 to 60 seconds** and spoken by **your ElevenLabs voice
clone**, at speed 0.95 with a short pause between lines (about 2.5 words a
second). A script has 7 to 9 steps and 150 to 165 spoken words; one outside
that is written again, and a video that would fall outside 50 to 60 seconds is
not kept.

There is no other voice. If the clone can't run (no keys, no credits, a failed
call), nothing is made or queued, the queue stays as it is, and the board shows
the reason (`data/voice_status.json`). The free Microsoft voice is used only by
the test renders in `scripts/smoke_test.py`, which are never posted.

In a Hinglish video the voice is Hinglish and the headings, points and labels on
screen are English; the word-by-word captions follow what is spoken.

Script prompts carry accuracy rules (`engine/accuracy.py`). A script that names
a package missing or deprecated on npm, PyPI or NuGet, puts comments in JSON, or
calls Claude Code's `.mcp.json` something else is written again.

A queued video that is not in your voice, or not 50 to 60 seconds long, is
**held**: the daily run skips it until you remake it. Upload now refuses one
that is not in your voice.

**How many:** the "How many videos" box on Make videos (1, 2, 3 or 5). The daily
run always makes or posts one.

**Topics:** type one, or leave it empty and Gemini picks a specific topic from
the lists in `config/niches.json`, skipping the last 20 topics and leaning
towards what got views once YouTube is connected.

**Upload queue:** make videos whenever you have ideas and let them go out one a
day. With **Add to the upload queue** ticked, each video is stored in a *draft*
release (only you can see drafts, even though the repo is public) and gets an
issue labelled `short-queue`. Set **Queue from this date** to give them
consecutive days from that date, skipping days already taken; leave it empty
and they take the next free day. Each morning the Daily Short run takes the
earliest video whose date has come, otherwise the oldest video with no date,
and only makes a fresh one when nothing is waiting (set
`"make_when_queue_empty": false` to skip those days instead). Videos with a
future date wait. Actions → Daily Short and Make videos both print the queue in
their run summary.

**Voice check:** before a video enters the queue, the pipeline listens to it
for the voice-over (engine/voice_check.py). The music bed has nothing above
4.5 kHz and speech always does, so a music-only video is caught. A video with
no voice is **held**: the board shows it as Held with a red *Voice: missing*
label, and the daily run skips it until you remake it. Each queue card shows
which voice it used. Videos made before the check are listened to by the next
`python main.py queue` run or just before the daily upload.

**Commands** (comment on the video's issue; only the repo owner's comments count):

| Comment | On | What happens |
|---|---|---|
| `/date 2026-12-25` | queued video | posts on that day; `/date today`, or `/date none` for the next free day |
| `/remove` | queued video | takes it out of the queue |
| `/redo slower, bigger code` | queued or uploaded-but-private video | makes it again with your note; a queued one keeps its date, an uploaded one stays private and its remake goes first in the queue |
| `/feedback more real-world examples` | any video | saved in `data/feedback.json`; the newest 15 notes go into every later topic pick and script |
| `/approve`, `/reject` | uploaded video | publish now, or keep private |

Feedback shapes what Gemini writes: topics, steps, examples, code, wording.
Things like voice speed or colours are settings and template changes, so ask
for those directly. To drop a note, delete its line in `data/feedback.json`.

## What happens every day

```
01:55 IST  Daily Short (backup run 08:25 IST if the first one did not run)
           1. sweep: refresh views/likes of earlier Shorts, cross-post any that went public
           (if a queued video is due, it is uploaded as is and steps 2-6 are skipped)
           2. topic  (Gemini, steered by which earlier Shorts got the most and least views)
           3. script (Gemini, Hinglish, 7-9 steps, 150-165 words)
           4. voice  (your ElevenLabs clone, word timings)
           5. render (HTML scenes -> Playwright frames -> ffmpeg, 1080x1920)
           6. thumbnail
           7. check  (Gemini: YouTube policy risk + technical accuracy)
           8. upload to YouTube as private with "publish at 18:00 IST"
           9. open a GitHub issue with the link, script and captions
18:00 IST  YouTube makes the Short public by itself
18:45 IST  Sweep: posts it to LinkedIn, Facebook (video) and Instagram (Reel),
           comments the results on the issue and closes it
```

You get a GitHub email for each issue. **You don't have to do anything.** If
you don't like a Short, comment `/reject` on its issue before 18:00 IST and it
stays private. Comment `/approve` to publish it straight away. Only the repo
owner's comments are obeyed.

If the automatic check flags anything (wrong code, a risky claim, copyright),
that Short is **held**: it stays private, the issue gets a `needs-attention`
label, and it only goes out if you comment `/approve`.

### Publish modes (`config/settings.example.json` → `publish_mode`)

| mode | what happens |
| --- | --- |
| `window` (default) | private upload, public by itself after `review_window_hours` (12) unless you `/reject` |
| `review` | private upload, waits for your `/approve` |
| `auto` | public immediately and cross-posted at once |

The workflows read `config/settings.example.json` (a local `config/settings.json`
overrides it on your own machine only).

## Video formats

Each day the pipeline picks one of three formats, weighted by `formats` in
`config/settings.example.json` (default story 3, grid 1, spotlight 1, explainer 0), and
never the same format three days running. Force one with `--format` or the
workflow's `format` input.

| Format | Looks like | Length | Audio |
|---|---|---|---|
| `story` | 3D studio stage that teaches one concept in 4 to 6 steps: a hook question, then blocks drop into a stack, objects appear on a heap, glowing arrows link them, packets fly between a laptop and a server, and so on. Each step has a caption, a line of code and a spoken sentence, and it ends on the finished picture, which is also what the video opens on behind the hook | 25 to 40 s | English voice + music |
| `grid` | Light pastel cheat sheet that fills the screen: big two-line title, 8 to 16 tiles, each tile with a small looping animation and a short Hinglish caption. Loops cleanly, so Shorts replays look seamless | 12 s | Music bed |
| `spotlight` | Dark screen with 3 to 5 rows; one row glows at a time (about 3 s each) with its meaning and a line of code | 10 to 16 s | Music bed |
| `explainer` | The original voiced Shorts: Hindi narration, word-by-word captions, code and comparison cards | 35 to 60 s | Hindi voice |

A story spec is a list of zones (`stack`, `pool`, `box`, `row`, `server`,
`client`, `database`, `cloud`) and steps whose actions are `add`, `copy`,
`move`, `remove`, `label`, `highlight`, `link`, `unlink` and `send`. Gemini
only writes that list; `templates/story.html` draws it with three.js, so a bad
answer can't break a render. See `STORY_STACK_HEAP` in
`scripts/sample_cheatsheets.py` for a full example.

The grid and spotlight specs are written by Gemini as JSON and drawn by
`templates/cheatsheet.html`. Any animation name Gemini invents that the
template does not know becomes a plain badge, so a bad answer never breaks a render.

### Animation library

Gemini picks one of these for each tile or row; it never writes drawing code.

| Area | Animations |
|---|---|
| Data and code | `filter`, `map`, `sort`, `group`, `distinct`, `take`, `skip`, `first`, `count`, `check`, `join` (all SQL join and set variants), `stack`, `queue`, `loop`, `layers`, `badge` |
| Git and networking | `flow` (one way or round trip), `git` (branch, merge) |
| DevOps | `pipeline`, `container`, `scale`, `balance`, `pulse`, `clock`, `lock` |
| Cloud | `cloud` (upload, download), `cache` (hit, miss), `split` (microservices) |
| AI | `tokens` (split, predict next token), `neural`, `vector` (embeddings, nearest neighbours) |

To add one, write a function in `PRIMS` in `templates/cheatsheet.html`, then
describe it in `ANIMATIONS` and add it to `VALID` in `engine/cheatsheet_writer.py`.

### Music

`grid` and `spotlight` play a soft generated music bed by default (made in
Python, no download, no licence question). For nicer music, drop royalty-free
MP3 or WAV files into `assets/music/` (for example from the YouTube Audio
Library in YouTube Studio, filtered to "No attribution required"). The pipeline
then picks one of those instead.

### What stays out of reach for free

Full 3D cinematic clips with characters, and hand-drawn illustrations in every
tile, need paid image or video generation or a designer. The formats here use
drawn shapes and motion instead.

## Setup (one time, about an hour)

Everything below is free. Each platform is optional: if its secrets are
missing, that platform is simply skipped.

Add every value as a **GitHub Actions secret**: repo → Settings → Secrets and
variables → Actions → New repository secret.

### 1. Gemini (required)

Create a key at https://aistudio.google.com/apikey → secret `GEMINI_API_KEY`.
Optional: an Actions *variable* `GEMINI_MODEL` to change the model without a
code change (default `gemini-3.8-flash`).

### 2. YouTube (required)

1. In https://console.cloud.google.com create a project, then enable
   **YouTube Data API v3** and **YouTube Analytics API** (the second is for
   the weekly report; both are free).
2. Google Auth Platform → **Branding**: app name "ConceptReel uploader", your email.
3. **Audience**: User type *External*, then click **Publish app** so the
   status says **In production**. Do not skip this: in *Testing* status Google
   expires the refresh token after 7 days and uploads stop.
4. **Clients** → Create client → *Desktop app* → download the JSON.
5. On your own computer:
   ```
   pip install google-auth-oauthlib
   python scripts/youtube_oauth_setup.py path/to/client_secret.json
   ```
   Sign in with the account that owns the Tech Yatra channel and choose the
   channel. "Google hasn't verified this app" is expected: Advanced → Go to app.
6. Add the three printed values as secrets: `YOUTUBE_CLIENT_ID`,
   `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`.
7. Optional: verify the channel with a phone number at
   https://www.youtube.com/verify so custom thumbnails are allowed.

### 3. LinkedIn (optional)

1. https://www.linkedin.com/developers/apps → create an app (it needs a
   LinkedIn Page; the Tech Yatra page works).
2. Products: add **Share on LinkedIn** and **Sign In with LinkedIn using OpenID Connect**.
3. Auth → add redirect URL `http://localhost:8765/callback`.
4. On your computer: `python scripts/linkedin_oauth_setup.py <client_id> <client_secret>`
5. Add secrets `LINKEDIN_ACCESS_TOKEN` and `LINKEDIN_PERSON_URN`.

LinkedIn tokens last 60 days. When one runs out, the Short's issue shows the
LinkedIn error and stays open; run step 4 again and update the secret.

### 4. Facebook Page and Instagram (optional)

1. The Instagram account must be a **Professional** (Creator or Business)
   account linked to the Tech Yatra **Facebook Page**.
2. https://developers.facebook.com → Create app → type *Business*. Add
   **Facebook Login for Business** and **Instagram** (API with Facebook Login).
3. While you are the app's admin, posting to your own Page and Instagram
   works without Meta's App Review.
4. On your computer: `python scripts/meta_token_setup.py` and follow its prompts.
5. Add secrets `META_PAGE_ID`, `META_PAGE_ACCESS_TOKEN`, `META_IG_USER_ID`.

X/Twitter is left out on purpose: its posting API is paid.

### 5. Test, then switch on

1. Actions → **Daily Short** → Run workflow with *Dry run* ticked. It renders
   a real Short and uploads nothing. Download the `short-…` artifact to watch it.
2. Run it again without *Dry run*. You get an issue; the Short goes public
   that evening (see "Publish time" below).
3. Switch on the schedule: in `.github/workflows/daily-short.yml`,
   `.github/workflows/sweep.yml` and `.github/workflows/weekly-report.yml`,
   remove the `#` in front of `schedule:` and `- cron:`, and commit.

## Weekly channel report

Every Sunday at 10:00 AM IST (once switched on) **Weekly channel report**
opens an issue labelled `weekly-report` and saves the same text under
`data/reports/`. It is read-only: it never changes a video.

- **Channel:** views, minutes watched and net subscribers, this week against last.
- **Each Short:** views, *watched* (average % of the Short people saw, the
  clearest sign of whether they stayed or swiped away), likes, shares,
  subscribers gained.
- **Publish time:** median views per go-public time (IST), and the best time
  once each time has at least two Shorts.
- **How people found you** (Shorts feed, search, ...) and **who watches**
  (age, gender, top countries), over the last 28 days.
- **Try next week:** two or three changes Gemini suggests from those numbers.

YouTube's numbers run about three days behind, so the report covers the week
ending three days ago. Try it without any YouTube keys: Actions → **Weekly
channel report** → Run workflow with *Sample* ticked (made-up numbers, nothing
posted). Locally: `python main.py report --sample`.

It needs the read-only analytics permission. `scripts/youtube_oauth_setup.py`
asks for it; a YouTube key made before this change keeps uploading, and the
report opens an issue explaining how to add the permission.

### Publish time

`publish_hours_ist` in `config/settings.example.json` (default `[18, 20, 22]`)
makes the Shorts take turns going public at 6, 8 and 10 PM IST, always at least
`review_window_hours` after upload, so the weekly report can tell which time
works. Once it shows a clear winner, set the list to that one hour. An empty
list means exactly `review_window_hours` after upload.

## Checking a change to the look or voice

Every push to a `claude/**` branch that touches the engine or templates runs
**Preview render**: it renders a built-in Hinglish sample with the real Hindi
voice, needs no secrets, posts nothing, and saves the MP4 plus still frames
as the `preview` artifact. It also renders the nine sample cheat sheets in
`scripts/sample_cheatsheets.py` (all four subjects) with a still and a strip
of six moments from each, so the motion can be checked from pictures.
Locally: `python scripts/smoke_test.py [--real-voice] [--cheatsheets]`.

## Search topics, long-video links, playlists and the first comment

- **Topics from searches.** The Ideas job reads what viewers typed into YouTube
  before watching your videos (Analytics, last 90 days) and YouTube's own search
  suggestions for C#, .NET, LINQ, interview questions and AI tools
  (`engine/search_topics.py`). Both go into its one Gemini call, and the board's
  Ideas tab shows them with "How ideas are picked". The daily topic reads the same
  lists from `data/ideas.json`, so no extra AI call. Each Short is one interview
  question (`shorts_as_interview_questions`), titled as a question that keeps the
  search words, with the question in big text from the first frame.
- **Long-video link.** The first line of each Short's description links the most
  related long video of yours (`engine/long_videos.py`, cached a week in
  `data/long_videos.json`). Set the same video as the **Related video** in
  YouTube Studio by hand: YouTube has no API for that field.
- **Playlists.** After upload the video goes into the playlist whose title fits its
  topic; a new one is made only when none fits (`engine/playlists.py`, rules in
  settings under `playlists.rules`). Uses the `youtube` permission you already have.
- **First comment.** Once the video is public, a comment links the long video and
  asks viewers a short question (`engine/first_comment.py`). This needs the
  `youtube.force-ssl` permission: run `scripts/youtube_oauth_setup.py` again and
  replace `YOUTUBE_REFRESH_TOKEN`. Until then the upload record says
  `needs_permission` and nothing else stops. The API can't pin comments; pin it in
  Studio if you want. Turn any of these off in settings (`link_long_video`,
  `playlists.enabled`, `first_comment.enabled`).

Quota per upload: playlist 51 to 101 units, comment 50, long-video list about 10
once a week. The free 10,000 a day covers it.

## YouTube API quota

The free daily quota covers one upload a day several times over, including
the thumbnail, the stats refresh and any approve or reject.

## Project layout

```
engine/
  gemini_client.py         One place for the Gemini model, with retries
  topic_generator.py       Picks the topic, learning from earlier views
  script_writer.py         Hinglish scene-by-scene script
  voice_generator.py       edge-tts Hindi voice + word timings
  scene_renderer.py        HTML scenes -> Playwright frames -> ffmpeg -> MP4
  thumbnail_generator.py   Thumbnail from an HTML template
  cheatsheet_writer.py     Gemini writes the grid / spotlight spec (JSON)
  cheatsheet_renderer.py   Spec -> Playwright frames -> ffmpeg + music -> MP4
  music.py                 Generated music bed, or your own tracks in assets/music
  content_safety_check.py  Policy + technical accuracy check
  youtube_uploader.py      Upload, scheduled publish, privacy changes, stats
  channel_report.py        Weekly report from YouTube Analytics (read-only) + Gemini advice
  social.py                LinkedIn link post, Facebook video, Instagram Reel
  github_api.py            Review issues, draft releases, fetching the MP4 from an earlier run
  video_queue.py           The upload queue (draft releases + short-queue issues)
  feedback.py              Your /feedback notes, fed into Gemini's prompts
docs/index.html            The board: one web page to make, queue and review videos
templates/                 cheatsheet.html (grid + spotlight), scene.html, thumbnail.html
config/
  settings.example.json    Live settings for the workflows
  niches.json              hinglish_dev (default, with the four subjects) and dev (English)
data/state.json            Every Short: ids, schedule, check result, captions, stats, cross-posts
data/feedback.json         Your /feedback notes (created on the first one)
main.py                    make | create | sweep | queue | comment --issue N | approve --issue N | reject --issue N
scripts/                   OAuth/token setup for YouTube, LinkedIn, Meta; smoke test
.github/workflows/
  make-videos.yml          Make 1-5 videos as a download and into the upload queue
  daily-short.yml          Make and upload (schedule off until you switch it on)
  sweep.yml                Stats + cross-posting (schedule off until you switch it on)
  weekly-report.yml        Weekly channel report (schedule off until you switch it on)
  review.yml               /approve, /reject, /feedback, /redo, /date, /remove comments
  preview-render.yml       Sample render on claude/** pushes
```

## Adding a new scene type

Add a case to `renderContentForType()` in `templates/scene.html`, then add it
to `SCENE_TYPES` in `engine/script_writer.py` so Gemini knows it exists.
