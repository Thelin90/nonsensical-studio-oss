# Architecture

![Layers and the agent loop](media/diagrams/architecture-overview.png)

Nonsensical Studio turns a history topic into a finished, fully animated YouTube Short on one Mac (M5 Pro, 24 GB), using only open models.

The core idea is **paint first, then animate**. Every shot is first made as a still that a human approves or edits (or, with `just auto`, that the still judge picks). Only then is it animated with image-to-video, and every animated take is scored by an automatic quality gate before it may be used.

## What this is
- **An inference-time harness.** The model weights are immutable at run time. The thinker, prompt lint, best-of-N takes, metric gate and judge decide what gets asked for and which take is used. This is test-time compute with a verifier.
- **An eval of the verifier.** `just eval-gate` replays every human-labelled take through the gate and the judge before each batch, as a regression test against human judgement. Each run logs the judge's score per version (`logs/judge_scores.jsonl`) and keeps every disagreement with a human label as a fine-tuning opportunity (`datasets/finetune_opportunities.jsonl`).
- **Not post-training yet.** The labels and `datasets/preference_pairs.jsonl` are the bridge to it later (FLUX LoRA, Wan DPO).

## 1. Pipeline

![Pipeline](media/diagrams/pipeline.png)

| Stage | Model or tool | Licence | Runs in |
|---|---|---|---|
| Stills | FLUX.1 schnell via mflux (4-bit) | Apache 2.0 | `.venv` (MLX) |
| Still edits | Qwen-Image-Edit | Apache 2.0 | `~/code/video-gen/.venv` (torch) |
| Narration | Chatterbox, cloned from our own Kokoro take | MIT | `~/code/chatterbox` |
| Word timings | faster-whisper | MIT | `.venv` |
| Music | ACE-Step 1.5 | MIT | `~/code/ace-step` |
| Animation | Wan 2.2 TI2V-5B, 704x1280, 24 fps, 40 steps | Apache 2.0 | `~/code/video-gen/.venv` |
| Quality gate | CLIP ViT-L/14, LAION aesthetic head, OpenCV, OWLv2, SAM 2.1 tiny | MIT / Apache 2.0 | `~/code/video-gen/.venv` |
| Topic ideas, thinker, era dossier and judges | Qwen3-VL-8B through Ollama (its own chat API, 16k context), answers forced to a JSON Schema | Apache 2.0 (Ollama: MIT) | Ollama on the Mac |
| Era sources | Wikipedia (MediaWiki API) and Wikidata, fetched by `adapters/research/wikipedia_sources.py` | CC BY-SA text, CC0 data; read, never republished | free, no key |
| Benchmark Shorts | yt-dlp (metadata only, throttled), `adapters/research/ytdlp_benchmarks.py` | Unlicense | `.venv` |
| Render | ffmpeg (xfade, zoompan, loudnorm) | LGPL/GPL tool, called as a program | system |
| Data lake | Delta (delta-rs), Lance, VersityGW (local S3) | Apache 2.0 | `.venv`, Homebrew |

## 2. Code layout (hexagonal)

The studio is split into ports and adapters, so a model can be swapped (local GPU, cloud GPU, paid API) without touching the application logic. Heavy models run as **worker scripts in their own virtual environments**: the studio calls them as subprocesses and reads one JSON line back. It never imports torch itself.

![Code layout](media/diagrams/hexagonal.png)

| Folder | Holds | Rule |
|---|---|---|
| `src/nonsensical_studio/models` | frozen dataclasses | no logic |
| `src/nonsensical_studio/domain` | pure functions (gate, timing, captions) | no I/O; fully unit tested |
| `src/nonsensical_studio/ports.py` | every port: `Protocol` interfaces and `Callable` types | one file, grouped by stage |
| `src/nonsensical_studio/application` | use cases that wire ports and domain | no model code |
| `src/nonsensical_studio/adapters` | real implementations and worker scripts | the only place that touches models, files, ffmpeg |
| `tests/` | pytest with fake adapters; mirrors `src/nonsensical_studio/` folder for folder | runs without any model (`just check`) |

Inside each layer, the folders follow the stages of the pipeline, so one stage has the same name everywhere. For
example, animation is `models/animation`, `domain/animation`, `application/animation` and
`adapters/animation`. A layer only has the folders it needs.

| Folder | Stage |
|---|---|
| `research` | topics, search interest, benchmark channels |
| `script` | era dossier, narration lines, numbers, packaging lint |
| `audio` | narrator, word timings, music |
| `stills` | painting, editing and judging stills, subject identity |
| `animation` | Wan takes, metric gate, take log, prompt lint, eval gate |
| `render` | timeline, shots, captions, transitions, ffmpeg, thumbnail |
| `llm` | the open-model client (`llm.py`), the thinker, the judges, era research and topic ideas; context and trace log |
| `machine` | topic states, daily budget, `machine.db`, one step per call |
| `publish` | publish targets: the `folder` export |
| `lake` | data lake tables, storage budget, feature groups, embeddings, model store |
| `explorer` | the lake explorer page and API, jobs, comparing versions of a Short |
| `project` | the project folder on disk, call timing |

`application/machine/produce.py` runs all the stages: `just make` and the machine's `produce` step.

## 3. The learning loop: thinker → generate → gate → judge → human → eval

Video models drift toward what they expect: a missing body part grows back, a body swells, a crowd loses arms, a still freezes. No single check catches all of it. So every shot passes through 5 layers, and every mistake a human finds becomes an eval case that the earlier layers must catch next time.

![The learning loop](media/diagrams/learning-loop.png)

| Step | Component | Model / tool | File | Catches |
|---|---|---|---|---|
| ① Thinker | plans motion, judge checks and still edits | Qwen3-VL-8B (Ollama), plan JSON Schema | `adapters/llm/thinker.py`, `just think` | asking for the wrong thing: "stands upright", a tool not at its target, crowds |
| ② Prompt lint | lessons as regex rules | none | `domain/animation/prompt_rules.py` | known-bad phrases, before GPU time |
| ③ Generate | best-of-N takes | Wan 2.2 TI2V-5B | `adapters/animation/wan_worker.py` | |
| Take archive | every take, scores, verdicts, labels | none | `takes/manifest.jsonl`, `domain/animation/takes.py` | nothing is lost; the eval set and training data |
| ④ Metric gate | cheap numeric checks | CLIP, LAION aesthetic, Farnebäck, OWLv2 + SAM 2.1 | `adapters/animation/clip_score_worker.py`, `domain/animation/clip_quality.py` | red regrowth, white heads (partly), melting, frozen, chaos, morph, sinking |
| ⑤ Judge | a vision check of each take | Qwen3-VL-8B (Ollama), JSON Schema | `adapters/llm/judges.py`, `judge.txt` per project | tiny beaks, swelling, missing actions, lost limbs, intruders, steam |
| ⑥ Owner review | the final say | a human | `just review` | everything else |
| ⑦ Eval | regression test for ④ and ⑤ | the same as ④ and ⑤ | `application/animation/eval_gate.py`, `just eval-gate` | the gate getting worse, or never learning |

| Score | How it is measured | Catches |
|---|---|---|
| regrowth | rise in strongly red pixels against frame 1 | a red head growing back |
| head | rise in CLIP zero-shot "a head" vs "no head" | a missing head growing back |
| drift | lowest CLIP similarity of any frame to the still | melting, the scene turning into something else |
| motion | mean Farnebäck optical flow at 256 px wide | chaos (> 3.0), frozen (< 0.05) |
| peak_motion | mean over frames of the 99th percentile of flow | frozen shots where nothing really moves (< 0.3; shot 8 scored 0.25) |
| aesthetic | LAION aesthetic predictor on CLIP ViT-L/14 | ranking |
| sharpness | Laplacian variance relative to the still | ranking |
| grow / shrink | subject found with OWLv2 (`subject.txt`), tracked with SAM 2.1 tiny; mask area vs frame 1 | morph (1.81x), sinking (0.14x); a real wing flap stays at 1.5x |
| identity_drop | DINOv2 crop of the tracked subject in the first, middle and last frame vs `refs/subject.png`; fall from frame 1; only measured when the project has that reference | the subject turning into another look (ears changing shape: 0.36; good takes 0.00-0.15; against its own still, good takes of a subject missing a body part fell 0.3-0.5) |
| subject_motion, jitter | flow inside vs outside the subject's mask; second difference of its mask area | reported for the agent and the owner; not gated until labels separate them |

The flow is computed once per take and reused; SAM 2 tracks on the Mac's GPU (65 s per take before, 26-53 s now).

**Judge verdicts:** each issue gets a category (`domain/animation/takes.CATEGORIES`) and a severity:
- 3 means a casual viewer would notice it on a phone, and fails the take;
- 2 means it shows when pausing;
- 1 means pixel-peeping.

An earlier "when unsure, fail it" judge failed every good take.

**One vision call per shot:** the judge looks at the takes the metrics passed, best quality first, and stops at the
first one it passes; that one is used. Takes behind it are logged as "not judged".

**Compact still-judge answers:** the still judge gives at most one issue per category, each with a reason of 80
characters or fewer, in 800 tokens. When an answer is cut off, every complete issue is kept (`judge_schema.salvage_issues`).

**Why both thinker and judge:** most failures come from the request, not the seed. The thinker prevents them; the judge catches what metrics cannot measure. In round 2, the shot 5 body rose while its area changed only 1.05x, and the shot 1 regrown part was a few pixels.

### The agent

`just auto` turns the thinker into an agent, so the owner is needed only to review the finished Short. Per shot it
runs a ReAct-style loop: look at the still and the results so far, pick one tool, read what happened, repeat.

![The agent loop](media/diagrams/agent.png)

- **The model chooses; the code rules.** `domain/agent/policy.py` decides which tools are allowed now:
  - the still is checked first;
  - a failing still can only be edited;
  - no GPU time is spent before a plan;
  - a still the checks passed is edited again only after a take fails on the subject's look (another look,
    changed shape, a head appeared); a motion failure (barely moves, too chaotic) only gets a new plan or another
    take, since those come from the prompt;
  - once the picked take passes the gate, the only choices are `finish` and `give_up`;
  - each tool has a budget (6 edits, 3 animate calls, 4 plans) and a shot has at most 16 steps.

  Each of these rules came from a wrong turn `just eval-agent` found: 3 of 8 right before them, 7 of 8 after.

  A tool that isn't allowed is refused, and the refusal goes into the history.
- **Tools report facts, not the model's claims.** Each tool sets the state the rules read (`still_ok`, `planned`,
  `clip_ok`).
- **Structured output, not free tool calls.** The next action is forced by a JSON Schema whose `tool` enum lists only
  the allowed tools. An 8B model keeps to an enum far better than to free-form tool calling, and the same request
  works on Ollama and on vLLM.
- **Memory is compact:** one line per step, plus the owner's keep-list (`"keep"` per shot in `animate.json`), the
  subject traits (`refs/subject.yaml`) and the thinker lessons.
- **One heavy model at a time:** the thinker unloads after every answer (`LLM_KEEP_ALIVE=0`) before Wan or Qwen-Edit
  loads.
- **Keep the good part of a bad take.** A label can keep aspects of a take (`--keep motion`; also `identity`,
  `composition`, `action`, `look`). When the picked take's motion is kept, the agent may not re-plan that shot.
  It fixes the still and re-animates with the same prompt and seed, which tends to move the same way.
  Preference pairs carry `rejected_keeps`, so a later DPO round doesn't learn against the kept aspect.
- **Its own eval:** `just eval-agent` replays known situations from `knowledge/agent_cases.yaml` and counts how
  often the thinker picks one of the expected tools. Each score goes to `logs/agent_scores.jsonl`, and it must not
  fall before a release. A case looks like this:
  `{id, project, shot, still_ok, planned, clip_ok, motion_seed, keep, history: ["1. animate() -> barely moves"], expect: [plan_motion], forbid: [...]}`. `forbid` lists words the
  instruction must not contain: in a pilot the agent copied one subject's description from a lesson
  into another subject's still edit, so lessons are now marked as coming from other subjects. Add a case whenever the owner finds the agent took a wrong turn.
- **Trait questions decide the subject:** with `refs/subject.yaml`, `check_still` asks the vision model one yes/no
  question per `must` and `never` trait, and keeps only the questions the reference picture itself answers right (on
  an animal subject the 8B model failed 3 of 5 `must` traits on the reference, and one `never` trait fired even on the real photo).
  "Ears standing straight up" flagged 8 of 9 wrong stills that the still judge and the DINOv2 likeness (which mostly
  sees colour) had passed. A still with a wrong trait fails; the likeness score is then only reported.
- **Edits start from the run's still:** each `edit_still` on a shot edits the still the run began with (kept as
  `edits/NN-agent-start.png`), with a new seed. Stacked edits drifted the colours and kept the wrong ears.
- **Edits change only the subject:** the edit is blended into the shot's original (`edits/NN-agent-origin.png`, the
  still before the agent's first edit), taking the subject in both
  pictures and the changes inside its original box (SAM 2.1 masks, `adapters/stills/edit_blend.py`). The scene keeps
  its original quality; a whole-picture edit drifted soft or grainy shot to shot. The full edit is kept as
  `edits/NN-agent-editN-full.png`; `blend_edits: false` in `refs/subject.yaml` turns blending off.
- **Scene quality is checked:** `check_still` compares the still's sharpness with its original's. Outside 1.5x either
  way, it blends the still into the original (kept whole as `edits/NN-whole-*.png`) and re-animates. A blend taking
  over half the picture marks a new still, which becomes the original.
- **One look per Short:** `style_shots` in `refs/subject.yaml` names the owner's look shots. `check_still` compares
  each still's saturation, warmth and line density with theirs (10% margin; fewer lines are fine). An off-look still
  climbs a ladder: colours matched to the look shots, then a redraw that repaints the shot's own scene (Picture 1: its still from before the first look rung, kept as
  `edits/NN-scene.png`; an older redraw had already replaced the scene in the later stills) in
  a look shot's style (Picture 2) with the reference subject (Picture 3), colours matched. The judge's findings reach it
  as one positive target the thinker writes (`polish`), and negated clauses are dropped (`positive`): named faults were
  drawn again. It keeps keeping the best of 3 seeds by trait questions, then the still judge (the scene shows its line), then
  the look. The ladder has its own limit, so the
  edit budget stays for the subject. A scene fault with the traits right, or 2 edits that leave a trait wrong,
  redraws the scene the same way, up to 2 times: a blended edit keeps the scene, so a wrong-era detail left by a redraw needs a
  new one. After both redraws, a scene edit keeps the whole edit as the shot's new original instead of blending. Once every rung is spent the look is reported only. Fitted on 9 owner-judged stills: all 9 right.
  CLIP and VGG style features scored the two look shots as far apart as off-look ones.
- **The agent animates at 576x1024** (`a14b-576`): the 480p profile morphed free hands between frames.
- **Words the traits rule out of motion are dropped:** `refs/subject.yaml` can list `avoid_in_motion` (such as
  `tail`); a plan's clause naming one is dropped. A lesson alone did not stop the 8B writing "short tail wags once",
  which grew a long tail.
- **A new plan is animated before the next plan:** the 8B re-planned three times in a row to fix a still detail that
  no motion prompt can fix.
- **The owner's keep outranks the judge:** on a shot with a `keep` list the owner has reviewed the scene, so the
  still judge's verdict is reported and the traits decide. A wrong trait gets an edit built in code from
  `refs/subject.yaml` (`subject_edit`); a free-form edit once moved a kept scene to another place. After a look redraw the
  scene is new, so the judge decides again.
- **A question line passes on a caption mismatch alone:** the hook asks; no picture shows a question, so the judge's
  caption mismatch on a line ending in `?` is reported only.
- **Traits decide the subject:** with trait questions, the still judge's `wrong_subject` is reported only. A judge
  called a dog with every trait right another breed on alternate checks. Escalation reads the last check's traits.
- **Trajectory store:** the runner owns the record of each attempt (one shot in one run). Every step is a row in
  `machine.db` `trajectory_steps`: run id, step number, tool, instruction, why, result, the still's sha and the ids of
  the model calls it made (their prompts, answers and stages are in the traces). It is written in one transaction
  with the shot's progress and its outbox event, so a killed run leaves every step written once. `agent_runs` holds
  each run's engine version and models. Rewards and the lake tables come next.
- **A stopped run carries on:** after every step a shot's budget spent, history, look tries and redraws go to
  `machine.db` (`shot_progress`); a killed run resumes them. A finished or given-up shot starts fresh.
- **An outbox for the continuity judge:** each new still, picked take and finished shot is appended to `machine.db`
  (`outbox`). A consumer reads past its high-water mark (`consumers`) and writes its `findings` and the new mark in
  one transaction, so a killed judge repeats nothing. An open finding fails the shot's still check; a new still
  closes it. A finding re-opens a shot at most twice per run, then goes to the owner.
- **Cheap paths first:** a shot whose picked clip still passes today's gate, against today's still, with no owner
  label against it, only needs a still check and `finish`.

### Runs on its own, better with every run (goal)

A user starts a Short; the agent runs every step until its checks say the Short is good enough, without asking. The
human reviews the result once, before it ships. Each run leaves the studio better for the next one.

- **No questions mid-run:** budgets end a shot as open (`logs/<topic>-open.md`), never as a prompt. A stopped run
  resumes at its last step (the saga in [deployment.md](deployment.md#many-requests-transactional-outbox)).
- **Good enough:** every shot passes the gate, the judge and its trait questions, within budget; the Short then
  renders.
- **Learning after each run** (`studio learn <topic>`, run by the agent at the end):

| From the run | Becomes | Kept when |
|---|---|---|
| Each shot's tool path and outcome | agent cases (`knowledge/agent_cases.yaml`, marked `by: agent`) | `eval-agent` holds |
| Every human label so far | re-learned gate and likeness thresholds (`learn_threshold`) | `eval-gate` recall holds, false alarms do not rise |
| A fault seen on 2+ shots | a lesson drafted by the thinker, `status: proposed` | both evals hold; then `active` |
| Picked vs rejected takes, kept aspects | preference pairs, training sets | label counts reach the fine-tune bar |
| Label counts per category | a fine-tune run (subject LoRA, judges) | the adapter beats the base on held-out shots |

- **Ground truth stays human:** agent outcomes train and propose; only human labels score the evals.

### The harness: work that moves into the loop

A review of one Short (2026-12-26) found that the developer, not the agent, did the work that made the Short
better: watching the render, tracing a defect to its cause, comparing shots, setting thresholds and choosing the next
strategy. Each becomes part of the loop.

![Two loops: shots, then the Short](media/diagrams/harness.png)

| Done by hand | In the loop | Decided by |
|---|---|---|
| Watching the rendered Short, comparing shots | **The Short loop.** After render, `review_short` checks across shots: one model profile, one look, one subject; each finding re-opens its shot with the reason. Two passes at most. | measured, per shot |
| Tracing "something explodes" to "a puff of dust" in the motion prompt | **Diagnose.** A defect at a time maps to its shot (timeline) and the clause that caused it; the clause becomes a proposed rule, checked against every past prompt and take. | rule vs past takes |
| Choosing a strategy when a tool fails ("repaint did not change the look") | **Strategy ladder.** Each fault type has ordered strategies (look: edit, redraw from a look shot, best of seeds); a tool that does not move its measure moves the shot to the next rung. The owner is not asked. | the measure moved or not |
| Setting a threshold from nine stills | **Checks are fitted, or report only.** Each check records the owner labels it was fitted on and its agreement with them; below the bar it reports and never blocks. A CLIP look check shipped with a hand-set threshold scored 0.77 between two stills in the same look. | owner labels |
| Re-applying a rule learned later to old takes | **Provenance.** Each take records its model profile, still, prompt and rule version; a take made under older ones is stale. | code |
| Owner notes by timestamp in chat | **Review by time.** `studio reject <topic> "0:05 the ground explodes" -c chaos` maps the time to the shot, writes the owner's label and starts the diagnosis. | owner |
| Fixing research failures from dry runs | **Traces become cases.** A failed step's state becomes an `agent_cases.yaml` case (`by: agent`), so the fix is kept by `eval-agent`. | evals |
| Fetching a model the measurements call for (VGG19 style features) | **Allowed.** Open, commercial-safe models only; the run reports what it fetched and why. | the facts |

Build order: provenance and the strategy ladder (look first), then `review_short`, then diagnose and review by time,
then fitted checks and traces to cases inside `studio learn`.

### The machine: research, production, publishing and analytics agents

Four agents move each topic through `idea → researched → scripted → produced → awaiting_review → scheduled →
published → measured`, or `failed`, one step per call of `studio machine`. State is in SQLite, so a stopped step resumes.

**Built now** (no YouTube, no network beyond research):

| Step | Moves | Does |
|---|---|---|
| `research` | idea → researched | ranks the backlog (`research`) and adds its top 3 new ideas |
| `script` | researched → scripted | the research agent writes the dossier, script, subject and upload pack |
| `produce` | scripted → produced | voice, stills, the per-shot agent, render, thumbnail; the result names open shots |
| `review` | produced → awaiting_review | produces again, then lists it in `logs/review-queue.md` once every shot finished |
| `publish` | awaiting_review → published | the `folder` target copies the Short, thumbnail and `upload.md` to `exports/<topic>/` |

- **Research agent** (`script` step, also `just new <topic> --write`): the open model picks each tool, and
  `domain/agent/policy.py` (`script_allowed`) allows them in order: `build_dossier` (era), `write_script`
  (`narration.txt`, `hook.txt`, `prompts.txt`, each line tied to dossier events in `era.json`), `lint_script`,
  `write_subject` (`refs/subject.yaml`, `subject.txt`), `package` (`upload.md`), `finish`.
  - `lint_script` = `era --check` (a sourced event per line, legends hedged), one prompt per line, and the packaging
    length and opening.
  - A failed lint means a rewrite. After the first draft and 3 rewrites the topic fails, with the lint errors.
  - It resumes from its files, writes the script and packaging lessons into its prompts, and logs each step to
    `logs/<topic>-script.jsonl`. `eval-agent` covers it with `agent: research` cases.
- **Production** (`application/machine/produce.py`, also `just make`): voice, then stills, then the per-shot agent,
  render and thumbnail.
  - Each sub-step is idempotent: it is skipped while its output is newer than its input (voice after
    `narration.txt`, stills after `prompts.txt`, the render after stills, clips and voice). A killed run resumes.
  - Stills are per line: `shots/NN.prompt` holds the hash of the line each still was drawn from. A reworded line
    moves only its still aside and draws it again. A still with no record and newer than `prompts.txt` is adopted.
    A shot with `keep` in `animate.json` is never redrawn; the run logs the skip.
  - The agent runs every shot first, then only shots open in `logs/<topic>-open.md` and shots whose picked take
    carries a fault label.
  - Good enough = every shot finished. `review` with open shots is a failed run: the topic stays in `produced` and
    fails after 3.
- **Review queue:** `logs/review-queue.md`, rewritten after every change (`just review-queue` prints it): each Short
  awaiting review, its path, the notes of earlier rejects to check again, and the commands.
  - `just approve <topic>`: the next `machine --once` publishes it.
  - `just reject <topic> "0:23 a third leg" -c limb_loss`: the same function as `just review` labels the take on
    screen (`"by": "human"`), and the topic goes back to `produced`; the next `review` redoes that shot.
- **Rules:** `domain/machine/states.py`: transitions, `next_step`, a daily budget per step, 3 failed runs per step;
  `Failed` (not built, budget spent) fails the topic at once.
  A target with no audience (`PUBLISH_TARGET=folder`, the default) skips `scheduled` and `measured`.
- **State:** `machine.db` in the workspace (`adapters/machine/store.py`). `topics` holds state, failed runs and
  approval. `steps` is append-only: one row per run, its end, result and error written once. Each move is one
  transaction and only from the expected state, so a re-run is idempotent. A killed run keeps an open row and runs
  again on the next call.
- **Use case:** `application/machine/run_machine.py` `run_once` runs the oldest topic's next step through injected
  `Step` callables (`ports.py`).
- **Commands:** `just machine --once`, `just machine --status`, `just machine --add <topic>`, `just review-queue`,
  `just approve <topic>`, `just reject <topic> "0:23 what is wrong" -c <category>`.
- **Every 15 minutes:** copy `tools/launchd/studio.machine.plist` to `~/Library/LaunchAgents/`, replace `WORKSPACE`
  with the workspace path, then `launchctl load ~/Library/LaunchAgents/studio.machine.plist`. launchd starts no
  second run while one is going, so a long `produce` blocks the next call.

![The four agents](media/diagrams/machine.png)

| Agent | Does | Learns from |
|---|---|---|
| Research | ranks topics, builds the dossier, writes and lints the script, packages title and description | views per topic feature, retention at 3 s |
| Production | voice, stills, the per-shot agent, render, thumbnail | owner labels, gate, judge, retention dips mapped to shots |
| Publish | uploads private to YouTube, schedules public after the owner approves | the channel's best posting hour |
| Analytics | pulls views, retention, likes and comments at 24 h, 72 h and 7 days | feeds `studio learn` |

Principles (after IBM Technology, "AI Trends 2027", 2026-12-21):
- **Specialised agents, one orchestrator, governance in code:** policy, budgets and the review gate are code.
- **Agent-native interface:** the studio is exposed as MCP tools; each call carries the agent's identity and scope.
- **Continual learning without forgetting:** trace, grade, update; every update replays old examples and passes the
  held-out evals of every earlier set.
- **Reliability per step:** 100 steps at 99% succeed 37% of the time, at 99.9% 90%. Checkpoint each step, compact
  context, and fix the least reliable step first (`eval-agent` reports it).
- **Discovery loop:** each harness change is a hypothesis, screened cheaply before full renders and publishing.
- **Trust is earned:** scoped permissions per agent; after a track record of approved Shorts the owner may relax
  review to a sample.
- **Fast, then slow:** metrics first, the 8B next, a larger open model only when the 8B is unsure.
- **Pairing:** the owner can edit any project file mid-run; the agent keeps the change.

### Context engineering: what goes into the thinker's and judge's prompt

After an hour of runs, a naive prompt fills with retries, old rules and unchecked labels. Each of the four ways a
long context fails has one fix, implemented in `src/nonsensical_studio/domain/llm/context.py` over the [data lake](data-lake.md):

| Failure | What happens | Fix |
|---|---|---|
| Poisoning | a wrong label or note keeps steering later calls | **validate**: only owner-confirmed labels become examples |
| Distraction | the history of retries crowds out the task | **compact**: one summary line per shot |
| Confusion | irrelevant lessons and tools | **curate**: lessons by role and shot tags, capped; the Read tool only |
| Clash | two versions of a rule or verdict | **prune**: the feature store keeps only current versions (SCD1) |

How each check is scored, the release criteria and what is watched when hosted: [evaluation.md](evaluation.md).

## 4. Timeline and transitions

Each narration line is one shot. Whisper word timings give each line's cue time. Shots meet in 0.4 s crossfades **centred on the narration cue**, so the picture changes exactly when the sentence does, and there is no black frame between shots.

- `domain/render/transitions.segment_seconds` gives each segment half a fade of overlap per neighbour, so the total length is unchanged.
- `domain/render/transitions.frames_for` picks the Wan clip length per shot: enough frames to cover the segment at no more than 1.5x slow-down, rounded to 4n+1 and clamped to 49–121.
- `adapters/render/ffmpeg_renderer.crossfade_graph` chains `xfade` filters at offsets `start_k - start_0 - fade/2`.
- `domain/render/captions.separate_captions` shows one caption at a time: each ends 0.05 s before the next starts; `just render` reports any overlap.

## 5. Project files

```
projects/<topic>/
  narration.txt   one line per shot
  prompts.txt     one image prompt per shot
  animate.json    motion prompt per shot, or {"prompt": ..., "checks": [...]} (no animal words when judge.txt says a body part is missing)
  shot_plans.json the thinker's proposals (approve, then copy into animate.json; `think --apply` writes them)
  subject.txt     what the gate tracks, e.g. "a white animal"
  judge.txt       project rules for the judge, e.g. "The subject is missing its head: any head is a defect"
  refs/subject.png  the one reference picture of the recurring subject: every identity check, edit and judge
                    compares against it. Make it from the research (a photo of the real animal), never from a
                    generated still: a reference with a long tail taught every check to accept a long tail.
  refs/subject.yaml its traits, read by the still and take judges: {must: [a short tail, ...], never: [a long tail]}
  fixes.json      caption spelling fixes
  shots/          stills and picks        (git-ignored media)
  takes/          NN/<key>-seedK.mp4 every take ever made (git-ignored), manifest.jsonl (committed)
  clips/          NN.mp4: copies of the picked takes that the renderer uses
  build/          renders                 (git-ignored)
```

Media files are not committed; only text, prompts and scores are.

**Data contracts:** each file format has a Pandera schema over a Polars frame in `models/<stage>/contracts.py`
(manifest events, `animate.json`, `era.json`, `refs/subject.yaml`, lessons, eval logs, worker JSON lines). Readers
and writers check it (`adapters/project/contract_files.py`); a bad row fails with its file, row and field.

## 6. Runtime on the Mac

| Step | Time | Memory peak |
|---|---|---|
| FLUX still, 4-bit | about 30 s | 18.6 GB |
| Wan 2.2, 121 frames at 704x1280, 40 steps | 35–60 min | 26.9 GB (swaps on 24 GB) |
| Clip scoring | about 30 s, plus 1–2 min for subject tracking (CPU) | about 3 GB |
| Final render | about 2 min | small |

A full 17-shot animated Short is an overnight job on one Mac. The hosting plan moves the Wan step to a rented GPU (an RTX 4090 at about $0.34/h does a take in a few minutes).
