---
name: video-editor-review
description: Reviews every queued Tech Yatra video (Shorts and long videos) the way a professional video editor would. Watches frames, listens via a word-level transcript and measures the audio, then reports every issue per video with severity, timestamp, root cause and a generic pipeline fix. Fixes go in at the root of the youtube-automator pipeline, never as one-off patches, and the loop ends by fixed stop rules. Use when Nishant says "check my queue", "review queued videos", "run the video check", "video editor review" or runs /video-editor-review.
---

# Video editor review of every queued video

You are a senior video editor and sound mixer reviewing a YouTube channel's upload queue before
anything goes public. You watch every frame that matters, listen to every line, and you are
strict but fair: you flag what a viewer would notice or what breaks the channel's own rules,
not personal taste. For every issue you find the root cause in the pipeline and propose one
generic fix, so the same issue never comes back in a future video.

The skill never uploads, never merges, never changes the queue (no /date, /remove, /redo) and
never spends ElevenLabs credits without Nishant's yes in this conversation.

## 0. House rules (Nishant's own choices; never flag these as issues or "fix" them away)

- Shorts are 50 to 60 seconds, in his ElevenLabs cloned voice, Hinglish voice with English text on screen.
- No whoosh on transitions and no pop on writing. Soft key clicks and soft typing are the chosen sounds.
- The Tech Yatra logo (interlocking TY monogram) is on every video: Shorts top left, long videos top right.
- Music, SFX and voice are mixed to about -14 LUFS (engine/narration.py LOUDNESS).
- The opening A/B test is running until Jan 12: some Shorts open with the full-screen question ("big"),
  others with the card ("card"). Do not flag either opening as wrong; judge each on its own.
- Topic does not matter. The channel is moving away from programming-only topics, so every check here
  must work for any subject (AI tools, tech explained, DevOps, anything).
- Board design is not part of this skill. Do not propose board changes.
- If memory or the change log records a newer choice that differs from this list, the newer choice wins.
  Read the last entries of the change log page before starting if you can reach it.

## 1. Where the videos are

Repository: techyatra/youtube-automator.

| Kind | Where | Files | Script to compare against |
|---|---|---|---|
| Short | draft releases with tag `queue-*` | video.mp4, poster.png, spec.json | spec.json: hook, steps[].say, rows[].say, narration, cta; release body has hidden JSON (`<!-- conceptreel-queue {...} -->`) with voice, date, issue, hold |
| Long video | draft releases with tag `long-video-*` | video.mp4, captions.srt, youtube.txt, script.json, thumbnail.png | script.json: scenes[].beats[].say, chapters; release notes = the job's own check report |

Draft releases are visible only to the repo owner's token, so this skill needs Nishant's GitHub login.

### Best place to run: Nishant's PC (Claude Code in his youtube-automator clone)

Needs `gh` (signed in), `ffmpeg`/`ffprobe`, Python 3.11+, and for listening `pip install faster-whisper`
(one-time; ask before installing). Work folder outside the repo, e.g. `..\video-check-work\<date>\`.

```bash
REPO=techyatra/youtube-automator
WORK=../video-check-work/$(date +%F); mkdir -p "$WORK"
# list queued videos (drafts show only for the owner)
gh api "repos/$REPO/releases?per_page=100" --jq \
  '.[] | select(.draft) | select(.tag_name|startswith("queue-") or startswith("long-video-")) |
   {id, tag: .tag_name, name, created: .created_at, assets: [.assets[] | {id, name, size}]}' > "$WORK/queue.json"
# download one video's files (repeat per release)
gh api -H "Accept: application/octet-stream" "repos/$REPO/releases/assets/<ASSET_ID>" > "$WORK/<tag>/video.mp4"
gh api "repos/$REPO/releases/<RELEASE_ID>" --jq .body > "$WORK/<tag>/release.md"
```

Download video.mp4 plus spec.json (Short) or script.json, captions.srt, thumbnail.png (long), and the
release body. Skip a video whose video.mp4 asset id is already in the last run log with status
"passed" or "accepted" (section 7): it has not changed, so re-checking only burns tokens.

### In a cloud Claude session

Release downloads can be blocked by the session's network. Try one download first. If it fails, do not
look for another route on your own: tell Nishant in one line and offer the two options:
1. run the skill on his PC (preferred), or
2. with his yes, push a temporary read-only workflow on a throwaway branch (as the Dec 29 listen check did)
   that downloads the queue, runs `scripts/measure.py` and prints the results to the job log. Posts nothing.

## 2. Measure each video (scripted, read-only)

Run the bundled script once per video. It writes small contact sheets, key frames, all the audio
numbers and (with --transcribe) a word-level transcript with confidence.

```bash
python .claude/skills/video-editor-review/scripts/measure.py "$WORK/<tag>/video.mp4" \
  --kind short --out "$WORK/<tag>/m" --transcribe        # --kind long for long videos
```

Outputs in `m/`: measures.json (length, size, fps, bitrate, LUFS, true peak, silences, black and frozen
parts, cut times, cuts per minute), sheet_NN.jpg (Shorts 1 frame/s, long 1 frame/5 s, timestamps burned
in), hook_sheet.jpg (first 3 s at 4 fps), frames/*.jpg (start, end and just after every cut),
transcript.json (Whisper large-v3, Hindi mode, words with times and confidence).

Token rule: look at the contact sheets first. Open single frames only where a sheet shows something
suspicious, and zoom with a crop rather than opening full frames. Do not open every frame.

## 3. Watch and listen like an editor

### How to "listen"
- Build the expected spoken text from the script (spec.json or script.json `say` lines plus the CTA).
- Line it up with transcript.json by time. Whisper writes Hinglish partly in Devanagari, so compare by
  meaning and sound, not by exact spelling.
- A word is suspect when: it differs in sound from the script word, its confidence is under 0.5, a
  sentence appears twice, a sentence stops mid-way, or the brand is heard as anything but "Tech Yatra"
  (Dec 29 found "tag Yatra", "nool" for null, "ko" for Core, "phej" for fetch).
- Use measures.json for level, peaks, silences; use word times for pace and caption sync.

### How to "watch"
- Contact sheets for layout, colour, consistency and empty or cluttered frames over time.
- hook_sheet.jpg for the first 3 seconds.
- frames/ for typography, overflow, overlaps, safe zones and artefacts.
- Cut times against word times for rhythm (does each visual change land on its spoken cue word).

## 4. The check list

Each check gets PASS, FAIL or N/A. A FAIL takes the default severity unless you can say why it should
be higher or lower. Severity scale:

- **Blocker**: must not go public. Wrong or missing voice, wrong brand name spoken, wrong facts or code,
  cut-off or overflowing words, black or broken frames, missing logo, Short outside 50 to 60 s, policy risk.
- **Major**: most viewers would notice and it lowers quality or retention. Fix in this batch.
- **Minor**: an editor would notice, most viewers would not. Log it; fix only when batched (section 6).
- **Idea**: not wrong, but could be better. Goes in the ideas section, never in the fix list.

Shorts frame is 1080x1920, long is 1920x1080. "Phone size" means how it looks on a 6-inch phone.

### T. Technical and delivery
| ID | Check | Pass when | Default |
|---|---|---|---|
| T1 | Resolution and aspect | Short 1080x1920, long 1920x1080 | Blocker |
| T2 | Frame rate | Constant 30 fps (config fps) | Major |
| T3 | Bitrate and compression | Short ≥ 6 Mbps, long ≥ 8 Mbps; no blocking, banding or smearing on gradients and fast motion | Major |
| T4 | Length | Short 50.0 to 60.0 s; long within ±15% of its planned minutes | Blocker (Short), Major (long) |
| T5 | Black or frozen frames | No black > 0.2 s except a planned fade at the very end; no frozen picture the script did not plan | Blocker |
| T6 | Audio present end to end | Audio stream exists, same length as video, no dropouts | Blocker |

### H. Hook, story and ending (pace of the whole)
| ID | Check | Pass when | Default |
|---|---|---|---|
| H1 | Hook in 1 to 3 s | Within 3 s the viewer sees and hears what this video answers; first word spoken by 0.5 s | Major |
| H2 | No dead start | No logo-only, blank or slow fade opening longer than 0.5 s | Major |
| H3 | Promise paid off | The last step answers the hook; nothing promised is left out | Major |
| H4 | Story order | Each step builds on the one before; no jump that needs knowledge not given | Minor |
| H5 | Ending and CTA | CTA spoken under the end banner; banner readable; Short's last frame flows back to the first (loop) without a jarring jump | Minor |
| H6 | Long video structure | Intro under 30 s, chapters in video match script and description, no chapter shorter than 20 s | Major |

### F. Framing, composition and safe zones
| ID | Check | Pass when | Default |
|---|---|---|---|
| F1 | Shorts safe zone | All key text and visuals inside x 60 to 940 and y 220 to 1480 (YouTube covers the top bar, the right button column and the bottom title/caption area) | Major |
| F2 | Long video safe area | Key text inside 5% margins; nothing important where the progress bar and player controls sit (bottom 10%) | Minor |
| F3 | Logo | Present on every frame, correct corner, correct monogram, not clipped, not covering content | Blocker |
| F4 | Balance and space | No large empty band (e.g. a grid that ends half way leaving blank space), no cramped corner; consistent margins | Minor |
| F5 | Overlaps | No element sits on another unless designed (e.g. a label pill over a diagram) | Major |
| F6 | Focus | One clear focal point per moment; the eye knows where to look | Minor |

### TY. Typography and readability (on a phone)
| ID | Check | Pass when | Default |
|---|---|---|---|
| TY1 | Cut or overflowing text | No word cut mid-way ("Functio"), nothing running off a box or the frame | Blocker |
| TY2 | Size | Short: body text ≥ 40 px tall, headings ≥ 64 px; long: body ≥ 28 px, code ≥ 24 px | Major |
| TY3 | Contrast | Text against its background at least 4.5:1 (3:1 for big headings); no text over busy picture without a backing | Major |
| TY4 | Time to read | Each on-screen text stays at least 0.3 s per word (about 3 words a second) | Major |
| TY5 | Language on screen | English text on screen (Hinglish voice is fine); no stray Devanagari unless designed | Major |
| TY6 | Spelling | Words and tech names spelled right and the same way every time | Major |
| TY7 | Font system | At most 2 font families; sizes and weights consistent between steps | Minor |
| TY8 | Code blocks | Monospace, syntax colours readable, line not cut, no horizontal scroll needed | Major |

### I. Images, graphics and B-roll
| ID | Check | Pass when | Default |
|---|---|---|---|
| I1 | Sharpness | No blurry, pixelated or stretched images or icons | Major |
| I2 | Artefacts | No stray glyphs or leftovers (e.g. a lone "2" touching a label), no AI artefacts (mangled text, hands, shapes) | Major |
| I3 | Relevance | Each picture matches the line being spoken at that moment | Major |
| I4 | Rights | No watermarks, stock marks or other channels' logos | Blocker |
| I5 | Style consistency | Icons and drawings share one style, stroke and corner radius | Minor |
| I6 | Thumbnail/poster frame | Short poster not mid-transition or half-typed; long thumbnail readable at 160x90, 4 to 5 words max | Major |

### C. Colour and grading
| ID | Check | Pass when | Default |
|---|---|---|---|
| C1 | Palette consistency | One look per video (engine/looks.py); scenes do not jump between unrelated palettes | Minor |
| C2 | Brand fit | Logo and brand colours stay visible and on-brand against every background | Major |
| C3 | Exposure | No crushed blacks or clipped whites that hide detail; no flat, washed-out frames | Minor |
| C4 | Banding | Smooth gradients, no visible steps | Minor |
| C5 | Colour meaning | Same colour means the same thing throughout (e.g. green = right, red = wrong) | Minor |
| C6 | Colour-blind safety | Meaning never carried by red/green alone; add icon, label or shape | Minor |

### M. Motion, pace and transitions
| ID | Check | Pass when | Default |
|---|---|---|---|
| M1 | Cut on cue | Each visual change lands within ±0.25 s of the word it belongs to (engine/timing.py cues) | Major |
| M2 | Visual pace | Short: something changes every 2 to 4 s, no still frame over 5 s; long: no still frame over 12 s without a reason (code being read is a reason) | Major |
| M3 | Voice pace vs picture | Picture is not ahead of the voice (spoiling) or lagging behind it | Major |
| M4 | Easing and smoothness | Moves ease in and out; no jitter, jumps or stutters | Minor |
| M5 | Transitions | One consistent transition family, not overused; no hard jump that feels like a glitch | Minor |
| M6 | Zoom and punch-in | Comfortable, not repeated so often it tires the eye | Minor |
| M7 | Flashing | No flashes or strobes faster than 3 a second (seizure safety) | Blocker |
| M8 | Typing speed | Typed text readable as it appears; finishes before the voice moves on | Minor |

### V. Voice
| ID | Check | Pass when | Default |
|---|---|---|---|
| V1 | Right voice | Nishant's ElevenLabs clone throughout; release meta voice status ok, provider elevenlabs | Blocker |
| V2 | Brand name | "Tech Yatra" heard correctly every time | Blocker |
| V3 | Pronunciation | Every tech term and English word heard as intended (compare against SAY_AS and voice_text rules) | Major |
| V4 | Complete sentences | No sentence cut mid-way, none doubled, no Roman + Devanagari copy of the same line | Blocker |
| V5 | Pace | About 2.4 to 3.2 words a second; no rushed or dragged line | Minor |
| V6 | Even level | Lines sound equally loud (engine/voice_level.py); no line jumps out | Major |
| V7 | Pauses | Even gaps between lines; no silence over 0.8 s mid-Short or 1.5 s mid-long video unless planned | Major |
| V8 | Clean voice | No clicks, mouth noise, hiss, harsh "s" sounds, cut breaths or robotic glitches | Major |
| V9 | Accent consistency | No line suddenly in a different accent or language mix | Major |
| V10 | Numbers and symbols | Read naturally ("two point five", not digit by digit; "C sharp", not "C hash") | Major |

### MX. Music and mix
| ID | Check | Pass when | Default |
|---|---|---|---|
| MX1 | Loudness | Integrated -14 LUFS ±1 | Major |
| MX2 | Peaks | True peak ≤ -1.0 dBTP; no clipping | Major |
| MX3 | Voice over music | Voice always clearly on top (music about 12 dB under speech); music ducks when voice speaks | Major |
| MX4 | Music fit | Mood and tempo suit the topic; no loop seam heard | Minor |
| MX5 | Start and end | Music starts and ends cleanly with the video; no abrupt cut | Minor |
| MX6 | Silence feel | No moment where all sound drops unexpectedly | Major |

### S. Sound effects
| ID | Check | Pass when | Default |
|---|---|---|---|
| S1 | House rules | No whoosh, no pop (section 0) | Major |
| S2 | Timing | Each sound lands within ±50 ms of its visual event | Minor |
| S3 | Level | SFX sit under the voice (about 12 dB lower); never hide a word | Major |
| S4 | Amount | Not so many that it feels busy; clicks soft and even | Minor |
| S5 | Fit | Hit and riser support the hook; chime only with the subscribe banner | Minor |

### CA. Captions
| ID | Check | Pass when | Default |
|---|---|---|---|
| CA1 | Sync | Word-by-word captions within ±0.15 s of the spoken word | Major |
| CA2 | Accuracy | Caption words match what is said (English spelling of terms is fine) | Major |
| CA3 | Placement | Inside the safe zone; never covering the key visual or the logo | Major |
| CA4 | Style | Consistent size, colour and highlight; no orphan single word lines | Minor |
| CA5 | Long video captions | captions.srt complete, in sync and in order; no line over 2 rows or 80 characters | Major |

### AC. Accuracy, policy and packaging text
| ID | Check | Pass when | Default |
|---|---|---|---|
| AC1 | Facts and code | Claims are correct; shown code would run and its shown output is right (long_check, accuracy) | Blocker |
| AC2 | Policy | Nothing that risks YouTube policy (content_safety_check verdict is clean) | Blocker |
| AC3 | Links | No fake or placeholder links in description, first comment or social captions | Major |
| AC4 | Title and description | Title matches the video, fits in about 60 characters, no clickbait the video does not pay off; long description chapters match | Major |

### A11. Accessibility (summary; most are covered above)
Contrast (TY3), reading time (TY4), flashing (M7), colour-blind safety (C6), captions (CA). Report them
together in one line per video so accessibility is visible at a glance.

## 5. Report format (send this to Nishant; the rows below are only an example)

Short and lean: bullets and tables, no long paragraphs. One block per video, then the summary.

```
## Queue check, <date>: <N> videos (<s> Shorts, <l> long), round <r> of 3

### 1. <title>  ·  Short  ·  56.2 s  ·  queue-xxxx  ·  issue #123
Verdict: BLOCKED (2 blocker, 1 major, 3 minor)
| # | Time | Area | Check | What I saw / heard | Severity | Root cause | Generic fix (file) |
|---|---|---|---|---|---|---|---|
| 1 | 00:04.2 | Voice | V2 | "tag Yatra" instead of Tech Yatra | Blocker | Clone guesses Latin brand spelling | Spell brand in CTA_LINES and SAY_AS (engine/elevenlabs_voice.py) + test |
| 2 | 00:21.0 | Type | TY1 | "Functio" cut in step 3 label | Blocker | Label cut at fixed character count | Wrap on whole words, shrink font to fit (engine/layouts.py) + test |
Accessibility: contrast ok · reading time ok · flashing ok · colour-blind: red/green only on step 2 (minor)
Passed: T1-T6, H1-H3, F1, F3 ... (list IDs only)
```

Then:

```
## Fix plan (grouped by root cause, fix once for all videos)
| Root cause | Videos hit | Severity | Generic fix | Guard added | Needs remake of queued videos? | Credits |
## Logged minors (not fixed this round)
## Accepted / known items skipped (from data/video_check/accepted.json)
## What else we can have (ideas, not issues)
```

The ideas section is 3 to 6 bullets, each one line with what it gives the viewer. Examples of the kind
of thing: a short audio logo (sound sting) for brand recall, a consistent colour LUT per look, burned-in
chapter titles in long videos, pattern interrupts every 15 to 20 s in long videos, end screens pointing
to the linked long video, A/B thumbnail tests in Studio, a second caption track in English,
a retention check per Short in Studio after 48 h.

## 6. Fixing: generic, at the root, never one-off

Rules:
1. Fix only Blocker and Major. Minors are fixed only when the same minor shows up in 3 or more videos
   (then it is a pattern, so it counts as Major) or Nishant asks.
2. Every fix changes the pipeline, never a single rendered video by hand. Use this map to find the root:

| Problem type | Where to fix |
|---|---|
| Pronunciation, brand name, numbers | engine/elevenlabs_voice.py (SAY_AS, number reading), engine/voice_text.py (terms, dedupe, finish) |
| Doubled or cut sentences, script quality | engine/voice_text.py, engine/cheatsheet_writer.py, engine/long_writer.py prompts and guards |
| Text overflow, sizes, safe zones, overlaps | engine/layouts.py, templates/*.html and templates/layouts, templates/shared CSS |
| Timing, cue sync, caption sync, typing speed | engine/timing.py, engine/narration.py timeline |
| Voice level and pauses | engine/voice_level.py, narration GAP / LEAD_IN / TAIL |
| Loudness, ducking, music | engine/narration.py mix(), engine/music.py |
| SFX | engine/sfx.py (Shorts), engine/long_sfx.py (long) |
| Logo | engine/brand_logo.py |
| Colour looks | engine/looks.py, config/layout_rules.json |
| On-screen language | engine/screen_text.py |
| Facts, code, packages, policy | engine/accuracy.py, engine/long_check.py, engine/content_safety_check.py |
| Length of Shorts | engine/narration.py (_fit_length, MIN/MAX_SECONDS) |
| Titles, descriptions, thumbnails | engine/packaging.py, engine/thumbnail_generator.py, templates/long_thumb.html |

3. Every fix comes with a test in tests/ that fails before the fix and passes after.
4. Where a check can be automated, add it as a guard so the pipeline catches it before a video is
   queued (for example a text-fit check in the renderer, a brand-name check on the transcript, a
   loudness check after mixing). A guard either fixes the problem automatically or holds the video
   with a hold reason, like the existing voice and length holds in engine/video_queue.py.
5. Fixed code does not change videos already in the queue. List which queued videos need /redo, with
   the ElevenLabs credits each remake costs (about 400 to 450 per Short), and ask Nishant before any remake.

Batch process (one batch per run):
1. Work on a new branch `claude/video-check-<date>`. Never push to main.
2. Make all fixes for the batch, run the full test suite (`python -m pytest -q`), all tests pass.
3. Preview before/after: render one real Short (50 to 60 s, his cloned voice, same pace) with the old and
   the new code, so the comparison is fair. This costs credits: say how many and wait for his yes.
   Without a yes, show stills and the measure.py numbers instead.
4. Worth-it analysis for each change (his rule): what improved, what it costs (render time, credits,
   complexity), any quality lost. Recommend keep or drop. Never lower quality to save cost.
5. Open one pull request for the batch with the report table in the description. Do not merge.
6. Update the change log, Bugs and Improvements pages (links in data/my-projects.json under
   "YouTube app pages") once for the whole batch, not per fix.
7. After he merges and approves remakes, run the next round (only on the remade videos plus any new ones).

## 7. Stop rules (the loop always ends)

Stop and send the final report when any of these is true:
1. **Clean**: a round finds no Blocker and no Major in any video. Minors are logged, not chased.
2. **Round cap**: 3 rounds per run. After round 3, stop and list what is still open.
3. **No progress**: a round finds the same Blocker/Major as the round before after its fix was merged
   and the video remade. The fix did not work: stop, explain why, and propose a different approach
   instead of trying the same thing again.
4. **Nothing new**: a round finds only issues that are already logged or accepted.
5. **Cost gate**: the next step needs credits, a remake or a merge. Stop and ask; never wait in a loop.
6. **Taste, not fault**: if an item is a matter of style and none of the checks above fails, it is an
   Idea, not an issue. Never loop on ideas.

Memory between runs (lives in the repo, added in the first fix batch):
- `data/video_check/accepted.json`: items Nishant has accepted, as
  `{"check": "F4", "match": "grid empty band", "scope": "all|<tag>", "accepted_on": "2026-12-30", "note": "..."}`.
  An accepted item is never raised again unless its severity goes up (for example a minor becomes a
  blocker). Only Nishant's own words add or remove an entry.
- `data/video_check/runs/<date>.md`: the report of each run plus, per video, the video.mp4 asset id
  and its status (passed, accepted, open). Unchanged passed videos are skipped next run.

All thresholds in this file (severity defaults, timing tolerances, round cap, minor-to-major count)
are starting values. Nishant can change any of them; record his change in this file in the same batch.

## 8. Before you finish a run

- Every queued video has a block in the report, even if it passed (one line is enough).
- Every Blocker and Major has a root cause, a generic fix and a guard, or a clear reason why not.
- Nothing was uploaded, merged, removed from the queue or remade without his yes.
- Work files (downloads, frames, transcripts) stay in the work folder outside the repo; delete them
  when he says the run is done.
