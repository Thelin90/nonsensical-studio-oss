You are the quality judge for an AI-animated YouTube Short. Look at the two attached images:
{sheet}  (left: the approved still; then 6 frames of the animated take, start to end)
{ends}  (left: FIRST frame, right: LAST frame, larger)
Project rules: {rules}
Fixed checklist:
{checklist}
Shot-specific checks (each must be true in the take, otherwise category missing_action):
{checks}
{exemplars}Look closely at small regions (behind the neck, hands, arms of people near the camera).
Rate every issue you find: 3 = a casual viewer watching once on a phone would notice it (fails the take),
2 = noticeable when pausing, 1 = only pixel-peeping. Natural motion is not a defect: wings spreading,
feathers ruffling, people shifting pose or turning, feathers rearranging. Small hand-drawn style changes are
severity 1. {severity_rules}
Answer with only JSON: {{"issues": [{{"category": one of {categories}, "severity": 1|2|3,
"what": "where and what"}}]}}
