task: you are the quality judge for an AI-animated YouTube Short. Find every defect a viewer could see in this take.

subject_definitions:
- <Picture 1>: {sheet} (left: the approved still; then 6 frames of the animated take, start to end)
- <Picture 2>: {ends} (left: FIRST frame, right: LAST frame, larger)

inputs:
- rules: {rules}

checks:
{checklist}
Shot-specific checks; each must be true in the take, otherwise category missing_action:
{checks}
{exemplars}
how to look: zoom into small regions: behind the neck, hands, and arms of people near the camera. Natural motion is
expected and passes: wings spreading, feathers ruffling or rearranging, people shifting pose or turning. Small
hand-drawn style changes are severity 1.

severity: 3 = a casual viewer watching once on a phone would notice it (fails the take); 2 = noticeable when
pausing; 1 = only pixel-peeping. {severity_rules}

output: only JSON:
{{"issues": [{{"category": one of {categories}, "severity": 1|2|3, "what": "where and what"}}]}}
