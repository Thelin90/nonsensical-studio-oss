# Research Behind The Harness

Here I collect the papers and guides behind the choices in the judges, the agent and the continuity judge. For each
one you get the link, the number that matters, and what we take from it. If your PR adds a design choice, please add
its row here too.

## Subject Consistency Across Shots

| Source | Number | What we take |
|---|---|---|
| [ViStoryBench](https://arxiv.org/abs/2505.24862) (CVPR 2026) | CIDS (character identity) in two forms, cross-shot and self; OCCM checks the on-screen character count | Report CIDS-cross (shot vs shot and vs the reference) and CIDS-self (within a clip) per Short; "exactly one subject" as an OCCM-style count |
| [Mind-the-Glitch](https://arxiv.org/abs/2509.21989) (NeurIPS 2025) | a localized match beats global CLIP and DINO features at finding subject inconsistencies | Crop the subject before any comparison; never score the whole frame |
| [Multi-subject stress test](https://arxiv.org/abs/2603.26078) (2026) | global CLIP metrics are insensitive to local identity | The same: crop first |
| [DreamBooth](https://arxiv.org/abs/2208.12242) (CVPR 2023) | DINO similarity tracks subject fidelity better than CLIP-I | DINO on the crop is the baseline measure; it blocks only after it agrees with the owner's labels |
| [DreamSim](https://arxiv.org/abs/2306.09344) (NeurIPS 2023) | 96.2% agreement with humans on NIGHTS vs 94.6% for DINO | A candidate measure on the crop, if its licence is commercial-safe |
| [VideoGen-of-Thought](https://arxiv.org/abs/2412.02259) (NeurIPS 2025) | CS-FC: face identity across shots | A head-crop identity score, where a subject's markings sit |
| [WildlifeDatasets / MegaDescriptor](https://arxiv.org/abs/2311.09118) | re-identification of individual animals | Not used: the checkpoint is CC BY-NC 4.0 |

## Judges

| Source | Number | What we take |
|---|---|---|
| [Davidsonian Scene Graph](https://arxiv.org/abs/2310.18235) (ICLR 2024) | atomic yes/no questions in a dependency graph; a "no" skips its children | Trait and action checks as a small question graph: "is the subject visible?" before its traits |
| [Is your video language model a reliable judge?](https://arxiv.org/abs/2503.05977) (2025) | weaker VLMs judging stronger generators are unreliable | An open 8B judge blocks only at ≥ 85% agreement with the owner's labels and ≤ 10% false alarms; otherwise it reports |
| [VideoGen-Agent](https://arxiv.org/abs/2609.24997) (2026) | a strong judge matched the human majority on 92.0% of 600 pairs | The agreement bar above is set below a frontier judge's |
| [Gaming the Judge](https://arxiv.org/abs/2601.14691) (2026) | persuasive reasoning raised judges' false positives by up to 90% | Evidence must name a region of the picture; reasoning order is measured, not assumed |

## Agent Loop

| Source | Number | What we take |
|---|---|---|
| [Less Is More](https://arxiv.org/abs/2604.21746) (2026) | small models fail schema validation in 35–47% of attempts; multi-step tool use collapses first | Schema-constrained output for every model call; judges stay single calls |
| [Retry, Repeat or Quit](https://arxiv.org/abs/2612.08648) (2026) | Qwen3-8B: 93.8% with native tool calls vs 75.0% with JSON in the prompt | Native tool calling is the next step for the agent's tool choice |
| [VQQA](https://arxiv.org/abs/2603.12310) (2026) | VLM critiques as prompt feedback: +8.43% on VBench2, +11.57% on T2V-CompBench | A judge's findings go back to the shot agent as re-plan input |
| [VISTA](https://arxiv.org/abs/2510.15831) (CVPR 2026) | critique and rewrite loop: 60% pairwise wins, 68% human preference | The same shape: plan, generate, critique, rewrite |

## Prompting

* [H3 prompt-writing skill](https://github.com/MiniMax-AI/MiniMax-H3/tree/main/skills/h3-prompt-writing): we use its
  labelled sections (`task`, `inputs`, `output`) for the thinker and the era researcher. We only take the structure,
  the text stays under its own licence. Measured on the owner's labels, H3 judge templates changed the still judge
  from 21/22 faults caught and 3/3 false alarms to 18/22 and 2/3, and the take judge from 21/28 and 4/5 to 26/28
  and 5/5, so neither judge switches yet. We also took `subject_definitions` (the reference picture is where the
  subject comes from) and `retention_analysis` (one line per subject: the shots it is in, the traits it keeps) as the
  spec for the continuity judge.
* [Qwen-Image-Edit-2509](https://huggingface.co/Qwen/Qwen-Image-Edit-2509) and the
  [Qwen-Image repo](https://github.com/QwenLM/Qwen-Image): it takes 1 to 3 input pictures named by position, a blank
  negative prompt, and edit prompts rewritten by a vision model first. So a redraw sends the scene, the look and the
  subject as Pictures 1, 2 and 3, and the thinker writes the findings as one positive target.
* [Qwen3-VL](https://github.com/QwenLM/Qwen3-VL): input pictures are labelled "Picture N" (`add_vision_id`), and
  boxes come as relative 0–1000 coordinates, which we use for the subject crop.
* [Black Forest Labs prompting guide](https://docs.bfl.ml/guides/prompting_summary): no negative prompts, say what
  changes and what is kept, with specific verbs. That is why we drop negated clauses from still prompts.
* [Alibaba Model Studio video prompt guide](https://help.aliyun.com/en/model-studio/text-to-video-prompt): for
  image-to-video the prompt is motion plus camera, since the picture already sets the subject and the look. So the
  thinker writes one continuous motion with its speed and ends with one camera phrase ("fixed camera", "the camera
  pushes in slowly").
