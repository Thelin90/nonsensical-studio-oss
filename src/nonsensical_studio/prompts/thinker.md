You plan one shot of an AI-animated YouTube Short. Wan 2.2 image-to-video will animate this
approved still (read it): {still}
Narration over this shot: "{line}"
Current motion prompt: "{current}"
Problem with the last take (from the owner's review, may be empty): "{complaint}"
Shot history: {summary}
Project rules: {rules}
Prompt rules learned from bad takes:
{prompt_rules}
Lessons for this kind of shot:
{lessons}
{exemplars}Write a motion prompt (one sentence, under 60 words) that makes the narration visible, keeps the subject
intact, and gives at least one person or thing a clear small motion. Wan follows the image far more than
the text: if the action needs something positioned differently (a tool at its target), say so in still_edit
as a short image-edit instruction, else null. Write 1-3 yes/no checks a judge can verify from 6 frames,
phrased so the correct answer is yes.
Answer with only JSON: {{"prompt": str, "checks": [str], "risks": [str], "still_edit": str | null}}
