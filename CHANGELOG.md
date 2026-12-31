# Changelog

One entry per release tag, newest first, at most 50 words each (a test checks it). Install a tag with
`nonsensical-studio @ git+https://github.com/Thelin90/nonsensical-studio-oss@vX.Y.Z`. Releases move in patch steps;
1.0.0 comes with the first Short the studio makes good enough to publish on its own.

## Unreleased
Each agent step keeps its state summary, action, propensity, shaped reward and GPU minutes in `machine.db` and the lake. `studio learn` adds my terminal reward per attempt from my labels.

A Thompson sampling bandit can choose the fix and the seed count for a failing still with `BANDIT=1`, starting from the hand ladder. `just bandit <topic>` compares it with the ladder by IPS. The default stays the ladder.

## v0.7.23
`just auto` holds off idle sleep for the length of a run where `caffeinate` exists. A run had paused two and a half hours while the machine slept.

## v0.7.22
A still showing another individual gets its swap before any look rung. A colour match had spent a step on a still that kept the wrong animal.

## v0.7.21
The main character bar is fitted on my `same_subject` and `other_subject` labels, 0.78 when they overlap. For a real subject the research agent gathers open-licence pictures (public domain, CC0, CC BY) from Wikimedia Commons into `refs/real/`, each logged with source and licence.

## v0.7.20
The subject shots are checked against their frozen copies too, so a look redraw of an approved shot keeps the approved animal.

## v0.7.19
A still that shows another individual after its swaps ends open for review. Blended edits had spent two more 28 minute steps on it, keeping only 3 to 5% of a new animal.

## v0.7.18
A look redraw replaces the still only when a seed beats it, and starts from the swapped still. A redraw from the old scene had undone a swap that matched the main character at 0.81.

## v0.7.17
Still edits run on Qwen-Image-Edit-2511. A still showing another individual gets a swap that paints the main character in from the subject crop and keeps the scene, best of 3 seeds by likeness. 2509 swapped at 0.33 with colour noise, 2511 at 0.60 clean.

## v0.7.16
Edits and redraws draw the main character from a crop of the frozen subject shot, since a redraw given the whole shot kept its own animal. `just workers` builds the worker venvs from pinned uv locks. The lake gets `brz_trajectory_step`.

## v0.7.15
A still showing another individual than the main character goes straight to a redraw, since a blended edit kept only 3 to 5% of the new animal and two edits were wasted per shot. This release also carries v0.7.14's version bump, which that tag missed.

## v0.7.14
A subject edit says each fix once and only positively, since repeated checks stacked the same repaint line and an unmatched trait went in as words to draw. The explorer drops three job routes the page never called.

## v0.7.13
The main character check measures DINOv2 likeness of the animal crop to the subject shots (bar 0.78, from 9 owner-judged stills), since the vision model called every animal the same. `same_threshold` overrides the bar.

## v0.7.12
Each never-show rule of a line's era brief becomes its own yes/no question on the still, so a wrong uniform fails the check and goes to a redraw. Rules that fire on the owner's look shots are dropped as misfires.

## v0.7.11
The same-individual check's docstring and docs say what it catches in generic words.

## v0.7.10
One main character throughout. `subject_shots` names the owner's approved subject shots, frozen in `refs/`. Every other still is asked whether it shows that same individual, coat, legs and markings included, and edits and redraws draw the animal from the frozen shot.

## v0.7.9
The explorer serves its read-only routes as MCP tools at `/mcp` (FastAPI 0.169 `app.mcp()`), so a coding agent reads the lake, every take's verdicts and the agent's trajectory directly. The docs are hardware-generic.

## v0.7.8
A look redraw now carries the shot's narration line, so it keeps the moment the line tells. One helper runs every heavy model. The docs are in the owner's voice, with the trajectory store, the hexagon, silver as the feature store, `AGENTS.md` and `llms.txt`.

## v0.7.7
A look redraw starts from the shot's still from before its first look rung, kept as `edits/NN-scene.png`: the later stills already held another shot's scene from an older redraw.

## v0.7.6
A memory budget: Wan, Qwen-Edit and FLUX start only when they fit, unloading the vision model first, which otherwise stays warm. Every model call records its swap. `just perf` and `just trajectory` show where time goes and what the agent did.

## v0.7.5
A trajectory store: every agent step is recorded in machine.db with its run, engine, models, the still's sha and its model calls, together with the shot's progress. `just trajectory <topic>` replays it.

## v0.7.4
Every model call's trace records its stages: model load, prompt reading and answer writing for the vision model, denoising for image edits. They show where a run's time goes.

## v0.7.3
The thinker's and the era researcher's prompts use H3's labelled sections. Motion prompts follow Wan's image-to-video formula, motion then camera. Edit instructions say what the picture shows.

## v0.7.2
A scene edit with the subject's traits right keeps the whole edit: a blend kept the wrong-era detail it was meant to remove.

## v0.7.1
A look redraw repaints the shot's own scene in a look shot's style, so it keeps the line. The judge's findings reach the image editor as one positive target: a negated fault was drawn again.

## v0.7.0
A scene fault on a still with the right traits is redrawn at once. Saved queries live in the lake with history. Docker Desktop and Helm start the lake store and explorer. docs/research.md lists the papers behind the judges and agent.

## v0.6.14
The agent drops Chinese the 8B slips into an edit instruction. machine.db gains an outbox, consumer marks and findings: an open finding fails a still check, the base for the continuity judge.

## v0.6.13
A scene fault left by a redraw gets a second redraw instead of a blended edit. Agent progress lives in machine.db (WAL), ready for the continuity judge.

## v0.6.12
A stopped run carries on each shot where it was: budget spent, history, look tries and redraws are saved after every step.

## v0.6.11
An edit follows the last check: wrong traits get the edit built from the traits, otherwise the thinker's scene fix goes through.

## v0.6.10
A redraw avoids what the still judge found on the last check, as well as the traits seen wrong.

## v0.6.9
Redraws made before v0.6.3 count as new scenes, so the still judge decides them; two edits that leave the scene failing escalate to a redraw.

## v0.6.8
With trait questions, the traits decide the subject and the judge's wrong_subject is reported only. Escalation reads the last check's traits.

## v0.6.7
A question line's still passes when caption mismatch is the judge's only finding: no picture shows a question.

## v0.6.6
A redraw takes the subject from the reference picture and names the traits seen wrong on the shot.

## v0.6.5
Two subject edits that leave a trait wrong escalate to a scene redraw, the best of three seeds.

## v0.6.4
A look redraw keeps the line: seeds are ranked by traits, the still judge, then the look, and a redrawn scene is judged again. fix-stills goes, replaced by the agent; fixtures are neutral.

## v0.6.3
A look redraw keeps the best of three seeds and leaves the edit budget for the subject. A give-up names its reason, and publishing writes a preview GIF.

## v0.6.2
One look per Short by palette: an off-look still gets its colours matched, then is redrawn from a look shot. The CLIP look check is gone, and the harness review plans the next loop work.

## v0.6.1
A shot whose motion prompt trips a rule learned since its take is planned and animated again.

## v0.6.0
The machine writes and produces: a research agent turns a topic into a sourced script, subject and upload pack, then
produce and the review queue follow. The agent keeps one look and one model across a Short, and the head check is
generic.

## v0.5.1
Comment and recipe examples name no past project.

## v0.5.0
The `machine` command moves topics from idea to export, with `approve` and `reject`. Workers run on any GPU or CPU,
batch through DataLoader, and score takes 2.4x faster. Stills lose stray signatures. The engine is generic: a
missing body part is guarded when `judge.txt` says "missing". About 1,400 lines compacted.

## v0.4.4
Still edits blend into the shot's original still, so only the subject changes. `check_still` restores the scene of
a still whose sharpness drifted 1.5x from its original. The agent animates with `a14b-576`, a sharper profile with
steadier hands.

## v0.4.3
Motion plans drop clauses naming a word in `refs/subject.yaml` `avoid_in_motion`, such as `tail`. A clip older than
its still no longer counts as passing, so a re-edited still is animated again.

## v0.4.2
Still edits start from the run's still and name the exact fix for every wrong trait seen. The planner reads the
keep list, and a new plan is animated before the next one. A tool error is one failed step; a Wan take stops after
three hours.

## v0.4.1
`check_still` asks one yes/no question per trait in `refs/subject.yaml`, kept when the reference answers it right.
Wrong traits get an edit built from the traits; a shot with a `keep` list keeps its scene. Agent cases can forbid
words. A `pick` moves its take to the named shot.

## v0.4.0
`just auto` runs each shot as an agent: the thinker picks the next tool, and code rules and budgets bound it.
`just eval-agent` scores its choices. Takes gain an identity check against `refs/subject.png`, and labels can keep a
good aspect (`--keep motion`). The judge stops at the first passing take.

## v0.3.8
The metric gate's `min_shrink` can be set per shot in `animate.json`, for a subject that goes partly behind someone
(a dog tugging a man's trousers) without changing shape.

## v0.3.7
Every dependency is pinned with `==` and `uv.lock` pins the rest; setup and CI install the lock frozen. Updates
arrive as weekly Dependabot PRs, one package each, tested and merged by hand. FastAPI and uvicorn move to the
`explorer` extra.

## v0.3.6
Optional voice clean-up: the cloned narration runs through DeepFilterNet3 (MIT / Apache 2.0) in its own venv,
removing the echo and noise floor of the voice sample. The raw take is kept.

## v0.3.5
The autopilot (`just auto`) decides takes with the metric gate only; the open take judge stays off until it passes
`just eval-gate`.

## v0.3.4
The autopilot drops a motion-prompt clause the lint flags as risky, or plans again from the original prompt, and
skips shots that have no plan.

## v0.3.3
The autopilot learns from earlier runs: it never replaces a still the owner labelled good, re-plans when the lint
blocks a plan, and applies the thinker's prompt and checks but not its gate.

## v0.3.2
`just auto` makes a Short end to end on the Mac. Judge scores are tracked per version, and every disagreement with an
owner label is kept as a fine-tuning opportunity. Fairer still judge on caption mismatches.

## v0.3.1
Simpler code: stateless adapters are plain functions, every port lives in one `ports.py`, and the README explains the
architecture.

## v0.3.0
Open models only: the judges, thinker, era dossier and research run on Qwen3-VL-8B through Ollama, with Wikipedia and
Wikidata as sources. No Claude or vidIQ calls. PR checks (lint, types, tests) and contribution rules.

## v0.2.0
The engine becomes an installable package, grouped by pipeline stage, so a private workspace can pin it by tag.
