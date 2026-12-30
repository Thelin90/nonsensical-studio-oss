# The Data Lake

The thinker and the judges are only as good as what we put in their prompt. So the lake keeps one clean, current copy
of everything we know, and each prompt gets only what it needs.

![The lake in one picture](media/diagrams/data-lake-overview.png)

# In Short

* Raw and processed files are non-tabular, bronze tables keep the full history, and silver is the feature store with
  only current facts.
* `just lake` builds it, `just lake-ui` explores it on http://127.0.0.1:8766.
* Prompts read silver through `domain/llm/context.py`.
* Everything is local on VersityGW, and a cloud bucket stops at half the free tier.

# 1. Files, Bronze And Silver

The lake has two kinds of storage. The files are non-tabular, and the tables describe them.

| Layer | Holds | Format | History |
|---|---|---|---|
| raw files | stills, takes, voice, music | files under `raw/` | immutable |
| processed files | contact sheets, frames, render archives | files under `processed/` | a new version is a new file |
| bronze | metadata about every file, label, prompt and model | Delta tables `brz_*` | SCD2, every change a new row |
| silver, the feature store | the current truth the prompts use | Delta `entity_*`, `asset_*`, `feat_*`, one Lance table | SCD1, overwritten |

The history lives once, in bronze, and silver only keeps the current version of each fact, so a prompt can never hold
two versions of the same fact. The OBT views and the explorer read silver.

`NOTE!` Tables never hold the bytes of a picture or video, only a `uri` pointing to the raw or processed file.

# 2. The Tables

![Raw and bronze tables](media/diagrams/data-lake-history.png)

![Feature store tables](media/diagrams/data-lake-features.png)

* `raw_file` has one append-only row per file ever seen.
* `brz_media`, `brz_label`, `brz_prompt`, `brz_query` and `brz_feat_group` keep the full history of files, labels,
  prompts and lessons, saved queries and feature groups, with `valid_from`, `valid_to` and `is_current`.
* `brz_trace`, `brz_still_label`, `brz_still_verdict`, `brz_era` and `brz_trajectory_step` hold every model call, my
  still labels, the still judge's verdicts, the era dossier and each agent step, which joins `brz_trace` by trace id.
* `entity_media` has one row per image or video, with the exact prompt and seed that made it.
* `asset_sheet` has one row per take's contact sheet, the still plus 6 frames.
* `feat_media` has one row per video and feature, with the gate scores, the verdicts and my review.
* `feat_shot` has one row per shot, with the line, the picked take and a one-line history.
* `feat_search` (Lance) has a BM25 index and a CLIP ViT-L/14 embedding per item. Text and pictures share one space, so
  text finds images. 140 stills embed in 5 s.
* `feat_embedding_map` has each item's 2D t-SNE position and named cluster.

On top sit the one big table views, `obt.obt_images`, `obt.obt_videos` and `obt.obt_assets`, with every feature as a
column named `<feature_group>__<feature_name>`. We choose views over tables since DuckDB runs them on the spot, so
they are never stale.

A few words we use. An **entity** is an original image or video, an **asset** is something derived from it, and a
**feature** is one value about it. A **feature group** is the model or rule that made the features, and its version
hashes the model, code and params, so a change makes the old values stale. A **pinned** file can never be retired.

# 3. Flows

## A Take Is Made

Wan writes the take and the gate and judge append to `takes/manifest.jsonl`. Then `just lake` hashes every project
file, adds bronze rows for what changed, uploads new files once, makes missing contact sheets and rebuilds the feature
store. Running it twice writes nothing the second time.

## A Context Window Is Built

`domain/llm/context.py` keeps lessons that match the role and the shot's tags (up to 8 or 1,500 characters), only
labels I confirmed as examples, one summary line of the shot's history, and only current versions. The judge never
sees the take it is judging as an example.

## A File Is Retired

```bash
just lake --retire <media_id> --reason "..."
```

That marks the file `live = false` in bronze, retires what was made from it, and deletes the stored copy. Pinned files
are refused and local project files are never touched. Unlabelled failed takes go last, and only with my OK.

## A Dataset Is Loaded

Every stored file is cached once by checksum in `~/.cache/nonsensical-lake/objects/`, so training and eval read local
paths and never the network.

# 4. Storage

Everything sits in one S3 bucket, `nonsensical-lake`, with `raw/`, `processed/`, `delta/` and `lance/` inside. Today
that is [VersityGW](https://github.com/versity/versitygw) on `127.0.0.1:9000`, storing plain files in
`~/.local/share/nonsensical-lake/`. MinIO was my first choice, but its Homebrew build crashes on the M5. Moving to R2
or S3 later means copying the bucket and changing four settings.

| Media | Stored as | Size vs original |
|---|---|---|
| takes | as Wan wrote them | 100%, so the checksums the labels point to stay |
| approved stills | lossless WebP | 68% |
| unpicked tries, sheets | WebP quality 90 | 10–14% |
| final render archive | H.264 CRF 23 | about half |

# 5. Commands

```bash
just up
```

```bash
just lake
```

Skip the CLIP embeddings so no model loads

```bash
just lake --no-embed
```

Open the explorer on http://127.0.0.1:8766

```bash
just lake-ui
```

# 6. The Explorer

**Explore** lets you pick images, videos or assets, filter on every column with sliders and chips, and see the result
as a gallery, a table or a map. **Search** finds exact words with BM25, or meaning with CLIP, where you describe the
picture rather than typing one word. **Map** shows the embeddings in 2D with named clusters. **Catalog** shows every
table with its schema and Delta history. The **SQL editor** opens from the top right.

The Inspector plays a take frame by frame and shows the prompt that made it, the other takes of the shot, every feature
by model and my labels.

`NOTE!` CLIP over contact sheets finds scenes ("a tool in a hand"), not small details, since a sheet is seven small
tiles. Details need per-frame or cropped embeddings.

The page runs on DuckDB over the bucket, read-only, at most 5,000 rows and 60 s per query, on localhost only.

## For Agents

The explorer also serves its read-only routes as MCP tools at http://127.0.0.1:8766/mcp (Streamable HTTP, FastAPI's
`app.mcp()`). A coding agent can then ask the lake and the studio directly.

* `catalog`, `lake_query` and `saved` for the tables, read-only SQL with `bm25()`, `ann()` and `hybrid()`, and the
  saved queries
* `list_shorts` and `shorts` for every take with its gate and judge verdicts and my labels
* `trajectory` for what the agent did on a topic or shot, step by step
* `inference` for the workers and jobs running now

To connect Claude Code while `just lake-ui` runs

```bash
claude mcp add --transport http studio-lake http://127.0.0.1:8766/mcp
```

`NOTE!` FastAPI dependencies do not apply to MCP tools, so the tools are read-only and the server listens on
127.0.0.1. Review, choose, render and lake builds stay in the page, with me.

| Kind | Write |
|---|---|
| SQL | `SELECT … FROM feature_store.feat_media` |
| Words | `SELECT * FROM bm25('tool target gripped', k := 10)` |
| Meaning | `SELECT * FROM ann('an animal with a second head', k := 20)` |
| Images only | `SELECT * FROM ann_images('a tool in a hand', k := 20)` |
| Both | `SELECT * FROM hybrid('wing below the belly')` |

Saved queries come from `tools/queries/default/queries.sql` and the workspace's `knowledge/queries.sql`, versioned in
`bronze.brz_query`.

## Shorts

The **Shorts** mode shows every version of a Short, rebuilt from the pick events in the manifest. **harness** is what
the job alone would ship, and **current** is what `clips/` holds now. Each version shows pass counts, flagged takes and
how often the harness picked the same take as me. Every disagreement is a preference pair.

Click takes and press **Save my choice** to copy them into `clips/`, the only thing the explorer writes. **Review**
renders a version and lets you pause, type a note and press Enter, which labels the take on screen like `just review`.

## Jobs

Slow work returns `202 Accepted` with a job id straight away, and the page follows its server-sent events. The jobs tab answers what is running and when it is done, whether the latest takes worked, and whether the
GPU and memory are OK. Every page answers its main question first in one sentence and keeps the numbers one click away.

# 7. Settings

The settings live in `~/.config/nonsensical-studio/lake.env` with mode 600, and they are never printed.

```
LAKE_URI=s3://nonsensical-lake
LAKE_ENDPOINT=http://127.0.0.1:9000
LAKE_ACCESS_KEY_ID=...
LAKE_SECRET_ACCESS_KEY=...
LAKE_DATA=~/.local/share/nonsensical-lake
```

We never leave the free tier. On a cloud bucket `domain/lake/budget.py` counts every call and refuses one that would
pass half of any free limit, 5 of 10 GB stored, 500k of 1M writes or 5M of 10M reads.
