# How We Know It Works

![How quality is checked](media/diagrams/evaluation-overview.png)

The studio makes Shorts with frozen open models, and we do not trust any single one of them. Every step is checked by
something else, and every check is itself measured against human labels. In this doc I show how we prove the quality
before a release, and how we will watch it once the studio runs for other people.

# What Can Go Wrong, And What Catches It

| Risk | Example | Caught by | Its eval |
|---|---|---|---|
| A wrong fact or era detail | insignia of the wrong colour for the army and year | era dossier with sources, still judge | `just era --check`, `just judge-stills --labels` |
| A still that misses its line | the line names a bite, the picture shows none | still judge | `just judge-stills --labels` |
| A subject that looks different | a long tail on an animal with a short tail | likeness to `refs/subject.png`, subject traits | `just stills-check` |
| A prompt known to fail | "stands upright" swells a body | prompt lint | unit tests in `tests/domain/animation` |
| A broken take | frozen, melting, a head growing back | metric gate, take judge | `just eval-gate` |
| A wrong turn by the agent | editing a still to fix motion | policy rules in code | `just eval-agent` |
| A Short with stills left in it | a shot over 2 s plays as a picture | coverage gate at render | unit tests |
| Anything else | | the owner's review | becomes a label, then a check |

# Ground Truth

Only human labels count. A take, a still or an agent step is right only because a person said so (`just review`,
`just stills-check --label`, an agent case). A label written by a model is never ground truth or training data.

Every review note becomes an eval case, in this order:

1. Label it.
2. Make the matching eval catch it: a metric, a judge lesson, a policy rule or an agent case.
3. Only then generate again.

That way the eval sets grow from real mistakes, not made-up ones.

* A take can be wrong overall but keep one good part (`--keep motion`). That part is never used as a negative example.
* When we fine-tune a judge or a model on the labels, we keep a test split it never sees, and the tuned version must
  beat the current one on it before we use it.

# Every Check Is Scored

* **Still judge**: faults caught and false alarms on good stills, logged to `logs/judge_scores.jsonl`.
* **Metric gate and take judge**: every labelled bad take rejected and every good one passed, in
  `docs/gate-results.md` (in the workspace) and `logs/judge_scores.jsonl`.
* **Agent**: the share of known situations where it picks a right next tool, in `logs/agent_scores.jsonl`.
* **Disagreements**: every case where a judge disagrees with a label goes to `datasets/finetune_opportunities.jsonl`.

We keep a score per version, and the version is a hash of the prompt, the rules and the model. So a change that
lowers a score shows up as a new line with a lower number, never as a silent change.

# Before A Release

1. `just check` is green: lint, types, unit tests with fakes, exact pins and the changelog entry.
2. `just eval-gate` is green: every explicit label is called right.
3. No judge or agent score is lower than the last release's on the same labels.
4. A regression Short: `just auto` on a reference project with its stills fixed, watched by a person. It must not be
   worse than the last release's render.
5. A changelog entry of at most 50 words, which is also the tag message.

# When It Runs For Other People

The same loop, with more watching:

* A person reviews every Short before it is published. The gate and the judges filter, they do not approve.
* Each run reports the shots the agent left open (`logs/<topic>-open.md`) and every step in the trajectory store.
  An open shot goes to a person, not into the Short. To replay one:

```bash
just trajectory <topic> --shot N
```

* **Drift**: we watch the gate scores and judge verdicts per model version. A shift with no code change means a model
  or an input changed.
* **Failures become cases**: a bad take a reviewer catches becomes a label in `eval-gate`, and a wrong agent step
  becomes an agent case. Both block the next release until they are caught.
* **Everything pinned**: exact package versions and a lock file, models by name and tag. An update arrives as one
  tested change, and rolling back means installing the previous tag.
* **Budgets in code**: the agent's policy caps the steps and GPU calls per shot, so a confused model cannot run up
  time or cost.

# Known Limits

* The open 8B take judge does not pass `eval-gate` yet, so the metric gate and the human decide on takes.
* Mask jitter (parts changing shape) is measured but not gated, since it does not separate good takes from bad ones yet.
* The subject likeness score depends on the pose, so its threshold is learned from labels instead of fixed.
* The agent's choices are measured on a small set of cases. Treat its score as a regression signal, not a promise.
