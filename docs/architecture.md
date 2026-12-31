# Architecture

![Layers and the agent loop](media/diagrams/architecture-overview.png)

# In Short

* Paint first, then animate. Each shot is a still, then Wan takes, then the gate and the judge.
* The agent in `just auto` picks one tool at a time, and `domain/agent/policy.py` allows it or not.
* Every step goes to the trajectory store in `machine.db`, so a killed run carries on.
* Code is hexagonal, rules in `domain/`, use cases in `application/`, all I/O in `adapters/`.
* Read [The Agent](#the-agent) before changing the loop, and [Trajectory Store](#trajectory-store) before touching state.

The studio turns a history topic into an animated YouTube Short on one machine with open models only.

## Design Goal

Anyone runs it on any topic, and it runs on its own until the Short is good enough, then gets better with every run.
Every change I make follows from that.

* **A fix is a step for every project**. A defect found on one Short becomes a tool, a check or a rule the agent runs
  on every topic, never a hand fix to that Short.
* **The agent measures itself**. Bars and thresholds come from my labels in the run, so a hand measurement is only a
  first look.
* **The engine stays generic**. It holds no topic, subject or project words, and a project brings its own.
* **No asks during a run**. Budgets end a shot as open for my review, and a human still approves before anything ships.

The core idea is **paint first, then animate**. Every shot starts as a still that a human approves or the still judge
picks, and only then do we animate it. Every take goes through a quality gate before we use it.

It is an inference-time harness. The weights never change at run time, and the thinker, the prompt lint, best-of-N
takes, the gate and the judge decide what we ask for and which take we use. `just eval-gate` replays every labelled
take through the gate and the judge, so we know the verifier itself is right. Post-training comes later, from the same
labels and `datasets/preference_pairs.jsonl`.

# 1. Pipeline

![Pipeline](media/diagrams/pipeline.png)

| Stage | Model or tool | Licence | Runs in |
|---|---|---|---|
| Stills | FLUX.1 schnell via mflux (4-bit) | Apache 2.0 | `.venv` (MLX) |
| Still edits | Qwen-Image-Edit 2511 via mflux (q4, 8-step Lightning) | Apache 2.0 | `.venv` (MLX) |
| Narration | Chatterbox | MIT | `~/code/chatterbox` |
| Word timings | faster-whisper | MIT | `.venv` |
| Music | ACE-Step 1.5 | MIT | `~/code/ace-step` |
| Animation | Wan 2.2 I2V-A14B Q4 + Lightning, 576x1024, 4 steps | Apache 2.0 | `~/code/video-gen/.venv` |
| Gate | CLIP, LAION aesthetic, OpenCV, OWLv2, SAM 2.1 | MIT / Apache 2.0 | `~/code/video-gen/.venv` |
| Thinker, dossier, judges | Qwen3-VL-8B in Ollama, JSON Schema answers | Apache 2.0 | Ollama |
| Era sources | Wikipedia and Wikidata, read only | CC BY-SA, CC0 | free, no key |
| Real subject pictures | Wikimedia Commons, read only | public domain, CC0, CC BY | free, no key |
| Render | ffmpeg | LGPL/GPL, called as a program | system |
| Data lake | Delta, Lance, VersityGW | Apache 2.0 | `.venv`, Homebrew |

# 2. Code Layout

We split the studio into ports and adapters, so we can swap a model without touching the application logic. The
heavy models run as worker scripts in their own virtual environments, and the studio reads one JSON line back.

![Code layout](media/diagrams/hexagonal.png)

* `models/` holds frozen dataclasses
* `domain/` holds pure, unit tested functions
* `ports.py` holds every port as a `Protocol` or `Callable` type
* `application/` holds the use cases
* `adapters/` holds the implementations and workers, the only place that touches models, files and ffmpeg
* `tests/` mirrors `src/` with fake adapters

Inside each layer the folders follow the pipeline stages, so animation is `domain/animation`,
`application/animation` and `adapters/animation`. The stages are `research`, `script`, `audio`, `stills`,
`animation`, `render`, `llm`, `agent`, `machine`, `publish`, `lake`, `explorer` and `project`.
`application/machine/produce.py` runs them all for `just make`.

# 3. The Learning Loop

Video models drift toward what they expect. A missing body part grows back, a body swells, a crowd loses arms. No
single check catches all of it, so every shot passes several layers, and every mistake I find becomes an eval case
the earlier layers must catch next time.

![The learning loop](media/diagrams/learning-loop.png)

1. The **thinker** (`adapters/llm/thinker.py`) plans the motion, the judge checks and the still edits.
2. The **prompt lint** (`domain/animation/prompt_rules.py`) refuses known-bad phrases before any GPU time.
3. **Wan** (`adapters/animation/wan14b_worker.py`) makes best-of-N takes, all kept in `takes/manifest.jsonl`.
4. The **metric gate** (`domain/animation/clip_quality.py`) runs cheap numeric checks.
5. The **judge** (`adapters/llm/judges.py`) looks at each take for what the metrics cannot measure.
6. **My review** (`just review`) has the final say.
7. **`just eval-gate`** replays every label through the gate and the judge.

| Score | How it is measured | Catches |
|---|---|---|
| regrowth | rise in strongly red pixels vs frame 1 | a red head growing back |
| head | CLIP "a head" vs "no head" | a missing head growing back |
| drift | lowest CLIP similarity of any frame to the still | melting |
| motion | mean optical flow | chaos above 3.0, frozen below 0.05 |
| peak_motion | 99th percentile of flow | shots where nothing really moves |
| aesthetic, sharpness | LAION predictor, Laplacian variance | ranking |
| grow / shrink | subject mask area vs frame 1 (OWLv2 + SAM 2.1) | morph at 1.81x, sinking at 0.14x |
| identity_drop | DINOv2 on the subject vs `refs/subject.png` | the subject changing look |
| jitter | second difference of the mask area | reported only |

Each judge issue gets a severity. 3 means a casual viewer notices it on a phone and fails the take, 2 shows when you
pause, and 1 is pixel-peeping. We ask for severity because an earlier "when unsure, fail it" judge failed every good
take. The judge looks at the takes the metrics passed, best first, and stops at the first one it passes.

Most failures come from the request, not the seed. That is why we have both a thinker to prevent them and a judge to
catch the rest.

## The Agent

`just auto` turns the thinker into an agent, so I only review the finished Short. For each shot it looks at the still
and the results so far, picks one tool, reads what happened and repeats.

![The agent loop](media/diagrams/agent.png)

`domain/agent/policy.py` decides which tools are allowed right now.

* The still is checked first, and a failing still can only be edited.
* No GPU time before a plan.
* A passing still is edited again only after a take fails on the subject's look. A motion failure gets a new plan or
  another take, since it comes from the prompt.
* Once the picked take passes, the only choices are `finish` and `give_up`.
* Each shot gets 6 edits, 3 animate calls, 4 plans and 16 steps at most.

Each rule came from a wrong turn `just eval-agent` found, and they took it from 3 of 8 cases right to 7 of 8. The next
action is forced by a JSON Schema whose `tool` enum lists only the allowed tools, since an 8B model keeps to an enum
far better than to free tool calling. Tools set the facts the rules read (`still_ok`, `planned`, `clip_ok`), and
heavy models only start once they fit in memory ([inference.md](inference.md#memory-and-serving)).

A label can keep parts of a take (`--keep motion`, `identity`, `composition`, `action`, `look`). When the motion is
kept, the agent fixes the still and animates again with the same prompt and seed. Preference pairs carry
`rejected_keeps`, so training never learns against the kept part.

`just eval-agent` replays the cases in `knowledge/agent_cases.yaml` and logs to `logs/agent_scores.jsonl`.

```yaml
{id, project, shot, still_ok, planned, clip_ok, keep,
 history: ["1. animate() -> barely moves"], expect: [plan_motion], forbid: [...]}
```

`forbid` lists words the instruction must not contain, since the agent once copied one subject's description from a
lesson into another subject's edit. Please add a case for every wrong turn you find.

### The Subject

* `check_still` asks one yes/no question per trait in `refs/subject.yaml` and keeps only the questions the reference
  picture answers right. "Ears standing straight up" flagged 8 of 9 wrong stills that the judge and DINOv2 had passed,
  so traits decide the subject and the likeness is reported.
* Each edit starts from the run's first still with a new seed, since stacked edits drifted the colours.
* The edit is blended into the original inside the subject's box (`adapters/stills/edit_blend.py`), so the scene
  keeps its quality. `blend_edits: false` turns that off.
* A still whose sharpness moves more than 1.5x from its original is blended back and animated again.
* `avoid_in_motion` words (like `tail`) are dropped from motion plans, since a lesson alone did not stop "short tail
  wags once".
* On a shot with my `keep` list the traits decide, and a wrong trait gets an edit built in code (`subject_edit`).

### One Main Character

`subject_shots` in `refs/subject.yaml` names the shots whose animal I approved. The engine freezes them in `refs/` on
first use, so a later edit of those shots never moves the subject. Every still, those shots included, has its animal
cropped by OWLv2 and compared with the frozen shots by DINOv2. Below 0.78 to the closest one it fails. A swap then paints the animal in
from an OWLv2 crop of the frozen shot with Qwen-Image-Edit-2511 and keeps the rest of the picture, best of 3 seeds by
likeness. The swapped still becomes the scene later redraws start from, and a redraw replaces a still only when a
seed beats it. A swap comes before any look rung, since a colour match keeps the wrong animal. When the swaps are spent the shot ends open for my review. A blended edit kept only 3 to 5% of a new
animal, a redraw given the whole shot kept its own animal, and
2509 swapped at 0.33 with colour noise where 2511 reached 0.60 with a clean scene. DINOv2 also sees pose, so a held
animal that looks right scored 0.58 to 0.63 against seated subject shots. Such a shot ends open for my review, with the
swapped still in place.

On 9 stills I judged by eye, the same animal scored 0.83 and 0.84 and every other one 0.48 to 0.73. The 8B vision
model, asked the same question, called every one of them the same animal.

The bar comes from my own labels in the run. I mark a still with `studio stills-check <topic> --label N same_subject`
or `other_subject`, and only that command writes `by: human`.

* Before the shots are checked the agent scores each labelled still against its closest subject shot.
* When every same still beats every other one, the bar sits halfway between them.
* When they overlap, or a side has no labels, it keeps 0.78 or `same_threshold`, and always sits above every other
  individual.
* The agent and `studio learn <topic>` print the bar and where it came from, like `identity bar 0.81 from 3 same and
  4 other labels`.

### Era Rules As Questions

Each never-show rule of a line's era brief, like a wrong uniform or a later insignia, becomes its own yes/no question
on the still. One long judge prompt carried the same rules and still passed a wrong uniform. A rule that fires on my
look shots is dropped as a misfire. A broken rule fails the still as a scene fault, so it goes to a redraw.

### One Look Per Short

`style_shots` in `refs/subject.yaml` names my look shots, and `check_still` compares each still's saturation, warmth
and line density with theirs. Fitted on 9 stills I judged, it got all 9 right, where CLIP and VGG features did not.

An off-look still climbs a ladder. First its colours are matched to the look shots. Then Qwen-Image-Edit redraws it
with its own scene as Picture 1 (`edits/NN-scene.png`), a look shot as Picture 2 and the subject as Picture 3. The
thinker writes the judge's findings as one positive target, and we keep the best of 3 seeds. Once every rung is spent,
the look is only reported. A scene fault can redraw the scene up to 2 times.

### Small Rules From Real Runs

* The agent animates at 576x1024, because 480p morphed hands between frames.
* A new plan is animated before the next plan, since the 8B once re-planned three times in a row.
* A line ending in `?` passes a caption mismatch, since no picture shows a question.
* A shot whose clip still passes today's gate with no label against it only needs a still check and `finish`.

### Strategy Bandit

The fix a failing still gets and the seeds a swap or redraw draws are options the agent can learn from its own runs.
`domain/agent/bandit.py` runs Thompson sampling with a Beta posterior per decision, context bucket and arm.

* The arms are `swap`, `match`, `redraw` and `edit`, and the seed counts 1 to 3. The hard rules still decide which arms
  are allowed, so a swap needs subject shots and another individual, and spent swaps still end the shot.
* The bucket is the fault the last check found and the edits so far, like `look:1`.
* Each rung is an option, a temporally extended action that runs until the next still check (Sutton and Barto 17.2).
* The prior gives the hand ladder's arm 5 pseudo-wins and every other arm 5 pseudo-losses. With no evidence a rival arm
  wins about 1 draw in 900. This puts the ladder in the initial value estimate, as 17.4 advises with eq. 17.11.
* A fix pays 1 when the next still check passes, less 0.01 per GPU minute, and 0 on an attempt I labelled bad.
  `studio learn <topic>` replays every logged choice with my labels into the evidence.
* The shaped step reward `r1` is for analysis only. Rewards for subgoals can steer an agent away from the goal (17.4), so
  the bandit learns from outcomes and my labels alone.
* Evidence in a bucket fades by 0.95 per update, a recency-weighted average for a nonstationary problem (2.5), since
  the models and checks change.
* The evidence lives per topic in `machine.db` `bandit` and is updated on every run, also with the bandit off.
* A fix waiting for its check is saved with the shot's progress, so a resumed run still rewards it. Each run seeds its
  draws from its run id.

`BANDIT=0`, the default, keeps the hand ladder exactly. `BANDIT=1 just auto <topic>` lets the bandit choose and logs
each choice's propensity. `just bandit <topic>` prints the evidence and an inverse propensity estimate of the bandit
and the ladder on every logged choice. I switch the default only after that estimate and one real run.

NOTE! The estimate reuses the logs the evidence came from, so it flatters the bandit until fresh runs come in.

## Trajectory Store

The runner owns the record of each attempt, one shot in one run. Every step is a row in `machine.db`
`trajectory_steps` with the run id, step number, tool, instruction, why, result, the still's sha and the ids of its
model calls, whose prompts, answers and stages sit in `logs/traces.jsonl`. `agent_runs` holds each run's engine version
and models, and `just trajectory <topic> --shot N` replays it.

The step is written in one transaction with the shot's progress (`shot_progress`) and its outbox event. So a killed
run carries on from its last step, with its budget, history and look tries, and nothing is written twice.

The outbox feeds the continuity judge and the lake. A consumer reads past its high-water mark and writes its findings
and the new mark in one transaction. An open finding fails the shot's still check, and re-opens a shot at most twice
per run. The lake loads every step into `brz_trajectory_step`.

Each step also keeps what a learner needs.

* `state` is a summary of the history before the step, with the tools tried, the last likeness and its trend, the
  budget left, the fault the last check found and the swaps spent. The still alone is not Markov, since what works next
  depends on what was tried, so the recent history serves as an approximate state as in Sutton and Barto 17.3.
* `action` is the tool and the option it ran, like `edit_still:redraw:3`. `decisions` holds each choice with its
  context bucket, the allowed arms, the hand ladder's arm and the propensity, 1 for the ladder and the Thompson
  sampling probability for the bandit.
* `reward` is a shaped step reward under `reward_version` `r1`, for analysis only. A finish is worth 1, giving up -1, a passing check 0.2,
  a refused or failed step -0.2, and each GPU minute costs 0.01.
* `gpu_minutes` sums the model calls of the step, from its traced spans and timed adapter calls.
* `terminal_reward` is my verdict, 1 or -1, on each attempt's last step. `studio learn <topic>` reads it from my
  `by: human` labels on the picked take and on the still.

The thinker's prompts and answers stay in `logs/traces.jsonl`, so a fine-tune dataset is one join on `trace_ids`.

## Better With Every Run

A Short runs from start to finish without asking. Budgets end a shot as open in `logs/<topic>-open.md`, and I review
the result once before it ships. After each run `studio learn <topic>` turns the run into something the next one uses.

| From the run | Becomes | Kept when |
|---|---|---|
| each shot's tool path | agent cases, `by: agent` | `eval-agent` holds |
| every human label | re-learned gate and likeness thresholds | recall holds and false alarms do not rise |
| a fault on 2+ shots | a proposed lesson | both evals hold |
| picked vs rejected takes | preference pairs | the label counts reach the fine-tune bar |
| label counts per category | a fine-tune run | the adapter beats the base on held-out shots |
| my labels on each attempt | terminal rewards in `machine.db` | each GRPO group has a good and a bad attempt |
| each fix and whether its check passed | the strategy bandit's evidence | its IPS estimate beats the ladder's |

The evals themselves are scored on human labels, so what the agent learns has to hold up against them.

## Work That Moves Into The Loop

A review on 2026-12-26 found that I, not the agent, did the work that made the Short better. So each of those steps
becomes part of the loop.

![Two loops, shots then the Short](media/diagrams/harness.png)

* **The Short loop**. After the render, `review_short` checks across shots for one profile, one look and one subject,
  and re-opens a shot with the reason.
* **Diagnose**. A defect maps to its shot and the clause that caused it, and the clause becomes a proposed rule.
* **Strategy ladder**. A tool that does not move its measure moves the shot to the next strategy.
* **Fitted checks**. A check below its agreement bar with my labels reports and never blocks.
* **Provenance**. Each take records its profile, still, prompt and rule version.
* **Review by time**. `studio reject <topic> "0:05 the ground explodes" -c chaos` maps the time to the shot.
* **New models**. The agent may fetch an open, commercial-safe model the measurements call for, and reports why.
* **Real subject references**. For a real subject the research agent gathers public-domain and CC pictures of it from
  open archives, with source and licence logged, and the swap model paints the approved subject into each of their
  poses. A still is then compared with the reference in its own pose.

## The Machine

Four agents move each topic through `idea → researched → scripted → produced → awaiting_review → published`, one step
per call of `studio machine`, with the state in SQLite.

![The four agents](media/diagrams/machine.png)

* `research` ranks the backlog and adds its top 3 ideas
* `script` lets the research agent write the dossier, script, subject and upload pack
* `produce` runs voice, stills, the shot agent, render and thumbnail
* `review` lists the Short in `logs/review-queue.md` once every shot finished
* `publish` copies the Short to `exports/<topic>/`

The research agent's tools run in order (`build_dossier`, `write_script`, `lint_script`, `write_subject`, `package`,
`finish`). A failed lint means a rewrite, and after 3 rewrites the topic fails.

## Real Pictures Of A Real Subject

When the subject is a real individual, the stills need more than one photo of it. So `write_subject` also asks the
model whether the subject is real and what archives call it, and writes `real` and `name` into `refs/subject.yaml`.

* A real subject's pictures come from Wikimedia Commons, free and keyless, and a busy search is tried 3 times
* Only public domain, CC0 and CC BY pictures are kept (`config.REFERENCE_LICENCES`)
* Each picture lands in `refs/real/` with one row in `sources.jsonl`, its url, archive, licence, credit and sha256
* A listed url or sha256 is never fetched or saved again, so a rerun only adds
* A fictional subject, or one the research does not mark, gets no pictures and the step says why

```bash
just gather <topic>
```

Production skips each sub-step while its output is newer than its input, so a killed run carries on. A reworded line
only redraws its own still, and a shot with `keep` is never redrawn. Topics fail after 3 failed runs per step.

To run it every 15 minutes, schedule `just machine --once` with cron or a systemd timer. On macOS copy
`tools/launchd/studio.machine.plist` to `~/Library/LaunchAgents/` and set your workspace path in it.

```bash
launchctl load ~/Library/LaunchAgents/studio.machine.plist
```

Later the publish agent uploads to YouTube after I approve, and the analytics agent feeds views and retention back
into `studio learn`. We keep governance in code, checkpoint every step, and fix the least reliable step first, since
100 steps at 99% succeed only 37% of the time.

## Context

After an hour of runs a naive prompt fills with retries, old rules and unchecked labels. `domain/llm/context.py`
keeps only owner-confirmed labels as examples, one summary line per shot, lessons that match the role and shot, and
only current versions from the [lake](data-lake.md).

# 4. Timeline

Each narration line is one shot, and the word timings give each line's cue. Shots meet in 0.4 s crossfades centred
on the cue, so the picture changes when the sentence does. `frames_for` picks each clip's length at no more than 1.5x
slow-down, and captions never overlap.

# 5. Project Files

```
projects/<topic>/
  narration.txt     one line per shot
  prompts.txt       one image prompt per shot
  animate.json      per shot {"prompt", "checks", "keep", "gate"}
  subject.txt       what the gate tracks
  judge.txt         project rules for the judge
  refs/subject.png  the one reference picture of the subject
  refs/subject.yaml its must and never traits, and whether it is real
  refs/real/        a real subject's open-licence pictures and sources.jsonl
  takes/            every take (git-ignored) and manifest.jsonl (committed)
  clips/            the picked takes
  build/            renders (git-ignored)
```

`NOTE!` Make `refs/subject.png` from a real photo, never from a generated still. A reference with a long tail once
taught every check to accept a long tail.

Each file format has a Pandera schema in `models/<stage>/contracts.py`, and a bad row fails with its file, row and field.

# 6. Runtime

Measured on an M5 Pro with 24 GB. `just auto` keeps the machine awake for the whole run, and a closed lid still
sleeps it.

| Step | Time | Memory peak |
|---|---|---|
| FLUX still | about 30 s | 18.6 GB |
| Qwen-Image-Edit, one seed | 12–15 min | about 20 GB |
| Wan A14B take | about 12.5 min | 27.8 GB |
| Clip scoring | about 1 min | about 3 GB |
| Render | about 2 min | small |

A full Short is an overnight job. On a rented RTX 4090 at about $0.34/h a take would take a few minutes.
