# TODO

## Status (2026-12-07)

This is an incomplete plan for the remaining work and still needs refinement. The module goal lives in `README.md`. The dead-code inventory was rechecked on 2026-12-07 and includes follow-up questions from that review.

## Design constraints for remaining work

- Model readiness must be represented as **separate criteria and groups**, never as one combined score.
- HPO output quality is not a readiness criterion. Readiness uses the final saved model and its diagnostics only.
- Human-effort efficiency and the final trained model are owned by `README.md`; this file only sequences implementation work.

## Dead-code removal inventory

This is an inventory only; no source code has been removed. Rechecked 2026-12-07. The scan treated every non-test file in this module as a possible caller, including Python code in notebooks, and ignored all test-file references. The only clients of this module are in-module, so an endpoint with no in-module caller has no external caller either. Remove an item only after confirming the listed call graph is still unchanged. Where a live replacement already exists, the replacement is named and must not be rebuilt.

### Restoration-comment policy

- [ ] Keep the existing “Removed as unreferenced…” comments in `domain/graph/chain_proxy.py`, `node_proxy.py`, and `link_proxy.py`. They intentionally preserve how removed APIs worked so they can be re-added later; they are not dead code. Previous inventory guidance to delete them is reverted. (Confirmed.)
- Every such comment must state both the removed behavior or values and the reason it is absent (no live caller, or superseded by a named replacement). Apply the same rule when removing other unreferenced functions below.
- [ ] Remove `generate_fastest_setup` and `generate_slowest_setup` from `application/hyperparameters/hyperparameter_optimizer.py:59,79` and leave one restoration comment recording their force-key sets (`min_child_samples`, `reg_alpha`, `reg_lambda`, `min_split_gain`, `learning_rate`), their `training_time` seed value, and that their only caller was `reset_hyperparameters`. `generate_random_config` remains live. (Confirmed.)
- [ ] Clean `domain/training/grid.py:159,181,183,195` and replace the scattered commented-out variants with one restoration comment describing the random-mutation condition and the candidate-set alternatives, and say the live candidate construction superseded them. (Confirmed.)

### Confirmed unused code — remove

- [ ] Remove `core/filesystem/operations.py:list_directory`; no non-test in-module caller was found.
- [ ] Remove `domain/training/statistics.py:standard_error`; no non-test in-module caller was found.
- [ ] Remove `domain/graph/chain_manager.py:get_min_chain_count`; no call sites of any kind. Replacement already present: chain totals use `len(self._chain.get_chains())` in `application/services/graph_service.py:331-338`.
- [ ] Remove the unused bounded reachability path from `domain/graph/chain_manager.py`: `ChainManager.can_reach` (`:435`), `_quick_reject` (`:976`), `_bfs_search` (`:1021`), `_can_reach` (`:1050`), `_check_same_chain` (`:1069`), the module helper `find_common_chain_id` (`:155`), and the `_common_chains` state (`:326,838,1077`). Also remove `_node_chains` (`:327,639,849,1070-1071`), which is used only by `_check_same_chain`. Keep `_quick_reject_shared` (`:986`); `are_in_same_path` (`:994`) still uses it and is the live same-path check.
- [ ] Remove `domain/graph/chain_proxy.py:ChainProxy.is_main` (`:58`); only a test reads it. Replacement already present: the payload computes `is_main` in `adapters/server/endpoints/maps.py:70`. Update `FUNCTION_INDEX.md:50` when removing it.
- [ ] Remove `domain/ports/graph.py:CrystalGraphPort.is_loaded` and `application/services/graph_service.py:CrystalGraph.is_loaded` (`:75-77`). Remove the `_loaded` field and its writes (`:52,125,502`), which serve only this method. No replacement; test-only readers.
- [ ] Remove `application/hyperparameters/hyperparameter_optimizer.py:reset_hyperparameters` (`:131`); it has no call site. Replacement already present: HPO state comes from config via `_load_state` (`:107`). Update the invalid-state diagnostic at `:361`, which currently tells users to call it. Remove `generate_fastest_setup` / `generate_slowest_setup` (`:59,79`) with the restoration comment described above.
- [ ] Remove the empty, unreferenced leaf packages `domain/loading`, `adapters/comfyui/input_adapters`, and `adapters/comfyui/output_adapters`. Update `FUNCTION_INDEX.md:262,336,337` when removing them.
- [ ] Remove write-only fields: `adapters/server/main.py:303` `scanner_thread` (`init_ranking_system()` at `:329` starts a daemon thread without storing it and `main()` has no join or shutdown path, so the field has no consumer), `domain/graph/chain_manager.py:310-311` `_node_pos`/`_chain_end_at`, `infrastructure/ml_models/model_loader.py:249` `cnn_model`, `domain/vectors/image_vector.py:54` `image_list`, `domain/analysis/image_analysis.py:111,541` `processed_data` (the loop you remembered is `run_split_vectors` at `adapters/cli/commands/vectors.py:32-46`; cross-iteration reuse is the processed-file filter at `application/data_transform/prepare_data.py:72-98`, and within a batch the analysis cache lookup at `image_analysis.py:497-504` feeds `result`; `:538-539` caches that result, then `:541-545` builds an unused second copy; callers use the returned `result` at `:547`, for example `prepare_data.py:124`), `domain/training/matrix_analysis.py:29,135` `all_params`, `domain/analysis/attribute_analysis.py:59,73,135,145` `_output_dim` (the loader reads `prepare_config["attribute_models"][model_key]["output_dim"]`; the analyzer stores it but never reads it), and `domain/comparison/algorithm/loop_detection.py:64,339` `PassResult.pruned_count`.
- [ ] Remove `domain/data_transformation/data_transformer.py:122-125` `feature_to_vector`/`vector_ranges` instance fields and `:32-33` `FeatureInfo.position_in_vector`/`total_in_vector`. `get_feature_mapping_from_config()` recreates the whole mapping (`feature_to_vector`, `vector_ranges`, `total_features`) from `config["vector"]["vectors"]` at `:644-660`; live consumers read only `vector_name` at `:656`.
- [ ] Remove unused proxy properties: `domain/graph/chain_proxy.py:62` `first`, `:68` `last`, and `:33` `main_nodes` (test-only). `main_node_at` and `main_length` stay live. Absolute winner/loser is handled by `NodeProxy.is_top()`/`is_bottom()` through `domain/comparison/algorithm/graph_helpers.py:114-115`, not by `first`/`last`.
- [ ] Remove dead statements: `domain/training/matrix_analysis.py:251` unreachable log after `return` referencing undefined `output_path`; `application/services/vector_list.py:493` duplicated `example` assignment; `domain/training/frequent_combinations.py:1311` unused `property_columns`; `domain/analysis/image_analysis.py:468-469` no-op `else` in `_normalize_lora` that re-reads `entry["lora"]` already read at `:457`; `domain/data_transformation/data_transformer.py:604-605` `pass` branch in `_print_vector_summary`, which is reachable for units with no kept slots but changes nothing.
- [ ] Remove `POST /api/ranking/sync-all` and `sync_all_to_json` at `adapters/server/endpoints/comparison.py:301-325`. Replacement already present: `scorer.py database sync` (`adapters/cli/commands/database.py:32-37`) and `POST /api/ranking/sync` (`adapters/server/endpoints/database.py:25-30`) call `sync_ranked_files_from_database` → `sync_database_to_files`; keep `sync_image_metadata_to_json`, which is still used per comparison by `domain/comparison/comparison_recorder.py:117,125`.
- [ ] Remove the dead catch-all `serve_html` route at `adapters/server/main.py:281-284`; it serves `adapters/server/frontend/html`, which does not exist. Replacement already present: `index.html` is served at `:185` and section HTML at `:202`. Unmatched paths still return `{"error": "Not found"}, 404` from the 404 handler at `:287-289`, and `/api/...` paths from `:276-278`.
- [ ] Remove leftover commented-out code: `infrastructure/ml_models/training/model_trainer.py:59,65,315-322,326,330,335,481-482,543-544`; `domain/training/grid.py:159,181,183,195` (subject to the restoration-comment policy above); `core/io/serialization.py:105,107,139,193`; `domain/graph/chain_manager.py:437`; `application/data_transform/prepare_data.py:196`; `domain/data_transformation/data_transformer.py:191,195-197`.
- [ ] Remove stale historical comments: `application/hyperparameters/hyperparameter_optimizer.py:45-47` (guard now lives in `HpoRunner`), `application/services/graph_service.py:53-54` (former module globals no longer exist), `application/services/vector_list.py:495` (Python 3.10 note; target is py313).
- [ ] Rewrite the historical paragraph at `infrastructure/ml_models/plot.py:711-712` to describe only current behavior: the caller derives pose/left-hand/right-hand splits from landmark visibility, and an empty side is reported as not comparable. Remove the obsolete whole-image `left_hand`/`right_hand` description.
- [ ] Remove `docs/spike_config_schema.md`; it is an obsolete design spike with no current use. Then remove `docs/`, which becomes empty. `FUNCTION_INDEX.md` does not reference this file; keep the config-description corrections below independent of this deletion. (Confirmed.)

### Dead CLI mode path — remove with a restoration comment

- [ ] Remove the unreachable `mode` path from `adapters/cli/main.py:278-296` and the `mode` parameter from `run_scores`/`run_all` (`adapters/cli/commands/vectors.py:94-107`) and `run_rebuild_scores_only` (`application/data_transform/prepare_data.py:193-218`). No parser defines `--mode`, so the value is always `"public"` and the trueskill branch never runs. Leave a restoration comment recording that this option selected the score form written to `scores.jsonl`, that only `"public"` was reachable, and that the trueskill branch would have used `trueskill_score_from_rating`. Do not offer `position`: `node_proxy.NodeProxy.position_score` is a chain-rank signal, and `prepare_data.py:212-213` would have treated it as trueskill.

Training target note for this removal: `scores.jsonl` is the default score-file source, not the only target semantics. `load_training_data` (`application/hyperparameters/hyperparameter_optimizer.py:196-234`) replaces `y` with recomputed public scores from `comparison_rule.npz` when `rule_filter_comparisons` is enabled (`config/training_config.json:12-13`), and `objective: "lambdarank"` trains from comparisons instead of `y` (`model_trainer.py:461-479`, `pair_data.py:51-65`). Cached `scores.npz` and `comparison_rule.npz` can shadow regenerated files (`training_loader.py:127-147,300-328`).

### Documentation corrections

- [ ] `FUNCTION_INDEX.md:59`: remove the `apply_comparison` mention. The API was renamed to `apply_link`; no `apply_comparison` symbol exists.
- [ ] `FUNCTION_INDEX.md:240`: remove the `domain/comparison/constants.py` row. The file no longer exists; values come from config files.
- [ ] `FUNCTION_INDEX.md:371`: change the `graph3_` storage prefix to `graph5_` (`adapters/frontend/graph/js/constants.js:29`).
- [ ] `FUNCTION_INDEX.md:31,184`: replace the "mutable configuration manager with mapping wrappers" description. Live `core/configuration/settings.py` is a read-only validated view. The old `docs/spike_config_schema.md` records that the wrappers were removed and is scheduled for deletion; do not depend on it as a live reference.

### Scan results to preserve

- No unused imports were reported by Ruff for non-test sources.
- Keep code referenced by notebooks, including the analysis helpers and the experiment modules; notebook references count as live uses. In particular, `experiments/parameters_analysis.ipynb` imports `generate_combinations_sparse` and `analyze_sparse_combination_influence`.
- No confirmed dead frontend JavaScript declarations or CSS selectors were found. The `executedFunction` name in `adapters/frontend/shared/js/utils.js` is the callback returned by `Utils.debounce`, not an unused function.
- Framework-registered routes, ComfyUI node hooks, CLI entry points, and package markers are not dead merely because ordinary in-module call searches do not find callers; judge endpoint and CLI deadness by the absence of in-module clients plus the known client set.

## Task — Verify analysis notebooks

This is a standalone task, not part of the removal inventory. `experiments/parameters_analysis.ipynb` calls `generate_combinations_sparse` (`:1010`) and `analyze_sparse_combination_influence` (`:1104`); the dense variants are currently referenced only by tests. Record findings here; any source removal is a separate follow-up change.

- [ ] Confirm whether the notebook intends sparse per-level image-row-ID match sets or dense property matrices. `generate_combinations_sparse` (`domain/training/frequent_combinations.py:1264-1279`) stores match sets as sparse row IDs and caches aligned combination/offset/image-ID arrays per level; the dense path multiplies level matrices.
- [ ] Benchmark sparse and dense paths on representative data sizes, including millions of image rows. Dense matrices scale with rows × properties × combinations and can exhaust memory; sparse row-ID sets are usually cheaper when matches are rare, while dense BLAS multiplication can win when the matrix is small and dense enough to fit in memory. Decide from measurements, not assumptions.
- [ ] Record whether the dense variants are needed by the notebook workflow. If they are not, add their removal as a separate item to the inventory in a follow-up change: `domain/training/frequent_combinations.py:543` `generate_combinations`, `:279` `create_qualifying_extension_mask`, `:195,204,211,229,241` cache helpers, `:293,362,525` mask/match helpers, and `application/analysis/score_influence.py:467` `analyze_combination_influence`. Shared helpers `_collect_combination_fold_results` and `_calculate_null_lifts` stay live either way.
- [ ] Check the notebook for stale calls to removed or dense APIs before updating `FUNCTION_INDEX.md`.

## Remaining work

### 1. Define model-readiness criteria

Create separate readiness groups with independent pass/fail criteria and thresholds. Do not merge them into one scalar.

Candidate groups:

- **Held-out preference validation:** reserve comparison pairs from training and measure winner/loser prediction on them.
- **Final objective metrics:** use the final saved model's regression/classification/ranking metrics from `model_trainer.py`; do not use HPO trial scores.
- **Calibration:** measure whether predicted `0.0-1.0` scores match observed outcomes.
- **Retrain stability:** compare validation metrics across recent trainings to detect plateau or regression.
- **Freshness and drift:** track comparisons/images added since the saved model and changes in rule/feature fingerprints.
- **Coverage:** check readiness across prompt, model, LoRA, style, component, and score groups instead of raw totals.
- **Prediction confidence:** track how many existing and new images receive confident vs uncertain predictions.
- **Score-form agreement:** compare predicted score with public, TrueSkill, and position signals.
- **User-friction signals:** if recorded, use time per comparison, skips, undo, and refusal patterns.
- **Training-cost estimate:** estimate the cost of the next full training and compare it with expected readiness gain.
- **Persisted readiness state:** store per-group state such as `ready`, `needs_refine`, or `drifted` with model version and thresholds.

Deliverables:

- Config keys for each group's criteria.
- A typed readiness result containing separate group outcomes.
- Persistence through training diagnostics/model metadata.
- No single readiness score.

### 2. Define information-value signals

Create separate signals for deciding what user action is worth requesting. Do not collapse them into one weighted score until their units and interactions are understood.

Candidate signals:

- **Expected readiness gain:** estimate progress toward the readiness groups from step 1.
- **Outcome uncertainty:** prefer comparisons whose result is genuinely uncertain.
- **Model disagreement:** compare current model, previous model, and score forms.
- **Expected sigma reduction:** estimate uncertainty drop from `update_ratings()` under both possible outcomes.
- **Expected TrueSkill movement:** estimate conservative score change from the comparison.
- **Expected public-score change:** estimate how much the target score would move.
- **Component bridging:** prefer pairs from different graph components.
- **Expected chain growth:** estimate whether a link can absorb a small chain into a longer one.
- **Elimination value:** quantify how permanently a result rules out candidates.
- **Coverage bonus:** prefer underrepresented prompt/model/LoRA/style/component groups.
- **Score-form disagreement on the pair:** public vs TrueSkill vs position conflict.
- **Visual-feature disagreement:** image metrics, face, pose, and attribute differences.
- **Metadata disagreement:** model, LoRA, cfg, steps, scheduler, and prompt-structure differences.
- **Influence-condition evidence:** use score-influence/twin-condition results to target property combinations.
- **Cold-start model priors:** use existing models to pre-score new images and choose better first comparisons.
- **Human-cost model:** assign different costs to comparison, confirm, rating, grouping, or correction actions.
- **Noise risk:** penalize likely ties, near-duplicates, or redundant comparisons.
- **Readiness-stop value:** give high value to comparisons likely to make further comparisons unnecessary.
- **Recency:** use `last_compared_at` as a selection signal.
- **Near-duplicate redundancy:** detect equivalent comparisons beyond exact pair identity.

Deliverables:

- Typed context object carrying the signals without turning them into a single scalar.
- Separate grouping for graph signals, model signals, image/metadata signals, and cost signals.
- Explicit decision rule for how groups interact: all gates, any gate, or priority order. This is unresolved.

### 3. Design the readiness/training gate

Refine and implement how training runs relative to the comparison server.

Known steps that must be considered:

- Add existing comparison records to vectors.
- Analyze images with expensive models/GPU work.
- Create split vectors and join them.
- Apply vector filters and compression.
- Run training.
- Create metrics and trained object.
- Save final model and diagnostics.
- Optional HPO remains outside readiness.

Open questions to resolve before implementation:

- Training cadence after comparison batches.
- Whether training runs in background or on demand.
- How the comparison server receives readiness state.
- Whether comparison stops automatically or becomes optional refinement.
- How to avoid stale readiness after new images or new comparisons.

### 4. Add an informative active-pairing phase

- Add a phase in `pair_active.py`/`phase_order.py` after `chain_small` and before `fallback`.
- Reuse existing pair formation, existing-pair filtering, same-path filtering, and cascade shortlisting.
- Feed the phase with the information signals from step 2.
- Skip the phase when readiness groups say no more human comparison is needed.
- Preserve existing phase behavior and phase metadata.

### 5. Add model-assisted candidate generation

- Use existing trained models to pre-score new images and seed first comparisons.
- Prefer uncertain or high-disagreement candidates.
- Treat predicted scores as priors, not ground truth for readiness.
- Keep this separate from the information metric unless it lowers human cost.

### 6. Add tests when implementing each step

- Readiness group criteria and persistence tests.
- Information-signal tests for each signal group.
- Active-pairing phase tests.
- Model-assisted candidate-selection tests.
- Gate behavior tests for stale, ready, and drifted states.
- Architecture and layer-boundary tests for new services.

### 7. Final validation after implementation

- `python -m pytest -q`
- `ruff check --select ARG,F401,SLF001 --target-version py313 .`
- strict `pyright`
- ComfyUI node registration smoke check
- Update `FUNCTION_INDEX.md` only after the live tree changes.

## Explicitly unresolved

- Which readiness groups are mandatory vs advisory.
- Which threshold values to use.
- How groups interact: gates, priority order, or separate reports.
- Whether the comparison UI stops automatically when readiness is met.
- Whether training is background, scheduled, or triggered by comparison batches.
- Whether user-friction signals can be recorded without adding user-visible noise.
