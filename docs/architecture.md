# Architecture

![Layers and the agent loop](media/diagrams/architecture-overview.png)

Nonsensical Studio turns a history topic into a finished, fully animated YouTube Short on one Mac (M5 Pro, 24 GB),
using only open models.

The core idea is **paint first, then animate**. Every shot is first made as a still that a human approves or edits,
or with `just auto`, that the still judge picks. Only then do we animate it with image-to-video, and every take is
scored by an automatic quality gate before we use it.

A few things to know about what this is:

* **An inference-time harness.** The model weights never change at run time. The thinker, the prompt lint, best-of-N
  takes, the metric gate and the judge decide what we ask for and which take we use. It is test-time compute with a
  verifier.
* **An eval of the verifier.** `just eval-gate` replays every human-labelled take through the gate and the judge, as a
  regression test against human judgement. It logs the judge's score per version (`logs/judge_scores.jsonl`) and
  keeps every disagreement with a human label as a fine-tuning opportunity (`datasets/finetune_opportunities.jsonl`).
* **Not post-training yet.** The labels and `datasets/preference_pairs.jsonl` are the bridge to that later (a FLUX
  LoRA, Wan DPO).

# 1. Pipeline

![Pipeline](media/diagrams/pipeline.png)

| Stage | Model or tool | Licence | Runs in |
|---|---|---|---|
| Stills | FLUX.1 schnell via mflux (4-bit) | Apache 2.0 | `.venv` (MLX) |
| Still edits | Qwen-Image-Edit 2509 via mflux (q4, 8-step Lightning) | Apache 2.0 | `.venv` (MLX) |
| Narration | Chatterbox, cloned from our own Kokoro take | MIT | `~/code/chatterbox` |
| Word timings | faster-whisper | MIT | `.venv` |
| Music | ACE-Step 1.5 | MIT | `~/code/ace-step` |
| Animation | Wan 2.2 I2V-A14B Q4 + Lightning, 576x1024, 4 steps (`a14b-576`) | Apache 2.0 | `~/code/video-gen/.venv` |
| Quality gate | CLIP ViT-L/14, LAION aesthetic head, OpenCV, OWLv2, SAM 2.1 tiny | MIT / Apache 2.0 | `~/code/video-gen/.venv` |
| Topics, thinker, era dossier, judges | Qwen3-VL-8B in Ollama (16k context), answers forced to a JSON Schema | Apache 2.0 (Ollama: MIT) | Ollama on the Mac |
| Era sources | Wikipedia (MediaWiki API) and Wikidata | CC BY-SA text, CC0 data, read and never republished | free, no key |
| Benchmark Shorts | yt-dlp, metadata only and throttled | Unlicense | `.venv` |
| Render | ffmpeg (xfade, zoompan, loudnorm), called as a program | LGPL/GPL | system |
| Data lake | Delta (delta-rs), Lance, VersityGW (local S3) | Apache 2.0 | `.venv`, Homebrew |

# 2. Code Layout (Hexagonal)

We split the studio into ports and adapters, so we can swap a model (local GPU, cloud GPU, a paid API) without
touching the application logic. The heavy models run as **worker scripts in their own virtual environments**. The
studio calls them as subprocesses and reads one JSON line back, so it never imports torch itself.

![Code layout](media/diagrams/hexagonal.png)

* `models/` holds frozen dataclasses, no logic.
* `domain/` holds pure functions (gate, timing, captions), no I/O and fully unit tested.
* `ports.py` holds every port, as `Protocol` interfaces and `Callable` types, grouped by stage.
* `application/` holds the use cases that wire ports and domain together, no model code.
* `adapters/` holds the real implementations and the worker scripts. It is the only place that touches models,
  files and ffmpeg.
* `tests/` runs pytest with fake adapters and mirrors `src/nonsensical_studio/` folder for folder, so `just check`
  needs no model.

Inside each layer the folders follow the stages of the pipeline, so one stage has the same name everywhere. Animation
for example is `models/animation`, `domain/animation`, `application/animation` and `adapters/animation`. A layer only
has the folders it needs.

* `research`: topics, search interest, benchmark channels
* `script`: era dossier, narration lines, numbers, packaging lint
* `audio`: narrator, word timings, music
* `stills`: painting, editing and judging stills, subject identity
* `animation`: Wan takes, metric gate, take log, prompt lint, eval gate
* `render`: timeline, shots, captions, transitions, ffmpeg, thumbnail
* `llm`: the open-model client (`llm.py`), the thinker, the judges, era research, topic ideas, context and trace log
* `agent`: the per-shot and research agents and their policy
* `machine`: topic states, daily budget, `machine.db`, one step per call
* `publish`: publish targets, today the `folder` export
* `lake`: data lake tables, storage budget, feature groups, embeddings, model store
* `explorer`: the lake explorer page and API, jobs, comparing versions of a Short
* `project`: the project folder on disk, call timing, memory admission

`application/machine/produce.py` runs all the stages, both for `just make` and the machine's `produce` step.

# 3. The Learning Loop

Video models drift toward what they expect: a missing body part grows back, a body swells, a crowd loses arms, a
still freezes. No single check catches all of that. So every shot passes through several layers, and every mistake a
human finds becomes an eval case that the earlier layers must catch next time.

![The learning loop](media/diagrams/learning-loop.png)

1. **Thinker** (`adapters/llm/thinker.py`, `just think`): Qwen3-VL-8B plans the motion, the judge checks and the
   still edits. It stops us asking for the wrong thing, like "stands upright", a tool not at its target, or crowds.
2. **Prompt lint** (`domain/animation/prompt_rules.py`): lessons as regex rules that catch known-bad phrases before
   any GPU time.
3. **Generate** (`adapters/animation/wan14b_worker.py`): best-of-N Wan takes. Every take, score, verdict and label is
   kept in `takes/manifest.jsonl`, so nothing is lost.
4. **Metric gate** (`adapters/animation/clip_score_worker.py`, `domain/animation/clip_quality.py`): cheap numeric
   checks for regrowth, melting, frozen, chaos, morph and sinking.
5. **Judge** (`adapters/llm/judges.py`, `judge.txt` per project): a vision check of each take for tiny beaks,
   swelling, missing actions, lost limbs, intruders and steam.
6. **Owner review** (`just review`): the final say, for everything else.
7. **Eval** (`application/animation/eval_gate.py`, `just eval-gate`): a regression test for the gate and the judge,
   so they never get worse and they do learn.

The gate's scores:

| Score | How it is measured | Catches |
|---|---|---|
| regrowth | rise in strongly red pixels against frame 1 | a red head growing back |
| head | rise in CLIP zero-shot "a head" vs "no head" | a missing head growing back |
| drift | lowest CLIP similarity of any frame to the still | melting, the scene turning into something else |
| motion | mean Farnebäck optical flow at 256 px wide | chaos (> 3.0), frozen (< 0.05) |
| peak_motion | mean over frames of the 99th percentile of flow | shots where nothing really moves (< 0.3) |
| aesthetic | LAION aesthetic predictor on CLIP ViT-L/14 | ranking |
| sharpness | Laplacian variance relative to the still | ranking |
| grow / shrink | subject found with OWLv2, tracked with SAM 2.1 tiny, mask area vs frame 1 | morph (1.81x), sinking (0.14x), while a real wing flap stays at 1.5x |
| identity_drop | DINOv2 on the tracked subject in the first, middle and last frame vs `refs/subject.png` | the subject changing look (ears changing shape: 0.36, good takes 0.00–0.15) |
| subject_motion, jitter | flow inside vs outside the mask, second difference of the mask area | reported only, until labels separate them |

The flow is computed once per take and reused, and SAM 2 tracks on the Mac's GPU in 26–53 s per take (65 s before).

Each judge issue gets a category (`domain/animation/takes.CATEGORIES`) and a severity:

* 3 means a casual viewer would notice it on a phone, and it fails the take
* 2 means it shows when you pause
* 1 means pixel-peeping

We ask for severity because an earlier "when unsure, fail it" judge failed every good take.

* **One vision call per shot**: the judge looks at the takes the metrics passed, best first, and stops at the first
  one it passes. That one is used, and the takes behind it are logged as "not judged".
* **Compact still-judge answers**: at most one issue per category, each reason 80 characters or fewer, in 800 tokens.
  When an answer is cut off, every complete issue is kept (`judge_schema.salvage_issues`).
* **Why both a thinker and a judge?** Most failures come from the request, not the seed. The thinker prevents them,
  and the judge catches what the metrics cannot measure.

## The Agent

`just auto` turns the thinker into an agent, so the owner is only needed to review the finished Short. For each shot
it runs a ReAct-style loop: look at the still and the results so far, pick one tool, read what happened, repeat.

![The agent loop](media/diagrams/agent.png)

### The Model Chooses, The Code Rules

`domain/agent/policy.py` decides which tools are allowed right now:

* the still is checked first, and a failing still can only be edited
* no GPU time before a plan
* a still that passed is edited again only after a take fails on the subject's look (another look, changed shape, a
  head appeared). A motion failure only gets a new plan or another take, since that comes from the prompt.
* once the picked take passes the gate, the only choices are `finish` and `give_up`
* each tool has a budget (6 edits, 3 animate calls, 4 plans) and a shot has at most 16 steps

Each of these rules came from a wrong turn that `just eval-agent` found: 3 of 8 right before them, 7 of 8 after. A
tool that is not allowed is refused, and the refusal goes into the history.

* **Tools report facts, not the model's claims.** Each tool sets the state the rules read (`still_ok`, `planned`,
  `clip_ok`).
* **Structured output instead of free tool calls.** The next action is forced by a JSON Schema whose `tool` enum lists
  only the allowed tools. An 8B model keeps to an enum far better than to free tool calling, and the same request
  works on Ollama and vLLM.
* **Compact memory**: one line per step, plus the owner's keep-list (`"keep"` per shot in `animate.json`), the subject
  traits (`refs/subject.yaml`) and the thinker lessons.
* **One heavy model at a time**: Wan and Qwen-Image-Edit start only once they fit in memory, and the warm vision
  model is unloaded only when they need its room ([inference.md](inference.md#memory-and-serving)).

### Keep The Good Part Of A Bad Take

A label can keep parts of a take (`--keep motion`, also `identity`, `composition`, `action` and `look`). When the
picked take's motion is kept, the agent may not re-plan that shot. It fixes the still and animates again with the same
prompt and seed, which tends to move the same way. Preference pairs carry `rejected_keeps`, so a later DPO round does
not learn against the kept part.

### Its Own Eval

`just eval-agent` replays known situations from `knowledge/agent_cases.yaml` and counts how often the thinker picks one
of the expected tools. Each score goes to `logs/agent_scores.jsonl`, and it must not fall before a release. A case
looks like this:

```yaml
{id, project, shot, still_ok, planned, clip_ok, motion_seed, keep,
 history: ["1. animate() -> barely moves"], expect: [plan_motion], forbid: [...]}
```

`forbid` lists words the instruction must not contain. In a pilot the agent copied one subject's description from a
lesson into another subject's edit, so lessons are now marked as coming from other subjects. Please add a case
whenever the owner finds a wrong turn.

### The Subject

* **Trait questions decide the subject.** With `refs/subject.yaml`, `check_still` asks one yes/no question per `must`
  and `never` trait, and keeps only the questions the reference picture itself answers right. On an animal subject
  the 8B failed 3 of 5 `must` traits on the reference, so that filter matters. "Ears standing straight up" flagged 8
  of 9 wrong stills that the still judge and the DINOv2 likeness (which mostly sees colour) had passed. A still with a
  wrong trait fails, and the likeness is then only reported. The judge's `wrong_subject` is also only reported, since
  it called a dog with every trait right another breed on alternate checks.
* **Edits start from the run's still** (`edits/NN-agent-start.png`) with a new seed. Stacked edits drifted the colours
  and kept the wrong ears.
* **Edits change only the subject.** The edit is blended into the shot's original (`edits/NN-agent-origin.png`),
  taking the subject in both pictures and the changes inside its original box (SAM 2.1 masks,
  `adapters/stills/edit_blend.py`). A whole-picture edit drifted soft or grainy from shot to shot. The full edit is
  kept as `edits/NN-agent-editN-full.png`, and `blend_edits: false` in `refs/subject.yaml` turns blending off.
* **Scene quality is checked.** `check_still` compares the still's sharpness with its original's. Outside 1.5x either
  way it blends the still into the original (kept whole as `edits/NN-whole-*.png`) and animates again.
* **Words the traits rule out of motion are dropped.** `refs/subject.yaml` can list `avoid_in_motion` (like `tail`),
  and a plan's clause naming one is dropped. A lesson alone did not stop the 8B writing "short tail wags once", which
  grew a long tail.
* **The owner's keep beats the judge.** On a shot with a `keep` list the owner has already reviewed the scene, so the
  still judge is only reported and the traits decide. A wrong trait gets an edit built in code from
  `refs/subject.yaml` (`subject_edit`), since a free-form edit once moved a kept scene somewhere else.

### One Look Per Short

`style_shots` in `refs/subject.yaml` names the owner's look shots. `check_still` compares each still's saturation,
warmth and line density with theirs (10% margin, fewer lines are fine). This was fitted on 9 owner-judged stills and
got all 9 right, while CLIP and VGG style features scored the two look shots as far apart as off-look ones.

An off-look still climbs a ladder:

1. Match its colours to the look shots.
2. Redraw it with Qwen-Image-Edit: Picture 1 is the shot's own scene (`edits/NN-scene.png`, the still from before the
   first look rung), Picture 2 a look shot's style, Picture 3 the reference subject. The thinker writes the judge's
   findings as one positive target (`polish`), and negated clauses are dropped (`positive`), since named faults got
   drawn again. We keep the best of 3 seeds by trait questions, then the still judge, then the look.
3. Once every rung is spent, the look is only reported.

The ladder has its own limit, so the edit budget stays for the subject. A scene fault with the traits right, or 2
edits that leave a trait wrong, redraws the scene the same way, up to 2 times. After both redraws a scene edit keeps
the whole edit as the shot's new original.

### Small Rules That Came From Real Runs

* The agent animates at 576x1024 (`a14b-576`), because 480p morphed free hands between frames.
* A new plan is animated before the next plan. The 8B once re-planned three times in a row to fix a still detail that
  no motion prompt can fix.
* A question line passes on a caption mismatch alone. The hook asks, and no picture shows a question, so the judge's
  caption mismatch on a line ending in `?` is only reported.
* Cheap paths first: a shot whose picked clip still passes today's gate, against today's still, with no owner label
  against it, only needs a still check and `finish`.

### State

* **Trajectory store**: the runner owns the record of each attempt (one shot in one run). Every step is a row in
  `machine.db` `trajectory_steps` with the run id, step number, tool, instruction, why, result, the still's sha and the
  ids of its model calls (their prompts, answers and stages are in the traces). It is written in one transaction with
  the shot's progress and its outbox event, so a killed run leaves every step written exactly once. `agent_runs` holds
  each run's engine version and models.
* **A stopped run carries on**: after every step the shot's spent budget, history, look tries and redraws go to
  `shot_progress`, and a killed run resumes them. A finished or given-up shot starts fresh.
* **An outbox for the continuity judge**: each new still, picked take and finished shot is appended to `outbox`. A
  consumer reads past its high-water mark (`consumers`) and writes its `findings` and the new mark in one transaction,
  so a killed judge repeats nothing. An open finding fails the shot's still check, and a new still closes it. A finding
  re-opens a shot at most twice per run, then it goes to the owner.

## Runs On Its Own, Better With Every Run

This is the goal. A user starts a Short, and the agent runs every step until its checks say the Short is good enough,
without asking. The human reviews the result once, before it ships, and each run leaves the studio better for the
next one.

* **No questions mid-run**: budgets end a shot as open (`logs/<topic>-open.md`), never as a question. A stopped run
  carries on from its last step (the saga in [deployment.md](deployment.md#many-requests-with-a-transactional-outbox)).
* **Good enough** means every shot passes the gate, the judge and its trait questions within budget. Then the Short
  renders.
* **Ground truth stays human**: agent outcomes train and propose, only human labels score the evals.

After each run the agent runs `studio learn <topic>`:

| From the run | Becomes | Kept when |
|---|---|---|
| Each shot's tool path and outcome | agent cases (`knowledge/agent_cases.yaml`, `by: agent`) | `eval-agent` holds |
| Every human label so far | re-learned gate and likeness thresholds (`learn_threshold`) | `eval-gate` recall holds, false alarms do not rise |
| A fault seen on 2+ shots | a lesson drafted by the thinker, `status: proposed` | both evals hold, then `active` |
| Picked vs rejected takes, kept parts | preference pairs, training sets | the label counts reach the fine-tune bar |
| Label counts per category | a fine-tune run (subject LoRA, judges) | the adapter beats the base on held-out shots |

## Work That Moves Into The Loop

A review of one Short (2026-12-26) found that the developer, not the agent, did the work that made the Short better:
watching the render, tracing a defect to its cause, comparing shots, setting thresholds and choosing the next
strategy. So each of those becomes part of the loop.

![Two loops: shots, then the Short](media/diagrams/harness.png)

* **The Short loop**: after the render, `review_short` checks across shots for one model profile, one look and one
  subject. Each finding re-opens its shot with the reason, two passes at most.
* **Diagnose**: a defect at a time maps to its shot (via the timeline) and to the clause that caused it, for example
  "something explodes" to "a puff of dust" in the motion prompt. The clause becomes a proposed rule, checked against
  every past prompt and take.
* **Strategy ladder**: each fault type has ordered strategies (for the look: edit, redraw from a look shot, best of
  seeds). A tool that does not move its measure moves the shot to the next rung, without asking the owner.
* **Checks are fitted, or report only**: each check records the owner labels it was fitted on and its agreement with
  them. Below the bar it reports and never blocks. A CLIP look check with a hand-set threshold scored 0.77 between two
  stills in the same look, which is why.
* **Provenance**: each take records its model profile, still, prompt and rule version, and a take made under older
  ones is stale.
* **Review by time**: `studio reject <topic> "0:05 the ground explodes" -c chaos` maps the time to the shot, writes the
  owner's label and starts the diagnosis.
* **Traces become cases**: a failed step's state becomes an `agent_cases.yaml` case (`by: agent`), so `eval-agent`
  keeps the fix.
* **Fetching a model the measurements call for is allowed**, for example VGG19 style features, as long as it is open
  and commercial-safe. The run reports what it fetched and why.

We build them in this order: provenance and the strategy ladder (look first), then `review_short`, then diagnose and
review by time, then fitted checks and traces to cases inside `studio learn`.

## The Machine

Four agents move each topic through `idea → researched → scripted → produced → awaiting_review → scheduled →
published → measured` (or `failed`), one step per call of `studio machine`. The state is in SQLite, so a stopped step
carries on.

![The four agents](media/diagrams/machine.png)

Built now (no YouTube, and no network beyond research):

* `research` (idea → researched): ranks the backlog and adds its top 3 new ideas
* `script` (researched → scripted): the research agent writes the dossier, script, subject and upload pack
* `produce` (scripted → produced): voice, stills, the per-shot agent, render and thumbnail
* `review` (produced → awaiting_review): produces again, then lists it in `logs/review-queue.md` once every shot finished
* `publish` (awaiting_review → published): the `folder` target copies the Short, thumbnail and `upload.md` to
  `exports/<topic>/`

### Research Agent

The `script` step, also `just new <topic> --write`. The open model picks each tool, and `script_allowed` in
`domain/agent/policy.py` allows them in order: `build_dossier`, `write_script` (`narration.txt`, `hook.txt` and
`prompts.txt`, each line tied to dossier events in `era.json`), `lint_script`, `write_subject` (`refs/subject.yaml`,
`subject.txt`), `package` (`upload.md`) and `finish`.

`lint_script` is `era --check` (a sourced event per line, legends hedged), one prompt per line, and the packaging
length and opening. A failed lint means a rewrite, and after the first draft and 3 rewrites the topic fails with the
lint errors. It resumes from its files, logs each step to `logs/<topic>-script.jsonl`, and `eval-agent` covers it with
`agent: research` cases.

### Production

`application/machine/produce.py`, also `just make`: voice, then stills, then the per-shot agent, render and thumbnail.

* Each sub-step is skipped while its output is newer than its input (voice after `narration.txt`, stills after
  `prompts.txt`, the render after stills, clips and voice), so a killed run carries on.
* `shots/NN.prompt` holds the hash of the line each still was drawn from, so a reworded line only redraws its own
  still. A shot with `keep` in `animate.json` is never redrawn.
* The agent runs every shot first, then only the shots open in `logs/<topic>-open.md` and shots whose picked take has a
  fault label.
* Good enough means every shot finished. A `review` with open shots is a failed run: the topic stays in `produced`
  and fails after 3.

### Review Queue

`logs/review-queue.md` is rewritten after every change (`just review-queue` prints it). It lists each Short awaiting
review, its path, the notes of earlier rejects to check again, and the commands.

```bash
just approve <topic>
```

The next `machine --once` publishes it. Or:

```bash
just reject <topic> "0:23 a third leg" -c limb_loss
```

That labels the take on screen (`"by": "human"`, the same function as `just review`), and the topic goes back to
`produced`, so the next `review` redoes that shot.

### Rules And State

* `domain/machine/states.py` holds the transitions, `next_step`, a daily budget per step and 3 failed runs per step.
  `Failed` (not built, budget spent) fails the topic at once. A target with no audience (`PUBLISH_TARGET=folder`, the
  default) skips `scheduled` and `measured`.
* `machine.db` lives in the workspace (`adapters/machine/store.py`). `topics` holds the state, failed runs and
  approval. `steps` is append-only, one row per run with its end, result and error written once. Each move is one
  transaction and only from the expected state, so running it again is idempotent.
* `application/machine/run_machine.py` `run_once` runs the oldest topic's next step through injected `Step` callables.

To run it every 15 minutes, copy `tools/launchd/studio.machine.plist` to `~/Library/LaunchAgents/`, replace
`WORKSPACE` with your workspace path, then:

```bash
launchctl load ~/Library/LaunchAgents/studio.machine.plist
```

launchd never starts a second run while one is going, so a long `produce` blocks the next call.

### The Four Agents

| Agent | Does | Learns from |
|---|---|---|
| Research | ranks topics, builds the dossier, writes and lints the script, packages title and description | views per topic feature, retention at 3 s |
| Production | voice, stills, the per-shot agent, render, thumbnail | owner labels, gate, judge, retention dips mapped to shots |
| Publish | uploads private to YouTube, schedules public after the owner approves | the channel's best posting hour |
| Analytics | pulls views, retention, likes and comments at 24 h, 72 h and 7 days | feeds `studio learn` |

The principles we follow (after IBM Technology, "AI Trends 2027", 2026-12-21):

* Specialised agents and one orchestrator, with governance in code: policy, budgets and the review gate are code.
* An agent-native interface: the studio is exposed as MCP tools, and each call carries the agent's identity and scope.
* Continual learning without forgetting: trace, grade, update, and every update replays old examples and passes the
  held-out evals of every earlier set.
* Reliability per step: 100 steps at 99% succeed 37% of the time, at 99.9% 90%. So we checkpoint each step, compact
  the context, and fix the least reliable step first (`eval-agent` reports it).
* Each harness change is a hypothesis, screened cheaply before full renders and publishing.
* Trust is earned: scoped permissions per agent, and after a track record of approved Shorts the owner may relax the
  review to a sample.
* Fast, then slow: metrics first, the 8B next, a larger open model only when the 8B is unsure.
* The owner can edit any project file mid-run, and the agent keeps the change.

## Context Engineering

After an hour of runs, a naive prompt fills up with retries, old rules and unchecked labels. Each of the four ways a
long context fails has one fix in `domain/llm/context.py`, over the [data lake](data-lake.md):

* **Poisoning** (a wrong label keeps steering later calls): validate, only owner-confirmed labels become examples.
* **Distraction** (the retries crowd out the task): compact, one summary line per shot.
* **Confusion** (irrelevant lessons and tools): curate, lessons by role and shot tags, capped.
* **Clash** (two versions of a rule): prune, the feature store only keeps current versions (SCD1).

How each check is scored, the release criteria and what we watch when hosted are in [evaluation.md](evaluation.md).

# 4. Timeline And Transitions

Each narration line is one shot, and the Whisper word timings give each line's cue time. Shots meet in 0.4 s
crossfades **centred on the narration cue**, so the picture changes exactly when the sentence does, with no black
frame in between.

* `domain/render/transitions.segment_seconds` gives each segment half a fade of overlap per neighbour, so the total
  length stays the same.
* `domain/render/transitions.frames_for` picks the Wan clip length per shot: enough frames to cover the segment at no
  more than 1.5x slow-down, rounded to 4n+1 and clamped to 49–121.
* `adapters/render/ffmpeg_renderer.crossfade_graph` chains `xfade` filters at offsets `start_k - start_0 - fade/2`.
* `domain/render/captions.separate_captions` shows one caption at a time, each ending 0.05 s before the next starts.
  `just render` reports any overlap.

# 5. Project Files

```
projects/<topic>/
  narration.txt     one line per shot
  prompts.txt       one image prompt per shot
  animate.json      motion prompt per shot, or {"prompt": ..., "checks": [...], "keep": [...]}
  shot_plans.json   the thinker's proposals (`think --apply` writes them into animate.json)
  subject.txt       what the gate tracks, e.g. "a white animal"
  judge.txt         project rules for the judge, e.g. "The subject is missing its head: any head is a defect"
  refs/subject.png  the one reference picture of the recurring subject
  refs/subject.yaml its traits: {must: [a short tail, ...], never: [a long tail]}
  fixes.json        caption spelling fixes
  shots/            stills and picks (git-ignored)
  takes/            NN/<key>-seedK.mp4 every take ever made (git-ignored), manifest.jsonl (committed)
  clips/            NN.mp4, the picked takes the renderer uses
  build/            renders (git-ignored)
```

`NOTE!` Make `refs/subject.png` from the research (a photo of the real animal), never from a generated still. Every
identity check, edit and judge compares against it, and a reference with a long tail once taught every check to
accept a long tail.

We only commit text, prompts and scores, never media.

Each file format has a Pandera schema over a Polars frame in `models/<stage>/contracts.py` (manifest events,
`animate.json`, `era.json`, `refs/subject.yaml`, lessons, eval logs, worker JSON lines). Readers and writers check it
through `adapters/project/contract_files.py`, and a bad row fails with its file, row and field.

# 6. Runtime On The Mac

| Step | Time | Memory peak |
|---|---|---|
| FLUX still, 4-bit | about 30 s | 18.6 GB |
| Qwen-Image-Edit, one seed | 12–15 min | about 20 GB |
| Wan 2.2 A14B take at 576x1024, 4 steps | about 12.5 min | 27.8 GB (swaps on 24 GB) |
| Clip scoring | about 30 s, plus up to 1 min for subject tracking | about 3 GB |
| Final render | about 2 min | small |

A full animated Short is an overnight job on one Mac. The hosting plan moves Wan to a rented GPU, where an RTX 4090
at about $0.34/h does a take in a few minutes.
