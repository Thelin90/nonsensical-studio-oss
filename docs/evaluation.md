# How We Know It Works

![How quality is checked](media/diagrams/evaluation-overview.png)

# In Short

* Every check is scored against labels from human reviews, per version.
* `just eval-gate` replays every labelled take, `just eval-agent` every agent case.
* A release needs both green, and no score lower than the last release.
* A new review note becomes a label first, then a check that catches it.

The studio makes Shorts with frozen open models, and we check every step with something else. Each check is in turn
measured against the labels from my reviews. Here I show how we prove the quality before a release, and how we will
watch it once the studio runs for other people.

# What Can Go Wrong

| Risk | Example | Caught by | Its eval |
|---|---|---|---|
| A wrong era detail | insignia of the wrong colour for the year | era dossier, still judge | `just era --check`, `just judge-stills --labels` |
| A still that misses its line | the line names a bite, the picture shows none | still judge | `just judge-stills --labels` |
| A subject that looks different | a long tail on an animal with a short tail | trait questions, likeness | `just stills-check` |
| A prompt known to fail | "stands upright" swells a body | prompt lint | unit tests |
| A broken take | frozen, melting, a head growing back | metric gate, take judge | `just eval-gate` |
| A wrong turn by the agent | editing a still to fix motion | policy rules | `just eval-agent` |
| A Short with stills left in it | a shot over 2 s plays as a picture | coverage gate | unit tests |

Anything else is caught in my review, and then it becomes a label and a check.

# Where The Labels Come From

The evals are scored on labels a person gave (`just review`, `just stills-check --label`, agent cases from a review).
A judge or the agent also writes labels and cases, marked `by: agent`. Those go into the agent cases and the training
sets once `eval-agent` and `eval-gate` still hold, but they never score an eval themselves.

Every review note goes the same way.

1. Label it.
2. Make the matching eval catch it, with a metric, a judge lesson, a policy rule or an agent case.
3. Then generate again.

A take can be wrong overall and still keep one good part (`--keep motion`), and that part is never used as a negative
example. When we fine-tune on the labels, a held-out split decides whether the tuned version replaces the current one.

# Every Check Is Scored

* The still judge logs faults caught and false alarms to `logs/judge_scores.jsonl`
* The gate and take judge log every labelled take called right or wrong to `docs/gate-results.md`
* The agent logs how often it picks a right next tool to `logs/agent_scores.jsonl`
* Every disagreement with a label goes to `datasets/finetune_opportunities.jsonl`

Each score is kept per version, a hash of the prompt, rules and model, so a drop shows up as a new line with a lower
number.

# Before A Release

1. `just check` is green.
2. `just eval-gate` calls every explicit label right.
3. No judge or agent score is lower than the last release's on the same labels.
4. `just auto` on a reference project is watched by a person and is not worse than the last release.
5. A changelog entry of at most 50 words, which is also the tag message.

# When It Runs For Other People

* A person reviews every Short before it is published.
* Each run reports its open shots (`logs/<topic>-open.md`) and every step, which you replay with
  `just trajectory <topic> --shot N`.
* We watch gate scores and judge verdicts per model version, since a shift with no code change means a model or an
  input changed.
* A bad take a reviewer catches becomes a label, a wrong agent step becomes a case, and both block the next release.
* Packages and models are pinned, so rolling back means installing the previous tag.
* The agent's policy caps steps and GPU calls per shot.

# Known Limits

* The open 8B take judge does not pass `eval-gate` yet, so the gate and I decide on takes.
* Mask jitter is measured but not gated, since it does not separate good takes from bad ones yet.
* The likeness score depends on pose, so its threshold is learned from labels.
* The agent is measured on a small set of cases, so treat its score as a regression signal.
