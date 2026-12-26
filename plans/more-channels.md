# Plan: running more YouTube channels with ConceptReel

Plan only. No code has changed. Limits were checked on **26 December 2026** and
they change often. **(estimate)** marks a number that is my own reckoning, not a
published or measured one.

## Short answer

- It can be done: **one folder per channel**, one shared engine.
- The code is the easy part for another **Hinglish tech** channel. A non-tech
  channel is much more work, because the writing prompts and many layouts
  assume developers.
- Free quotas are shared by all channels. The first to run short are
  **ElevenLabs voice credits**, then **Gemini**.
- The biggest risk is not a quota. It is YouTube's rule against mass-produced,
  templated videos, which can affect **all your channels**, Tech Yatra included.

## 1. One folder per channel

```
channels/
  tech-yatra/
    channel.json     settings: name, language, voice, schedule, layout mix, colours
    niche.json       audience, tone, topics, hashtags, call to action
    data/            state, feedback, ideas, schedule switch, goal, reports
    assets/          optional: logo, music
  <new-channel>/
    ...same
```

### Per channel

| Thing | Where it is today |
|---|---|
| Audience, tone, topics, hashtags, call to action | `config/niches.json` |
| Name, language, layout mix, subjects, publish hour, cross-posting | `config/settings.example.json` |
| Voice (free voice and clone voice) | settings, secret `ELEVENLABS_VOICE_ID` |
| Colours | `config/layout_rules.json` |
| History, queue switch, feedback, ideas, reports | `data/` |
| YouTube login, and LinkedIn / Facebook / Instagram if used | repository secrets |

### Shared

The engine, `main.py`, the layouts in `templates/`, the workflows, the Google
Cloud project, the Gemini, Groq and ElevenLabs keys, and the AI usage counts
(`data/usage/`, because the quota is shared too).

### Logins

- Make one **GitHub Environment** per channel (repo Settings, Environments).
  Each holds `YOUTUBE_REFRESH_TOKEN`, `ELEVENLABS_VOICE_ID` and any social
  tokens, under the same names as today. A run for a channel reads only that set.
- **Move** the YouTube and social secrets out of the repository level into Tech
  Yatra's environment. A repository secret is visible to every channel, so a new
  channel with no LinkedIn token would post to Tech Yatra's LinkedIn.
- One Google Cloud project and one OAuth client serve all channels. Run
  `scripts/youtube_oauth_setup.py` once per channel and pick that channel at
  sign-in.
- Do not make extra Google projects to get more YouTube quota. YouTube's
  [developer policies](https://developers.google.com/youtube/terms/developer-policies)
  say one API client gets exactly one project.

## 2. What must change in the code

| Change | Why |
|---|---|
| Take a `--channel` option; read config and data from its folder | Everything is read from one `config/` and `data/` today |
| Tag each queued video with its channel; upload only matching ones | All draft releases are in one queue. Without this, a video can go to the **wrong channel** |
| Before upload, check the login's channel ID matches the one in `channel.json` | A second guard against the same mistake |
| Give each channel its own concurrency group (now all `shorts-state`) | GitHub normally keeps only one waiting run per group, so a third channel's run could be cancelled |
| Daily Short, sweep, weekly report and ideas run once per channel | They run once today |
| Remove the hard-coded "Tech Yatra" from `scene.html`, `thumbnail.html`, `banner.js`, social and ideas prompts | Another channel would show the wrong name |
| Move tech wording out of the prompts into `niche.json` | Writer, safety check, captions, report and ideas all assume developers |
| Make "made for kids" a channel setting | It is fixed to "no" in `youtube_uploader.py` |
| Channel picker on the board (`docs/index.html`) | The board reads one `data/` |

Suggested order, each step its own pull request:

1. Move Tech Yatra into `channels/tech-yatra/`. Nothing should look different.
2. Add the queue tag, the channel check, per-channel environments and groups.
3. Move names and tech wording out of code and templates.
4. Add the channel picker to the board.
5. Add channel two with the daily switch **off**, make a few videos, watch them,
   then switch on.

## 3. Free quotas that collide

| Service | Free limit | Shared by | What it means here |
|---|---|---|---|
| **ElevenLabs** (clone voice) | [Free: 10k credits a month; Starter $6: 30k; Creator $22: 121k](https://elevenlabs.io/pricing). About 1 credit per character | the whole account | The tightest one. See below |
| **Gemini** | 20 requests a day on `gemini-3.8-flash` (measured: this repo's `data/usage/` records it) | the Google project, not the key ([docs](https://ai.google.dev/gemini-api/docs/rate-limits)). Resets at midnight Pacific | Tight. Extra keys in the same project add nothing |
| **Groq** (backup) | [10 a minute, 100 a day, 200k tokens a day per model](https://console.groq.com/docs/rate-limits). The page calls these Developer plan base limits, so check your console | the whole organisation | A cushion, not a second engine |
| **YouTube upload** | [100 uploads a day](https://developers.google.com/youtube/v3/determine_quota_cost) | the Cloud project | No problem at one a day per channel |
| **YouTube search** (Ideas tab) | 100 searches a day | the Cloud project | One ideas run uses about 14, so about 7 channels a day |
| **YouTube everything else** | 10,000 units a day; a thumbnail costs 50 | the Cloud project | No problem |
| **GitHub Actions** | [Free minutes on public repos](https://docs.github.com/en/billing/concepts/product-billing/github-actions); [20 jobs at once](https://docs.github.com/en/actions/reference/limits) | your account | No minute problem while the repo stays public |
| **GitHub releases** (the queue) | [1000 files per release, each under 2 GiB, no total size limit](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases) | the repo | No problem |

### ElevenLabs sums (estimate)

One Short is roughly 300 to 600 characters.

| Plan | Shorts a month | Daily channels it covers |
|---|---|---|
| Free | 15 to 30 | under 1 |
| Starter | 50 to 100 | 1 to 3 |
| Creator | 200 to 400 | 6 to 13 |

Remakes spend credits again. Long videos are far bigger: a 10 to 20 minute one
is about 10,000 to 20,000 characters, so Tech Yatra's plan of two a week could
use 80,000 to 160,000 a month by itself.

- The free plan has no commercial licence and no voice cloning. A monetised
  channel needs a paid plan.
- When credits run out, the code already falls back to the free Edge voice. A
  new channel can simply use the free voice from the start.

### Gemini sums (estimate)

One video takes about 3 to 5 successful requests, more with busy-server retries,
remakes and the board's ideas and reviews. So `gemini-3.8-flash` alone covers
about **4 to 6 videos a day across all channels**. After that the code moves to
other Gemini models and then Groq. Those add room, but I could not confirm their
free limits. Check [your own limits](https://aistudio.google.com/rate-limit).

**Plan for 2 or 3 daily channels on free tiers (estimate).** Beyond that, expect
to pay, or post less often.

### Timing

Scheduled runs start late here: the 6:10 AM IST run has been starting around
noon. Stagger channels, set publish hours in the evening, and keep a few days of
videos in each queue.

## 4. Risks outside quotas

- **Monetisation.** YouTube does not pay for
  [mass-produced, repetitive or templated content](https://support.google.com/youtube/answer/1311392),
  including AI videos made from generic templates. The same page says new or
  other channels must not be used to get around restrictions, and that action
  can reach all your channels. Several channels sharing the same layouts look
  like exactly this. Give each one a real audience, its own topics and your own
  review before posting.
- **GitHub terms.** Actions may not be used for activity
  [unrelated to the software project](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features)
  in the repository. Making videos for many channels, or for other people,
  stretches this. My reading, not legal advice.
- **The repo is public.** Every channel's topics, numbers and reports in
  `data/` would be readable by anyone. For someone else's channel, get their
  agreement first. A private repo avoids this but has limited free minutes.
- **One failure hits all.** A refused Gemini key or a suspended Cloud project
  stops every channel.

## 5. Questions to ask yourself before a new channel

1. Who is it for, and how is that different from Tech Yatra's viewers?
2. Can you list 30 topics today without stretching?
3. What does a viewer get that is **yours**, not just a filled template?
4. Is it tech? If not, are you ready for the prompt and layout work first?
5. Which language? Does the free voice speak it, and do the fonts show it?
6. Your voice, the free voice, or another person's (with written permission)?
7. Can you watch every video before it goes public?
8. How many a week can you keep up for three months?
9. Do the free quotas still add up with this channel included?
10. Would you pay for voice or AI if it needed it? How much a month?
11. Does the topic give health, money, legal or political advice, or aim at
    children? Then the rules are stricter.
12. Whose channel is it, and are they happy for its data to be in a public repo?
13. When will you stop? For example: under N views per video after 60 videos.

## 6. New channel template

Copy this, fill in every `____`, and keep it with the channel's folder.

```
CHANNEL
  Folder id (small letters and dashes):  ____
  Channel name / @handle:                ____ / @____
  YouTube channel ID (starts with UC):   ____
  Owner and Google account:              ____
  Made for kids:                         yes / no

AUDIENCE
  Who watches (age, job, place):         ____
  What they want from a video:           ____
  Tone (one line):                       ____
  Language spoken / on screen:           ____ / ____

TOPICS
  Subjects and weights (e.g. A 2, B 1):  ____
  30 starting topics:                    ____
  Never make videos about:               ____

LOOK AND FORMAT
  Layout mix (name and weight):          ____
    Fit most subjects: story, spotlight, grid, whiteboard, quiz, mythfact,
    timeline, stats, mindmap, countdown, versus, flowchart
    Mostly tech only: editor, terminal, bugfix, pods, memory, packet,
    devtools, datatable, datastruct, cloudcity, archmap, layers, breakfix
  Colour looks (dark, light, indigo, orange): ____
  Video length:                          ____ seconds

VOICE
  Voice type:                            free Edge voice / ElevenLabs clone
  Voice name or ID:                      ____
  Speed:                                 ____
  Words it says wrong (term -> spelling): ____

WORDS
  Call to action:                        ____
  Hashtags (3 to 8):                     ____
  YouTube category ID:                   ____

SCHEDULE
  Videos per week:                       ____
  Publish hour (IST):                    ____
  Review window (hours):                 ____
  Daily upload switch at start:          off

LOGINS (values go in the GitHub Environment, never in this file)
  Environment name = folder id           [ ] made
  YOUTUBE_CLIENT_ID / SECRET             [ ] added
  YOUTUBE_REFRESH_TOKEN for this channel [ ] added
  ELEVENLABS_VOICE_ID (if used)          [ ] added
  LinkedIn / Facebook / Instagram        [ ] added / not used

CHECK BEFORE SWITCHING ON
  [ ] 5 test videos watched: right name, voice, colours, hashtags, call to action
  [ ] One private upload landed on the RIGHT channel
  [ ] Quota sums (section 3) still work
  Stop or rethink if:                    ____
```

## Not confirmed

- Free limits for the Gemini fallback models.
- Whether your Groq account gets the limits shown above.
- How many channels one Google account may own.
- Which ElevenLabs plan you are on.
