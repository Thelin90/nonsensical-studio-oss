# How we know it works

![How quality is checked](media/diagrams/evaluation-overview.png)

The studio makes Shorts with frozen open models. It does not trust any one of them: every step is checked by
something else, and every check is itself measured against human labels. This page explains how quality is shown
before a release, and how it will be watched once the studio runs for other people.

## 1. What can go wrong, and what catches it

| Risk | Example | Caught by | Its eval |
|---|---|---|---|
| A wrong fact or era detail | insignia of the wrong colour for the army and year | era dossier with sources; still judge | `just era --check`; `just judge-stills --labels` |
| A still that misses its line | the line names a bite, the picture shows none | still judge | `just judge-stills --labels` |
| Another-looking subject | a long tail on an animal with a short tail | likeness to `refs/subject.png`; subject traits | `just stills-check` (threshold learned from labels) |
| A prompt known to fail | "stands upright" swells a body | prompt lint | unit tests in `tests/domain/animation` |
| A broken take | frozen, melting, a head growing back, the subject changing look | metric gate; take judge | `just eval-gate` |
| A wrong turn by the agent | re-planning a take that passed; editing a still to fix motion | policy rules in code | `just eval-agent` |
| A Short with stills left in it | a shot over 2 s plays as a picture | coverage gate at render | unit tests |
| Anything else | | the owner's review | becomes a label, then a check |

## 2. Ground truth

- **Only human labels count.** A take, a still or an agent step is "right" only because a person said so (`just review`,
  `just stills-check --label`, an agent case). Labels written by a model are never treated as ground truth or training data.
- **Every review note becomes an eval case:**
  1. label it;
  2. make the matching eval catch it (a metric, a judge lesson, a policy rule or an agent case);
  3. only then generate again.

  The eval sets grow from real mistakes, not invented ones.
- **Partial labels:** a take can be wrong overall but keep one good aspect (`--keep motion`). That aspect is never used
  as a negative example.
- **Held out for training:** when a judge or model is fine-tuned on the labels, a test split it never sees is kept,
  and the tuned version must beat the current one on it before it is used.

## 3. Every check is scored

| Check | Score | Logged to |
|---|---|---|
| Still judge | faults caught, false alarms on good stills | `logs/judge_scores.jsonl` |
| Metric gate + take judge | every explicitly labelled bad take rejected, every good one passed | `docs/gate-results.md` (in the workspace), `logs/judge_scores.jsonl` |
| Agent | share of known situations where it picks a right next tool | `logs/agent_scores.jsonl` |
| Disagreements | every case where a judge disagrees with a label | `datasets/finetune_opportunities.jsonl` |

A score is kept per version: the version is a hash of the prompt, rules and model. A change that lowers a score
shows up as a new line with a lower number, never as a silent change.

## 4. Release criteria (before a tag)

1. `just check` is green: lint, types, unit tests with fakes, exact pins, the changelog entry.
2. `just eval-gate` is green: every explicit label is called right.
3. No judge or agent score is lower than the last release's on the same labels.
4. **Regression Short:** `just auto` on a reference project with its stills fixed, watched by a person. It must not
   be worse than the last release's render.
5. A changelog entry of at most 50 words, also used as the tag message.

## 5. When it runs for other people

The same loop, with more watching:

- **Every Short is reviewed by a person before it is published.** The gate and the judges filter; they do not approve.
- **Per-run report:** the shots the agent left open (`logs/<topic>-open.md`), and every step in the trajectory store
  (`studio trajectory <topic> --shot N` replays it).
  An open shot goes to a person, not into the Short.
- **Drift:** watch the distribution of gate scores and judge verdicts per model version. A shift with no code change
  means a model or input changed.
- **Failures become cases:**
  - a bad take a reviewer catches becomes a label in `eval-gate`;
  - a wrong agent step becomes an agent case;
  - both block the next release until they are caught.
- **Pinned everything:** exact package versions and a lock file; models by name and tag. An update arrives as one tested
  change. Rolling back means installing the previous tag.
- **Budgets in code:** steps and GPU calls per shot are capped by the agent's policy, so a confused model cannot run up
  time or cost.

## 6. Known limits

- The open 8B take judge doesn't yet pass `eval-gate`, so the metric gate and the human decide on takes.
- Mask jitter (parts changing shape) is measured but not gated: it doesn't yet separate good takes from bad ones.
- The subject likeness score depends on pose, so its threshold is learned from labels, not fixed.
- The agent's choices are measured on a small set of cases. Treat its score as a regression signal, not a promise.
