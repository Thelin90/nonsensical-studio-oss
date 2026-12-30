# The Data Lake

The thinker and the judge are only as good as what we put in their prompt. After an hour of runs the prompt would
fill up with old retries, stale rules and unchecked labels. So the lake keeps one clean, current copy of everything we
know, and each prompt gets only what it needs.

You can read this top to bottom in about 10 minutes. The code docstrings point back to the section they implement.

![The lake in one picture](media/diagrams/data-lake-overview.png)

# 1. Four Layers

| Layer | Holds | Format | History |
|---|---|---|---|
| **raw files** | the original media: stills, edited stills, takes, voice, music | files under `raw/` | immutable |
| **bronze** | metadata about every file, label, prompt and model version | Delta tables `brz_*` | **SCD2**, every change is a new row |
| **processed files** | files we derive: contact sheets, first and last frames, render archives | files under `processed/` | a new version is a new file |
| **feature store** | the current truth that the prompts use | Delta tables `entity_*`, `asset_*`, `feat_*`, plus one Lance table | **SCD1**, overwritten |

The history lives once, in bronze, and the feature store only holds the current version of each fact. That way a
prompt can never hold two versions of the same fact.

`NOTE!` Tables never hold the bytes of a picture or a video, only a `uri` that points to the file.

# 2. The Tables

![Raw and bronze tables](media/diagrams/data-lake-history.png)

![Feature store tables](media/diagrams/data-lake-features.png)

## Raw

* `raw_file`: one row per file ever seen (path, kind, checksum, bytes), append-only.

## Bronze

Every bronze table has the SCD2 columns `valid_from`, `valid_to`, `is_current` and `row_hash`.

* `brz_media`: one row per raw or processed file, with where it is stored, what it is, and its `live`, `pinned` and
  `stored` flags.
* `brz_label`: one row per labelled take from the owner's reviews. A correction closes the old row.
* `brz_prompt`: one row per prompt text: the templates in `prompts/` (the engine's or the workspace's own), the lessons
  in `knowledge/lessons.yaml`, and each shot's motion prompt.
* `brz_query`: one row per saved query version, `by` engine or workspace.
* `brz_feat_group`: one row per feature group, with its model ids, model revisions, code version and params.

## Feature Store

* `feat_group`: the current version of each feature group.
* `entity_media`: one row per image or video, with the exact prompt that made it, its seed, frames and still.
* `asset_sheet`: one row per take's contact sheet (the still plus 6 frames, and first vs last).
* `feat_media`: one row per video and feature, with the gate scores, the gate verdict, the judge verdict and the
  owner's review.
* `feat_shot`: one row per shot, with the narration line, the checks, tags, the picked take and a one-line summary of
  the shot's history.
* `feat_prompt`: one row per active prompt text.
* `feat_search` (Lance): one row per searchable item, with a BM25 index on `text` and a 768-dim CLIP ViT-L/14
  embedding. Lessons, prompts, review notes and narration lines go through the text tower, and stills, edits and
  contact sheets through the image tower, into one space, so text finds images. The worker batches 32 items per kind
  on the Mac GPU in fp16: 140 stills in 5 s (it was 29 s).
* `feat_embedding_map`: one row per embedded item, with its 2D t-SNE position, its k-means cluster and the cluster's
  name (the nearest prompt or narration line). Pure numpy, seeded and versioned like a feature group.

## One Big Tables

On top of the feature store we have SQL views, one per granularity: `obt.obt_images`, `obt.obt_videos` and
`obt.obt_assets` (contact sheets and first/last frames). `obt_clips` or `obt_audios` show up by themselves once those
types exist.

Each view gives one wide row per item: the entity's columns, its shot, its sheet, and every feature as a column named
`<feature_group>__<feature_name>`. We choose views over tables because DuckDB runs them on the spot, so they are never
stale and `just lake` writes nothing for them. dbt could manage them later if they multiply.

A new table only appears when the grain (what one row is about) is different.

# 3. Words We Use

* **Entity**: an original image or video.
* **Asset**: a piece derived from an entity, like a contact sheet, a frame, a clip or a crop.
* **Feature**: one measured or judged value about an entity, for example `head = 0.03`.
* **Feature group**: the model or rule that made a set of features, pinned to its exact version. Its `group_version`
  is a hash of the model ids, model revisions, code and params, so if any of them change, the old values are stale.
* **SCD2**: keep every version of a row, each with the dates it was true.
* **SCD1**: keep only the latest version.
* **live**: false means the file is retired. It leaves the feature store and its stored copy is deleted.
* **pinned**: may never be retired. That covers labelled or picked takes, approved stills, final renders and audio.

# 4. Five Flows

## A Take Is Made, Then `just lake`

1. Wan writes the take into `projects/<p>/takes/NN/`, and the gate and the judge append to `takes/manifest.jsonl`.
2. `just lake` hashes every project file and adds a bronze row for each new or changed one.
3. Files that are not stored yet are converted (see section 5) and uploaded once.
4. Every take without a contact sheet gets one, stored under `processed/`.
5. The feature store tables are rebuilt from the current bronze rows and only written if they changed. So running it
   twice writes nothing the second time.

## A Context Window Is Built

This lives in `domain/llm/context.py`.

1. **Curate**: the shot's tags come from its narration, prompt and checks. Only lessons for this role (thinker or
   judge) with matching tags are kept, up to 8 lessons or 1,500 characters.
2. **Validate**: only labels the owner confirmed become examples. Labels a model made by eye stay pending.
3. **Compact**: the shot's history is one line, for example "11 takes; failures: a head appeared x5…".
4. **Prune**: only current versions reach the window. The feature store is SCD1, so there is nothing else.
5. The judge never sees the take it is judging as an example (leave-one-out).

## A Run Is Logged

Every model call is a span in `logs/traces.jsonl`, and every agent step a row in `machine.db` with the ids of its
calls. Next we load both into bronze (`brz_run_call`).

## A File Is Retired And Purged

`just lake` prints how much is stored. To retire a file:

```bash
just lake --retire <media_id> --reason "..."
```

That sets `live = false` as a new bronze row, retires the processed files made from it too, deletes the stored copies
and records `stored = false`. Pinned files are refused, and running it again does nothing. The next `just lake` drops
the retired files from every feature store table. Local project files are never touched, and bronze keeps the full
history of what was retired, when and why.

Retire in this order: rebuildable processed files first, then old renders, then FLUX tries that were never picked.
Unlabelled failed takes come last, and only with the owner's OK each time, since we never delete a take by default.

## A Dataset Is Loaded Once Onto Local Disk

Every stored file is cached once by checksum in `~/.cache/nonsensical-lake/objects/`, and only fetched from the server
on a cache miss. Training and eval read local paths only, never the network.

# 5. Storage And Codecs

Everything sits in one S3-compatible bucket, `nonsensical-lake`:

* `raw/<project>/...` for entity files
* `processed/<project>/...` for asset files
* `delta/<table>/` for the Delta tables
* `lance/feat_search.lance` for the search table

Today that is a local S3 server, [VersityGW](https://github.com/versity/versitygw) (Apache-2.0). It listens on
`127.0.0.1:9000` only and stores objects as plain files in `~/.local/share/nonsensical-lake/`. MinIO was my first
choice, but its Homebrew build crashes on the M5 chip.

Later it can be Cloudflare R2 or AWS S3. The code only reads four settings, so moving means copying the bucket and
changing those settings (see section 7).

Codecs, measured on one project:

| Media | Stored as | Size vs original |
|---|---|---|
| takes | as Wan wrote them (already H.264) | 100%, re-encoding would change the checksum the labels point to |
| approved stills and edits | lossless WebP | 68%, identical pixels |
| unpicked tries, contact sheets | WebP quality 90 | 10–14% |
| final render (archive copy) | H.264 CRF 23, AAC 128k | about half, the upload master stays local |

# 6. Commands

Start the local S3 server and the explorer in Docker Desktop (or `just lake-server` without Docker):

```bash
just up
```

Build or update the lake for every project, or just one:

```bash
just lake
```

```bash
just lake <topic>
```

Skip the CLIP embeddings, fast and with no model loaded:

```bash
just lake --no-embed
```

Open the lake explorer on http://127.0.0.1:8766:

```bash
just lake-ui
```

Check the judge and the gate against the owner's labels:

```bash
just eval-gate
```

## The Explorer

There are two modes on one local page.

**Explore**: pick a granularity (Images, Videos, Assets) and a project. The left panel has a filter for every column
of that OBT: a range slider with a histogram for numbers, chips with counts for categories, one chip per item for list
columns, and a "contains" box for prose. The counts update as you filter. Show the result as a **Gallery**, a
**Table** or a **Map**, and click an item in any of them to open the Inspector.

**Search** sits above the filters and tells you what it did:

* *Words (BM25)* finds exact words in prompts, narration lines, lessons and review notes. Each card shows its score
  and what it matched ("score 4.42 · narration line").
* *Meaning (ANN)* compares the text with the pictures through CLIP. It always returns the 40 nearest, so the banner
  warns when the distances are all close. Describe the picture rather than typing one word.

**Map** shows the CLIP embeddings in 2D, with clusters drawn as named hulls. Videos are placed by their contact sheet,
images by the still. Hover a point to see the still or play the take. Filters fade the points that fail them, and
search matches get a ring.

**Catalog** shows every table by layer, with its schema and Delta history.

The **SQL editor** is a drawer you open from the top right. In Explore it starts with the SQL your filters make, and
the rows it returns open in the Inspector.

`NOTE!` ANN over contact sheets finds scenes ("a tool in a hand", "a farmer and his wife"), not small details. "An
animal with a second head" did not rank the known head-regrowth takes first, since a contact sheet is seven small
tiles. Details need per-frame or cropped embeddings.

## Queries

The page runs on DuckDB, which reads the Delta and Lance tables in place on the bucket, so nothing is copied. Only
reads are allowed (SELECT, WITH, DESCRIBE, SHOW, SUMMARIZE, EXPLAIN), with at most 5,000 rows and 60 s per query, and
the server listens on localhost only.

The Inspector plays a take with a scrubber and a frame strip (arrow keys step one frame), or shows the image. Below
that you get the exact prompt that made it and where that prompt came from, the words changed since, the still it
started from, the other takes of the shot with the picked one marked, every feature grouped by model with stale
versions flagged, the owner's labels and the bronze history.

You can mix these in one statement:

| Kind | Write |
|---|---|
| SQL | `SELECT … FROM feature_store.feat_media` |
| Full text (BM25) | `SELECT * FROM bm25('tool target gripped', k := 10)` |
| Vector (ANN) | `SELECT * FROM ann('an animal with a second head', k := 20)` |
| Vector, images only | `SELECT * FROM ann_images('a tool in a hand', k := 20)` |
| Hybrid | `SELECT * FROM hybrid('wing below the belly')` |

`embed('text')` sends text to a CLIP ViT-L/14 text worker in the video-gen venv, so text finds images. Saved queries
live in `bronze.brz_query` with full history: `just lake` loads the defaults (`tools/queries/default/queries.sql`) and
the workspace's `knowledge/queries.sql`, and every run is logged to `~/.cache/nonsensical-lake/query-history.jsonl`.

# 7. Settings And Secrets

The settings live in `~/.config/nonsensical-studio/lake.env`, outside the repo with mode 600, and they are never
printed:

```
LAKE_URI=s3://nonsensical-lake
LAKE_ENDPOINT=http://127.0.0.1:9000
LAKE_ACCESS_KEY_ID=...
LAKE_SECRET_ACCESS_KEY=...
LAKE_DATA=~/.local/share/nonsensical-lake
```

Plain `http` is only accepted for a server on this machine.

To move to R2 later:

1. Create a private bucket.
2. Create a token for that bucket only, with Object Read & Write, limited to your IP and with an expiry date.
3. Turn on billing notifications.
4. Paste the endpoint and keys into `lake.env` yourself.
5. Copy the bucket over and run `just lake`.

We never leave the free tier (`domain/lake/budget.py`). On a cloud bucket every call is counted per month in a local
ledger, and a call that would pass **half** of any free limit is refused before it is sent: 5 of 10 GB stored, 500k
of 1M writes, 5M of 10M reads. Calls are over-counted on purpose, and the local server is not counted.

# 8. Later

* Delta care: `optimize` (merge small files), `vacuum` (drop old files) and a health report.
* Nearest-neighbour examples from `feat_search` in the prompts.
* The run log (`brz_run_call`) and stats on which lessons help.

# Shorts And The Pick Eval

The **Shorts** mode of the explorer shows every version of a project's Short. A version is the lineup (shot to take)
after a burst of picks: one job run, one review session, or one choice by the owner. They are rebuilt by replaying the
pick events in `takes/manifest.jsonl` (`domain/explorer/short_versions.py`). Two lineups are pinned on top:

* **harness**: what the job alone would ship (gate and judge, no eyes)
* **current**: what `clips/NN.mp4` holds now, found by checksum, so the render's real input

Each version shows the judge and gate pass counts, how many of its takes the owner flagged, the mean aesthetic and
peak motion, and how many of the owner's chosen shots it already had right. The owner's choices are the reference, and
each disagreement is a preference pair (owner's take vs harness's take) for the judge eval and training later.

To choose, click takes in the lineup grid and press **Save my choice**. That copies the takes into `clips/` and logs
owner picks. It is the only thing the explorer writes, and it never writes to the lake. **Play version** plays a
lineup's takes in order.

**Review** plays the selected version. The first time a version is picked it renders in the background (under a
minute) to `build/versions/<id>-<hash>.mp4`. The hash covers the lineup and the narration, so adding audio later makes
a new render. Pause where something is wrong, type the note, pick a category and press Enter. The note labels the take
on screen, the same event as `just review`, plus the time and the render, and it shows as a red mark on the shot track.

# Jobs

Slow work never blocks a request. `POST /api/jobs/query` and `POST /api/jobs/lake` return `202 Accepted` with a job id
and a `Location` header straight away, and the work runs on a small thread pool. You can poll `GET /api/jobs/{id}`, or
subscribe to `GET /api/jobs/{id}/events` (server-sent events, one message per status or progress change, closed when
the job ends). Jobs live in memory, and finished ones are logged to `~/.cache/nonsensical-lake/jobs.jsonl`.

# One Design For Every Page

Every page answers its main question first in one sentence, gives each item one plain verdict, and keeps the numbers
one click away.

* Verdicts use the same words everywhere, served by `GET /api/words` from `domain/explorer/inference.py`: your label
  first, then the judge, then the automatic check ("✗ The head grows back", "✓ Passed the checks and the judge",
  "★ in the short").
* Explore cards show the shot, the seed and the verdict, and every score sits under "All scores and features".
* Shorts opens with what the Short is now ("17 of 18 shots animated, 1 still. Nothing you flagged is in it.") and how
  the harness compares with your choices.

# Jobs Tab

The jobs tab (`GET /api/inference`, `adapters/explorer/inference_status.py`) answers three questions, most important
first:

1. **What is running and when will it be done?** One sentence at the top ("Animating shot 9 of my-topic: take 2 of 3,
   about 12 min left"). Below it, each running job is drawn as a flow (`domain/explorer/inference.job_dag`): "Before
   animating", then one lane per shot with its takes and "Pick the best". The GPU box says what is using it, with a
   progress bar from the median of recent runs in `logs/timings.jsonl`, and one chip per take.
2. **Did the latest takes work?** Cards that play the take on hover, with one plain verdict.
3. **Is the machine OK?** A GPU box (busy, light or idle, from `ioreg`) and a Memory box (fine, tight or nearly full,
   from swap, since Wan slows down when it is full).

Everything else is under **Show details**. The page refreshes every 5 s and only redraws what changed. `just` runs the
studio with `PYTHONUNBUFFERED=1`, so the job logs fill live.
