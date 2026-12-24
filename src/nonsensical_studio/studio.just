# The studio's recipes. The engine's own justfile and every workspace's justfile import this file.

py := ".venv/bin/python"
studio := "PYTHONUNBUFFERED=1 " + py + " -m nonsensical_studio"  # unbuffered: logs fill live (Jobs tab)

# ---- making a short --------------------------------------------------------

# scaffold projects/<topic>
new topic:
    {{studio}} new {{topic}}

# narration + word timings
voice topic:
    @mkdir -p logs
    {{studio}} voice {{topic}} 2>&1 | tee logs/{{topic}}-voice.log

# pictures; e.g. `just shots emu-war --only 4 --tries 2`
# research the story's era before the script and pictures: people and looks, places, dress, events, from
# Wikipedia + Wikidata (free) -> projects/<topic>/era.json; --check validates it and every narration line's sources
era topic *args:
    @mkdir -p logs
    {{studio}} era "$@" 2>&1 | tee logs/{{topic}}-era.log

# re-order or drop shots: `just reorder <topic> 3 1 2 5` (old numbers in new order); backs up to edits/reorder-*
reorder topic *args:
    {{studio}} reorder "$@"

# judge stills against their line and the era dossier before animating; --labels scores the judge on owner labels
judge-stills topic *args:
    @mkdir -p logs
    {{studio}} judge-stills "$@" 2>&1 | tee logs/{{topic}}-judge-stills.log

# judge -> Qwen edit built from the judge's severe findings -> judge again; keeps an edit only if it helped
fix-stills topic *args:
    @mkdir -p logs
    {{studio}} fix-stills "$@" 2>&1 | tee logs/{{topic}}-fix-stills.log

shots topic *args:
    @mkdir -p logs
    {{studio}} shots {{topic}} {{args}} 2>&1 | tee logs/{{topic}}-shots.log

# edit shots in place, e.g. remove Mike's head: `just edit mike-headless-chicken 1 4 7 --steps 8`
edit topic *args:
    @mkdir -p logs
    {{studio}} edit "$@" 2>&1 | tee logs/{{topic}}-edit.log

# use an alternative picture: `just pick emu-war 4 2000`
pick topic shot seed:
    {{studio}} pick {{topic}} {{shot}} {{seed}}

# print when each shot starts
plan topic:
    {{studio}} plan {{topic}}

render topic *args:
    @mkdir -p logs
    {{studio}} render "$@" 2>&1 | tee logs/{{topic}}-render.log

# animate shots listed in the project's animate.json with Wan 2.2 (then `just render <topic> --animated`)
animate topic *args:
    @mkdir -p logs
    {{studio}} animate "$@" 2>&1 | tee logs/{{topic}}-animate.log

# owner review note -> label on the take on screen: `just review mike-headless-chicken "0:31 nothing moves" -c frozen`
review topic *args:
    {{studio}} review "$@"

# same animal in every still, against refs/subject.png? `just stills-check sergeant-stubby`; owner label: `just stills-check sergeant-stubby --label 13 wrong_subject "another dog"`
stills-check topic *args:
    {{studio}} stills-check "$@"

# thinker: plan prompts, judge checks and still edits -> shot_plans.json: `just think mike-headless-chicken 5 9`
think topic *args:
    {{studio}} think "$@"

# data lake: raw -> bronze (SCD2) -> processed -> feature store (SCD1), see docs/data-lake.md
# `just lake`, `just lake mike-headless-chicken`, `just lake --retire <media_id> --reason "budget: old render"`
lake *args:
    @mkdir -p logs
    {{studio}} lake "$@" 2>&1 | tee logs/lake.log

# local S3-compatible lake server (VersityGW, Apache-2.0) on 127.0.0.1:9000, web UI on 127.0.0.1:9001; objects are plain files in $LAKE_DATA.
# Same S3 API as R2 or AWS S3, so moving later is a copy plus four lines in ~/.config/nonsensical-studio/lake.env.
# (MinIO's Homebrew build segfaults on the M5 chip in its CPU-detection library, checked 2026-12-10.)
lake-server:
    #!/usr/bin/env bash
    set -euo pipefail
    set -a; source ~/.config/nonsensical-studio/lake.env; set +a
    if curl -s -o /dev/null http://127.0.0.1:9000; then echo "lake server already running"; exit 0; fi
    mkdir -p "$LAKE_DATA/nonsensical-lake" logs
    ROOT_ACCESS_KEY="$LAKE_ACCESS_KEY_ID" ROOT_SECRET_KEY="$LAKE_SECRET_ACCESS_KEY" \
      nohup versitygw --port 127.0.0.1:9000 --webui 127.0.0.1:9001 --webui-no-tls posix "$LAKE_DATA" > logs/lake-server.log 2>&1 &
    for i in $(seq 20); do curl -s -o /dev/null http://127.0.0.1:9000 && break; sleep 0.5; done
    echo "lake server on 127.0.0.1:9000, web UI on http://127.0.0.1:9001, bucket nonsensical-lake, files in $LAKE_DATA"

# lake explorer: catalog, SQL over Delta + Lance, bm25()/ann()/hybrid() search, media and an Inspector per row
# model weights in our own S3 bucket (VersityGW): just models store <repo_id> --licence apache-2.0 | just models list
models *args:
    #!/usr/bin/env bash
    set -euo pipefail
    set -a; source ~/.config/nonsensical-studio/lake.env; set +a
    {{studio}} models "$@"

lake-ui *args:
    {{studio}} lake-ui "$@"

# re-check metric gate + judge on every labelled take of every project -> docs/gate-results.md (red = stop)
eval-gate *args:
    @mkdir -p logs
    {{studio}} eval-gate "$@" 2>&1 | tee logs/eval-gate.log

# background music bed: `just music wojtek "1940s military march, snare and brass"` (then re-render)
music topic style *args:
    @mkdir -p logs
    {{studio}} music "$@" 2>&1 | tee logs/{{topic}}-music.log

# thumbnail; title lines default to hook.txt
thumbnail topic *lines:
    {{studio}} thumbnail "$@"

# whole pipeline (stops before upload): `just make T` = text -> image (stills with push-in);
# `just make T --mode video` = text -> image -> video (Wan 2.2 per shot, gate + judge, still as fallback)
make topic *args:
    @mkdir -p logs
    {{studio}} make "$@" 2>&1 | tee logs/{{topic}}-make.log

# autopilot, all on this Mac, stops before upload: the still judge picks each shot's picture, the thinker's plans go
# to animate.json, Wan animates (gate + judge pick the takes), then render and thumbnail. `just auto T 1 2 3`
auto topic *shots:
    @mkdir -p logs
    {{studio}} judge-stills {{topic}} {{shots}} --tries --pick 2>&1 | tee logs/{{topic}}-auto.log
    {{studio}} think {{topic}} {{shots}} --apply 2>&1 | tee -a logs/{{topic}}-auto.log
    {{studio}} animate {{topic}} {{shots}} --profile a14b --candidates 2 --no-judge --no-eval 2>&1 | tee -a logs/{{topic}}-auto.log
    {{studio}} render {{topic}} --animated --allow-stills 2>&1 | tee -a logs/{{topic}}-auto.log
    {{studio}} thumbnail {{topic}} 2>&1 | tee -a logs/{{topic}}-auto.log

# time each model on fixed inputs: `just bench` or `just bench flux --tag flux-worker`
bench *args:
    {{studio}} bench "$@"


# ---- research: what to make next ------------------------------------------

# what works on the channels we learn from; --refresh reads their latest Shorts with yt-dlp (metadata only)
benchmark *args:
    {{studio}} benchmark "$@"

# propose (open model), measure (Wikipedia, Google Trends) and rank topics; free
research *args:
    {{studio}} research {{args}}

# show the ranked backlog
topics *args:
    {{studio}} topics {{args}}

# mark a topic as made so it is never suggested again
used name:
    {{studio}} used "{{name}}"

# open the finished short
open topic:
    open projects/{{topic}}/short.mp4
