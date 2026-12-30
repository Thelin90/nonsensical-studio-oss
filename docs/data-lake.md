# The data lake

The thinker and the judge are only as good as what we put in their prompt. After an hour of runs, the prompt would
fill with old retries, stale rules and unchecked labels. The lake keeps one clean, current copy of everything we
know, so each prompt gets only what it needs.

Read this top to bottom in about 10 minutes. Code docstrings point back to the section they implement.

![The lake in one picture](media/diagrams/data-lake-overview.png)

## 1. Four layers

| Layer | Holds | Format | History |
|---|---|---|---|
| **raw files** | original media: stills, edited stills, take videos, voice, music | files under `raw/` | immutable |
| **bronze** | metadata about every file, label, prompt and model version | Delta tables `brz_*` | **SCD2**: every change is a new row |
| **processed files** | files we derive: contact sheets, first and last frames, render archives | files under `processed/` | a new version writes a new file |
| **feature store** | the current truth, used by the prompts | Delta tables `entity_*`, `asset_*`, `feat_*`, plus one Lance table | **SCD1**: overwritten, no history |

History lives once, in bronze. The feature store holds only the current version of each fact. That way a prompt can
never hold two versions of the same fact.

Tables never hold the bytes of a picture or a video. They hold a `uri` that points to the file.

## 2. The tables

![Raw and bronze tables](media/diagrams/data-lake-history.png)

![Feature store tables](media/diagrams/data-lake-features.png)

**raw**
- `raw_file`: one row per file ever seen (path, kind, checksum, bytes). It is append-only.

**bronze** (SCD2 columns: `valid_from`, `valid_to`, `is_current`, `row_hash`)
- `brz_media`: one row per raw or processed file. It records where the file is stored, what it is, and its
  `live`, `pinned` and `stored` flags.
- `brz_label`: one row per labelled take, from the owner's reviews. A correction closes the old row.
- `brz_prompt`: one row per prompt text. That covers the templates in `prompts/` (the engine's, or the workspace's own), the lessons in
  `knowledge/lessons.yaml`, and each shot's motion prompt.
- `brz_query`: one row per saved query version, `by` engine or workspace.
- `brz_feat_group`: one row per feature group, with its model ids, model revisions, code version and params.

**feature store** (SCD1)
- `feat_group`: the current version of each feature group.
- `entity_media`: one row per image or video, with the exact prompt text that made it and its seed, frames and
  still.
- `asset_sheet`: one row per take's contact sheet (the still plus 6 frames, and first vs last).
- `feat_media`: one row per video × feature. It holds the gate scores, the gate verdict, the judge verdict and the
  owner's review.
- `feat_shot`: one row per shot. It holds the narration line, the checks, tags, the picked take and a one-line
  summary of the shot's history.
- `feat_prompt`: one row per active prompt text.
- `feat_search` (Lance): one row per searchable item, with a BM25 index on `text` and a 768-dim CLIP ViT-L/14
  embedding. It covers lessons, prompts, review notes and narration lines (text tower), and stills, still edits and
  contact sheets (image tower), in one space, so text finds images.
  The worker batches 32 items per kind through a `DataLoader` on the Mac GPU in fp16: 140 stills in 5 s (was 29 s).
- `feat_embedding_map`: one row per embedded item, with its 2D t-SNE position, its k-means cluster on that layout
  and the cluster's name (the nearest prompt or narration line). Pure numpy, seeded, versioned like a feature
  group.

**OBT** (one big tables, SQL views on top of the feature store)
- One view per granularity, named from the entity type: `obt.obt_images`, `obt.obt_videos`, and `obt.obt_assets`
  (contact sheets and first/last frames). `obt_clips` or `obt_audios` appear by themselves when those types exist,
  for example once longer videos are cut into clips.
- One wide row per item: the entity's columns, its shot, its sheet, and every feature as a column named
  `<feature_group>__<feature_name>`.
- They are views, not tables: DuckDB runs them on the spot over the feature store, so they are never stale and
  `just lake` writes nothing for them. dbt could manage them later if they multiply.

A new table appears only when the grain (what one row is about) is different.

## 3. Words used

- **Entity**: an original image or video.
- **Asset**: a piece derived from an entity, such as a contact sheet, a frame, a clip or a crop.
- **Feature**: one measured or judged value about an entity, for example `head = 0.03`.
- **Feature group**: the model or rule that made a set of features, pinned to its exact version. Its
  `group_version` is a hash of the model ids, model revisions, code and params. If any of them changes, the
  group's old values are stale.
- **SCD2**: keep every version of a row, each with the dates it was true.
- **SCD1**: keep only the latest version.
- **live**: false means the file is retired. It leaves the feature store and its stored copy is deleted.
- **pinned**: may never be retired. That applies to labelled or picked takes, approved stills, final renders and
  audio.

## 4. Five flows

**A take is made, then `just lake`**
1. Wan writes the take into `projects/<p>/takes/NN/`, and the gate and the judge append to `takes/manifest.jsonl`.
2. `just lake` hashes every project file and adds a bronze row for each new or changed one.
3. Files that are not stored yet are converted (see section 5) and uploaded once.
4. A contact sheet is made for every take that has none, and stored under `processed/`.
5. The feature store tables are rebuilt from the current bronze rows and written only if they changed. Running it
   twice writes nothing the second time.

**A context window is built** (`src/nonsensical_studio/domain/llm/context.py`)
1. **Curate:** the shot's tags come from its narration, prompt and checks. Only lessons for this role (thinker or
   judge) with matching tags are kept, up to 8 lessons or 1,500 characters.
2. **Validate:** only labels the owner confirmed become examples. Claude's own by-eye labels stay pending.
3. **Compact:** the shot's history is one line, for example "11 takes; failures: a head appeared x5…".
4. **Prune:** only current versions reach the window. The feature store is SCD1, so there is nothing else.
5. The judge never sees the take it is judging as an example (leave-one-out).

**A run is logged** (next step)
- Each `just animate`, `think` or `eval-gate` run gets an id and its git sha. Every model call will record the
  versions it used and the full prompt it sent.

**A file is retired and purged**
1. `just lake` prints how much is stored.
2. `just lake --retire <media_id> --reason "..."` sets `live = false` as a new bronze row. Processed files made from
   that file are retired with it. Pinned files are refused.
3. The same command deletes the stored copies and records `stored = false`. Running it again does nothing.
4. The next `just lake` drops the retired files from every feature store table.
5. Local project files are never touched. Bronze keeps the full history of what was retired, when and why.

Retire in this order: rebuildable processed files first, then old renders, then FLUX tries that were never picked.
Unlabelled failed takes come last, and only with the owner's OK each time, because of "never delete a take".

**A dataset is loaded once onto local disk**
- Every stored file is cached once by checksum in `~/.cache/nonsensical-lake/objects/`. A file is fetched from
  the server only if the cache misses. Training and eval read local paths only, never the network.

## 5. Storage and codecs

**Where:** one S3-compatible bucket, `nonsensical-lake`:
- `raw/<project>/...`: entity files
- `processed/<project>/...`: asset files
- `delta/<table>/`: the Delta tables
- `lance/feat_search.lance`: the search table

**Now:** a local S3 server, [VersityGW](https://github.com/versity/versitygw) (Apache-2.0). It listens on
`127.0.0.1:9000` only and stores objects as plain files in `~/.local/share/nonsensical-lake/`. MinIO was the first
choice, but its Homebrew build crashes on the M5 chip.

**Later:** Cloudflare R2 or AWS S3. The code only reads four settings, so moving means copying the bucket and
changing those settings (see section 7).

**Codecs** (measured on one project):

| Media | Stored as | Size vs original |
|---|---|---|
| take videos | as Wan wrote them (already H.264) | 100%: re-encoding would change the checksum that labels point to |
| approved stills and edits | lossless WebP | 68%, identical pixels |
| unpicked tries, contact sheets | WebP quality 90 | 10–14% |
| final render (archive copy) | H.264 CRF 23, AAC 128k | about half; the upload master stays local |

## 6. Commands

```
just up                             # the local S3 server and the explorer in Docker Desktop (or: just lake-server)
just lake                           # build or update the lake for every project
just lake <topic>                   # one project
just lake --retire <topic>/edits/01-old.png --reason "budget: unpicked try"
just lake --no-embed                # skip the CLIP embeddings (fast, no model loaded)
just lake-ui                        # the lake explorer on http://127.0.0.1:8766
just eval-gate                      # the judge and the gate against the owner's labels
```

### Explore the corpus and query (`just lake-ui`)

Two modes on one local page (http://127.0.0.1:8766):

- **Explore:** pick a granularity (Images, Videos, Assets) and a project. The left panel holds a filter for every
  column of that OBT: a range slider with a histogram for numbers, chips with counts for categories, one chip per
  item for list columns (judge categories, shot tags), and a "contains" box for prose. Counts update as you filter,
  and each facet counts as if its own filter were off. Show the result as a **Gallery**, a **Table** or a **Map**.
  Click an item in any of them to open the Inspector.
- **Search** sits above the filters and says what it did:
  - *Words (BM25)* finds exact words in prompts, narration lines, lessons and review notes. An item matches through
    its own review note or through its shot's narration line and motion prompt. Each card shows its score and what
    it matched ("score 4.42 · narration line").
  - *Meaning (ANN)* compares the text with the pictures (CLIP). It always returns the 40 nearest, so the banner warns
    when the distances are all close and nothing stands out. Describe the picture rather than typing one word.
- **Map** (a view of Explore): the CLIP embeddings in 2D, with clusters drawn as hulls and named. Videos are placed
  by their contact sheet, images by the still. Hover a point to see the still or play the take. Filters fade the
  points that fail them, and search matches are ringed, with a star at the centre of the best five. Colour by
  cluster, project, owner label, judge verdict or kind.
- **Catalog:** every table by layer, with its schema and Delta history.

The **SQL editor** is a drawer that you open from the top right. In Explore it starts with the SQL the filters make.
You can edit and run it there, and the rows it returns open in the Inspector. The Inspector only lives in Explore and
Map, and it closes when you change mode or browse the catalog.

**What the image search can and cannot do:** ANN over contact sheets finds scenes ("a tool in a hand",
"a farmer and his wife"), not small details. "An animal with a second head" did not rank the known
head-regrowth takes first, because a contact sheet is seven small tiles. Finding details needs per-frame or cropped
embeddings.

### Query details

One local page, laid out like a catalog explorer with a Rerun-style inspector. It runs on DuckDB, which reads the
Delta and Lance tables in place on the bucket. Nothing is copied, and only reads are allowed (SELECT, WITH,
DESCRIBE, SHOW, SUMMARIZE, EXPLAIN), with at most 5,000 rows and 60 s per query. The server listens on localhost only.

- **Left:** the catalog. Four schemas (`raw`, `bronze`, `feature_store`, `search`), each table with its format and
  columns. Click a table to query it, click a column to insert its name.
- **Middle:** the SQL editor (Cmd+Enter runs, Tab completes) and the results. Any cell that holds an image or video
  key shows the media. The Gallery switch shows the results as cards.
- **Right, the Inspector:** click any row. It plays the take with a scrubber and a frame strip (arrow keys step one
  frame), or shows the image. Below that come the exact prompt that made it and where that prompt came from
  (recorded, or inferred for legacy takes), the words changed since, the still it started from, its sheet and ends,
  the other takes of the shot with the picked one marked, every feature grouped by model with stale versions
  flagged, the owner's labels and the bronze history.

Four kinds of query, which can be mixed in one statement:

| Kind | Write | Engine |
|---|---|---|
| SQL | `SELECT … FROM feature_store.feat_media` | `delta_scan` views |
| Full text (BM25) | `SELECT * FROM bm25('tool target gripped', k := 10)` | `lance_fts` |
| Vector (ANN) | `SELECT * FROM ann('an animal with a second head', k := 20)` | `lance_vector_search` + `embed()` |
| Vector, images only | `SELECT * FROM ann_images('a tool in a hand', k := 20)` | the same, image rows only |
| Hybrid | `SELECT * FROM hybrid('wing below the belly')` | `lance_hybrid_search` |

`embed('text')` sends text to a CLIP ViT-L/14 text worker in the video-gen venv, so text finds images: stills and
contact sheets were embedded with the image tower into the same space. Saved queries live in `bronze.brz_query` with
full history: `just lake` loads the defaults (`tools/queries/default/queries.sql`) and the workspace's
`knowledge/queries.sql`, and every run is logged to `~/.cache/nonsensical-lake/query-history.jsonl`.

## 7. Settings and secrets

The settings live in `~/.config/nonsensical-studio/lake.env`, outside the repo, with mode 600. They are never
printed:

```
LAKE_URI=s3://nonsensical-lake
LAKE_ENDPOINT=http://127.0.0.1:9000
LAKE_ACCESS_KEY_ID=...
LAKE_SECRET_ACCESS_KEY=...
LAKE_DATA=~/.local/share/nonsensical-lake
```

Plain `http` is only accepted for a server on this machine.

**Moving to R2 later:**
1. Create a private bucket.
2. Create a token for that bucket only, with Object Read & Write, limited to your IP and with an expiry date.
3. Turn on billing notifications.
4. Paste the endpoint and keys into `lake.env` yourself.
5. Copy the bucket over and run `just lake`.

**Never leave the free tier** (`src/nonsensical_studio/domain/lake/budget.py`):
- On a cloud bucket, every call is counted per month in a local ledger.
- A call that would pass **half** of any free limit is refused before it is sent: 5 of 10 GB stored, 500k of 1M
  writes, 5M of 10M reads.
- Calls are over-counted on purpose.
- The local server is not counted.

## 8. Later

- Delta care: `optimize` (merge small files), `vacuum` (drop old files), and a health report.
- Image and text embeddings in `feat_search`, and nearest-neighbour examples in the prompts.
- The run log (`brz_run_call`), and stats on which lessons help.

## Shorts and the pick eval

The **Shorts** mode of the explorer shows every version of a project's short. A version is the lineup (shot to
take) after a burst of picks: one job run, one review session by Claude, or one choice by the owner. They are
rebuilt by replaying the pick events in `takes/manifest.jsonl` (`domain/explorer/short_versions.py`). Two lineups are
pinned on top:

- **harness:** what the job alone would ship (gate and judge, no eyes);
- **current:** what `clips/NN.mp4` holds now, found by checksum, so the render's real input.

Each version shows judge and gate pass counts, how many of its takes the owner flagged, mean aesthetic and peak
motion, and how many of the owner's chosen shots it already had right. The owner's choices are the reference: on
the shots the owner chose, how often did the harness pick the same take? Each disagreement is a preference pair
(owner's take vs harness's take) for the judge eval and later training.

To choose, click takes in the lineup grid and press **Save my choice**. That copies the takes into `clips/` and
logs owner picks; it is the only thing the explorer writes, and it never writes to the lake. **Play version**
plays a lineup's takes in order.

**Review** (top of the Shorts mode) plays the selected version. The first time a version is picked it is rendered
in the background (a render job, under a minute) from its own takes, with whatever narration, music and captions
exist then, to `build/versions/<id>-<hash>.mp4`. The hash covers the lineup and the narration, so adding audio
later makes a new render. `stills` is the text -> image short (every shot a still with the push-in). Pause where
something is wrong, type the note, pick a category and press Enter: the note labels the take on screen in that
version, the same event as `just review`, plus the time and the render. Notes show as red marks on the shot
track; notes on takes that are not in the version are dimmed.

## Jobs (asynchronous request-reply)

Slow work does not block a request. `POST /api/jobs/query` and `POST /api/jobs/lake` return `202 Accepted` with a
job id and a `Location` header at once. The work runs on a small thread pool. Read the status by polling
`GET /api/jobs/{id}`, or subscribe to `GET /api/jobs/{id}/events` (server-sent events: one message per status or
progress change, closed when the job ends). Jobs live in memory; finished ones are logged to
`~/.cache/nonsensical-lake/jobs.jsonl`. **Rebuild lake** in the Shorts mode uses it.

## One design for every page

Every page answers its main question first in one sentence, gives each item one plain verdict, and keeps the
numbers one click away (progressive disclosure):

- **Verdicts** use the same words everywhere, served by `GET /api/words` from `domain/explorer/inference.py`: your label
  first, then the judge, then the automatic check ("✗ The head grows back", "✓ Passed the checks and the
  judge", "★ in the short").
- **Explore** cards show the shot, the seed and the verdict; the Inspector opens with the verdict, and every score
  is under "All scores and features".
- **Shorts** opens with what the short is now ("17 of 18 shots animated, 1 still. Nothing you flagged is in it.")
  and how the harness compares with your choices; versions read as sentences ("Changed shot 5", "What the
  harness would ship on its own"), with the numbers under "Show the numbers".

## Jobs tab

Answers three questions, most important first (`GET /api/inference`, `adapters/explorer/inference_status.py`, wording in
`domain/explorer/inference.py`):

1. **What is running and when will it be done?** One sentence at the top ("Animating shot 9 of
   my-topic: take 2 of 3, about 12 min left (done around 12:25)"). Below it, a card per running job drawn as a flow (`domain/explorer/inference.job_dag`): "Before
   animating" (prompt lint, then the judge re-checked against your labels), then one lane per shot with its takes
   and "Pick the best". Each step is done, failed (with the reason), running (pulsing, saying whether it uses the
   GPU) or waiting. The GPU box says what is using it, or why it is idle, a progress bar from the median of recent runs with
   the same settings in `logs/timings.jsonl`, and one chip per take ("take 1 ✗ almost nothing moves",
   "take 2 ⏳ generate video", "take 3 waiting"). Scripts waiting to start are listed under it.
2. **Did the latest takes work?** Cards with the take playing on hover and one plain verdict, from your label
   first, then the judge, then the automatic check: "✓ Passed the checks and the judge · ★ in the short",
   "✗ Something extra appears in the frame". Hover for the judge's reasons, click to inspect.
3. **Is the machine OK?** Two boxes: GPU (busy, light or idle, with a short history; from `ioreg`, whole machine)
   and Memory (fine, tight or nearly full, from swap; Wan slows down when it is full).

Everything else (processes, every take score, explorer jobs, model calls, logs) is under **Show details**.
The page refreshes every 5 s and redraws only the parts that changed. `just` runs the studio with
`PYTHONUNBUFFERED=1`, so job logs fill live.
