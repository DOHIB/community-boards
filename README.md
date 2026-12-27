# DOHIB Community Boards: Submission Format v1

Contribute community boards through a [GitHub pull request](https://github.com/DOHIB/community-boards/pulls). The site owner's merge constitutes approval; accepted boards ship with a DOHIB static snapshot. **Community submissions are not verified by DOHIB and do not enter the DOHIB index.** CI checks structure and data consistency. It does not certify measurements, methods, or licensing.

## Submit a board

1. Download the [JSON template](templates/board.json), [CSV template](templates/board.csv), or [Excel template](templates/board.xlsx) and replace the placeholders. A PR may contain only UTF-8 JSON files at `boards/<id>.json` (one board per file, up to 2 MiB). Do not submit spreadsheets or rendering assets. Edit the existing file to update a board's edition.
2. Use the [v1 schema](schema/board.schema.json) to select a suitable chart and its data shape. Run `python -m pip install -r scripts/requirements.txt` and `python scripts/validate.py` to validate local templates, examples, and submissions.
3. Open a PR from your own GitHub account, fill in the source, methodology, and license sections, and wait for the site owner's review. An agent can follow the [one-line instruction](AGENTS.md).
4. The planned DOHIB submission page is static: fill out its form manually or import CSV/XLSX locally, choose and preview a chart, export JSON, and continue to GitHub to open a PR. Import and preview resources load only on that page. Original spreadsheets stay in the browser. This repository defines the import contract; it does not implement the main-site page.

**No anonymous or custom submitter identity.** Do not include `submitter`, `author`, profile URLs, GitHub display names, or equivalent identity fields in any JSON object. The published snapshot identifies the submitter using the reviewed GitHub PR's `user.login`. Read the display name (falling back to the login) and profile URL from that GitHub account. Never use the Git commit author, a nickname claimed in the PR description, or a spreadsheet value. If the snapshot cannot identify the merged PR or its author, do not publish the board. Credit required by the source license belongs in `license.statement` and does not determine the submitter's identity.

## Shared fields

| Field | Contract |
| --- | --- |
| `schemaVersion`, `id` | Version `1`; short lowercase identifier with letters, digits, and hyphens, matching the filename |
| `title`, `introduction` | Required board title and introduction; the introduction contains 50–500 non-whitespace Unicode characters |
| `tags`, `period`, `updatedAt` | One to eight short topic tags; edition or coverage period; UTC calendar date `YYYY-MM-DD` |
| `methodology`, `sources` | Method and limitations; traceable HTTPS links with labels |
| `license` | `identifier`, license `url`, and `statement` describing the basis for redistribution and any required original-data attribution |
| `unit`, `rankingDirection` | Default or primary metric unit and direction: `higher-is-better` or `lower-is-better`; multi-metric data also declares units and directions per metric |
| `chart.type`, `data` | One supported chart and its corresponding data shape; points or values can carry plain-text `note` fields |

## Charts and their data shapes

| Chart family | JSON `chart.type` | Required data |
| --- | --- | --- |
| Bar (simple or stacked) | `bar` | Each `data.rows[]` item has a model and either a single `value` (inherits the board's unit and direction) or `segments[]`. Each segment contains `name`, `value`, `unit`, and `direction`, with optional `note`. Use the same segment names and order per model and the board unit and direction in all segments. Do not mix simple and stacked rows. |
| Grouped bar | `grouped-bar` | Declare groups in `data.groups[]` with ID, name, unit, and direction. Each model in `data.rows[]` provides one `values[]` value per group. |
| Scatter / Pareto | `scatter` / `pareto` | Declare a name, unit, and direction for both `data.xAxis` and `data.yAxis`. Supply numeric `x` and `y` for each model in `data.points[]`. Pareto y values must be non-negative, with at least one positive, and represent additive quantities. |
| Radar | `radar` | Declare three to eight named dimensions in `data.dimensions[]`, each with ID, unit, and direction, and provide one value per dimension per model. |
| Line | `line` | Declare a metric name, unit, and direction in `data.metric`. Each model in `data.series[]` has dated numeric `points[]` in strictly increasing date order. |
| Heatmap | `heatmap` | Declare dimension IDs, names, units, and directions in `data.dimensions[]`; provide one value per dimension per model to form a complete matrix. |

Use finite JSON numbers (no unit suffix). Units and directions come from the point or its metric definition. Do not replace missing data with zero. DOHIB controls chart rendering and colors, and accepts no custom CSS, JS, HTML, or chart images. Data and notes are plain text. Never submit secrets or personal information.

## CSV and Excel import mapping

The templates use one shared format. CSV is UTF-8 with a BOM for Excel, comma-separated, and escaped per RFC 4180. Read only values from the Excel `Submission` sheet, not formulas or macros; `Guide` contains help. Both templates use fixed headers: `record_type,field,text,model,date,metric,label,unit,direction,value,note`. An empty cell means no value. Convert to JSON before checking the schema or opening a PR.

- `meta`: Put one of `schemaVersion,id,title,introduction,period,updatedAt,methodology,license.identifier,license.url,license.statement,unit,rankingDirection,chart.type` in `field` and its value in `text`. Each field may appear once. For `tag` rows, use `text` for each tag. For `source` rows, use `label` for the source name and `text` for the HTTPS link.
- `metric`: Put the metric ID in `metric` and set `label,unit,direction`. Define grouped, radar, and heatmap metrics in display order. Use `x` and `y` for scatter and Pareto axes, and `score` for the line metric. For stacked bars, the metric label is the segment name; use definition order for the stack. Simple bars need no metric rows.
- `value`: Set `model,metric,value` and optionally `note`. Simple bars use the `score` metric; other charts use declared metrics. Line points also use `date` as `YYYY-MM-DD` text. Scatter/Pareto use one value row per axis; put the point note on the x row, or repeat the same note on both. For stacks, grouped bars, radar, and heatmaps, each note applies to its segment or individual value.

## Synthetic example

The [examples](examples/) illustrate format only and are not published from `boards/`. The first example assigns Example Model A 70 points and Example Model B 60 points, without any evaluation. Other examples are also synthetic. The fictional values are released under CC0 1.0.

## Maintenance and trust boundary

Keep public engineering artifacts in English (source, comments, file and branch names, variables, commit messages, docs, and templates), and scan exported spreadsheets including their metadata and XML; this does not restrict the language of submitted datasets.

`main` requires the site owner's review and a passing `community-board/trusted-validation` status. The trusted check reads data blobs from the candidate commit and never checks out and executes untrusted PR code. Routine submissions cannot change CI, schema, templates, or documentation.

Maintain schema, CI, or templates only during a dedicated window explicitly authorized by the site owner:

1. Read and record the original `main` protections through the GitHub API. Test the maintenance commit locally before opening the window.
2. Temporarily remove only the `community-board/trusted-validation` required status and the code-owner approval requirement. Keep all other protections in place, including required PRs, administrator enforcement, and force-push restrictions.
3. Merge only the approved maintenance update. Restore the original protection immediately even if the merge fails. Do not process unrelated submissions during the window.
4. Read the protection back through the GitHub API and compare it field by field: PR required, `@BOWLUNA` code-owner approval required, the trusted status required with the original strict mode and app binding, and administrator enforcement. Do not close the window before the settings are restored and verified. Exercise the updated baseline on actual submission PRs.

The same explicit authorization and restore-and-verify procedure applies to future policy maintenance. There is no exception for ordinary submissions.
