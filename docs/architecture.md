# Architecture

Nonsensical Studio turns a history topic into a finished, fully animated YouTube Short on one Mac (M5 Pro, 24 GB), using only open models.

The core idea is **paint first, then animate**. Every shot is first made as a still that a human approves or edits (or, with `just auto`, that the still judge picks). Only then is it animated with image-to-video, and every animated take is scored by an automatic quality gate before it may be used.

## What this is
- **An inference-time harness.** The model weights never change. The thinker, prompt lint, best-of-N takes, metric gate and judge decide what gets asked for and which take is used. This is test-time compute with a verifier.
- **An eval of the verifier.** `just eval-gate` replays every human-labelled take through the gate and the judge before each batch, as a regression test against human judgement. Each run logs the judge's score per version (`logs/judge_scores.jsonl`) and keeps every disagreement with a human label as a fine-tuning opportunity (`datasets/finetune_opportunities.jsonl`).
- **Not post-training yet.** The labels and `datasets/preference_pairs.jsonl` are the bridge to it later (FLUX LoRA, Wan DPO).

## 1. Pipeline

```mermaid
flowchart LR
    T[Topic] --> S[Script<br/>narration.txt]
    S --> V[Voice<br/>Chatterbox]
    V --> W[Word timings<br/>faster-whisper]
    S --> P[Shot prompts<br/>prompts.txt]
    P --> I[Stills<br/>FLUX.1 schnell]
    I --> H{"Human approves<br/>or just auto, judge picks"}
    H -- edit --> E[Edit<br/>Qwen-Image-Edit]
    E --> H
    H -- approved --> TH[Thinker + prompt lint<br/>open model, see section 3]
    TH --> A[Animate<br/>Wan 2.2 TI2V-5B<br/>N takes per shot]
    A --> G{Metric gate<br/>then judge}
    G -- all takes fail --> TH
    G -- best usable take --> R[Render<br/>ffmpeg]
    W --> TL[Timeline<br/>shot = narration line]
    TL --> R
    M[Music<br/>ACE-Step 1.5] --> R
    R --> O[short-animated.mp4<br/>captions, crossfades,<br/>-14 LUFS]
    O --> HR{Owner review<br/>just review}
    HR -- labels --> EV[eval-gate<br/>+ lessons]
    EV --> LK[(Data lake<br/>just lake)]
    LK -- curated context --> TH
    LK -- curated context --> G
```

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

```mermaid
flowchart TB
    CLI["main.py + justfile<br/>(just shots / animate / render ...)"] --> APP

    subgraph APP[application: use cases]
        direction LR
        gs[generate_shots] ~~~ es[edit_shots] ~~~ an[animate_shots] ~~~ pt[plan_timeline] ~~~ rv[render_video] ~~~ bl[build_lake]
    end

    APP --> DOM
    subgraph DOM[domain: pure rules, unit tested]
        direction LR
        cq[clip_quality<br/>gate thresholds, best-of-N] ~~~ tr[transitions<br/>segment lengths, frame counts] ~~~ cap[captions] ~~~ sh[shots] ~~~ ctx[context, scd, retention, budget<br/>data lake rules]
    end
    DOM --> MOD[models: dataclasses<br/>ClipScore, Shot, Timeline, Word ...]

    APP --> PORTS
    subgraph PORTS[ports.py: interfaces]
        direction LR
        p1[ImageGenerator] ~~~ p2[ImageEditor] ~~~ p3[VideoAnimator] ~~~ p4[ClipScorer] ~~~ p5[VoiceSynthesizer] ~~~ p6[VideoRenderer] ~~~ p7[Lake]
    end

    PORTS -. implemented by .-> ADP
    subgraph ADP[adapters]
        direction LR
        a1[flux_mlx] ~~~ a2[qwen_edit] ~~~ a3[wan_animator] ~~~ a4[clip_scorer] ~~~ a5[chatterbox_voice] ~~~ a6[ffmpeg_renderer] ~~~ a7[delta_lance_lake]
    end
    a7 -->|S3 API| s3[(local S3 server now,<br/>R2 or S3 later)]

    a3 -->|subprocess| w1[wan_worker.py<br/>video-gen venv]
    a4 -->|subprocess| w2[clip_score_worker.py<br/>video-gen venv]
    a5 -->|subprocess| w3[chatterbox_worker.py<br/>chatterbox venv]
```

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
| `lake` | data lake tables, storage budget, feature groups, embeddings, model store |
| `explorer` | the lake explorer page and API, jobs, comparing versions of a Short |
| `project` | the project folder on disk, call timing |

`application/make_short.py` sits above the folders because it runs all the stages.

## 3. The learning loop: thinker → generate → gate → judge → human → eval

Video models drift toward what they expect: a headless chicken grows its head back, a body swells, a crowd loses arms, a still freezes. No single check catches all of it. So every shot passes through 5 layers, and every mistake a human finds becomes an eval case that the earlier layers must catch next time.

```mermaid
flowchart TD
    subgraph BEFORE["Before GPU time"]
        S[Approved still + narration line] --> T["① Thinker<br/>Qwen3-VL, sees the still<br/>just think"]
        L[(Lessons<br/>knowledge/lessons.yaml + prompt rules)] --> T
        T --> PL["Plan<br/>prompt, judge checks,<br/>still edit if needed"]
        PL --> H1{"Owner approves, or<br/>think --apply → animate.json"}
        H1 --> LINT["② Prompt lint<br/>domain/animation/prompt_rules.py<br/>refuses known-bad phrases"]
    end
    subgraph GEN["Generate and check (just animate)"]
        EG0["eval-gate must be green"] --> W
        LINT --> W["③ Wan 2.2 TI2V-5B<br/>seeds 1..N, FirstBlockCache"]
        W --> TK[("Take archive<br/>takes/NN/key-seedK.mp4<br/>manifest.jsonl, never deleted")]
        TK --> M["④ Metric gate<br/>clip_score_worker"]
        M -- problems --> R1[rejected, logged]
        M -- clean --> J["⑤ Judge<br/>Qwen3-VL looks at a contact sheet<br/>+ first vs last frame"]
        J -- "severity 3 issue" --> R2[rejected, logged]
        J -- pass --> P["Pick best<br/>aesthetic + sharpness + drift"]
        P --> C[clips/NN.mp4]
    end
    subgraph AFTER["Render, review, learn"]
        C --> RN["Render<br/>crossfades, captions, music"]
        RN --> HR["⑥ Owner review<br/>just review 'm:ss note' -c category"]
        HR --> LB[("Labels in manifest")]
        LB --> EV["⑦ just eval-gate<br/>every labelled bad take rejected?<br/>every good take passed?"]
        EV --> GR[docs/gate-results.md]
        LB --> PP[("datasets/preference_pairs.jsonl<br/>for a later Wan DPO")]
        EV -. "a miss: add a metric, judge rule or check" .-> M
        HR -. "new lesson" .-> L
    end
```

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
| regrowth | rise in strongly red pixels (comb, wattles) against frame 1 | a red head growing back |
| head | rise in CLIP zero-shot "chicken head" vs "headless chicken" | a white head growing back |
| drift | lowest CLIP similarity of any frame to the still | melting, the scene turning into something else |
| motion | mean Farnebäck optical flow at 256 px wide | chaos (> 3.0), frozen (< 0.05) |
| peak_motion | mean over frames of the 99th percentile of flow | frozen shots where nothing really moves (< 0.3; shot 8 scored 0.25) |
| aesthetic | LAION aesthetic predictor on CLIP ViT-L/14 | ranking |
| sharpness | Laplacian variance relative to the still | ranking |
| grow / shrink | subject found with OWLv2 (`subject.txt`), tracked with SAM 2.1 tiny; mask area vs frame 1 | morph (1.81x), sinking (0.14x); a real wing flap stays at 1.5x |
| identity_drop | DINOv2 crop of the tracked subject in the first, middle and last frame vs `refs/subject.png`; fall from frame 1; only measured when the project has that reference | the subject turning into another look (ears changing shape: 0.36; good takes 0.00-0.15; against its own still, a headless chicken's good takes fell 0.3-0.5) |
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

**Why both thinker and judge:** most failures come from the request, not the seed. The thinker prevents them; the judge catches what metrics cannot measure. In round 2, the shot 5 body rose while its area changed only 1.05x, and the shot 1 beak was a few pixels.

### The agent

`just auto` turns the thinker into an agent, so the owner is needed only to review the finished Short. Per shot it
runs a ReAct-style loop: look at the still and the results so far, pick one tool, read what happened, repeat.

```mermaid
flowchart TD
    S["Shot state<br/>still, line, keep-list, history"] --> D["Thinker (Qwen3-VL-8B)<br/>picks the next tool<br/>JSON Schema: allowed tools only"]
    P[["policy.py<br/>allowed tools, budget, step cap"]] --> D
    D --> C{tool}
    C -->|check_still| T1["Still judge + likeness to refs/subject.png"]
    C -->|edit_still| T2["Qwen-Image-Edit, reference attached,<br/>keep-list; original kept"]
    C -->|plan_motion| T3["Motion prompt + checks,<br/>past the prompt lint"]
    C -->|animate| T4["Wan 2.2 takes → metric gate<br/>(identity drop, motion, shape)"]
    T1 & T2 & T3 & T4 --> R["Result in one line<br/>→ history, logs/&lt;topic&gt;-agent.jsonl"]
    R --> S
    C -->|finish| F["Shot done"]
    C -->|give_up / budget spent| O["logs/&lt;topic&gt;-open.md<br/>for the owner"]
    F & O --> RN["Render + thumbnail → owner review"]
```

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
  instruction must not contain: in a pilot the agent copied a headless chicken's "white feathered figure" from a lesson
  into a dog's still edit, so lessons are now marked as coming from other subjects. Add a case whenever the owner finds the agent took a wrong turn.
- **Trait questions decide the subject:** with `refs/subject.yaml`, `check_still` asks the vision model one yes/no
  question per `must` and `never` trait, and keeps only the questions the reference picture itself answers right (on
  a dog subject the 8B model failed 3 of 5 `must` traits on the reference, and "boxer face" fired even on the real photo).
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
- **The agent animates at 576x1024** (`a14b-576`): the 480p profile morphed free hands between frames.
- **Words the traits rule out of motion are dropped:** `refs/subject.yaml` can list `avoid_in_motion` (such as
  `tail`); a plan's clause naming one is dropped. A lesson alone did not stop the 8B writing "stub tail wags once",
  which grew a long tail.
- **A new plan is animated before the next plan:** the 8B re-planned three times in a row to fix a still detail that
  no motion prompt can fix.
- **The owner's keep outranks the judge:** on a shot with a `keep` list the owner has reviewed the scene, so the
  still judge's verdict is reported and the traits decide. A wrong trait gets an edit built in code from
  `refs/subject.yaml` (`subject_edit`); a free-form edit once moved a kept scene to another place.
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

### The machine: research, production, publishing and analytics agents (design)

Four agents move each topic through `idea → researched → scripted → produced → awaiting_review → scheduled →
published → measured`, one step per call of `studio machine`. State is in SQLite, so a stopped step resumes.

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
  animate.json    motion prompt per shot, or {"prompt": ..., "checks": [...]} (no "bird" words for Mike)
  shot_plans.json the thinker's proposals (approve, then copy into animate.json; `think --apply` writes them)
  subject.txt     what the gate tracks, e.g. "a white chicken"
  judge.txt       project rules for the judge, e.g. "Mike is HEADLESS"
  refs/subject.png  the one reference picture of the recurring subject: every identity check, edit and judge
                    compares against it. Make it from the research (a photo of the real animal), never from a
                    generated still: a reference with a long tail taught every check to accept a long tail.
  refs/subject.yaml its traits, read by the still and take judges: {must: [a stub tail, ...], never: [a long tail]}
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
