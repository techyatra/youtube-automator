# Long videos: how ConceptReel should make 8 to 12 minute tutorials

Written 26 December 2026. A plan only; no code has changed.

## The answer in short

**Use your screen recording (option 2).** You record the real code and talk. The
pipeline does the boring work: trims silences, adds a short opening, chapter
cards, captions, thumbnail and description, and puts the video in the upload
queue.

Start with **one video a week**, and move to two once a video takes you under
2 hours. `data/goal.json` asks for two a week, **10 to 20 minutes**; this plan
was asked for 8 to 12. Aim for about 10.

## Where you are now

From `data/channel.json` and `data/insights.json` (your own YouTube numbers):

| Fact | Number |
|---|---|
| Long videos, average share watched (last 365 days) | 17.6% |
| Long videos, average time watched (last 365 days) | about 3 min 50 s |
| Your two Big O videos (14 and 19 min) | about 9% |
| "Over and Partition By" (11 min, one clear question) | 34% |
| JWT and Role-Based Authorization (72 min) | 8% |
| Where views come from (last 28 days) | 62% YouTube search |

So people do arrive, mostly by searching. A low percentage is partly because
many videos are very long: the same 4 minutes is 8% of a 50 minute video but
40% of a 10 minute one. Shorter, single-question videos help by themselves, but
the opening still has to be fixed.

## The two options

All numbers marked "est." are estimates, not measurements.

| | 1. Fully generated from layouts | 2. Your screen recording + generated parts |
|---|---|---|
| Build work | Large: about 5 to 7 pull requests (est.) | Medium: about 2 to 3 pull requests (est.) |
| Your time per video | 1.5 to 3 h checking script, code and video (est.) | 2 to 3 h preparing, recording, checking (est.) |
| ElevenLabs characters per video | 8,000 to 12,000 (est.) | 0 if you speak live; under 500 if the clone reads an opening line (est.) |
| Render time per 10 to 12 min video | about 50 to 60 min with 4 browsers; 2.5 h or more with one (est.) | about 15 to 35 min (est.) |
| Quality risk | High | Low to medium |

### Option 1: fully generated

What would have to be built:

- **New 16:9 layouts.** Every current layout is drawn for 1080x1920, so they
  cannot just be turned sideways. A long video needs at least a code editor, a
  diagram, a comparison, a terminal, a chapter card and a recap.
- **A long script writer** that plans chapters first, then writes each one.
- **A code checker** that really compiles and runs every snippet. One wrong line
  in a 10 minute tutorial ruins it. Today's safety check already flags code
  errors in Shorts.
- **Resume and retry**, so one failed chapter does not restart the whole video.

**Characters.** ElevenLabs rates 10,000 characters as about 10 minutes of speech
on Multilingual v2. Eight videos a month is about 65,000 to 100,000 characters,
plus Shorts (about 400 characters for a short one, so 12,000 or more a month).
The Creator plan gives 121,000 credits a month at 1 credit per character, so a
few remakes would use it all. Starter (30,000) is far too small. Today, when the
clone fails, the whole video uses the free voice; for long videos it should
wait instead.

**Render time.** The unmerged `claude/faster-video-runs` branch logged 0.14 to
0.18 seconds per vertical frame with 4 browsers. A 16:9 frame has the same
number of pixels, so 18,000 to 21,600 frames (10 to 12 min at 30 fps) is roughly
45 to 65 minutes, plus setup, voice and joining. New layouts may be slower.

**Quality risk: high.** Ten minutes of animated boxes with a synthetic voice is
harder to watch than real code. YouTube's monetisation rules also refuse
"inauthentic" content, including content that "looks like it's made with a
template" and AI content from generic templates that looks mass-produced. They
allow the same intro and outro when the bulk of each video is different. They do
not ban AI voices by name (on the page checked).

### Option 2: your recording plus generated parts

You do:

1. Read a one-page outline the pipeline writes for the topic (question, demo
   steps, chapters).
2. Record with OBS Studio (free): 1920x1080, 30 fps, large editor font, your
   own mic. Speak in Hinglish as you normally would. No need to be perfect;
   pause and repeat a sentence if you slip.
3. Upload the file to a **draft** release, then press Make on the board.
4. Check the result and approve.

The pipeline does:

- cuts long silences (ffmpeg), then makes a transcript with times;
- adds a short opening, chapter cards and zooms or highlights;
- makes captions (`.srt`), thumbnail (the current template is already 1280x720),
  title, description with chapter times, and tags;
- puts the video in the queue as private.

**Characters:** almost none, because it is your real voice. All your ElevenLabs
credits stay for Shorts.

**Render time (est.):** transcript 5 to 20 min, encoding the video 5 to 10 min,
drawing about 40 s of cards about 5 min. Test this on your first recording.

**Quality risk: low to medium.** The weak points are the transcript (free
speech-to-text on Hindi mixed with English can get tech words wrong; not tested
here) and your recording sound. Keep a word list (LINQ, JWT, async) to fix
common mistakes, and use a decent mic.

**Privacy.** The repo is public. Keep the raw recording and finished video in
draft releases, not in Actions artifacts, which other signed-in people can
download. Do not print the transcript in logs. Never show keys, passwords or
`appsettings` secrets on screen.

## Limits to know

| Limit | Value | Matters how |
|---|---|---|
| GitHub Actions job | 6 hours at most | Both options fit |
| Runner for public repos (`ubuntu-latest`) | 4 CPU, 16 GB RAM, 14 GB disk; free minutes | Delete frames as you go in option 1 |
| Jobs at once (Free plan) | 20 | Option 1 could draw chapters side by side |
| Release asset | under 2 GiB per file | Record at a sensible bitrate (about 6 Mbps is under 1 GiB for 15 min) |
| YouTube length | 15 min unless the account is phone-verified | Verify anyway: the goal allows 20 min |
| Chapters | first at `00:00`, at least 3, each at least 10 s | The pipeline should check this |
| Uploading captions by API | needs the `youtube.force-ssl` scope | Our token does not ask for it. Upload the `.srt` by hand, or make a new token later |

`daily-short.yml` stops after 45 minutes and `make-videos.yml` after 330, so
long videos need their own workflow.

## How to stop people leaving

YouTube Studio's "Intro" number is the share still watching after 30 seconds.
That is the first thing to fix.

1. **Show the result in the first 10 seconds.** "Here is the API refusing a
   user without the Admin role. In 10 minutes you will build this."
2. **No welcome, channel intro or subscribe request at the start.** The
   generated opening is the result plus the question, not a logo animation.
3. **One video, one searched question.** Split big topics into a playlist:
   "JWT login" and "role-based access" are two videos.
4. **Code on screen within 30 seconds.** Explain theory when the code needs it.
5. **Cut dead time:** silences, installs, typing long boilerplate, waiting for
   builds. Paste and explain instead.
6. **Change something on screen every 20 to 30 seconds:** zoom, highlight,
   output, small diagram.
7. **Chapters that read like questions,** so searchers jump to their part
   instead of leaving.
8. **Keep a reason to stay:** "at the end, the mistake that breaks this in
   production."
9. **End in 10 seconds** with an end screen to the next video in the playlist.
10. **Check the retention graph after 7 days** and fix the biggest drop in the
    next video.

Targets to try (my suggestion, not a YouTube rule): at least 60% still watching
at 30 seconds, and at least 35% average share watched on a 10 minute video.

First topics, from what people already search on your channel: LINQ, events in
C#, SOLID interview questions, async/await, JWT on .NET 10.

## First three steps

1. **Make one pilot by hand, with no new code.** Record a 10 minute LINQ video
   using the rules above, type the chapters into the description, upload. Note
   how long it took you and the 30 second and average numbers after 7 days.
   Keep the raw recording: it is the test file for step 2.
2. **Build `python main.py polish recording.mp4`** and its own workflow:
   silence cut, transcript, chapters, `.srt`, thumbnail, description and the
   short opening. First test transcript quality on your pilot (a free
   faster-whisper model on the runner against Gemini) and measure the real run
   time.
3. **Connect it to the queue and the board:** pick up the draft release, upload
   as private with thumbnail and playlist, and add the 30 second and average
   numbers of each long video to the weekly report.

Link each related Short to its long video by hand in YouTube Studio.

**Revisit option 1** after about 8 videos, only for theory topics (for example
SOLID interview questions), and only if retention is healthy. The chapter cards
and diagrams from option 2 are a good start for it.

## Not checked

- Your ElevenLabs plan. The API key cannot read credits (the run logs show it
  lacks the `user_read` permission).
- Speech-to-text accuracy and speed on your Hinglish.
- Real render time for either option; no 16:9 video has been rendered.

## Sources

- [GitHub runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), [Actions limits](https://docs.github.com/en/actions/reference/limits), [releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)
- [ElevenLabs pricing](https://elevenlabs.io/pricing), [models](https://elevenlabs.io/docs/overview/models)
- [YouTube: longer videos](https://support.google.com/youtube/answer/71673), [monetisation policies](https://support.google.com/youtube/answer/1311392), [audience retention](https://support.google.com/youtube/answer/9314415), [chapters](https://support.google.com/youtube/answer/9884579), [captions API](https://developers.google.com/youtube/v3/docs/captions/insert)
