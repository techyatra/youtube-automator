# Tech Yatra Shorts Automator

One Hindi YouTube Short a day for **Tech Yatra**, made, checked, uploaded and
cross-posted to LinkedIn, Facebook and Instagram, with nobody needing to touch it.

**Audience:** Hindi-speaking B.Tech, BCA and MCA students, freshers looking
for their first developer job, and junior developers in India. Each Short is
one practical .NET/C#, SQL, Azure, Angular or AI-tool trick (Claude, ChatGPT,
Gemini, Cursor), or an interview question, explained in about 50 seconds.

**Language:** narration in Hindi (Devanagari) with tech words kept in English,
voiced by Microsoft's free `hi-IN-MadhurNeural`. On-screen text in short
Hinglish. Captions are burned in, word by word, in Devanagari.

## What happens every day

```
06:00 IST  Daily Short
           1. sweep: refresh views/likes of earlier Shorts, cross-post any that went public
           2. topic  (Gemini, steered by which earlier Shorts got the most and least views)
           3. script (Gemini, Hinglish, 5-7 scenes)
           4. voice  (edge-tts Hindi, word timings)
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
`config/settings.example.json` (default grid 3, spotlight 2, explainer 0), and
never the same format three days running. Force one with `--format` or the
workflow's `format` input.

| Format | Looks like | Length | Audio |
|---|---|---|---|
| `grid` | Light pastel cheat sheet: big two-line title, 8 to 16 tiles, each tile with a small looping animation (filter, map, sort, join, stack, queue, git branch, request flow and more) and a short Hinglish caption | 12 s | Music bed |
| `spotlight` | Dark screen with 3 to 5 rows; one row glows at a time (about 3 s each) with its meaning and a line of code | 10 to 16 s | Music bed |
| `explainer` | The original voiced Shorts: Hindi narration, word-by-word captions, code and comparison cards | 35 to 60 s | Hindi voice |

The grid and spotlight specs are written by Gemini as JSON and drawn by
`templates/cheatsheet.html`. Any animation name Gemini invents that the
template does not know becomes a plain badge, so a bad answer never breaks a render.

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
   **YouTube Data API v3**.
2. Google Auth Platform → **Branding**: app name "Tech Yatra uploader", your email.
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
   12 hours later.
3. Switch on the schedule: in `.github/workflows/daily-short.yml` and
   `.github/workflows/sweep.yml`, remove the `#` in front of `schedule:` and
   `- cron:`, and commit.

## Checking a change to the look or voice

Every push to a `claude/**` branch that touches the engine or templates runs
**Preview render**: it renders a built-in Hinglish sample with the real Hindi
voice, needs no secrets, posts nothing, and saves the MP4 plus still frames
as the `preview` artifact. It also renders sample grid and spotlight cheat sheets.
Locally: `python scripts/smoke_test.py [--real-voice] [--cheatsheets]`.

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
  content_safety_check.py  Policy + technical accuracy check
  youtube_uploader.py      Upload, scheduled publish, privacy changes, stats
  social.py                LinkedIn link post, Facebook video, Instagram Reel
  github_api.py            Review issues, fetching the MP4 from an earlier run
templates/                 scene.html, thumbnail.html (Devanagari-ready)
config/
  settings.example.json    Live settings for the workflows
  niches.json              hinglish_dev (default) and dev (English)
data/state.json            Every Short: ids, schedule, check result, captions, stats, cross-posts
main.py                    create | sweep | approve --issue N | reject --issue N
scripts/                   OAuth/token setup for YouTube, LinkedIn, Meta; smoke test
.github/workflows/
  daily-short.yml          Make and upload (schedule off until you switch it on)
  sweep.yml                Stats + cross-posting (schedule off until you switch it on)
  review.yml               /approve and /reject comments
  preview-render.yml       Sample render on claude/** pushes
```

## Adding a new scene type

Add a case to `renderContentForType()` in `templates/scene.html`, then add it
to `SCENE_TYPES` in `engine/script_writer.py` so Gemini knows it exists.
