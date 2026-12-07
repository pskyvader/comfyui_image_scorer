/**
 * Comparison Mode — Phase-Driven View
 *
 * All rendering of the per-image detail, footer, phase badge, and debug panel
 * lives here. The backend sends a flat payload:
 *   {
 *     left:  describe_image(node_a),
 *     right: describe_image(node_b),
 *     pair:  describe_pair(node_a, node_b, phase_index)
 *   }
 * The phase index is an int into the backend PHASES list; names, labels,
 * colors, and display flags come from that metadata, never a hardcoded index.
 */

const CompareView = (() => {
    const _baseLogger = window.FrontendLogger || { create: () => console };
    const viewLogger = _baseLogger.create("external_modules.comparison.frontend.compare_view");

    let _phases = [];

    // Session-only prediction accuracy tracking (#45): incremented after each
    // successful submit-comparison; resets on page reload.
    let prediction_correct = 0;
    let prediction_incorrect = 0;

    function recordPrediction(correct) {
        if (correct) {
            prediction_correct++;
        } else {
            prediction_incorrect++;
        }
    }

    function accuracyText() {
        const total = prediction_correct + prediction_incorrect;
        if (total === 0) {
            return "\u2014";
        }
        const pct = Math.round((prediction_correct / total) * 100);
        return `${pct}% (${prediction_correct}/${total})`;
    }

    function setPhases(phaseList) {
        _phases = phaseList;
    }

    function phaseLabel(phaseIndex) {
        const p = _phases[phaseIndex];
        if (p && p.phase_label) {
            return p.phase_label;
        }
        return `Phase ${phaseIndex}`;
    }

    function hexToRgba(hex, alpha) {
        const n = parseInt(hex.slice(1), 16);
        return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
    }

    // Card tint comes from the single backend color per phase; the fallback
    // phase (no color) keeps a muted variant.
    function renderPhaseCards(leftCard, rightCard, phaseIndex) {
        const p = _phases[phaseIndex];
        const muted = !p || !p.color;
        const color = muted ? "#9ca3af" : p.color;
        for (const card of [leftCard, rightCard]) {
            card.style.borderColor = hexToRgba(color, muted ? 0.3 : 0.6);
            card.style.backgroundColor = hexToRgba(color, muted ? 0.1 : 0.14);
            card.style.boxShadow = `0 0 20px ${hexToRgba(color, muted ? 0.05 : 0.15)}`;
        }
    }

    // Per-image detail is phase-driven. What to show is decided by phase + data.
    function detailLines(node, phaseIndex) {
        const lines = [];
        // Score + comparisons are always relevant.
        lines.push(`Score: ${Utils.formatScore(node.score)}`);
        lines.push(`Position Score: ${node.position_score}`);
        lines.push(`Links: ${node.link_count}`);
        // Later phases surface structural context.
        const phase = _phases[phaseIndex];
        if (phase && phase.show_chain_info) {
            if (node.chain_length > 0) {
                lines.push(`Chain ${node.chain_id}:${node.chain_length} (main-chain of ${node.chain_main_members})`);
            }
            if (node.is_top) {
                lines.push("Top");
            } else if (node.is_bottom) {
                lines.push("Bottom");
            }
        }
        if (phase && phase.show_mu_sigma) {
            lines.push(`TS: ${node.trueskill_score.toFixed(2)}`);
            lines.push(`μ: ${node.rating_mu.toFixed(2)}`);
            lines.push(`σ: ${node.rating_sigma.toFixed(2)}`);
        }
        if (phase && phase.name === "chain_middle") {
            const better = node.known_better ?? 0;
            const worse = node.known_worse ?? 0;
            lines.push(`Known: ${better} better / ${worse} worse`);
        }
        if (phase && phase.show_wins_losses) {
            const wins = node.wins ?? 0;
            const losses = node.losses ?? 0;
            if (wins === 1 && losses !== 1) {
                lines.push(`W:${wins} L:${losses} — mostly losers (1 win only)`);
            } else if (losses === 1 && wins !== 1) {
                lines.push(`W:${wins} L:${losses} — mostly winners (1 loss only)`);
            } else {
                lines.push(`W:${wins} L:${losses}`);
            }
        }
        return lines.join(" | ");
    }

    function renderStatsLine(el, text) {
        if (el) {
            el.textContent = text;
        }
    }

    function renderSeedBadge(filenameEl, isSeed) {
        const parent = filenameEl.parentElement;
        let badge = parent.querySelector(".seed-badge");
        if (isSeed) {
            if (!badge) {
                badge = document.createElement("span");
                badge.className = "seed-badge";
                badge.textContent = "🌱";
                parent.appendChild(badge);
            }
        } else if (badge) {
            badge.remove();
        }
    }

    function renderFooter(pair, left, right) {
        const footer = document.getElementById("global-stats-footer");
        if (!footer) {
            return;
        }
        // JSON serializes dict keys as strings; normalize level counts to int keys.
        const level = {};
        for (const [k, v] of Object.entries(pair.level)) {
            level[Number(k)] = v;
        }

        // An image at or above the threshold is done (has enough comparisons).
        // So "remaining" is strictly below threshold and "ready" is at or above.
        const countRemaining = (threshold) => {
            let n = 0;
            for (const [lvl, c] of Object.entries(level)) {
                if (Number(lvl) < threshold) {
                    n += c;
                }
            }
            return n;
        };
        const countReady = (threshold) => {
            let n = 0;
            for (const [lvl, c] of Object.entries(level)) {
                if (Number(lvl) >= threshold) {
                    n += c;
                }
            }
            return n;
        };

        let line;
        const phaseName = _phases[pair.phase]?.name;
        switch (phaseName) {
            case "seed": {
                // Seed bootstrap: progress toward seed_target comparisons.
                const remaining = countRemaining(pair.seed_target_comparisons);
                const ready = countReady(pair.seed_target_comparisons);
                line = `Bootstrap seed - ${remaining.toLocaleString()} images below ${pair.seed_target_comparisons} comparisons - ${ready.toLocaleString()} at \u2265${pair.seed_target_comparisons} - ${pair.total_nodes.toLocaleString()} images - ${pair.total_links.toLocaleString()} comparisons`;
                break;
            }
            case "anchor": {
                // Anchor insert: integrate low-count images up to insertion_target.
                const remaining = countRemaining(pair.insertion_target_comparisons + 1); // target is <=n, or <n+1
                const ready = countReady(pair.insertion_target_comparisons);
                line = `Anchor insert - ${remaining.toLocaleString()} images below ${pair.insertion_target_comparisons} comparisons - ${ready.toLocaleString()} at \u2265${pair.insertion_target_comparisons} - ${pair.total_nodes.toLocaleString()} images - ${pair.total_links.toLocaleString()} comparisons`;
                break;
            }
            case "only_losers":
                line = `Only losers - ${pair.matching_count.toLocaleString()} images that never won a comparison - ${pair.total_nodes.toLocaleString()} images - ${pair.total_links.toLocaleString()} comparisons`;
                break;
            case "only_winners":
                line = `Only winners - ${pair.matching_count.toLocaleString()} images that never lost a comparison - ${pair.total_nodes.toLocaleString()} images - ${pair.total_links.toLocaleString()} comparisons`;
                break;
            case "mostly_losers":
                line = `Mostly losers - ${pair.matching_count.toLocaleString()} images with exactly 1 win - ${pair.total_nodes.toLocaleString()} images - ${pair.total_links.toLocaleString()} comparisons`;
                break;
            case "mostly_winners":
                line = `Mostly winners - ${pair.matching_count.toLocaleString()} images with exactly 1 loss - ${pair.total_nodes.toLocaleString()} images - ${pair.total_links.toLocaleString()} comparisons`;
                break;
            case "chain_small":
                line = `Chain small - component ${left.component_id} (${left.component_size.toLocaleString()} images) - ${pair.target_chains.toLocaleString()} small chains to settle (of ${pair.total_chains.toLocaleString()}) - reserve ${pair.reserve_count} - ${pair.total_nodes.toLocaleString()} images - ${pair.total_links.toLocaleString()} comparisons`;
                break;
            case "chain_middle": {
                // Middle loop: report the shrinking eligible pool.
                const median = pair.median_status;
                let medianPart;
                if (!median) {
                    medianPart = "resolving middle image";
                } else if (median.resolved) {
                    medianPart = `Middle found: ${median.candidate_filename}`;
                } else {
                    medianPart = `${median.remaining_count.toLocaleString()} middle candidates left (at most ${median.est_comparisons_max} comparisons, middle bound ${median.middle_bound} = max proven better-or-worse per image)`;
                }
                const cascadeText = pair.cascade_range ? ` - cascade ${pair.cascade_range[0].toLocaleString()}-${pair.cascade_range[1].toLocaleString()}` : "";
                line = `Chain middle - ${medianPart}${cascadeText} - ${(median?.exited ?? 0).toLocaleString()} images ruled out - ${pair.total_nodes.toLocaleString()} images - ${pair.total_links.toLocaleString()} comparisons`;
                break;
            }
            case "refine":
                line = `Uncertainty refine - ${pair.sigma_above_threshold.toLocaleString()} above \u03c3 threshold (\u2265${pair.sigma_threshold}) / ${pair.sigma_below_threshold.toLocaleString()} ready (\u03c3 < ${pair.sigma_threshold}) - ${pair.total_nodes.toLocaleString()} images - ${pair.total_links.toLocaleString()} comparisons`;
                break;
            default:
                line = `Fallback - ${pair.total_nodes.toLocaleString()} images - ${pair.total_links.toLocaleString()} comparisons`;
                break;
        }
        footer.textContent = line;
    }

    function renderDebug(pair, left, right, debugEl) {
        if (!debugEl) {
            return;
        }
        const probA = pair.probability_a_beats_b;
        const probB = (1 - probA).toFixed(4);
        const winnerText = `winner: left (${Math.round(probA * 100)}%)`;
        // JSON serializes dict keys as strings; normalize to int keys.
        const level = {};
        for (const [k, v] of Object.entries(pair.level)) {
            level[Number(k)] = v;
        }
        const levels = Object.keys(level)
            .map(Number)
            .sort((a, b) => a - b);

        // Show the first N levels explicitly (seed target or 10), group the rest.
        const cap = Math.max(10, pair.seed_target_comparisons || 10);
        const shown = levels.filter(lvl => lvl <= cap);
        const restLevels = levels.filter(lvl => lvl > cap);
        let levelRows = shown
            .map(lvl => `<tr class="h-5"><td class="text-gray-500 pr-4">Level ${lvl}</td><td class="text-white text-right">${level[lvl]}</td></tr>`)
            .join("");
        if (restLevels.length > 0) {
            const restTotal = restLevels.reduce((sum, lvl) => sum + level[lvl], 0);
            levelRows += `<tr class="h-5"><td class="text-gray-500 pr-4">Level ${cap + 1}+</td><td class="text-white text-right">${restTotal}</td></tr>`;
        }

        const sameComponent = pair.same_component
            ? `yes (component ${left.component_id}, ${left.component_size} images)`
            : "no";

        const nodeRows = node => `
            <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Score</td><td class="text-white text-right font-mono">${Utils.formatScore(node.score)}</td></tr>
            <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Skill (μ)</td><td class="text-white text-right">${node.rating_mu}</td></tr>
            <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Uncertainty (σ)</td><td class="text-white text-right">${node.rating_sigma}</td></tr>
            <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Trueskill Score</td><td class="text-white text-right">${node.trueskill_score}</td></tr>
            <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Position Score</td><td class="text-white text-right">${node.position_score}</td></tr>
            <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Links</td><td class="text-white text-right">${node.link_count}</td></tr>
            <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Chain (id:size)</td><td class="text-white text-right">${node.chain_id}:${node.chain_length}</td></tr>
            <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Chain Main Members</td><td class="text-white text-right">${node.chain_main_members}</td></tr>
            <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Component Size</td><td class="text-white text-right">${node.component_size}</td></tr>
            <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Component ID</td><td class="text-white text-right">${node.component_id}</td></tr>
            <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Is Seed</td><td class="text-white text-right">${node.is_seed ? "yes" : "no"}</td></tr>
            <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Is Top</td><td class="text-white text-right">${node.is_top ? "yes" : "no"}</td></tr>
            <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Is Bottom</td><td class="text-white text-right">${node.is_bottom ? "yes" : "no"}</td></tr>
            <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Known Better / Worse</td><td class="text-white text-right font-mono">${node.known_better ?? 0} / ${node.known_worse ?? 0}</td></tr>
            <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Extremes</td><td class="text-white text-right">top ${node._extremes.top} / bottom ${node._extremes.bottom}</td></tr>
        `;

        debugEl.innerHTML = `
            <div class="grid grid-cols-1 md:grid-cols-2 gap-8 w-full items-start">
                <table class="w-full text-left border-collapse">
                    <thead><tr><th colspan="2" class="text-purple-400 border-b border-purple-500/20 pb-2 mb-2 uppercase tracking-widest text-[9px]">Selection Logic</th></tr></thead>
                    <tbody class="text-[10px]">
                        <tr class="h-6"><td class="text-gray-500 pr-4">Phase</td><td class="text-white font-bold">${phaseLabel(pair.phase)}</td></tr>
                        <tr class="h-6"><td class="text-gray-500 pr-4">Collapsible</td><td class="text-white">${pair.collapsible ? "yes" : "no"}</td></tr>
                        <tr class="h-6"><td class="text-gray-500 pr-4">Same Component</td><td class="text-white">${sameComponent}</td></tr>
                        <tr class="h-6"><td class="text-gray-500 pr-4">Cascade Range</td><td class="text-white text-right font-mono">${pair.cascade_range ? `${pair.cascade_range[0].toLocaleString()}-${pair.cascade_range[1].toLocaleString()}` : ""}</td></tr>
                        <tr class="h-6"><td class="text-gray-500 pr-4">${winnerText} / right (${Math.round(probB * 100)}%)</td><td class="text-white text-right">left ${probA.toFixed(4)}</td></tr>
                        <tr class="h-6"><td class="text-gray-500 pr-4">Prediction Accuracy</td><td class="text-white text-right">${accuracyText()}</td></tr>
                        ${pair.median_status ? `
                        <tr class="h-6"><td class="text-gray-500 pr-4">Middle Candidates Left</td><td class="text-yellow-400 font-bold text-right">${pair.median_status.remaining_count}</td></tr>
                        <tr class="h-6"><td class="text-gray-500 pr-4">Images Ruled Out</td><td class="text-white text-right">${pair.median_status.exited ?? 0}</td></tr>
                        <tr class="h-6"><td class="text-gray-500 pr-4">Max Comparisons Left</td><td class="text-green-400 font-bold text-right">${pair.median_status.est_comparisons_max}</td></tr>
                        <tr class="h-6"><td class="text-gray-500 pr-4">Middle Bound (max better / worse per image)</td><td class="text-white text-right">${pair.median_status.middle_bound}</td></tr>
                        <tr class="h-6"><td class="text-gray-500 pr-4">Nearest Exit (better / worse)</td><td class="text-white text-right font-mono">${pair.median_status.highest_known_better ?? 0} / ${pair.median_status.highest_known_worse ?? 0}</td></tr>
                        ` : ""}
                    </tbody>
                </table>
                <table class="w-full text-left border-collapse">
                    <thead><tr><th colspan="2" class="text-purple-400 border-b border-purple-500/20 pb-2 mb-2 uppercase tracking-widest text-[9px]">Level Distribution (first ${cap + 1})</th></tr></thead>
                    <tbody class="text-[10px]">${levelRows}</tbody>
                </table>
            </div>
            <div class="col-span-1 md:col-span-2 mt-4 grid grid-cols-1 md:grid-cols-2 gap-8">
                <table class="w-full text-left border-collapse">
                    <thead><tr><th colspan="2" class="text-purple-400 border-b border-purple-500/20 pb-2 mb-2 uppercase tracking-widest text-[9px]">Pair Config</th></tr></thead>
                    <tbody class="text-[10px]">
                        <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Total Images</td><td class="text-white text-right">${pair.total_nodes}</td></tr>
                        <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Total Comparisons</td><td class="text-white text-right">${pair.total_links}</td></tr>
                        <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Seed Target</td><td class="text-white text-right">${pair.seed_target_comparisons}</td></tr>
                        <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Seed Percentage</td><td class="text-white text-right">${pair.seed_percentage}</td></tr>
                        <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Insertion Target</td><td class="text-white text-right">${pair.insertion_target_comparisons}</td></tr>
                        <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Min Comparisons (pair)</td><td class="text-white text-right">${pair.base_level}</td></tr>
                        <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Reserve Count</td><td class="text-white text-right">${pair.reserve_count}</td></tr>
                    </tbody>
                </table>
                <table class="w-full text-left border-collapse">
                    <thead><tr><th colspan="2" class="text-purple-400 border-b border-purple-500/20 pb-2 mb-2 uppercase tracking-widest text-[9px]">Filenames</th></tr></thead>
                    <tbody class="text-[10px]">
                        <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Left</td><td class="text-white text-right">${left.filename}</td></tr>
                        <tr class="h-6 border-b border-white/5"><td class="text-gray-500 pr-4">Right</td><td class="text-white text-right">${right.filename}</td></tr>
                    </tbody>
                </table>
            </div>
            <div class="col-span-1 md:col-span-2 mt-4 grid grid-cols-1 md:grid-cols-2 gap-8">
                <table class="w-full text-left border-collapse">
                    <thead><tr><th class="text-purple-400 border-b border-purple-500/20 pb-2 mb-2 uppercase tracking-widest text-[9px]">Node Metrics (Left)</th><th class="text-[8px] text-gray-500 text-right uppercase tracking-tighter">Value</th></tr></thead>
                    <tbody class="text-[10px]">${nodeRows(left)}</tbody>
                </table>
                <table class="w-full text-left border-collapse">
                    <thead><tr><th class="text-pink-400 border-b border-pink-500/20 pb-2 mb-2 uppercase tracking-widest text-[9px]">Node Metrics (Right)</th><th class="text-[8px] text-gray-500 text-right uppercase tracking-tighter">Value</th></tr></thead>
                    <tbody class="text-[10px]">${nodeRows(right)}</tbody>
                </table>
            </div>
        `;
    }

    function render(pair, left, right, elements) {
        // viewLogger.info("render payload:", {
        //     pairKeys: pair ? Object.keys(pair) : null,
        //     pairPhase: pair ? pair.phase : undefined,
        //     leftKeys: left ? Object.keys(left) : null,
        //     rightKeys: right ? Object.keys(right) : null,
        // });

        if (!pair) {
            viewLogger.error("render called with undefined `pair` — backend payload missing `pair` envelope");
        }
        renderSeedBadge(elements.leftFilename, left.is_seed);
        renderSeedBadge(elements.rightFilename, right.is_seed);

        renderStatsLine(
            document.getElementById("left-stats-line"),
            detailLines(left, pair.phase),
        );
        renderStatsLine(
            document.getElementById("right-stats-line"),
            detailLines(right, pair.phase),
        );

        renderPhaseCards(elements.leftCard, elements.rightCard, pair.phase);
        renderFooter(pair, left, right);
        renderDebug(pair, left, right, elements.debugContent);
    }

    function renderDescriptions(labels) {
        const container = document.getElementById("phase-descriptions");
        if (!container || _phases.length === 0) {
            return;
        }
        const fmt = v => (v != null
            ? Number(v)
                .toLocaleString()
            : "\u2014");
        const seedSize = fmt(labels?.seed_size);
        const seedTarget = fmt(labels?.seed_target);
        const insertionTarget = fmt(labels?.insertion_target);
        const sigmaThreshold = fmt(labels?.sigma_threshold);
        const header = "<div class=\"text-[9px] uppercase tracking-widest font-bold mb-2 opacity-40\">Pair Selection Strategy</div>";
        const items = _phases.map((p) => {
            const color = p.color || "#9ca3af";
            const label = p.phase_label || "";
            const desc = (p.description || "")
                .replace(/\{seed_size\}/g, seedSize)
                .replace(/\{seed_target\}/g, seedTarget)
                .replace(/\{insertion_target\}/g, insertionTarget)
                .replace(/\{sigma_threshold\}/g, sigmaThreshold);
            return `<div><span class="font-bold" style="color:${color}">${label}</span> — ${desc}</div>`;
        })
            .join("\n");
        container.innerHTML = header + items;
    }

    return { render, phaseLabel, setPhases, renderDescriptions, recordPrediction };
})();

window.CompareView = CompareView;
