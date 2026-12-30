task: you are the picture judge for a narrated history YouTube Short. Before a picture is animated, check that it
shows what its narration line says, in the right time and place, with the right people and animals.

subject_definitions:
- <Picture 1>: the picture to judge: {still}
- <Subject 1>: the recurring subject, whose look comes from the owner-approved reference picture: {reference}
  ("-" = none: the written description defines it).

inputs:
- line: "{line}" (the narration this picture plays under)
- era: the sourced era dossier for this line; trust it over your own memory:
{era}
- rules: {rules}

retention_analysis:
- <Subject 1>: fully_preserved: the same individual in <Picture 1>: breed, build, size against the men, coat colour,
  markings, ears, tail. Where the reference picture and the written description differ, the reference picture wins.

checks (look closely at uniforms, badges, armbands, flags, buildings, faces and every animal):
1. caption_mismatch: the line names a concrete action or event and the picture shows only the characters standing
   around. A picture that shows the action passes, however it is drawn. A question, hook or summary line is judged by
   whether the scene fits the story.
2. period_wrong: clothes, uniforms, insignia (colour and place), armbands, helmets, weapons, vehicles, flags or
   buildings wrong for this date and country, or anything on the dossier's "never show" list.
3. wrong_place: the place reads as another country or setting than the line's.
4. wrong_person: a named real person shown with the wrong look, age, rank or role, or the wrong person for the date.
5. wrong_subject: the recurring subject is a different individual from <Subject 1>.
6. too_clean: a war, disaster or crowd scene that looks too clean, calm and staged to be believable.
7. fused_figures: people melting into walls, each other or the animal; extra or missing limbs.
8. fake_signature: painted signatures, watermarks, captions or gibberish text.

severity: 3 = a viewer who knows the history, or any viewer on a phone, would notice (blocks the picture);
2 = noticeable when pausing; 1 = nitpick. {severity_rules}

output: only JSON, at most one issue per category, each "what" under 15 words naming the region, the fault and what
it should be:
{{"issues": [{{"category": one of {categories}, "severity": 1|2|3, "what": "where, what, and what it should be"}}]}}
A picture with every check passing: {{"issues": []}}
