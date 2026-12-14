# Current Structure Index

This is the live file and symbol inventory for `comfyui_image_scorer`. Paths are relative to this directory.

## Root files

| Path | Description |
|---|---|
| `LICENSE` | Module license text. |
| `pyproject.toml` | Package metadata, dependencies, scripts, and pytest configuration. |
| `uv.lock` | Locked Python dependency resolution. |
| `.gitignore` | Git exclusions for runtime and generated data. |
| `__init__.py` | ComfyUI node exports; adds the host ComfyUI root to `sys.path` before importing the node registry. |
| `scorer.py` | Command-line launcher. |
| `pyrightconfig.json` | Strict type-checker configuration. |
| `requirements.txt` | Generated dependency requirements. |
| `AGENTS.md` | Agent rules and engineering constraints. |
| `README.md` | Module purpose, goals, functionality, usage, and general architecture. |
| `FUNCTION_INDEX.md` | This current structure and symbol inventory. |
| `TODO.md` | Implementation and documentation roadmap. |

## Public symbols

The entries below anchor the main public interfaces and composition points.
Private helpers and exhaustive method listings are omitted when their names
are implementation details.

| Path | Symbol | Description |
|---|---|---|
| `adapters/comfyui/node_registry.py` | `NODE_DISPLAY_NAME_MAPPINGS` | ComfyUI display-name mapping. |
| `core/configuration/settings.py` | `Config` | Read-only validated view over config.json with explicit persistence. |
| `core/configuration/settings.py` | `config` | Process configuration object. |
| `core/observability/logger.py` | `get_logger` | Create a package module logger. |
| `core/observability/logger.py` | `capture_log_output` | Capture package logs and writes during a command. |
| `core/io/serialization.py` | `discover_files` | Discover image and metadata pairs in sorted, reproducible traversal order. |
| `core/io/serialization.py` | `collect_valid_files` | Collect valid files in parallel, returning results in input order. A positive `limit` stops after that many collected entries and cancels the queued work. |
| `core/io/serialization.py` | `load_single_jsonl` | Yield records from a JSONL file, skipping blank and optionally invalid lines. |
| `core/io/serialization.py` | `write_single_jsonl` | Write records to a JSONL file, replacing any existing contents. |
| `core/io/serialization.py` | `collect_single_file` | Parse one image and companion JSON pair into an entry tuple, or return None when it is not usable. |
| `core/io/serialization.py` | `load_json` | Load a JSON file with optional expected-type validation, returning the data and an error code. |
| `core/io/serialization.py` | `atomic_write_json` | Write JSON through a temporary file and replace, so readers never see a partial file. |
| `core/io/serialization.py` | `extract_prompt_tags` | Find the first non-empty positive prompt in a metadata structure, searching nested dicts. |
| `core/io/serialization.py` | `clean_json_metadata` | Normalize a companion JSON entry into the canonical ranked-metadata shape, stripping database-only fields. |
| `core/utilities/concurrency.py` | `parallel_batch` | Run a batch function sequentially. |
| `core/utilities/concurrency.py` | `parallel_for` | Run argument tuples through a worker pool, returning results in input order. |
| `domain/graph/chain_manager.py` | `ChainManager` | Own in-memory graph topology, chains, components, and link history. History entries are indexed by `(winner, loser)` so applying a link stays constant-time as the history grows. Per-chain main-member counts and per-node main-chain positions are tallied at build time so `get_main_chain_member_count`/`get_node_main_position` stay constant-time. `build_reach_counts` tallies per-node transitive better/worse counts plus group reachability bitsets; contradiction groups share counts, never count each other, and each member counts individually toward nodes outside the group. `are_in_same_path` uses those bitsets for exact reachability instead of a depth-limited search, `get_reachability_bits` exports copies of the group map and bitsets, `reachable_pair_mask` batches same-path checks with a cached packed reachability matrix, `get_cascade_range` reports the guaranteed new ordering facts for a hypothetical pair as the min-max range across both outcomes, optionally limited to facts whose receiving endpoint is within a cap. `get_capped_known_counts(cap)` derives better/worse counts over within-cap source groups from the stored bitsets, cached single-entry per build. |
| `domain/graph/node_proxy.py` | `NodeProxy` | Expose graph node data and navigation. `link_count` reads the node's comparison count; `known_better_count`/`known_worse_count` read the chain manager's transitive reach counts; `position_score` reads the precomputed main-chain position. |
| `domain/graph/link_proxy.py` | `LinkRecord` | Public link record carrying the winner/loser edge payload. |
| `domain/graph/link_proxy.py` | `LinkProxy` | Expose one link record. |
| `domain/graph/chain_proxy.py` | `ChainProxy` | Expose one graph chain. `main_length` counts and `main_node_at` resolves nodes whose main chain is this chain. |
| `domain/graph/component_proxy.py` | `ComponentProxy` | Expose one connected component. |
| `domain/analysis/trueskill.py` | `update_ratings` | Apply one winner/loser rating update. |
| `domain/analysis/trueskill.py` | `replay_ratings` | Replay comparison history into ratings. |
| `domain/comparison/algorithm/history_collapse.py` | `canonicalize_pair` | Canonicalize an unordered image pair into a stable sort key. |
| `domain/comparison/algorithm/history_collapse.py` | `safe_parse_timestamp` | Parse and normalize timestamps into comparable datetime values for deterministic ordering. |
| `domain/comparison/algorithm/history_collapse.py` | `collapse_comparison_history` | Collapse comparison history to a deterministic survivor set via missing-node, self-link, same-direction, and contradiction rules. |
| `domain/comparison/algorithm/graph_helpers.py` | `stable_seed_pool`, `count_exact_result_nodes`, `describe_median_status`, `is_collapsable_pair`, `filter_excluded_images` | Seed-pool selection, exact win/loss-count tally, middle-pool status (symmetric half-set bound, monotone excluded count, nearest-exit counts), collapsibility test, and exclusion filter for the pair-selection strategies. Pair canonicalization, timestamp ordering, and the history collapse are owned by `history_collapse.py`. |
| `domain/comparison/algorithm/merge_sort_ranker.py` | `select_pair_for_comparison` | Select the next ranking pair. |
| `domain/ports/graph.py` | `CrystalGraphPort` | Protocol graph/database boundary; `add_link` replaces `add_comparison`; links are applied through `apply_link`. `get_graph_stats` returns `GraphStructure`. `reachable_pair_mask` reports a boolean same-path mask for a batch of filename pairs. `get_cascade_range` reports the guaranteed new ordering facts from a hypothetical pair as their min-max range across both outcomes, optionally limited by a cap. `get_capped_known_counts(cap)` reports better/worse counts over within-cap source groups for a caller-chosen cap. |
| `domain/ports/graph.py` | `GraphStructure` | Typed payload of chain-manager-owned structure counts: `total_nodes`, `total_links`, `total_components`, `total_chains`, `longest_chain_depth`, `top_nodes_count`, `bottom_nodes_count`, and `built_at`. |
| `domain/ports/repository.py` | `ImageRepository` | Image persistence protocol. |
| `domain/ports/repository.py` | `ComparisonRepository` | Comparison persistence protocol. |
| `domain/ports/files.py` | `FilePort` | Ranked-file operations protocol: `ranked_root`, `compute_path`, `sync_metadata`, `pop_sync_counters`, `clear_folder_cache`, `prewarm_folder_cache`, `deduplicate_scored`, and `cleanup_orphans`. Generic file IO lives in `core.io.operations` and `core.filesystem.operations`. |
| `domain/ports/loading.py` | `ModelLoader` | Vision, embedding, and attribute model loader protocol. |
| `application/services/graph_service.py` | `CrystalGraph` | Application graph facade and proxy factory. Parameter facade methods persist normalized parameters and query their option/value sets. Cascade score and range queries delegate to the chain manager. |
| `application/services/pairing_processor.py` | `PairingProcessor` | Ranked-file processing, rebuild, metadata sync, and rating replay service. |
| `application/services/pairing_processor.py` | `PairingProcessor.get_fast_total_count` | Counts candidate images with an application-owned `os.walk`/`Path.resolve` scan of the source tree; no port call. |
| `application/services/pairing_processor.py` | `PairingProcessor.index_image_parameters` | Flattens companion metadata, parses prompt terms, one model and the weighted `loras` list (or a single flat LoRA) through the vector aliases, and stores them through the parameter port; called only on import and rebuild. |
| `application/services/pairing_processor.py` | `PairingProcessor.describe_image_properties`, `PairingProcessor.describe_common_properties` | Per-image indexed parameters plus companion metadata fields; the common variant intersects exact parameters across images and merges maximal partial prompt overlaps flagged `partial`. |
| `application/services/pairing_processor.py` | `PairingProcessor.process_next_batch` | Selects one candidate batch with an application-owned `os.walk` and `os.path.getmtime` ordering; each inserted image stores that source file mtime as `added_at`. Candidate reads, writes, and moves use core IO/filesystem operations; ranked-path calls stay on `FilePort`. |
| `application/services/pairing_processor.py` | `PairingProcessor.process_image_file` | Moves one image and its JSON into the ranked tree; reads, writes, moves, and duplicate-image deletion use core IO/filesystem operations, while ranked-path computation stays on `FilePort`. Only the duplicate size check is read locally. |
| `application/services/pairing_processor.py` | `PairingProcessor.reorganize_folder_structure` | Detects loose tier files with an application-owned `Path.glob`/`os.listdir`/`Path.is_dir` scan; JSON reads, directory creation, and moves use core IO/filesystem operations, while tier-path computation stays on `FilePort`. |
| `application/services/pairing_processor.py` | `PairingProcessor.rebuild_database_from_ranked` | Rebuild flow; each rebuilt row stores its ranked file mtime as `added_at`. Deduplication, orphan cleanup, metadata sync, and folder-cache control are delegated to `FilePort`. |
| `application/services/pairing_processor.py` | `PairingProcessor.sync_ranked_files_from_database` | Sync database state into ranked companion JSON without changing the database; collects the ranked entries with an application-owned scan and uses core IO/filesystem operations for reads, writes, and moves. |
| `application/services/pairing_processor.py` | `PairingProcessor.sync_database_to_files` | Write one database row and its stored comparison history per collected ranked entry into companion JSON; the caller supplies the collected entries. |
| `application/services/scoring_service.py` | `ScoringService` | Image scoring orchestration service; applies the configured transforms in training order, in batch-size chunks, and guards the model against layout-width mismatch. |
| `application/services/vector_list.py` | `VectorList` | Vector collection and derived-data service. |
| `application/hyperparameters/hyperparameter_optimizer.py` | `HpoRunner` | Hyperparameter search runner. |
| `adapters/comfyui/node_registry.py` | `NODE_CLASS_MAPPINGS` | Registered ComfyUI node classes. |
| `adapters/comfyui/nodes/aesthetic_score/node.py` | `AestheticScoreNode` | ComfyUI aesthetic scoring node. |
| `adapters/comfyui/nodes/aesthetic_score/node.py` | `calculate_score` | Node execution method returning scored and discarded images. |
| `adapters/server/main.py` | `main` | Start and initialize the Flask ranking server. |
| `adapters/cli/main.py` | `main` | Parse CLI arguments and dispatch commands. |
| `application/analysis/run_stats.py` | `run_stats` | CLI entry point for `scorer.py analyze stats`; collects the payload once and prints it. |
| `application/analysis/run_stats.py` | `print_stats` | Print an already-collected `GraphStats`; the analyze endpoint calls it so the response log matches the CLI text. |
| `application/analysis/score_influence.py` | `ConditionData`, `CombinationInfluence`, `SparseCombinationSource`, `SparseCombinationArraySource` | Return data and protocols for condition preparation and indexed sparse combination fold/permutation analysis. |
| `application/analysis/score_influence.py` | `read_condition_elements`, `build_condition_data`, `analyze_combination_influence`, `analyze_sparse_combination_influence`, `load_score_influence_cache`, `save_score_influence_cache` | Extract per-image conditions, pack condition image masks, and measure dense or indexed sparse combinations with held-out folds and a shuffled-score noise floor. Condition families keep only a recorded-count floor; packed conditions require the minimum and drop conditions that match every analyzed image, keeping the first label for identical image masks. Measurement refuses totals over the maximum and skips folds below the minimum on both sides; the batched sparse passes mirror exactly that eligibility over the cached level arrays, with CSR multiplication for nulls and bincount eligibility plus score sums for folds. Cached NPZ results carry `combination_index` and `condition_names`, and the JSON sidecar stores the full parameter set — including the condition-vocabulary hash — behind its cache key. |
| `domain/training/frequent_combinations.py` | `CombinationFinder`, `SparseCombinationLevel`, `SparseCombinationResults`, `create_image_property_matrix`, `calculate_batch_capacity`, `create_qualifying_extension_mask`, `create_possible_image_mask`, `create_candidate_image_masks`, `collect_level_image_matches`, `generate_combinations`, `generate_combinations_sparse` | Enumerate supported condition combinations through a sparse path that stores per-level combinations, offsets, and flat matching image IDs; sparse workers rebuild only batch-local matrices. Seeds keep columns above the minimum except columns matching every image (zeroed in the working matrix so they can re-appear as candidates); extension candidates need only the minimum, so over-maximum intersections stay stored unmeasured and their deeper in-range subsets remain reachable. Each level merge hashes matching image sets and keeps the first combination per identical set. `SparseCombinationResults.image_match_arrays` exposes level arrays for sparse analysis without copying them. |
| `adapters/cli/commands/database.py` | `rebuild` | Explicitly rebuild the ranking database from ranked files. |
| `adapters/cli/commands/database.py` | `sync` | Reload the graph and write database state back into ranked companion JSON. |
| `adapters/cli/commands/database.py` | `recalculate` | Replay existing comparison history into ratings. |
| `adapters/cli/commands/database.py` | `cleanup` | Clean stale comparisons and VACUUM the database. |
| `adapters/cli/commands/server.py` | `run_server` | Start the ranking server from CLI. |
| `adapters/cli/commands/vectors.py` | `run_split_vectors` | Build split vector files. |
| `adapters/cli/commands/vectors.py` | `run_full_vectors` | Build full vectors and text data. |
| `adapters/cli/commands/vectors.py` | `run_scores` | Build scores and comparisons. |
| `adapters/cli/commands/vectors.py` | `run_all` | Run the full build pipeline. |
| `adapters/cli/commands/training.py` | `train_model` | Train model from vectors and scores with the configured transform flags, saving the layout width and rule fingerprint beside the model. |
| `adapters/cli/commands/training.py` | `run_hpo` | Run hyperparameter optimization. |
| `domain/analysis/image_analysis.py` | `ImageEntry` | Tuple type for image analysis entries, shaped `(image_path, metadata, category, file_id)`. The key is the image path/id. |
| `domain/analysis/image_analysis.py` | `ImageAnalysis` | Image metrics, metadata, and batch analysis orchestration class. |
| `domain/analysis/image_analysis.py` | `process_single_batch` | Process one batch of images through prepare, analyze, and save. |
| `domain/analysis/image_analysis.py` | `analyze_images_from_paths` | Analyze discovered image paths through the vision, face, and NSFW passes. Returns entries keyed by image path/id; list order is batch-completion order and must not be relied on. |
| `domain/analysis/image_analysis.py` | `analyze_face_attributes` | Public entry point for the face attribute models, returning one age/gender/race distribution per image. |
| `domain/analysis/image_analysis.py` | `analyze_nsfw` | Public entry point for the NSFW model, returning one probability per image. |
| `domain/analysis/derived_features.py` | `pose_geometry` | Framing scalars from the 33 landmarks: head, shoulder and hip widths, torso and leg lengths, head and shoulder positions, lateral asymmetry, and the count of detected landmarks. Lengths are in MediaPipe's own units and are not clamped to the frame. |
| `domain/analysis/derived_features.py` | `face_geometry` | Face count, area fractions, centre position, and mean detector confidence from the bbox cells. |
| `domain/analysis/derived_features.py` | `dominant_category` | The most probable label and its probability from one person-attribute distribution. |
| `domain/analysis/derived_features.py` | `presence` | Whether a pose, a left hand and a right hand were detected, judged on landmark visibility above `analysis_pose_visibility_threshold` rather than on landmark existence. |
| `domain/analysis/derived_features.py` | `prompt_features` | Prompt structure: length, term count and density, mean and maximum term weight, share of hand-written weights, nesting depth, connector count, duplicates, and normalised term position. |
| `domain/analysis/derived_features.py` | `mean_visibility` | Mean visibility over the named landmarks, ignoring the ones not detected. |
| `domain/analysis/derived_features.py` | `HAND_LANDMARKS` | Landmark groups for left and right hands. Landmark names are `POSE_LANDMARK_NAMES` in `domain/analysis/mediapipe_analysis.py`; the visibility threshold the presence splits use is `analysis_pose_visibility_threshold`. |
| `domain/analysis/attribute_analysis.py` | `FaceAttributeAnalyzer` | Predicts perceived age, gender, and race from face images. |
| `domain/analysis/attribute_analysis.py` | `NSFWAnalyzer` | Predicts NSFW score from images. |
| `domain/analysis/attribute_analysis.py` | `AGE_LABELS` | Age category label set. |
| `domain/analysis/attribute_analysis.py` | `GENDER_LABELS` | Gender category label set. |
| `domain/analysis/attribute_analysis.py` | `RACE_LABELS` | Race category label set. |
| `domain/analysis/mediapipe_analysis.py` | `MediaPipeAnalyzer` | Detects faces and body pose through the injected MediaPipe provider. |
| `domain/analysis/mediapipe_analysis.py` | `POSE_LANDMARK_NAMES` | MediaPipe Pose landmark names in model output order. |
| `domain/analysis/trueskill.py` | `Rating` | Dataclass holding mu_skill and sigma_uncertainty. |
| `domain/analysis/trueskill.py` | `INITIAL_MEAN` | Initial rating mean constant. |
| `domain/analysis/trueskill.py` | `INITIAL_UNCERTAINTY` | Initial rating uncertainty constant. |
| `domain/comparison/comparison_recorder.py` | `ComparisonRecorder` | Comparison persistence and graph recording port consumer. |
| `domain/comparison/comparison_recorder.py` | `update_scores_after_comparison` | Update scores and ratings after one comparison. |
| `domain/comparison/algorithm/view.py` | `describe_graph` | Whole-graph ranking measurements: score, rating-mu, rating-sigma and link-count distributions, the link-level histogram, the sigma-threshold above/below split, single-win, single-loss and ready counts, ranked/unranked totals, the highest- and lowest-scoring images, and the `structure` block collected from `CrystalGraphPort.get_graph_stats`. Reads every node field through `NodeProxy`. |
| `domain/comparison/algorithm/view.py` | `GraphStats` | Typed payload returned by `describe_graph`. |
| `domain/comparison/algorithm/view.py` | `Distribution` | Typed payload: a measured series' min, max, mean, and ascending equal-width histogram. |
| `domain/comparison/algorithm/view.py` | `ScoreBucket` | Typed payload: one histogram bucket's `lower`, `upper`, and `count`. |
| `domain/comparison/algorithm/view.py` | `RankedExtremes` | Typed payload: one row of a top/bottom score table. |
| `domain/comparison/algorithm/view.py` | `describe_pair` | Phase-specific pair payload from the two nodes: per-image payloads, whole-graph measurements and structure, chain totals with the chain_small settler's small-chain target (`minimum_chains_for_pairing`, or the count of chains at or below `chain_length_threshold`), the chain_middle median loop's `median_status` payload (resolved flag, candidate filename, remaining and excluded counts, middle bound, nearest-exit counts, comparison estimates), the exact-count node tally (`matching_count`) for the count-family phases, the expected win probability, and the `cascade_range` min-max reporting of both outcomes. |
| `infrastructure/external_services/mediapipe_models.py` | `download_mediapipe_models` | Explicit MediaPipe model download and location handling. |
| `infrastructure/persistence/cleanup_orphans.py` | `cleanup_orphans` | Clean orphaned image and JSON companion files. |
| `infrastructure/persistence/folder_organizer.py` | `ensure_tier_structure` | Ensure score folders scored_0.0 through scored_1.0 exist. |
| `core/filesystem/operations.py` | `DeletionMode`, `delete_file`, `delete_directory` | Generic deletion helpers accepting one path or an iterable of paths. `mode` is required: `PERMANENT` uses `unlink`/`rmtree`, `TRASH` uses `send2trash`. Missing paths are skipped; a 3s-delayed `tqdm` indicator shows on slow runs. |
| `core/io/operations.py` | `read_json`, `write_json` | Raw JSON file IO copied from the former FileManager methods: plain `json.load`/`json.dump`, distinct from the transforming `load_json` and atomic `atomic_write_json` in `core.io.serialization`. |
| `core/utilities/helpers.py` | `delete_full_vectors`, `remove_derived_caches` | Delete derived vector files and all split categories except `image/`, or only the named derived caches; both call the core deletion helpers with `PERMANENT` mode. |
| `core/filesystem/paths.py` | `models_dir` | Path to the models output directory. |
| `core/filesystem/paths.py` | `mediapipe_models_dir` | Path to the downloaded MediaPipe models directory. |
| `core/filesystem/paths.py` | `training_plots_dir` | Path to the training plots directory. |
| `core/filesystem/paths.py` | `analysis_dir` | Path to the parameter-analysis output directory. |
| `core/filesystem/paths.py` | `training_model` | Path to the training model artifact. |
| `infrastructure/persistence/database.py` | `get_db_connection` | Open a configured SQLite connection. |
| `infrastructure/persistence/images_repository.py` | `list_nodes` | Read image rows from SQLite, including the stored `added_at` file mtime used for added-newest/oldest sorting. |
| `infrastructure/persistence/parameters_repository.py` | `SQLiteParameterRepository` | Upsert shared `parameters`, replace an image's weighted `image_parameters` links, list options and per-image links, and resolve matching filenames for gallery search. |
| `infrastructure/persistence/comparisons_repository.py` | `add_comparison` | Insert a comparison row into SQLite. |
| `infrastructure/persistence/comparisons_repository.py` | `add_comparisons_bulk` | Insert many comparison rows in one transaction, returning one id per input row. |
| `infrastructure/persistence/images_repository.py` | `add_images_bulk` | Insert many image rows in one transaction, preserving each row's `added_at` file mtime. |
| `infrastructure/persistence/images_repository.py` | `update_image_rating_states_bulk` | Apply many rating updates in one transaction. |
| `infrastructure/persistence/path_handler.py` | `pop_sync_counters` | Return and reset the metadata-sync written/skipped counters. |
| `infrastructure/persistence/file_manager.py` | `FileManager` | Concrete filesystem-port implementation. |
| `infrastructure/ml_models/model_loader.py` | `ModelLoader` | Concrete ML model loading implementation. |
| `infrastructure/ml_models/model_loader.py` | `ComfyVisionModel` | Vision-model wrapper that loads through ComfyUI memory management on every call. |
| `infrastructure/ml_models/model_loader.py` | `ComfyEmbeddingModel` | Embedding-model wrapper that loads through ComfyUI memory management on every call. |
| `infrastructure/ml_models/model_loader.py` | `ComfyAttributeModel` | Attribute-model wrapper that loads through ComfyUI memory management on every call. |
| `infrastructure/ml_models/model_loader.py` | `MultiTaskClipVisionModel` | Multi-head face attribute network (age, gender, race). |
| `infrastructure/cache/memory_cache.py` | `InMemoryCache` | In-memory TTL cache implementation. |

## Configuration and documentation

| Path | Description |
|---|---|
| `.github/workflows/check-deps.yml` | Dependency drift workflow. |
| `config/config.json` | Main runtime configuration. |
| `config/prepare_config.json` | Image preparation settings. |
| `config/ranking_config.json` | Ranking settings. |
| `config/training_config.json` | Training settings. |
| `config/vector_config.json` | Vector-generation settings. |
| `config/README.md` | Configuration directory guidance. |
| `experiments/delete_high_comparison_files.ipynb` | Destructive ranked-file cleanup notebook. Rebuilds the graph from the database through `build_cli_deps`, selects node proxies whose `link_count` exceeds `MIN_COMPARISONS`, and computes ranked companion JSON paths with `compute_path_from_filename`; a preview flag guards deletion and `LIMIT` caps the selection. |
| `experiments/delete_loops.ipynb` | Loop-cutting notebook. Rebuilds the graph through `build_cli_deps`, builds the cut graph from chain-manager links, runs `build_cut_graph`/`run_cut_phase` with `ALLOW_NON_POSITIVE_GAP`, renders winner/loser grids, and applies staged removals through `remove_comparison` with `cycles_after_removal` verification. Preview mode guards writes. |
| `experiments/add_informative_comparisons.ipynb` | Comparison-addition notebook. Builds/ranks score-gap pairs with an optional middle-pool filter, shows every candidate in a configurable-size ipywidget selector with filename/score captions and min-max cascade ranges, and commits oriented `(winner, loser)` pairs into `ready_pairs` only on confirm. A rerun with `ready_pairs` skips generation and selection; preview keeps the list and warns, while non-preview copies it, clears `ready_pairs`, and writes once. |
| `experiments/parameters_analysis.ipynb` | Merged analysis notebook: parameter sections 1,2,3,5,5b,6,7,8,9; prompt sections 1,3,4,4b,5,6,7,8; all score-influence tasks. Uses `build_cli_deps`, `ExperimentContext`/`load_experiment_context`, `path_for=resolve_image_path`, current `analysis_min_images_per_term`, `analysis_pose_visibility_threshold`, `rule_min_comparisons`, and `load_feature_rule(n_features_in)`. The former `filter_comparison`, `comparison`, `cluster_summary`, and `characteristics` tables are now charts with plain-language labels. |
| `experiments/scores_analysis.ipynb` | Score-form and replay-stability notebook. Previews the current public score, compares public/TrueSkill/position score forms with 2D histograms and percentile grids, then uses `replay_statistics` for rank, score-distribution, movement, sigma, histogram, and image-gallery figures over random comparison orders. |
| `experiments/better_worse_distribution.ipynb` | Better/worse count distribution notebook. Builds transitive known and direct better/worse link counts from node proxies, shows totals grouped by count (binned transitive histograms with exact low-count totals, exact direct-count bars), the same totals as stacked better/worse bars labeled with better, worse, and sum per bar, then shows average-count bars grouped by score bin (the same bin count over the configurable public/TrueSkill/position score range) with std error bars and dashed average +/- std lines, and the same grouping as stacked average better/worse bars labeled with better, worse, and sum averages per bar and dashed sum average +/- std lines, from `informative_pairs.score_values`. |
| `experiments/informative_pairs.py` | Pair pipeline for the comparison-addition notebook: score-form values, absolute-bounded score-gap sampling, sigma/settled filtering, optional middle-pool node filtering, cascade ranking by minimum threshold, optional cap, and ascending or descending order, per-image detail lines, oriented pair titles, and comparison writes. |
| `experiments/selection_ui.py` | Ipywidget selector for committed comparison pairs. Renders configurable square aspect-preserving thumbnails with wrapping filename/score/position/better-worse/link captions, min-max cascade ranges, green/red winner/loser borders, and confirm logic that fills only `ready_pairs`. |
| `experiments/loop_ops.py` | Notebook glue for loop-cutting: winner/loser grid captions and staged comparison removal. |

## Core

| Path | Description |
|---|---|
| `core/__init__.py` | Core package marker and overview. |
| `core/configuration/__init__.py` | Configuration package exports. |
| `core/configuration/settings.py` | JSON configuration loading and validation, exposing a read-only validated view plus the typed config payload shapes it validates against. |
| `core/filesystem/__init__.py` | Filesystem path package exports. |
| `core/filesystem/paths.py` | Runtime path constants for config, output, vectors, models, and caches. |
| `core/observability/__init__.py` | Logging package exports. |
| `core/observability/logger.py` | Structured logging, formatting, and synchronous log capture. |
| `core/io/__init__.py` | Serialization package exports. |
| `core/io/serialization.py` | JSON/JSONL serialization, atomic writes, image discovery, and batch collection. |
| `core/utilities/__init__.py` | Utility package exports. |
| `core/utilities/concurrency.py` | Sequential and threaded batch execution helpers. |
| `core/utilities/helpers.py` | Cache, model, vector, and image export cleanup helpers. |
| `core/utilities/tests/test_concurrency.py` | Ordered worker-pool execution and result mapping tests. |

## Domain

| Path | Description |
|---|---|
| `domain/__init__.py` | Domain package marker and overview. |
| `domain/graph/__init__.py` | Graph package exports. |
| `domain/graph/chain_manager.py` | In-memory graph topology: directed edges, chains, components, and the link history that backs the ranking phases. Owns the structural counts — including the per-node transitive better/worse reach counts and cascade range queries — every proxy and the graph facade expose. |
| `domain/graph/node_proxy.py` | Node proxy exposing one node's graph data and navigation. |
| `domain/graph/link_proxy.py` | `LinkRecord` and the proxy that exposes one comparison edge. |
| `domain/graph/chain_proxy.py` | Chain proxy exposing one ordering of nodes. |
| `domain/graph/component_proxy.py` | Component proxy exposing one connected subgraph. |
| `domain/graph/tests/__init__.py` | Graph test package marker. |
| `domain/graph/tests/test_chain_manager.py` | Chain-manager behavior tests, including the transitive better/worse reach counts and cascade score/range behavior. |
| `domain/vectors/__init__.py` | Vector package exports. |
| `domain/vectors/terms.py` | Prompt and term extraction structures, plus `common_prompt_partials`: maximal prompt substrings (min `COMMON_PARTIAL_MIN_LENGTH` chars) shared by every image with weight ranges, excluding exact shared terms and stopword/single-character fragments. |
| `domain/vectors/helpers.py` | Vector helper functions. `flatten_entry` merges `custom_text` fields with top-level keys (top-level wins) and is shared by `get_value_from_entry` and gallery parameter indexing. |
| `domain/vectors/number_vector.py` | Scalar numeric vector implementations. |
| `domain/vectors/keypoint_vector.py` | Keypoint vector implementation. |
| `domain/vectors/position_vector.py` | Position vector implementation. |
| `domain/vectors/map_vector.py` | Map-backed vector implementation. |
| `domain/vectors/person_map_vector.py` | Person-map vector implementation. |
| `domain/vectors/embedding_vector.py` | Embedding vector implementation. |
| `domain/vectors/image_vector.py` | Image vector base and processing behavior; calls the loaded vision model directly and reads its device from the model. |
| `domain/vectors/tests/__init__.py` | Vector test package marker. |
| `domain/vectors/tests/test_terms.py` | Term extraction tests, plus common-partial coverage: shared phrases, sub-word matches, three-image intersection, exact/stopword exclusion, and weight ranges. |
| `domain/analysis/mediapipe_analysis.py` | Face and pose analysis through MediaPipe. |
| `domain/analysis/attribute_analysis.py` | Age, gender, race, and NSFW model analysis; calls the loaded attribute models directly and reads their device from the model. |
| `domain/analysis/__init__.py` | Analysis package marker. |
| `domain/analysis/trueskill.py` | Rating update, replay, and public-score calculations. |
| `domain/analysis/replay_statistics.py` | `ReplayStatistics` and `replay_statistics`. Replays stored comparisons in seeded random orders and derives public, conservative TrueSkill, and sigma statistics, production-order baselines, midranks, and finite z-scores for score-stability analysis. |
| `domain/analysis/image_analysis.py` | Image metrics, metadata, and batch analysis orchestration. |
| `domain/training/calibration.py` | Training calibration helpers. |
| `domain/training/__init__.py` | Training package marker. |
| `domain/training/grid.py` | Training grid definitions. |
| `domain/training/matrix_analysis.py` | Training matrix analysis. `MatrixAnalyzer.export_records` returns one record per surviving cell, upper triangle only; the caller writes it, so an analysis notebook can chart the same rows. `get_text_weight` falls back to unit weight when a trailing weight marker is not a number, so one malformed prompt token cannot abort a whole run. |
| `domain/training/frequent_combinations.py` | Boolean image/property matrix creation and two combination enumeration paths. The dense path caches multiplied/intersected matrices and filters image rows; the sparse path caches combinations, offsets, and flat matching image IDs per level, and reconstructs batch-local matrices in workers using `core.utilities.concurrency.parallel_for`. Both paths seed from the minimum-support, non-full-coverage columns, bound candidate extensions to the minimum and maximum counts, and dedupe combinations whose matching image sets are identical at merge time. |
| `domain/training/statistics.py` | Statistical helpers for score comparisons: `benjamini_hochberg` returns BH-adjusted q-values, `mann_whitney_pvalue` gives the two-sided p-value for two score groups, `cliffs_delta` gives the effect size in O(n log n), and `correlation_with_ci` returns a Pearson or Spearman coefficient with a bootstrap interval and its p-value. `max_statistic_bootstrap` corrects a whole screened family of binary-condition effects with the Westfall-Young max-T bootstrap, returning a family-wise threshold that widens as conditions overlap, and reports progress through an optional callback. |
| `domain/training/statistics.py` | `CorrelationResult` | Dataclass holding a coefficient, its bootstrap interval, its p-value, and the sample size behind it. |
| `domain/training/statistics.py` | `MaxStatisticResult` | Dataclass holding each condition's observed effect, its family-wise p-value, the largest effect expected from noise alone at the requested confidence, and the resample count behind both. |
| `domain/analysis/tests/__init__.py`, `domain/analysis/tests/test_derived_features.py` | Derived-feature tests: landmark geometry, the presence splits and their threshold, face geometry, attribute dominance, and prompt structure. |
| `domain/training/tests/__init__.py`, `domain/training/tests/test_statistics.py`, `domain/training/tests/test_matrix_analysis.py`, `domain/training/tests/test_frequent_combinations.py` | Statistical helper tests and the matrix record-export tests, plus the frequent-combination tests: sparse seeds ignore the maximum and drop full-coverage columns, over-maximum parents are kept so deeper in-range subsets stay reachable, identical match sets dedupe at merge time, and the qualifying-extension mask respects the minimum and its ordering. |
| `domain/data_transformation/__init__.py` | Transformation package marker. |
| `domain/data_transformation/data_transformer.py` | Feature transformation pipeline: optional interaction expansion and gain-based feature filtering with width-validated cached rules and the composite rule fingerprint. |
| `domain/comparison/__init__.py` | Comparison package marker. |
| `domain/comparison/comparison_recorder.py` | Comparison persistence and graph recording port consumer. |
| `domain/comparison/algorithm/__init__.py` | Ranking algorithm package marker. |
| `domain/comparison/algorithm/phase_order.py` | Ranking phase metadata, direct phase dispatch, and on-demand selection data preparation. `get_phases` derives sequential phase numbers and a red-to-violet palette from the active entries; the fallback entry keeps its gray color. |
| `domain/comparison/algorithm/history_collapse.py` | Pair canonicalization, sortable timestamp parsing, and the pure history collapse that reduces imported comparisons to a deterministic survivor set. The single owner of all three. |
| `domain/comparison/algorithm/loop_detection.py` | `build_cut_graph`, `proxy_scores`, `run_cut_pass`, `run_cut_phase`, `cycles_after_removal` | Cuts one cycle at a time until each cyclic SCC is acyclic. `run_cut_pass` only considers edges whose loser scores above the winner unless `allow_non_positive_gap` is set; when no edge qualifies, diagnostics name that flag and the SCC stays uncut, making `run_cut_phase` report an incomplete result. |
| `domain/comparison/algorithm/graph_helpers.py` | Graph-query, candidate-pool, and collapsibility helpers. |
| `domain/comparison/algorithm/pair_active.py` | `select_exact_count_pair`, `_middle_matching_count`, `filter_to_middle_pool`, `_middle_anchor_key`, `_middle_opponent_key`, phase functions | Active pair selection for the ranking phases. Every phase forms candidates, runs the shared `filter_existing_pairs` and `shortlist_by_cascade`, then applies its own selector. `select_exact_count_pair` pairs an anchor with a pool of candidates sharing an exact win/loss count. `filter_to_middle_pool` keeps nodes whose closest exit count is within the middle bound; the notebook calls this same helper. Chain middle uses half the image count as its middle bound, picks the side from the candidate closest to an exit, chooses the anchor with the highest within-cap opposite count on that side, then ranks opponents by matching-count proximity. Phase functions, in execution order: seed coverage, anchor insert, exact-count families, chain middle (picks the side from the closest-to-exit candidate, takes the highest within-cap-opposite-count image on that side as anchor, then takes the first pair from the cascade shortlist), uncertainty refine, chain small (pairs small-chain extreme nodes with long-chain main members so each chain grows past the length threshold), and fallback. After the retry limit, exact-count and chain-middle selection disables the same-path check; otherwise it stays enabled. Both pair members come from the supplied candidate nodes. |
| `domain/comparison/algorithm/pair_candidates.py` | `seed_pool_size`, seed-coverage pool helpers, anchor selectors, chain-member collectors | Candidate and anchor selection for the pairing phases. `collect_small_chain_anchors` returns each chain's extreme main nodes and `collect_long_chain_opponents` returns every main-chain member of the given chains; both filter to the supplied candidates, sort least-compared first, and cap by `lru_size`. |
| `domain/comparison/algorithm/pair_opponents.py` | `get_compatible_nodes`, opponent selectors | Self-exclusion and opponent-pool shaping for the pairing phases. `get_compatible_nodes` drops the anchor from a candidate pool and returns None when empty; the seed-coverage, anchor-insert, and uncertainty-refine selectors filter, sort, and cap their pools. |
| `domain/comparison/algorithm/pair_pipeline.py` | `Pair`, `form_candidate_pairs`, `filter_existing_pairs`, `shortlist_by_cascade`, `sigma_range_cap`, `closest_score_pair` | Pair formation; `filter_existing_pairs` removes canonicalized history pairs and, unless disabled, batches same-path pairs into one reachability mask, then caps at `lru_size`; `shortlist_by_cascade` keeps the `lru_size // 4` pairs with the highest capped cascade value, using half the node count as the cap; sigma range caps and closest or widest score-gap selection. |
| `domain/comparison/algorithm/tests/test_pair_active_pipeline.py` | Active-pair candidate-boundary and fallback filtering test. |
| `domain/comparison/algorithm/tests/test_pair_active_anchor.py` | Anchor Insert seed-pool eligibility, opponent ordering, and load-spreading tests. |
| `domain/comparison/algorithm/tests/test_pair_active_refine.py` | Uncertainty Refine target selection, seed-pool eligibility, and load-spreading tests. |
| `domain/comparison/algorithm/tests/test_pair_active_rules.py` | Extracted phase-rule and shared exact-count selector tests, median flanker and small-chain settler tests, callback-free orchestration, explicit intermediate results for nested calls, and fallback pair selection when the same-path filter finds no opponents after the retry limit. |
| `domain/comparison/algorithm/tests/test_phase_order.py` | Phase dispatch tests for direct calls and on-demand, reused selection data. |
| `domain/comparison/algorithm/tests/test_loop_detection.py` | Tied-cycle refusal with a diagnostic pointing at `allow_non_positive_gap`, forced cutting with sigma tie-breaking, and unchanged positive-gap cutting. |
| `domain/comparison/algorithm/tests/test_history_collapse.py` | History-collapse behavior tests: duplicate two-sided histories, contradictions, self-links, missing nodes, and deterministic survivor ordering. |
| `domain/comparison/algorithm/tests/test_pair_opponents.py` | Opponent-selection test: `get_compatible_nodes` returns None when only the anchor itself remains in the pool. |
| `domain/comparison/algorithm/merge_sort_ranker.py` | Pair selection orchestration for merge-sort ranking. |
| `domain/comparison/algorithm/view.py` | Ranking view and response shaping helpers. Owns the whole-graph ranking measurements in `describe_graph`; `describe_pair` is a projection of that payload. |
| `domain/comparison/tests/test_comparison_recorder.py` | Comparison recorder rating-state synchronization parity tests. |
| `domain/ports/__init__.py` | Domain port exports. |
| `domain/ports/cache.py` | Cache provider protocol. |
| `domain/ports/ml_providers.py` | ML provider protocols. |
| `domain/ports/repository.py` | Image and comparison repository protocols. |
| `domain/ports/comparison.py` | `PairingProcessorPort` | Full pairing-processor application protocol: processing state, batch processing, ranked-tree/database sync, and rebuild surface. |
| `domain/ports/files.py` | Filesystem service protocol. |
| `domain/ports/loading.py` | Model, map, batch, and training loader protocols, plus the callable vision, embedding, attribute, transform, and processor surfaces those loaders return. |
| `domain/ports/loading.py` | `TrainingLoader` | Training-vector, model-artifact, and cached-rule loader protocol; rule loads and saves are width-validated and memoize per-rule digests. |
| `domain/ports/loading.py` | `ModelTrainingService` | Complete trainer surface mirrored from `ModelTrainer`: metric directions, verbosity, build/fit/evaluate methods, callbacks, and result properties for the feature-importance model. |
| `domain/ports/loading.py` | `ScoringModel` | Loaded training model surface used for scoring and plotting. |
| `domain/ports/graph.py` | CrystalGraph application port (Protocol); `add_comparisons_bulk` shares the single insert transaction per batch. |

## Application

| Path | Description |
|---|---|
| `application/__init__.py` | Application package marker. |
| `application/services/__init__.py` | Application service exports. |
| `application/services/vector_list.py` | Vector collection and derived-data service. |
| `application/services/pairing_processor.py` | Ranked-image discovery, database rebuild, metadata sync, and rating replay. Ratings replay in stored link order so repeated rebuilds of unchanged files reproduce identical values. |
| `application/services/scoring_service.py` | ComfyUI-facing scoring orchestration; applies the configured transforms in training order in batch-size chunks and raises when the transformed width cannot match the model. |
| `application/services/graph_service.py` | CrystalGraph facade over graph state and repositories. `get_graph_stats` returns the `GraphStructure` counts owned by `ChainManager`; cascade score and range queries delegate to the chain manager. `add_image`, `add_images_bulk`, and `rebuild_from_database` intentionally leave the in-memory node map to be replaced wholesale by the next rebuild; `update_image_rating_state` and `update_image_rating_states_bulk` require the filename to be present in that map and raise `KeyError` otherwise. |
| `application/services/tests/test_pairing_processor.py` | PairingProcessor filesystem-boundary and rebuild behavior tests. |
| `application/data_transform/__init__.py` | Application transformation package marker. |
| `application/data_transform/prepare_data.py` | Training-data preparation orchestration. |
| `application/hyperparameters/hyperparameter_optimizer.py` | Hyperparameter search orchestration; `load_training_data` applies the optional transforms (interactions, feature filter, comparison filter) in order and returns the data with its rule fingerprint. |
| `application/hyperparameters/__init__.py` | Hyperparameter package marker. |
| `application/analysis/__init__.py` | Application analysis package marker. |
| `application/analysis/inputs.py` | `AnalysisInputs` and `collect_analysis_inputs`. Gathers the filename-keyed scores from the training loader and the prompt tags from the ranked database for both analyzers. Deliberately does not read `vectors.jsonl`, which holds embeddings and no score. |
| `application/analysis/experiment_context.py` | `ExperimentContext` and `load_experiment_context`. Replays the comparison rule into public scores and per-image counts, loads the comparison-rule target, and decodes the prompt, negative-prompt and dominant-model values shared by the experiment notebooks. |
| `application/analysis/row_fields.py` | Decoders for the text sidecar's values, which the writer stringifies: numbers arrive as strings and one-hot parameter maps as Python repr strings. Each helper prefers the real type and falls back to parsing. `as_object_list` covers the bbox, pose landmark and person-attribute columns, which the writer stores as repr strings of a list of dicts. |
| `application/analysis/feature_rows.py` | Flat feature table from scored text-sidecar rows, plus face, landmark, and detection-presence records for charts. |
| `application/analysis/score_influence.py` | Condition extraction and fixed-combination fold/permutation calculations for the score-threshold experiment. Dense inputs use a combination-to-row mapping; sparse inputs are read by combination index. `combination_twin_labels` lists condition tuples covering exactly the same images as a kept combination. Saved caches persist combination indices and condition names beside the analysis parameters; the caller supplies text rows and score mappings, and plotting remains in the notebook. |
| `application/analysis/tests/test_feature_rows.py` | Feature-table tests: cell decoding, the chart frames, the presence splits, and the missing-column error. |
| `application/analysis/run_stats.py` | Ranking-measurement printer. `run_stats` is the `scorer.py analyze stats` entry point and `print_stats` takes an already-collected `GraphStats`, so the analyze endpoint prints the same numbers the CLI does without walking the graph twice. |
| `application/analysis/run_parameter_analysis.py` | Parameter-analysis runner. Streams the text sidecar per analysis pass and writes to `core.filesystem.paths.analysis_dir`. |
| `application/analysis/run_matrix_analysis.py` | Matrix-analysis runner. `scored_rows` unpacks the sidecar's `{filename: payload}` rows and keeps only the generation parameters, because the build is quadratic in the parameter count. Writes `matrix_analysis.jsonl` under `analysis_dir` from `MatrixAnalyzer.export_records`. |
| `application/analysis/parameter_analysis.py` | Parameter-analysis service. Joins scores to rows by filename, extracts weighted prompt terms through `domain.vectors.terms.extract_terms`, and writes per-parameter, per-term and report artifacts under `core.filesystem.paths.analysis_dir`. |
| `application/analysis/parameter_analysis.py` | `analyze_term_correlations` | Scores every weighted prompt term in both prompt polarities and returns `TermCorrelationSummary` per polarity while still writing `term_correlations.json`. Terms below `analysis_min_images_per_term` are counted and left unranked. Each kept term reports its presence mean, the mean of the images lacking it, the gap between them, a Mann-Whitney p-value, its BH-corrected q-value, and Cliff's delta. |
| `application/analysis/parameter_analysis.py` | `TermCorrelationSummary` | One polarity's term records plus the row, unique-term, kept and dropped counts behind them. |
| `application/analysis/tests/__init__.py` | Analysis test package marker. |
| `application/analysis/tests/test_analysis.py` | Analyzer schema tests: the sidecar row shape, the filename join, the stringified-column decoders, weighted term output with separated positive/negative groups, the matrix column whitelist, and that no analysis module references `vectors_file`. |
| `application/analysis/tests/test_score_influence.py` | Score-influence tests: numeric families surviving the recorded-count floor, full-coverage condition drops, first-label keeping for identical masks, bounded combination measurement, cache identifiers, cache keys that separate condition vocabularies, and that the batched sparse analysis reproduces every dense fold measurement and null lift across rounds, including refusing a total above the maximum. |

## Adapters

| Path | Description |
|---|---|
| `adapters/__init__.py` | Adapter package marker. |
| `adapters/server/__init__.py` | Server adapter package marker. |
| `adapters/server/main.py` | Flask application factory and composition root. |
| `adapters/server/deps.py` | Server dependency container and CLI dependency conversion. |
| `adapters/server/compressed_image.py` | Image response compression helper. |
| `adapters/server/endpoints/__init__.py` | Endpoint package marker. |
| `adapters/server/endpoints/database.py` | Database HTTP endpoints. |
| `adapters/server/endpoints/analyze.py` | Analysis HTTP endpoints. |
| `adapters/server/endpoints/training.py` | Training HTTP endpoints. |
| `adapters/server/endpoints/build.py` | Build HTTP endpoints. |
| `adapters/server/endpoints/files.py` | File-management HTTP endpoints. |
| `adapters/server/endpoints/comparison.py` | Comparison HTTP endpoints. `POST /api/ranking/skip` keeps the named filename in the recent-images deque and, when `free_filename` is supplied, removes that counterpart so it can be paired immediately. |
| `adapters/server/endpoints/gallery.py` | Gallery HTTP endpoints. Filtering, search, sorting, and pagination are served by `GET /api/gallery/images`, whose `score_type` parameter selects the public, trueskill, or position score form for filtering, sorting, and the returned `score`; the same form drives opponent scores in `GET /api/gallery/history`. The `sort` parameter accepts `score_asc`/`score_desc`, `comparisons_asc`/`comparisons_desc`, and `added_asc`/`added_desc` (stored `added_at` file mtime, newest or oldest added). A `filters` JSON query parameter carries grouped weighted terms (prompt, model, LoRA, and filename kinds; filename matches node filenames by substring and ignores weights; null weight bounds mean the term matches at every weight, a range applies only when both bounds are given); AND binds tighter than OR both within each group and between groups, and legacy flat `terms` are accepted. `GET /api/gallery/options` supplies all matching prompt/model/LoRA/filename options without a result cap, `GET /api/gallery/image/<filename>` adds the image's indexed parameters and metadata fields, and `POST /api/gallery/common` reports properties shared by two or more selected images, with inexact prompt overlaps flagged `partial`. Legacy comma-separated `tags` and `search_mode` still work. |
| `adapters/server/endpoints/maps.py` | Map HTTP endpoints. |
| `adapters/server/tests/test_compressed_image.py` | Compressed-image adapter tests. |
| `adapters/server/tests/test_ranking_skip.py` | Skip-endpoint tests for keeping one filename in the recent cache and freeing its paired filename. |
| `adapters/server/tests/test_gallery_search.py` | Structured gallery search tests: weighted ranges, AND/OR grouping, forced model OR, the `filters` payload contract, filename substring/negated search, uncapped options, filename options, and the image endpoint's parameters/metadata. |
| `infrastructure/persistence/tests/test_parameters_repository.py` | Parameter upsert, replacement, lookup and option-listing tests. |
| `adapters/server/tests/__init__.py` | Server test package marker. |
| `adapters/comfyui/__init__.py` | ComfyUI node exports. |
| `adapters/comfyui/node_registry.py` | Node registration mappings. |
| `adapters/comfyui/services.py` | ComfyUI composition root and service wiring. |
| `adapters/comfyui/nodes/__init__.py` | Node package marker. |
| `adapters/comfyui/nodes/aesthetic_score/__init__.py` | Aesthetic-score node package marker. |
| `adapters/comfyui/nodes/aesthetic_score/node.py` | AestheticScore node implementation. |
| `adapters/cli/__init__.py` | CLI package marker. |
| `adapters/cli/main.py` | Argument parser and command dispatch. |
| `adapters/cli/deps.py` | CLI dependency composition root. |
| `adapters/cli/commands/__init__.py` | CLI command package marker. |
| `adapters/cli/commands/server.py` | Server command. |
| `adapters/cli/commands/training.py` | Training and HPO commands. |
| `adapters/cli/commands/vectors.py` | Vector-generation commands. |
| `adapters/cli/commands/database.py` | Database maintenance commands. |

## Frontend assets

| Path | Description |
|---|---|
| `adapters/frontend/analyze/analyze.css` | Analysis page styles. |
| `adapters/frontend/analyze/analyze.html` | Analysis page markup. |
| `adapters/frontend/analyze/analyze.js` | Analysis page behavior. Extends `SectionView`. Renders the graph structure cards from the stats payload. |
| `adapters/frontend/build/build.css` | Build page styles. |
| `adapters/frontend/build/build.html` | Build page markup. |
| `adapters/frontend/build/build.js` | Build page behavior. Extends `SectionView` and adds the prepare-limit buttons. |
| `adapters/frontend/comparison/compare.css` | Comparison page styles. |
| `adapters/frontend/comparison/compare.html` | Comparison page markup. |
| `adapters/frontend/comparison/compare.js` | Comparison page controller. |
| `adapters/frontend/comparison/compare_queue.js` | Comparison queue behavior. |
| `adapters/frontend/comparison/compare_view.js` | Comparison view rendering, including the chain-middle cascade min-max range in the footer and debug panel. |
| `adapters/frontend/database/database.html` | Database page markup. |
| `adapters/frontend/database/database.js` | Database page behavior. Extends `SectionView`. |
| `adapters/frontend/gallery/gallery.css` | Gallery page styles. |
| `adapters/frontend/gallery/gallery.html` | Gallery page markup. |
| `adapters/frontend/gallery/gallery.js` | Gallery page behavior. Score-type filtering/sorting, per-card selection of 2+ images with a common-properties panel, detail-view parameters with click-to-search, selection clearing on every new search, and the shared Compare Selected bridge. Search-group editing is delegated to `search.js`. |
| `adapters/frontend/gallery/search.js` | `GallerySearchGroups`: grouped prompt/model/LoRA/filename term editor owned by `GalleryView` through save/search callbacks. Owns storage-vs-query reads (enable checkboxes, collapsed groups, opt-in weight limits where null query weights match every weight), compact contextual term rows (separate drag handle and enable checkbox, Join hidden on first items, NOT button, Limit checkbox with sliders only shown when limiting), term option loading, connectors, and SortableJS drag reordering of terms (within and between groups) and groups. |
| `adapters/frontend/graph/graph.css` | Graph section styles. |
| `adapters/frontend/graph/graph.html` | Graph section markup: filters, physics, visibility, toolbar, viewport and stats. |
| `adapters/frontend/graph/vendor/three.min.js` | Locally vendored Three.js r128 used for batched point/line drawing. |
| `adapters/frontend/graph/vendor/OrbitControls.js` | Locally vendored OrbitControls 0.128.0 for 2D pan and zoom. |
| `adapters/frontend/graph/js/constants.js` | Graph defaults, link-type names and `graph5_` storage prefix. |
| `adapters/frontend/graph/js/data.js` | `GraphModel`: typed-array node/link storage, link classification, filters, radii and rest lengths. |
| `adapters/frontend/graph/js/physics.js` | `GraphPhysics`: power-curve link springs, one spatial-grid pass combining radius repulsion and optional overlap collisions plus unconditional border push, node forces, integration and per-phase timing. |
| `adapters/frontend/graph/js/renderer.js` | `GraphRenderer`: Three.js points/line batches, camera culling, visibility alpha, picking and chain highlight. |
| `adapters/frontend/graph/js/controls.js` | `GraphControls`: control bindings, persistence, filter reads and HUD updates. |
| `adapters/frontend/graph/js/main.js` | `GraphMapView` class and `window.Sections.chains` registration; selection/Compare Selected bridge. |
| `adapters/frontend/training/training.html` | Training page markup. |
| `adapters/frontend/training/training.js` | Training page behavior. Extends `SectionView`. |
| `adapters/frontend/shared/css/index.css` | Shared frontend styles. Owns the section action and log chrome (`.section-title`, `.action-btn` and its `primary`/`danger` variants, `.log-area`, `.action-row`, `.action-desc`) scoped to the analyze, build, database and training containers, plus the range sliders used by the gallery and graph controls. |
| `adapters/frontend/shared/html/index.html` | Shared frontend shell markup. Hosts the Compare Selected control, which the router shows only for the gallery and chain-map sections. |
| `adapters/frontend/shared/js/api.js` | Shared API client. |
| `adapters/frontend/shared/js/index.js` | Shared frontend bootstrap and SPA router. Owns Compare Selected visibility and the selected count, and delegates the control's click to the current section instance's `compareSelected`. |
| `adapters/frontend/shared/js/logger.js` | Shared browser logging. Messages take optional detail arguments rendered into the log target and passed to the console; there is no timing argument. |
| `adapters/frontend/shared/js/section_view.js` | `SectionView` base class for the analyze, build, database and training views. Owns the container lookup, the scoped logger, the `data-action` and clear-log wiring, and the log echo. Subclasses supply a container id and logger name and override `afterInit` or `bindActions`. |
| `adapters/frontend/shared/js/utils.js` | Shared browser utilities. |

## Infrastructure

| Path | Description |
|---|---|
| `infrastructure/__init__.py` | Infrastructure package marker. |
| `infrastructure/persistence/__init__.py` | Persistence package exports. |
| `infrastructure/persistence/database.py` | SQLite connection and schema lifecycle. Creates `images`, `comparisons`, `parameters` and `image_parameters` with no migration or `ALTER TABLE` code; the database is rebuilt from scratch by the operator. |
| `infrastructure/persistence/comparisons_repository.py` | Comparison table operations and history cleanup; uses domain comparison helpers for canonicalization and timestamp parsing. |
| `infrastructure/persistence/cleanup_orphans.py` | Orphaned-file cleanup. |
| `infrastructure/persistence/deduplicate_scored.py` | Duplicate scored-file cleanup; sorts merged entries through `domain.comparison.algorithm.history_collapse.safe_parse_timestamp`. Cross-stem matching hashes only files whose byte size is shared, since a unique size cannot be a duplicate. |
| `infrastructure/persistence/folder_organizer.py` | Ranked-folder organization. |
| `infrastructure/persistence/images_repository.py` | Image table operations. |
| `infrastructure/persistence/path_handler.py` | Runtime path, image-file handling, and history sorting through `domain.comparison.algorithm.history_collapse.safe_parse_timestamp`. `resolve_image_path` tries the score-derived path before falling back to a filename search. |
| `infrastructure/persistence/file_manager.py` | Concrete filesystem-port implementation. |
| `infrastructure/persistence/tests/test_bulk_repository.py` | Bulk repository writes must match per-row writes, including ids. |
| `infrastructure/persistence/tests/test_deduplicate_scored.py` | Deduplication tests over temporary ranked trees, including same-stem and cross-stem matches. |
| `infrastructure/external_services/__init__.py` | External-service package marker. |
| `infrastructure/external_services/mediapipe_models.py` | Explicit MediaPipe model download and location handling. |
| `infrastructure/ml_models/batch_sizer.py` | Model batch-size estimation; profiles CUDA memory through the model's ComfyUI patcher and returns a conservative size on non-CUDA devices. |
| `infrastructure/ml_models/model_loader.py` | Vision, embedding, and attribute model loading; wraps each model in a ComfyUI `ModelPatcher` and resolves its device through ComfyUI memory management. |
| `infrastructure/ml_models/model_loader.py` | `set_hub_offline` | Flips Hugging Face hub offline mode after import-time constants were mirrored. |
| `infrastructure/ml_models/model_loader.py` | `verify_models_present` | Raises when configured models are not downloaded locally. |
| `infrastructure/ml_models/model_loader.py` | `download_configured_models` | Downloads every configured model in download mode. |
| `infrastructure/ml_models/__init__.py` | ML-model package marker. |
| `infrastructure/ml_models/tests/__init__.py` | ML-model test package marker. |
| `infrastructure/ml_models/tests/test_model_loader.py` | Patcher-wrapper tests: each vision, embedding, and attribute forward runs under `torch.no_grad`, so no autograd graph is retained across a batch. |
| `infrastructure/ml_models/image_export.py` | Image export implementation. |
| `infrastructure/ml_models/plot.py` | Training and analysis plotting. Also holds `plot_correlation_bars`, `plot_paired_bars`, `plot_correlation_heatmap`, `plot_image_grid`, and the face and pose position charts the analysis notebooks call. Chart labels use plain-language explanations of link strength, overlap, repeated-sample ranges, and random-chance floors. `plot_score_distribution` composes `plot_score_histogram` and `plot_score_bucket_distribution`. |
| `infrastructure/ml_models/mediapipe_provider.py` | MediaPipe provider implementation. |
| `infrastructure/ml_models/training/__init__.py` | Training implementation package marker. |
| `infrastructure/ml_models/training/pair_data.py` | Pairwise training-data construction. |
| `infrastructure/ml_models/training/model_trainer.py` | Model training execution. |
| `infrastructure/loading/maps_loader.py` | Map configuration and value loading. |
| `infrastructure/loading/__init__.py` | Loading package exports. |
| `infrastructure/loading/training_loader.py` | Training-vector and model artifact loading, including width-validated transform rules and their digests. |
| `infrastructure/cache/__init__.py` | Cache package exports. |
| `infrastructure/cache/memory_cache.py` | In-memory TTL cache implementation. |

## Tests

| Path | Description |
|---|---|
| `tests/conftest.py` | Shared transform-pipeline fixtures: temp rule paths, a training loader stubbed with keyed data, and a deterministic fake trainer. |
| `tests/test_architecture.py` | Layer-import, database-boundary, and proxy-construction architecture gates. |
| `tests/test_general.py` | General command, endpoint, and integration contract tests, including the AestheticScoreNode wiring and delegation tests. |
| `tests/test_graph_facade.py` | CrystalGraph facade and persistence-adapter integration tests. |
| `tests/test_rule_guards.py` | Transform-rule cache behavior: width validation, missing-rule errors, stale and legacy rule cache misses, digest memoization, and fingerprint composition. |
| `tests/test_training_data_pipeline.py` | `load_training_data` flag-matrix tests over the real loader and a fake trainer: raw passthrough, interactions before feature filter, comparison filtering, and fingerprint changes. |
| `infrastructure/ml_models/tests/test_batch_sizer.py` | Batch calibration through the public `get()` with a scripted allocator: marginal-cost acceptance, stale-fit ceiling, and the least-squares fit. |
