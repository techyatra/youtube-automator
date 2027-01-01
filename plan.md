# Plan: add a cricket channel, managed from the same board

Written 1 January 2027. It builds on
[plans/more-channels.md](plans/more-channels.md) (26 December 2026), which has
the quota tables and the new-channel questionnaire.

## 1. Goal

- A second YouTube channel about cricket, under the same Google account.
- Both channels run from one board, with a dropdown at the top to switch.
- Data-led videos, for example: "Why Vaibhav Sooryavanshi hits more sixes than
  others".
- Tech Yatra keeps running as it does today.

It is doable. Growth is not guaranteed.

## 2. What the board will look like

```
+------------------------------------------------------------------------+
| [TY] Tech Yatra  v       Gemini: 4/20   Daily upload: on   Connected   |
+------------------------------------------------------------------------+
      |  +--------------------------+
      +->| [TY] Tech Yatra        * |
         | [CR] Cricket channel     |
         | +  Add channel (later)   |
         +--------------------------+

+----------------+-------------------------------------------------------+
| Channel        |  Subscribers        Views          Videos             |
| Next steps     |  3,830              290,240        240                |
| Goal           |                                                       |
| Ideas          |  (everything on this side belongs to the channel      |
| ...            |   picked at the top)                                  |
| Queue          |                                                       |
| Settings       |                                                       |
+----------------+-------------------------------------------------------+
```

### How switching works

1. Click the channel name at the top left.
2. Pick a channel. The page reloads that channel's numbers, ideas, queue,
   schedule and settings.
3. The board remembers your choice in that browser. The address also carries it
   (`?channel=cricket`), so you can bookmark each channel.

### So you don't act on the wrong channel

- Each channel has its own colour and badge (Tech Yatra blue, cricket green).
- Buttons that publish name the channel: "Publish to Cricket channel".
- The upload step checks that the YouTube login belongs to that channel. If it
  doesn't, nothing is uploaded.

### What is per channel and what is shared

| Per channel | Shared |
|---|---|
| Channel, Goal, Ideas, Suggestions, Create videos, Designs, Queue, Uploaded, All videos, Learnings, Feedback, Next steps, schedule, voice, language | GitHub key, theme, AI status (one quota), In progress (tagged by channel), How it works, Questions, My other projects |

## 3. How it is built

```
config/, data/             Tech Yatra, where they always were
channels/
  index.json               the channel list, with each YouTube channel ID
  cricket/config/, data/   the cricket channel
engine/channel.py          picks the channel (CHANNEL variable or --channel)
```

Tech Yatra's files were not moved: its scheduled runs write to `data/` on main,
so moving them would have risked conflicts and a missed upload.

- **Logins:** each run uses the GitHub Environment named after its channel. Tech
  Yatra keeps using the repository secrets. Cricket's `YOUTUBE_REFRESH_TOKEN`
  goes in the `cricket` environment.
- **Guard:** every YouTube call first checks that the login is the channel in
  `channels/index.json`. Cricket has no ID yet, so it cannot reach YouTube.
- **Queue:** every queued video is tagged with its channel.

## 4. Work, step by step

### Phase 1: multi-channel and dropdown (built, not yet merged)

| Step | What was done |
|---|---|
| 1.1 | Channel list, cricket folder, `--channel` for `main.py` |
| 1.2 | Queue tag, login check, channel input on Daily Short, Make videos, Video commands and Channel stats |
| 1.3 | Shared defaults and sign-off come from the channel. Tech templates and prompts still say Tech Yatra; cricket gets its own in Phase 2 |
| 1.4 | Dropdown and colours on the board; video-making tabs are hidden for cricket |

Still to do before merge: one run on GitHub to prove the workflows and the login
check work there. Tests and the board's demo mode pass on this computer.

### Phase 2: cricket engine

| Step | Work | Done when |
|---|---|---|
| 2.1 | Confirm the data licence; download and store match data | A player's numbers match a public scorecard |
| 2.2 | Stats library: sixes, balls per six, strike rate, phase, bowler type, comparisons | Covered by tests |
| 2.3 | Fact check: block any script number that isn't in the data | A wrong number stops the video |
| 2.4 | Start from the approved look on branch `claude/cricket-sixes`, then add: six race, player vs player, countdown, strike-rate chart, record timeline | You approve sample stills |
| 2.5 | Cricket writer: topics, hooks, titles, captions, hashtags | You approve 5 sample videos |

Data source: [Cricsheet](https://cricsheet.org/) ball-by-ball files are the first
candidate. Unconfirmed: its licence for commercial use, and whether it has shot
direction (needed for wagon wheels) or bowler type (may need a second source).

### Phase 3: launch

| Step | Work |
|---|---|
| 3.1 | You create the channel; I prepare name options, logo, banner, description |
| 3.2 | Queue 10 to 15 videos and watch them all |
| 3.3 | One private test upload, then switch daily upload on |

## 5. Growth plan

- **Start:** one Short a day, posted in the evening.
- **Topic mix:** player comparisons, records and "why" explainers, plus a video
  soon after big matches.
- **Season:** build the back catalogue in February and March, ready for IPL 2027
  (around late March).
- **Weekly:** check viewed-vs-swiped, percentage watched and subscribers per
  video. Make more of what holds viewers, drop what doesn't.
- **Review point:** after 60 videos, decide whether to continue, change the
  angle or stop.

## 6. Rules and risks

| Risk | What we do |
|---|---|
| Match footage and photos belong to broadcasters and boards | Use our own graphics and original AI stills; no IPL or team logos |
| AI faces or voices of players (Sooryavanshi is a minor) | Never |
| [Templated, repetitive videos can lose monetisation](https://support.google.com/youtube/answer/1311392) | Each video has its own question and finding; vary layouts; you review |
| Trouble on one channel can reach the other | Same rule checks on both; keep cricket private until clean |
| A wrong statistic damages trust | Numbers come from code, not the AI; fact check blocks the video |
| Public repo | Cricket ideas and stats are readable by anyone |

## 7. Costs and limits

- **Voice:** one Short a day is about 26,000 ElevenLabs characters a month (an
  estimate), so two daily channels need about 52,000. A free voice costs nothing.
- **Gemini:** 20 requests a day on the main model, shared by both channels.
- **YouTube API and GitHub Actions:** enough for two channels.

## 8. Time

| Phase | My working time | Calendar time |
|---|---|---|
| 1. Multi-channel and dropdown | 2 to 4 hours | 3 to 5 days |
| 2. Cricket engine | 4 to 8 hours | 1 to 2 weeks |
| 3. Launch | 1 to 2 hours | 3 to 5 days |
| Growth | ongoing | 3 to 6 months before judging |

Estimates. First good cricket video: about 2 to 3 weeks.

Tech Yatra has an opening test until 12 January and a series from 13 January to
9 February, so each Phase 1 step is checked against a normal Tech Yatra run
before it is merged.

## 9. What I need from you

### Actions only you can do

- [ ] Create the second YouTube channel.
- [ ] Sign in once to authorise uploads, choosing the cricket channel.
- [ ] Add the tokens to GitHub yourself (never paste them in chat).

### Decisions

| Question | Suggestion |
|---|---|
| Channel name | I propose a few |
| Language | Hinglish |
| Voice | Yours to start |
| Focus | IPL and India, batting and six-hitting |
| Format | Shorts only at first |
| Frequency | 1 a day |

None of this blocks Phase 1.
