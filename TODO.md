# TODO

## Status (2026-12-02)

The previous comparison, gallery and maps items are implemented and were removed. This file now tracks the experiments refactor only.

## Current baseline

The partial refactor already on disk is the accepted starting point: `delete_loops.ipynb`, `experiments/_lib/{graph_ops,paths,loop_ops}.py`, `resolve_image_path` in `infrastructure/persistence/path_handler.py`, and the server handlers that call it. Do not redo or revert it.

`resolve_image_path` was introduced without verification. Before any code relies on it, verify that a correct score returns the computed path, a wrong or missing score falls back to the directory search, an unknown filename returns `None`, and the metadata-sync fallback at `path_handler.py:190` still works. Add a focused permanent test for these cases in the test phase.

## Goal

Reduce the seven experiment notebooks to five, make every notebook call functions instead of implementing them, reuse existing code instead of adding duplicates, remove dead code, and keep only the analysis output that is actually needed.

## Final notebooks

1. `delete_high_comparison_files.ipynb` — keep all current tasks. Optimized, call-only. Output: progress bar and results text.
2. `delete_loops.ipynb` — rename of `loop_detection.ipynb`, keep all current tasks. Optimized, call-only. Output: progress bar, results text, and the winner/loser image viewer.
3. `add_informative_comparisons.ipynb` — rename of `depth_comparisons.ipynb`, redesigned as below. Output: progress bar, results text, and the winner/loser image viewer.
4. `parameters_analysis.ipynb` — merge of `parameter_and_analysis_correlation.ipynb`, `prompt_score_analysis.ipynb` and `score_influence_threshold.ipynb`.
5. `scores_analysis.ipynb` — from `random_order_scores.ipynb` plus the new score-form comparison.

## Kept and dropped tasks

### `add_informative_comparisons.ipynb`

The old depth-1/depth-2 weighting is replaced. Measured on the live graph, 100% of depth-derived pairs are already in the same path and have a cascade score of zero, so they add no ordering facts. New rule: skip pairs where `are_in_same_path()` is true, rank the rest by `get_cascade_score()` above a configurable minimum, then keep the existing filters (pair not in DB, metadata present, both sigmas at least 2.5, skip only when both images have more than 15 comparisons). Default `DRY_RUN=True`. Keep the pair image viewer.

### `parameters_analysis.ipynb`

- From the parameter notebook: keep sections 1, 2, 3, 5, 5b, 6, 7, 8, 9. Drop section 4 coverage and its table.
- From the prompt notebook: keep sections 1, 3, 4, 4b, 5, 6, 7, 8. Drop section 2 rule state and section 9 caveats. Section 7's clustering must still run because section 8 needs it, but keep its scatter figure too.
- From the influence notebook: keep every task. The best-combination image grid depends on the whole pipeline (conditions, combinations, twins, cache, influence, family threshold, chart data), so all computations stay.
- Keep the four tables with no chart equivalent: `filter_comparison`, `comparison`, `cluster_summary`, `characteristics`. Drop `coverage`, `correlations`, `stratified`, `structure_correlations`.

### `scores_analysis.ipynb`

- First, before any other analysis, show a preview of the current public-score distribution from DB node values.
- Keep sections 1, 2 and 3 of the old random-order notebook as prerequisites, plus sections 4b, 6, 7, 8, 9, 10 and 11. Drop section 4's summary table.
- Give all kept panels a consistent score-form and measure name; the existing names are ambiguous.
- New score-form comparison from DB node values: public multiplied by 100, TrueSkill scaled linearly so its dataset minimum becomes 0 and maximum becomes 100, and position score already 0-100. Three 2D histograms — public versus position, public versus TrueSkill, position versus TrueSkill — with one configurable bin count, default 25. Image grid of the images at the 25th, 50th and 75th percentile of each score form.

## Output policy

- No markdown cells, including the influence notebook's variable table.
- Analysis notebooks: no `print` and no `logger.info`. Only figures, image grids and the four kept tables.
- Writing notebooks: progress bars and results text only. Every loop uses `with tqdm(..., delay=3) as bar: for ... in bar`, never an inline bar.
- All notebook code cells contain imports, configuration values and function calls only. No inline `def`, `class`, or analysis implementation.

## Function placement

- Use `build_cli_deps()` directly. Do not add a separate experiment dependency builder.
- `application/analysis/experiment_context.py` — frozen `ExperimentContext` plus a loader built from existing replay, rule and prompt readers.
- `application/analysis/effect_tables.py` — correlation and full-versus-rule tables.
- `domain/analysis/replay_statistics.py` — replay aggregation and band summaries.
- `experiments/_lib/` — notebook-only glue for plotting, prompt clustering, graph maintenance and influence orchestration. Every helper takes data explicitly and has no notebook globals.
- New helper functions are introduced only where no existing function can do the job. Reuse existing graph, rating, statistics, analysis, path and plotting functions first. Keep every new helper generic.
- `resolve_image_path(filename, score=None)` belongs in `infrastructure/persistence/path_handler.py`. It composes `compute_path_from_filename` and `find_image_path`, and is used by the notebooks and by the two image handlers in `adapters/server/main.py`. Do not change either existing path function.
- Keep `compute_path` (the `FilePort`/`FileManager` method) and `compute_path_from_filename` (the module-level implementation) as distinct names; do not rename either to match the other.
- Split `PlotManager.plot_score_distribution` into `plot_score_histogram` and `plot_score_bucket_distribution`, keeping the original method as their composition so the training CLI stays unchanged. Use the histogram half for the score preview.
- `plot_image_grid` replaces the inline pair and gallery viewers.

## Structures

- `ExperimentContext` is shared by the two analysis notebooks; replay statistics derive from it.
- `GraphSession` and a typed pair candidate are shared by the three writing notebooks.
- A single module-wide structure is impossible: rating and prompt data, replay arrays, sparse condition bitmasks and graph proxies have different owners, keys, units and mutability, and graph work writes to the database while analysis is read-only. A union would carry irrelevant fields and break the proxy and layer ownership rules.

## Order of work

1. Modify `AGENTS.md` and `TODO.md` only, then stop for approval. Do not touch any other file in this step.
2. Verify the code already on disk before relying on it, starting with `resolve_image_path` and the `experiments/_lib` helpers. Do a read-only check first, then repair anything that fails. Do not read test files yet.
3. Refactor: extract functions, finish the notebook merges and renames, apply the output policy. Do not read test files yet.
4. Remove dead code across all `.py` files and notebooks, including the dense-only combination path. Re-verify references first. Do not read test files yet.
5. Read the tests, delete tests of removed code, then modify the remaining tests.
6. Add the focused `resolve_image_path` test and the raw versus optimized combination enumeration test on a synthetic 100-condition by 200-image matrix. Assert exact equality of full result sets at every level (combination tuples and sorted matching image IDs) and record wall time and peak memory. Report any gain.
7. Run the suite and adjust as needed.

Do not capture notebook output baselines.

## Over-maximum combinations

Keep combinations above `MAX_MATCHING_IMAGES` as parents for deeper levels and exclude them from that level's analysis. Measure the alternative (flag and drop at that level) on the synthetic matrix and report any time or memory gain. Change the policy only if the gain is approved.

## Validation

Use the ComfyUI virtual environment. Run the focused pytest suite, then `ruff check --select ARG,F401,SLF001 --target-version py313 .`, strict `pyright`, the architecture and database/proxy boundary tests, and the ComfyUI node registration smoke check.
