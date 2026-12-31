# Research Behind The Harness

Here I collect the papers and guides behind our choices, each with the number that matters and what we take from it.
If your PR adds a design choice, please add its row.

# In Short

* Crop the subject before any identity comparison.
* A judge blocks only once it agrees with human labels.
* One schema-constrained call per model answer.
* Prompts follow each model's own guide, positive and without negatives.

# Subject Consistency Across Shots

| Source | Number | What we take |
|---|---|---|
| [ViStoryBench](https://arxiv.org/abs/2505.24862) (CVPR 2026) | character identity across shots and within a clip, plus a character count | report both per Short, and count "exactly one subject" |
| [Mind-the-Glitch](https://arxiv.org/abs/2509.21989) (NeurIPS 2025) | a local match beats global CLIP and DINO at finding inconsistencies | crop the subject before any comparison |
| [Multi-subject stress test](https://arxiv.org/abs/2603.26078) (2026) | global CLIP metrics miss local identity | the same, crop first |
| [DreamBooth](https://arxiv.org/abs/2208.12242) (CVPR 2023) | DINO tracks subject fidelity better than CLIP-I | DINO on the crop as the baseline, blocking only once it agrees with labels |
| [DreamSim](https://arxiv.org/abs/2306.09344) (NeurIPS 2023) | 96.2% agreement with humans vs 94.6% for DINO | a candidate measure, if its licence allows |
| [VideoGen-of-Thought](https://arxiv.org/abs/2412.02259) (NeurIPS 2025) | face identity across shots | a head-crop identity score |
| [MegaDescriptor](https://arxiv.org/abs/2311.09118) | re-identifying individual animals | not used, the checkpoint is CC BY-NC 4.0 |

# Judges

| Source | Number | What we take |
|---|---|---|
| [Davidsonian Scene Graph](https://arxiv.org/abs/2310.18235) (ICLR 2024) | atomic yes/no questions in a graph, where a "no" skips its children | trait checks as a small question graph |
| [Is your video language model a reliable judge?](https://arxiv.org/abs/2503.05977) (2025) | weaker judges of stronger generators are unreliable | an 8B judge blocks only at 85% agreement and 10% false alarms or better |
| [VideoGen-Agent](https://arxiv.org/abs/2609.24997) (2026) | a strong judge matched the human majority on 92.0% of 600 pairs | our bar sits below a frontier judge's |
| [Gaming the Judge](https://arxiv.org/abs/2601.14691) (2026) | persuasive reasoning raised false positives by up to 90% | evidence must name a region of the picture |

# Agent Loop

| Source | Number | What we take |
|---|---|---|
| [Less Is More](https://arxiv.org/abs/2604.21746) (2026) | small models fail schemas in 35–47% of attempts | a schema for every call, judges stay single calls |
| [Retry, Repeat or Quit](https://arxiv.org/abs/2612.08648) (2026) | Qwen3-8B scores 93.8% with native tool calls vs 75.0% with JSON in the prompt | native tool calling is next for the agent |
| [VQQA](https://arxiv.org/abs/2603.12310) (2026) | VLM critiques as prompt feedback, +8.43% on VBench2 | a judge's findings go back to the agent |
| [VISTA](https://arxiv.org/abs/2510.15831) (CVPR 2026) | a critique and rewrite loop wins 60% of pairs | the same shape, plan, generate, critique, rewrite |

# Learning The Strategy

| Source | Idea | What we take |
|---|---|---|
| Sutton and Barto, Reinforcement Learning 2nd ed., 2.5 | recency-weighted averages track a nonstationary problem | evidence fades by 0.95 per update |
| Sutton and Barto, 17.2 | options are temporally extended actions | each rung is an option that runs until the next still check |
| Sutton and Barto, 17.3 | a k-th order history serves as an approximate state | `agent_state` summarises tries, likeness and budgets |
| Sutton and Barto, 17.4 | rewards for subgoals can steer the agent away from the goal, so guidance belongs in the initial value estimate (eq. 17.11) | the ladder lives in the prior, and the bandit learns from outcomes, never from the shaped reward |
| [ToolRL](https://arxiv.org/abs/2504.13958) (2025) | fine-grained rewards for tool choice and parameters train tool use better than outcome alone | a shaped step reward next to the terminal one |
| [Optimizing Life Sciences Agents in Real-Time using Reinforcement Learning](https://arxiv.org/abs/2512.03065) (2025) | an agent learns its strategy choices online from its own runs | Thompson sampling over the fix options |
| [On the Importance of Uncertainty in Decision-Making with Large Language Models](https://arxiv.org/abs/2404.02649) (2024) | Thompson sampling with uncertainty estimates beats greedy choice in contextual bandits | Beta posteriors, a strong ladder prior, IPS before the switch |

# Prompting

* The [H3 prompt-writing skill](https://github.com/MiniMax-AI/MiniMax-H3/tree/main/skills/h3-prompt-writing) gave us
  labelled sections (`task`, `inputs`, `output`) for the thinker and the era researcher. H3 judge templates moved the
  still judge from 21/22 faults caught and 3/3 false alarms to 18/22 and 2/3, and the take judge from 21/28 and 4/5 to
  26/28 and 5/5, so neither judge switches yet.
* [Qwen-Image-Edit-2511](https://huggingface.co/Qwen/Qwen-Image-Edit-2511), like 2509, takes 1 to 3 pictures named by position and
  a blank negative prompt. A redraw sends the scene, the look and the subject as Pictures 1, 2 and 3.
* [Qwen3-VL](https://github.com/QwenLM/Qwen3-VL) labels input pictures "Picture N" and gives boxes as 0–1000
  coordinates, which we use for the subject crop.
* The [Black Forest Labs guide](https://docs.bfl.ml/guides/prompting_summary) says no negative prompts, so we drop
  negated clauses from still prompts.
* The [Alibaba video prompt guide](https://help.aliyun.com/en/model-studio/text-to-video-prompt) says image-to-video
  prompts are motion plus camera. So the thinker writes one motion with its speed and ends with one camera phrase.
