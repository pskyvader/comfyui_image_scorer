# TODO

## Status (2026-12-07)

This is an incomplete plan for the remaining work and still needs refinement. The module goal lives in `README.md`.

## Design constraints for remaining work

- Model readiness must be represented as **separate criteria and groups**, never as one combined score.
- HPO output quality is not a readiness criterion. Readiness uses the final saved model and its diagnostics only.
- Human-effort efficiency and the final trained model are owned by `README.md`; this file only sequences implementation work.

## Task — Verify analysis notebooks

This is a standalone task. `experiments/parameters_analysis.ipynb` calls `generate_combinations_sparse` (`:1010`) and `analyze_sparse_combination_influence` (`:1104`); the dense variants still have test-only callers. Record findings here; any source removal is a separate follow-up change.

- [ ] Confirm whether the notebook intends sparse per-level image-row-ID match sets or dense property matrices. `generate_combinations_sparse` (`domain/training/frequent_combinations.py:1264-1279`) stores match sets as sparse row IDs and caches aligned combination/offset/image-ID arrays per level; the dense path multiplies level matrices.
- [ ] Benchmark sparse and dense paths on representative data sizes, including millions of image rows. Dense matrices scale with rows × properties × combinations and can exhaust memory; sparse row-ID sets are usually cheaper when matches are rare, while dense BLAS multiplication can win when the matrix is small and dense enough to fit in memory. Decide from measurements, not assumptions.
- [ ] Record whether the dense variants are needed by the notebook workflow. If they are not, add their removal as a separate follow-up change: `domain/training/frequent_combinations.py:543` `generate_combinations`, `:279` `create_qualifying_extension_mask`, `:195,204,211,229,241` cache helpers, `:293,362,525` mask/match helpers, and `application/analysis/score_influence.py:467` `analyze_combination_influence`. Shared helpers `_collect_combination_fold_results` and `_calculate_null_lifts` stay live either way.
- [x] Add a capped cascade path for the comparison-addition notebook: `get_cascade_range(first, second, cap)` counts only affected groups within the cap, and the notebook uses `total_images // 2` while production pairing stays uncapped.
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
