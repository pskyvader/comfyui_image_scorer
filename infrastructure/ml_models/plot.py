from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any
import warnings
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from PIL import Image
plt: Any = plt
import sklearn.metrics as _sklearn_metrics
r2_score: Any = getattr(_sklearn_metrics, "r2_score")
from statistics import mean, stdev

from ...core.observability.logger import get_logger, ModuleLogger

import math

from ...domain.ports.loading import TrainingLoader
from ...core.configuration.settings import config
from ...domain.training.calibration import apply_score_calibration, extract_score_calibration
from ...domain.training.statistics import mann_whitney_pvalue

logger: ModuleLogger = get_logger(__name__)


class PlotManager:
    """Manages all plotting functionality for model training and analysis."""

    @staticmethod
    def _prepare_finite_data(y: Any, preds: Any) -> tuple[np.ndarray, np.ndarray]:
        y_sample = np.asarray(y).ravel()
        preds = np.asarray(preds).ravel()
        mask = np.isfinite(y_sample) & np.isfinite(preds)
        if not mask.any():
            return np.array([]), np.array([])
        return y_sample[mask], preds[mask]

    @staticmethod
    def _calculate_scatter_sizes(
        counts: np.ndarray,
        min_size_px: float = 1.0,
        max_size_px: float = 800.0,
        power: float = 0.5,
    ) -> np.ndarray:
        counts_scaled = counts**power
        counts_norm = (counts_scaled - counts_scaled.min()) / (
            counts_scaled.max() - counts_scaled.min() + 1e-12
        )
        return min_size_px + counts_norm * (max_size_px - min_size_px)

    @staticmethod
    def _setup_scatter_axes(ax: Any, y_min: float, y_max: float) -> None:
        if np.isfinite(y_min) and np.isfinite(y_max):
            margin = max((y_max - y_min) * 0.02, 1e-6)
            ax.plot(
                [y_min - margin, y_max + margin],
                [y_min - margin, y_max + margin],
                "r--",
                label="perfect prediction",
                linewidth=2.0,
                zorder=10,
            )
            ax.set_xlim(y_min - margin, y_max + margin)
            ax.set_ylim(y_min - margin, y_max + margin)
            ax.set_aspect("equal", adjustable="box")

    @staticmethod
    def plot_scatter_comparison_continuous(
        y_plot: np.ndarray,
        p_plot: np.ndarray,
        plot: bool = True,
        min_size_px: float = 10.0,
        max_size_px: float = 100.0,
        power: float = 0.5,
        label_threshold: int = 10,
        title: str = "Actual vs Predicted (continuous)",
        x_label: str = "Actual",
        y_label: str = "Predicted",
        save_path: str | None = None,
        show: bool = True,
    ) -> None:
        if not plot:
            return

        sizes = PlotManager._calculate_scatter_sizes(
            np.ones(len(y_plot)), min_size_px, max_size_px, power
        )

        _, ax = plt.subplots(figsize=(6, 4))
        ax.scatter(
            y_plot,
            p_plot,
            s=sizes,
            alpha=0.85,
            edgecolors="none",
            zorder=5,
        )

        for x, y in zip(y_plot, p_plot):
            if round(x, 2) >= label_threshold:
                ax.annotate(
                    str(round(x, 2)),
                    (x, y),
                    textcoords="offset points",
                    xytext=(3, 3),
                    fontsize=8,
                    ha="left",
                    va="bottom",
                    zorder=20,
                )

        ymin = float(min(np.min(y_plot), np.min(p_plot)))
        ymax = float(max(np.max(y_plot), np.max(p_plot)))

        PlotManager._setup_scatter_axes(ax, ymin, ymax)

        ax.legend()
        ax.set_xlabel(x_label)
        ax.set_ylabel(y_label)
        ax.set_title(title)
        ax.grid(True)

        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches="tight")
        if plot and show:
            plt.show()

    @staticmethod
    def prepare_plot_data(y: Any, preds: Any) -> tuple[np.ndarray, np.ndarray]:
        y_sample, preds_sample = PlotManager._prepare_finite_data(y, preds)
        if y_sample.size == 0:
            logger.warning("No finite prediction/data pairs to plot; skipping compare plot.")
        return y_sample, preds_sample

    @staticmethod
    def print_comparison_metrics(
        y: Any,
        preds: Any,
        metrics: Any,
        objective: str | None,
        calibrated: bool,
    ) -> None:
        objective = objective or config["training"]["objective"]
        y_sample, p_sample = PlotManager._prepare_finite_data(y, preds)
        if y_sample.size > 0:
            sample_r2 = float(r2_score(y_sample, p_sample))
            label = "calibrated sample" if calibrated else "sample"
            logger.info(
                "Comparison metrics (%s): r2=%.4f, n=%d", label, sample_r2, len(y_sample)
            )
        if metrics is not None:
            if objective == "lambdarank":
                if hasattr(metrics, "pairwise_accuracy") and metrics.pairwise_accuracy is not None:
                    logger.info(
                        "Stored metrics: pairwise_accuracy=%.4f",
                        float(metrics.pairwise_accuracy),
                    )
                if (
                    hasattr(metrics, "score")
                    and hasattr(metrics, "primary_metric")
                    and metrics.primary_metric != "pairwise_accuracy"
                ):
                    logger.info(
                        "Stored metrics: %s=%.4f",
                        metrics.primary_metric,
                        float(metrics.score),
                    )
            elif "r2" in metrics:
                logger.info("Stored metrics: r2=%.4f", float(metrics["r2"]))

    @staticmethod
    def compare_model_vs_data(
        x: np.ndarray,
        y: np.ndarray,
        training_loader: TrainingLoader,
        plot: bool,
        limit: int,
        save_path: str | None,
        show: bool,
    ) -> None:
        rng = np.random.default_rng()
        size = min(limit, len(x))
        indices = rng.choice(len(x), size=size, replace=False)

        x_sample = x[indices]
        y_sample = y[indices]
        model = training_loader.load_training_model()

        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                category=UserWarning,
                message=".*X does not have valid feature names.*",
            )
            preds = model.predict(x_sample)

        diagnostics = training_loader.load_training_model_diagnostics()
        metrics = diagnostics if diagnostics is not None else None
        objective = config["training"]["objective"]

        calibration = extract_score_calibration(diagnostics)
        calibrated = False
        if objective == "lambdarank" and calibration is not None:
            preds = apply_score_calibration(preds, calibration)
            calibrated = True
        elif objective == "lambdarank":
            logger.warning(
                "No saved score calibration found; plotting raw ranker scores."
            )

        PlotManager.print_comparison_metrics(
            y_sample, preds, metrics, objective=objective, calibrated=calibrated
        )

        y_plot, p_plot = PlotManager.prepare_plot_data(y_sample, preds)

        if y_plot.size > 0 and p_plot.size > 0:
            if objective == "lambdarank":
                PlotManager.plot_scatter_comparison_continuous(
                    y_plot,
                    p_plot,
                    plot,
                    title="Actual vs Calibrated Predicted (ranking)",
                    x_label="Actual score",
                    y_label="Calibrated predicted score",
                    save_path=save_path,
                    show=show,
                )
            else:
                PlotManager.plot_scatter_comparison_continuous(
                    y_plot, p_plot, plot, save_path=save_path, show=show
                )

    @staticmethod
    def plot_loss_curve(
        result_metrics: dict[str, Any] | None = None,
        save_path: str | None = None,
        show: bool = True,
    ) -> None:
        curves = None

        if (
            result_metrics is not None
            and "curves" in result_metrics
            and result_metrics["curves"] is not None
        ):
            curves = result_metrics["curves"]

        if curves is None:
            logger.info("No curves available to plot.")
            return

        plt.figure(figsize=(6, 4))
        plotted = False

        for dataset_name, metrics_dict in curves.items():
            if dataset_name != "valid":
                continue
            for metric_name, values in metrics_dict.items():
                values = np.asarray(values, dtype=float).ravel()
                if values.size == 0:
                    continue

                plt.plot(
                    np.arange(1, values.size + 1),
                    values,
                    label=f"{dataset_name}_{metric_name}",
                    linewidth=1,
                )
                plotted = True

        if not plotted:
            logger.info("Curves are empty; nothing to plot.")
            return

        plt.xlabel("Iteration")
        plt.ylabel("Metric Value")
        plt.title("Training Curves")
        plt.legend()
        plt.grid(True)
        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches="tight")
        if show:
            plt.show()

    @staticmethod
    def plot_score_histogram(
        y: np.ndarray,
        axis: Any | None = None,
        save_path: str | None = None,
        show: bool = True,
    ) -> None:
        y_plot = np.asarray(y).ravel()
        if y_plot.size == 0:
            return
        own_figure = axis is None
        plot_axis: Any = axis if axis is not None else plt.subplots(figsize=(8, 4))[1]
        plot_axis.hist(y_plot, bins=50, alpha=0.7, edgecolor="black")
        plot_axis.set_xlabel("Score")
        plot_axis.set_ylabel("Frequency")
        plot_axis.set_title("Score Distribution (0-1)")
        plot_axis.grid(True)
        if own_figure:
            plt.tight_layout()
            if save_path:
                plt.savefig(save_path, dpi=150, bbox_inches="tight")
            if show:
                plt.show()

    @staticmethod
    def plot_score_bucket_distribution(
        y: np.ndarray,
        axis: Any | None = None,
        save_path: str | None = None,
        show: bool = True,
    ) -> None:
        y_plot = np.asarray(y).ravel()
        if y_plot.size == 0:
            return
        y_classes = np.digitize(y_plot, bins=np.arange(0, 1.01, 0.1), right=False)
        own_figure = axis is None
        plot_axis: Any = axis if axis is not None else plt.subplots(figsize=(8, 4))[1]
        plot_axis.hist(y_classes, bins=10, alpha=0.7, edgecolor="black", rwidth=0.8)
        plot_axis.set_xlabel("Score Bucket")
        plot_axis.set_ylabel("Frequency")
        plot_axis.set_title("Score Bucket Distribution")
        plot_axis.set_xticks(range(1, 11))
        plot_axis.set_xticklabels([f"{i / 10:.1f}-{(i + 1) / 10:.1f}" for i in range(10)])
        plot_axis.grid(True)
        if own_figure:
            plt.tight_layout()
            if save_path:
                plt.savefig(save_path, dpi=150, bbox_inches="tight")
            if show:
                plt.show()

    @staticmethod
    def plot_score_distribution(
        y: np.ndarray,
        save_path: str | None = None,
        show: bool = True,
    ) -> None:
        y_plot = np.asarray(y).ravel()
        if y_plot.size == 0:
            return
        _, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4))
        PlotManager.plot_score_histogram(y_plot, axis=ax1, show=False)
        PlotManager.plot_score_bucket_distribution(y_plot, axis=ax2, show=False)
        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches="tight")
        if show:
            plt.show()

    @staticmethod
    def plot_joint_histogram(
        x: np.ndarray,
        y: np.ndarray,
        bins: int,
        x_label: str,
        y_label: str,
        title: str,
    ) -> None:
        x_values = np.asarray(x).ravel()
        y_values = np.asarray(y).ravel()
        _, axis = plt.subplots(figsize=(6, 5))
        axis.hist2d(x_values, y_values, bins=bins, cmap="viridis")
        axis.set_xlabel(x_label)
        axis.set_ylabel(y_label)
        axis.set_title(title)
        plt.tight_layout()
        plt.show()

    @staticmethod
    def plot_aggregate_summary(
        data_dict: Mapping[
            str, Sequence[tuple[float, float] | tuple[float, float, int]]
        ],
        group_name: str,
        value_label: str,
        top_percent: float = 0.10,
        limit: int = 0,
        ascending: bool = False,
    ) -> None:
        if not data_dict:
            return

        sorted_by_usage = sorted(
            data_dict.items(), key=lambda x: len(x[1]), reverse=True
        )
        usage_threshold = max(1, int(len(sorted_by_usage) * top_percent))
        frequent_data = sorted_by_usage[:usage_threshold]

        stats_list: list[dict[str, Any]] = []
        for name, points in frequent_data:
            scores = [p[1] for p in points]
            stats_list.append(
                {
                    "name": name,
                    "mean": mean(scores),
                    "std": stdev(scores) if len(scores) > 1 else 0.0,
                    "count": len(scores),
                }
            )

        stats_list.sort(key=lambda x: x["mean"], reverse=not ascending)

        if limit > 0:
            stats_list = stats_list[:limit]

        if not stats_list:
            logger.info("No data meets the current filters.")
            return

        labels = [
            (
                f"{s['name'][:30]}...\n(n={s['count']})"
                if len(s["name"]) > 35
                else f"{s['name']}\n(n={s['count']})"
            )
            for s in stats_list
        ]
        means = [s["mean"] for s in stats_list]
        errors = [s["std"] for s in stats_list]

        plt.figure(figsize=(14, 8))

        cmap = (
            plt.cm.get_cmap("RdYlGn") if not ascending else plt.cm.get_cmap("RdYlGn_r")
        )
        colors = cmap([0.1 + (0.8 * (i / len(means))) for i in range(len(means))])

        bars = plt.bar(
            labels,
            means,
            yerr=errors,
            capsize=6,
            color=colors,
            edgecolor="black",
            alpha=0.8,
        )

        sort_type = "Worst" if ascending else "Best"
        limit_text = f"Top {limit} " if limit > 0 else "All Significant "
        plt.title(
            f"{limit_text}{sort_type} {group_name}\n(Filter: Top {int(top_percent*100)}% by Usage)",
            fontsize=14,
            fontweight="bold",
        )

        plt.ylabel(f"Avg {value_label}", fontsize=12)
        plt.xticks(rotation=45, ha="right", fontsize=9)
        plt.grid(axis="y", linestyle=":", alpha=0.5)

        for bar in bars:
            h = bar.get_height()
            plt.text(
                bar.get_x() + bar.get_width() / 2,
                h,
                f"{h:.3f}",
                ha="center",
                va="bottom",
                fontsize=8,
                fontweight="bold",
            )

        plt.tight_layout()
        plt.show()

    @staticmethod
    def plot_individual_metrics(
        data_dict: dict[str, list[tuple[float, float]]], cols: int = 4, bins: int = 10
    ) -> None:
        active_metrics = {k: v for k, v in data_dict.items() if v}
        keys = list(active_metrics.keys())
        num_plots = len(keys)

        if num_plots == 0:
            return

        rows = math.ceil(num_plots / cols)
        fig, axes = plt.subplots(rows, cols, figsize=(cols * 5, rows * 4), sharey=True)
        axes = np.array(axes).flatten()

        i = 0
        for i, key in enumerate(keys):
            ax = axes[i]
            x_raw = np.array([p[0] for p in active_metrics[key]])
            y_raw = np.array([p[1] for p in active_metrics[key]])

            unique_x: np.ndarray = np.asarray(np.unique(x_raw), dtype=np.float64)
            if len(unique_x) > bins:
                min_x, max_x = float(x_raw.min()), float(x_raw.max())
                bin_edges: np.ndarray = np.linspace(min_x, max_x, bins + 1)
                bin_centers: np.ndarray = (bin_edges[:-1] + bin_edges[1:]) / 2
                bin_indices: np.ndarray = np.digitize(x_raw, bin_edges[:-1])
            else:
                bin_centers = unique_x
                bin_indices = np.searchsorted(unique_x, x_raw) + 1

            means: list[float] = []
            stds: list[float] = []
            counts: list[int] = []
            actual_centers: list[float] = []

            for b_idx in range(1, len(bin_centers) + 1):
                mask = bin_indices == b_idx
                if not np.any(mask):
                    continue

                group_y = y_raw[mask]
                means.append(mean(group_y))
                stds.append(stdev(group_y) if len(group_y) > 1 else 0.0)
                counts.append(len(group_y))
                actual_centers.append(bin_centers[b_idx - 1])

            counts_array = np.array(counts)
            if len(actual_centers) > 1:
                max_width = (actual_centers[1] - actual_centers[0]) * 0.8
                widths = (counts_array / counts_array.max()) * max_width
            else:
                widths = [0.5]

            _ = ax.bar(
                actual_centers,
                means,
                yerr=stds,
                width=widths,
                capsize=5,
                color="skyblue",
                edgecolor="navy",
                alpha=0.7,
            )

            ax.set_title(
                f"{key}\n(Width = Sample Size)", fontsize=11, fontweight="bold"
            )
            ax.set_xlabel("Setting Value")
            ax.set_ylabel("Avg Score (± Std Dev)")
            ax.grid(axis="y", linestyle=":", alpha=0.6)

        for j in range(i + 1, len(axes)):
            fig.delaxes(axes[j])

        plt.tight_layout()
        plt.show()

    @staticmethod
    def plot_correlation_bars(
        labels: Sequence[str],
        coefficients: Sequence[float],
        ci_low: Sequence[float],
        ci_high: Sequence[float],
        q_values: Sequence[float] | None = None,
        value_label: str = "link strength with score (higher is stronger)",
        title: str = "How each feature moves with the score",
    ) -> None:
        """Rank features by how strongly they move with the score.

        A feature whose range crosses zero has no clear link at this sample
        size, which the vertical line makes visible across all bars.
        """
        if not labels:
            logger.info("No labels to plot")
            return

        pairs = sorted(
            zip(labels, coefficients, ci_low, ci_high, strict=True),
            key=lambda item: item[1],
        )
        ranked_labels = [item[0] for item in pairs]
        values = [item[1] for item in pairs]
        lows = [item[2] for item in pairs]
        highs = [item[3] for item in pairs]
        errors = [
            [max(0.0, value - low) for value, low in zip(values, lows, strict=True)],
            [max(0.0, high - value) for value, high in zip(values, highs, strict=True)],
        ]

        axis = plt.subplots(figsize=(11, max(4.0, 0.32 * len(pairs))))[1]
        positions = np.arange(len(pairs))
        axis.barh(positions, values, xerr=errors, color="steelblue", alpha=0.75)
        axis.axvline(0.0, color="black", linewidth=1.5, linestyle="-")
        axis.set_yticks(positions)
        axis.set_yticklabels(ranked_labels, fontsize=8)
        axis.set_xlabel(value_label)
        axis.set_title(title)
        axis.grid(axis="x", linestyle=":", alpha=0.5)

        if q_values is not None:
            significant = sum(1 for value in q_values if value <= 0.05)
            axis.text(
                0.99,
                0.02,
                f"clear links after many checks: {significant}/{len(q_values)}",
                transform=axis.transAxes,
                ha="right",
                fontsize=8,
                color="dimgray",
            )

        plt.tight_layout()
        plt.show()

    @staticmethod
    def plot_paired_bars(
        labels: Sequence[str],
        first: Sequence[float],
        second: Sequence[float],
        first_label: str,
        second_label: str,
        value_label: str,
        title: str,
    ) -> None:
        """Compare the same items under two score setups."""
        if not labels:
            logger.info("No labels to plot")
            return

        axis = plt.subplots(figsize=(11, max(4.0, 0.32 * len(labels))))[1]
        positions = np.arange(len(labels))
        width = 0.38
        axis.barh(positions + width / 2, first, height=width, label=first_label, alpha=0.8)
        axis.barh(positions - width / 2, second, height=width, label=second_label, alpha=0.8)
        axis.axvline(0.0, color="black", linewidth=1.5)
        axis.set_yticks(positions)
        axis.set_yticklabels(labels, fontsize=8)
        axis.set_xlabel(value_label)
        axis.set_title(title)
        axis.legend(fontsize=8, loc="lower right")
        axis.grid(axis="x", linestyle=":", alpha=0.5)
        plt.tight_layout()
        plt.show()

    @staticmethod
    def plot_correlation_heatmap(
        matrix: np.ndarray, labels: Sequence[str], title: str = "Feature overlap"
    ) -> None:
        """Show how similarly a small set of features moves across images."""
        size = len(labels)
        if size == 0 or matrix.shape != (size, size):
            logger.info("Heatmap needs a square matrix matching the labels")
            return

        fig, ax = plt.subplots(figsize=(1.1 * size + 3.0, 0.9 * size + 2.0))
        image = ax.imshow(matrix, cmap="coolwarm", vmin=-1.0, vmax=1.0)
        ax.set_xticks(np.arange(size))
        ax.set_yticks(np.arange(size))
        ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=8)
        ax.set_yticklabels(labels, fontsize=8)
        ax.set_title(title)
        for row in range(size):
            for column in range(size):
                value = matrix[row, column]
                ax.text(
                    column,
                    row,
                    f"{value:.2f}",
                    ha="center",
                    va="center",
                    fontsize=7,
                    color="white" if abs(value) > 0.55 else "black",
                )
        fig.colorbar(image, ax=ax, shrink=0.8, label="how similarly they move")
        plt.tight_layout()
        plt.show()

    @staticmethod
    def plot_image_grid(
        filenames: Sequence[str],
        titles: Sequence[str],
        path_for: Callable[[str], Path | str | None],
        columns: int = 4,
        title: str = "",
        edge_colors: Sequence[str] | None = None,
    ) -> None:
        """Show scored images side by side, resolved through the caller's path lookup.

        `path_for` is supplied rather than imported so this stays a plotting
        concern: the caller owns where images live on disk, and a filename it
        cannot resolve is skipped rather than plotted as an empty panel.
        """
        images: list[np.ndarray] = []
        captions: list[str] = []
        colors: list[str] = []
        for position, filename in enumerate(filenames):
            path = path_for(filename)
            if path is None:
                logger.info("no path resolved for %s", filename)
                continue
            with Image.open(path) as handle:
                images.append(np.asarray(handle.convert("RGB")))
            captions.append(titles[position] if position < len(titles) else filename)
            colors.append(
                edge_colors[position]
                if edge_colors is not None and position < len(edge_colors)
                else "black"
            )

        if not images:
            logger.info("No images resolved for the grid")
            return

        rows = (len(images) + columns - 1) // columns
        fig, axes = plt.subplots(
            rows, columns, figsize=(columns * 3.2, rows * 3.6), squeeze=False
        )
        for index, axis in enumerate(axes.flat):
            if index < len(images):
                axis.imshow(images[index])
                for spine in axis.spines.values():
                    spine.set_edgecolor(colors[index])
                    spine.set_linewidth(3)
                axis.set_title(captions[index], fontsize=7)
                axis.axis("off")
            else:
                axis.axis("off")
        if title:
            fig.suptitle(title, fontsize=12)
        plt.tight_layout()
        plt.show()

    @staticmethod
    def plot_detection_presence(
        pose_score: list[float],
        no_pose_score: list[float],
        lh_score: list[float],
        no_lh_score: list[float],
        rh_score: list[float],
        no_rh_score: list[float],
        visibility_threshold: float = 0.5,
    ) -> None:
        """Boxplot the score of detected against undetected images per detector.

        The caller derives the pose, left-hand, and right-hand splits from
        landmark visibility and passes the lists in. A split with an empty side
        is reported as not comparable rather than plotted, because a boxplot of
        one group would read as a real comparison.
        """
        fig, axes = plt.subplots(1, 3, figsize=(15, 5), sharey=True)
        detect_pairs = [
            ("Body Pose", pose_score, no_pose_score),
            ("Left Hand", lh_score, no_lh_score),
            ("Right Hand", rh_score, no_rh_score),
        ]
        for ax, (name, detected, undetected) in zip(axes, detect_pairs):
            if not detected or not undetected:
                ax.set_title(
                    f"{name}\\nnot comparable: {len(detected)} detected / "
                    f"{len(undetected)} not"
                )
                ax.axis("off")
                continue
            bp = ax.boxplot(
                [detected, undetected],
                labels=[f"Detected\\n(n={len(detected):,})", f"Not detected\\n(n={len(undetected):,})"],
                patch_artist=True,
            )
            bp["boxes"][0].set_facecolor("steelblue")
            bp["boxes"][1].set_facecolor("lightcoral")
            # The shared helper owns the test and the minimum group size, so the
            # panel label and the module agree on what counts as comparable.
            chance = mann_whitney_pvalue(detected, undetected)
            ax.set_title(f"{name}\nchance this gap is random: {chance:.3g}")
            ax.grid(axis="y", linestyle=":", alpha=0.4)
        axes[0].set_ylabel("Score (public score, 0-1)")
        fig.suptitle(
            f"Score by detection presence (landmark visibility > {visibility_threshold})\n"
            "box = middle half of scores; lines = usual range; lower chance means clearer gap",
            fontsize=12,
        )
        plt.tight_layout()
        plt.show()

    @staticmethod
    def plot_face_bbox(df_bbox: pd.DataFrame) -> None:
        if len(df_bbox) == 0:
            logger.info("No face bbox data")
            return
        _, ax = plt.subplots(figsize=(6, 6))
        sc = ax.scatter(
            df_bbox["x"],
            df_bbox["y"],
            c=df_bbox["score"],
            s=5,
            alpha=0.5,
            cmap="RdYlGn",
        )
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.invert_yaxis()
        ax.set_xlabel("Face x (fraction of image width, 0=left, 1=right)")
        ax.set_ylabel("Face y (fraction of image height, 0=top, 1=bottom)")
        ax.set_title("Face Position in Image (color = score)")
        plt.colorbar(sc, ax=ax, label="Score")
        plt.tight_layout()
        plt.show()
        _, axes = plt.subplots(1, 2, figsize=(12, 5), sharex=True, sharey=True)
        axes[0].scatter(df_bbox["w"], df_bbox["score"], s=3, alpha=0.3, c="steelblue")
        axes[0].set_xlabel("Face width (fraction of image width)")
        axes[0].set_title("Width vs Score")
        axes[1].scatter(df_bbox["h"], df_bbox["score"], s=3, alpha=0.3, c="orange")
        axes[1].set_xlabel("Face height (fraction of image height)")
        axes[1].set_title("Height vs Score")
        axes[0].set_ylabel("Score")
        for ax in axes:
            ax.axhline(0, color="gray", ls=":", alpha=0.3)
            ax.axvline(0, color="gray", ls=":", alpha=0.3)
        plt.tight_layout()
        plt.show()

    @staticmethod
    def plot_positional_data(
        pos_data: dict[str, dict[str, list[float]]],
        group_name: str = "Positional Data",
        cols: int = 4,
        invert_y: bool = True,
    ) -> None:
        names = [k for k, v in pos_data.items() if len(v.get("x", [])) > 0]
        if not names:
            return
        n_pos = len(names)
        rows = (n_pos + cols - 1) // cols
        fig, axes = plt.subplots(
            rows, cols, figsize=(cols * 5, rows * 4.5), squeeze=False
        )
        for i, name in enumerate(names):
            ax = axes.flat[i]
            d = pos_data[name]
            sc = ax.scatter(d["x"], d["y"], c=d["score"], s=5, alpha=0.5, cmap="RdYlGn")
            if invert_y:
                ax.invert_yaxis()
            ax.set_title(name, fontsize=9)
            ax.set_xlabel("x")
            ax.set_ylabel("y")
            plt.colorbar(sc, ax=ax, label="Score")
        for j in range(n_pos, rows * cols):
            axes.flat[j].axis("off")
        fig.suptitle(group_name, fontsize=14)
        plt.tight_layout()
        plt.show()
