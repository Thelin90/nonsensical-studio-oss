# The studio's recipes. The engine's own justfile and every workspace's justfile import this file.

py := env("STUDIO_PY", ".venv/bin/python")  # the image sets its own; the mounted .venv is macOS
studio := "PYTHONUNBUFFERED=1 " + py + " -m nonsensical_studio"  # unbuffered: logs fill live (Jobs tab)
awake := if os() == "macos" { "caffeinate -i env " } else { "" }  # a run holds off idle sleep, it paused 2.5 h

# ---- making a short --------------------------------------------------------

# scaffold projects/<topic>; --write: the research agent writes the dossier, script, subject and upload pack
new topic *args:
    {{studio}} new {{topic}} {{args}}

# narration + word timings
voice topic:
    @mkdir -p logs
    {{studio}} voice {{topic}} 2>&1 | tee logs/{{topic}}-voice.log

# pictures; e.g. `just shots <topic> --only 4 --tries 2`
# research the story's era before the script and pictures: people and looks, places, dress, events, from
# Wikipedia + Wikidata (free) -> projects/<topic>/era.json; --check validates it and every narration line's sources
era topic *args:
    @mkdir -p logs
    {{studio}} era "$@" 2>&1 | tee logs/{{topic}}-era.log

# real pictures of a real subject from open archives -> refs/real/ (sources.jsonl lists each licence)
gather topic *args:
    {{studio}} gather {{topic}} {{args}}

# re-order or drop shots: `just reorder <topic> 3 1 2 5` (old numbers in new order); backs up to edits/reorder-*
reorder topic *args:
    {{studio}} reorder "$@"

# judge stills against their line and the era dossier before animating; --labels scores the judge on owner labels
judge-stills topic *args:
    @mkdir -p logs
    {{studio}} judge-stills "$@" 2>&1 | tee logs/{{topic}}-judge-stills.log

# judge -> Qwen edit built from the judge's severe findings -> judge again; keeps an edit only if it helped
shots topic *args:
    @mkdir -p logs
    {{studio}} shots {{topic}} {{args}} 2>&1 | tee logs/{{topic}}-shots.log

# edit shots in place, e.g. remove a prop: `just edit <topic> 1 4 7 --steps 8`
edit topic *args:
    @mkdir -p logs
    {{studio}} edit "$@" 2>&1 | tee logs/{{topic}}-edit.log

# use an alternative picture: `just pick <topic> 4 2000`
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

# owner review note -> label on the take on screen: `just review <topic> "0:31 nothing moves" -c frozen`
review topic *args:
    {{studio}} review "$@"

# same main character in every still, against refs/subject.png? `just stills-check <topic>`; owner label: `just stills-check <topic> --label 13 other_subject "another individual"`
stills-check topic *args:
    {{studio}} stills-check "$@"

# after a run: the identity bar fitted on my same_subject and other_subject labels
learn topic:
    {{studio}} learn {{topic}}

# thinker: plan prompts, judge checks and still edits -> shot_plans.json: `just think <topic> 5 9`
think topic *args:
    {{studio}} think "$@"

# data lake: raw -> bronze (SCD2) -> processed -> feature store (SCD1), see docs/data-lake.md
# `just lake`, `just lake <topic>`, `just lake --retire <media_id> --reason "budget: old render"`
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

# the model workers' venvs from their pinned locks (tools/workers/): ~/code/video-gen, ~/code/chatterbox, ~/code/deepfilter
workers:
    #!/usr/bin/env bash
    set -euo pipefail
    tools="$({{py}} -c 'from nonsensical_studio.config import TOOLS; print(TOOLS)')"
    for w in video-gen chatterbox deepfilter; do
      UV_PROJECT_ENVIRONMENT="$HOME/code/$w/.venv" uv sync --frozen --project "$tools/workers/$w"
    done

# the always-on services in Docker Desktop: the lake's S3 store (127.0.0.1:9000) and the lake explorer (:8766).
# State stays in host folders ($LAKE_DATA, this workspace), so `just down` and a rebuild keep everything.
up:
    #!/usr/bin/env bash
    set -euo pipefail
    set -a; source ~/.config/nonsensical-studio/lake.env; set +a
    pkill -x versitygw && echo "stopped the host lake server: the container serves the same folder" || true
    export STUDIO_HOME="$PWD" STUDIO_TOOLS="$({{py}} -c 'from nonsensical_studio.config import TOOLS; print(TOOLS)')"
    docker compose -f "$STUDIO_TOOLS/docker/compose.yaml" --profile tools build studio
    docker compose -f "$STUDIO_TOOLS/docker/compose.yaml" up -d --build --wait
    echo "lake on http://127.0.0.1:9000 (web UI :9001), explorer on http://127.0.0.1:8766"

down:
    #!/usr/bin/env bash
    set -a; source ~/.config/nonsensical-studio/lake.env; set +a
    export STUDIO_HOME="$PWD" STUDIO_TOOLS="$({{py}} -c 'from nonsensical_studio.config import TOOLS; print(TOOLS)')"
    docker compose -f "$STUDIO_TOOLS/docker/compose.yaml" down

# the same services as a Helm release on Docker Desktop's Kubernetes (Settings > Kubernetes), on the same folders
up-k8s:
    #!/usr/bin/env bash
    set -euo pipefail
    set -a; source ~/.config/nonsensical-studio/lake.env; set +a
    tools="$({{py}} -c 'from nonsensical_studio.config import TOOLS; print(TOOLS)')"
    export STUDIO_HOME="$PWD" STUDIO_TOOLS="$tools"
    docker compose -f "$tools/docker/compose.yaml" --profile tools build studio
    docker compose -f "$tools/docker/compose.yaml" build explorer
    kubectl create secret generic lake --from-env-file="$HOME/.config/nonsensical-studio/lake.env" \
      --dry-run=client -o yaml | kubectl apply -f - >/dev/null
    host=/run/desktop/mnt/host
    helm upgrade --install studio "$tools/k8s/helm/nonsensical-studio" -f "$tools/k8s/helm/nonsensical-studio/local/values.yaml" \
      --set lake.hostPath="$host$LAKE_DATA" --set explorer.workspace.hostPath="$host$PWD" \
      --set explorer.hfCache.hostPath="$host$HOME/.cache/huggingface" --wait
    echo "kubectl port-forward svc/explorer 8766 (and svc/lake-s3 9000) to reach them"

down-k8s:
    helm uninstall studio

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
# does the thinker, as an agent, pick a right next tool in known situations (knowledge/agent_cases.yaml)?
eval-agent:
    @mkdir -p logs
    {{studio}} eval-agent 2>&1 | tee logs/eval-agent.log

eval-gate *args:
    @mkdir -p logs
    {{studio}} eval-gate "$@" 2>&1 | tee logs/eval-gate.log

# background music bed: `just music <topic> "1940s military march, snare and brass"` (then re-render)
music topic style *args:
    @mkdir -p logs
    {{studio}} music "$@" 2>&1 | tee logs/{{topic}}-music.log

# thumbnail; title lines default to hook.txt
thumbnail topic *lines:
    {{studio}} thumbnail "$@"

# whole pipeline (stops before upload): `just make T` = text -> image (stills with push-in);
# `just make T --mode video` = text -> image -> video (the per-shot agent, still as fallback); fresh work is skipped
make topic *args:
    @mkdir -p logs
    {{studio}} make "$@" 2>&1 | tee logs/{{topic}}-make.log

# autopilot, all on this Mac, stops before upload: the thinker runs each shot as an agent (check and edit the still,
# plan, animate, gate) until it passes or its budget is spent, then render and thumbnail. `just auto T 1 2 3`
auto topic *shots:
    @mkdir -p logs
    {{awake}}{{studio}} agent {{topic}} {{shots}} 2>&1 | tee logs/{{topic}}-auto.log

# median seconds per phase (load, text encode, step, decode, upscale) and swap per Wan setting: `just wan-profile`
wan-profile *args:
    {{studio}} wan-profile "$@"

# median seconds, model load, compute and swap per kind of model call: `just perf`
perf *args:
    {{studio}} perf "$@"

# replay the agent's recorded steps: `just trajectory <topic> --shot 5`
trajectory topic *args:
    {{studio}} trajectory {{topic}} {{args}}

# the strategy bandit's evidence and its IPS estimate against the hand ladder: `just bandit <topic>`
bandit topic:
    {{studio}} bandit {{topic}}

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

# ---- the machine: topics from idea to published, one step per call ---------

# `just machine --once` runs the next step; `--status` shows every topic; `--add <topic>` adds an idea
machine *args:
    @mkdir -p logs
    {{studio}} machine "$@" 2>&1 | tee -a logs/machine.log

# the owner's yes for a Short in logs/review-queue.md: the next `machine --once` publishes it
approve topic:
    {{studio}} approve {{topic}}

# the owner's no, as a label on the take on screen: `just reject <topic> "0:23 a third leg" -c limb_loss`;
# the topic goes back to produced and the agent redoes that shot
reject topic *args:
    {{studio}} reject "$@"

# the Shorts awaiting review, their notes and commands -> logs/review-queue.md
review-queue:
    {{studio}} review-queue
