const GRAPH_ACCEL_SCALE = 3600;
const GRAPH_SPEED_SCALE = 60;
const GRAPH_LINK_MULT_MAX = 32;
const GRAPH_LINK_MULT_STEPS = 100;

const linkScaleFromSlider = (pos) =>
    GRAPH_LINK_MULT_MAX * Math.pow(Number(pos) / GRAPH_LINK_MULT_STEPS, 2);

const linkScaleToSlider = (value) =>
    Math.round(
        GRAPH_LINK_MULT_STEPS
        * Math.sqrt(Math.max(0, Math.min(GRAPH_LINK_MULT_MAX, Number(value))) / GRAPH_LINK_MULT_MAX)
    );

globalThis.GraphControls = class {
    constructor(view) {
        this.view = view;
        this.config = view.config;
        this.model = view.model;
        this.els = {};
        this._debouncedSave = Utils.debounce(() => this.save(), 300);
    }

    cache() {
        const ids = [
            "g-score-min", "g-score-max", "g-score-val", "g-score-mode",
            "g-links-min", "g-links-max", "g-links-val", "g-node-type",
            "g-max-nodes", "g-max-nodes-val", "g-link-length", "g-link-length-val",
            "g-link-score-mult", "g-link-score-mult-val",
            "g-main-rigidity", "g-main-rigidity-val", "g-secondary-rigidity", "g-secondary-rigidity-val",
            "g-extra-rigidity", "g-extra-rigidity-val",
            "g-repulsion-strength", "g-repulsion-strength-val", "g-repulsion-radius", "g-repulsion-radius-val",
            "g-collision-strength", "g-collision-strength-val",
            "g-buoyancy", "g-buoyancy-val", "g-damping", "g-damping-val",
            "g-max-velocity", "g-max-velocity-val", "g-area", "g-area-val",
            "g-enable-damping", "g-enable-clamp", "g-freeze", "g-collisions",
            "g-hide-long-links", "g-hide-small-nodes",
            "g-min-radius", "g-min-radius-val",
            "g-coords", "g-zoom",
            "g-node-base-size", "g-node-base-size-val",
            "g-node-link-mult", "g-node-link-mult-val",
            "g-max-link-length", "g-max-link-length-val",
            "g-main-opacity", "g-main-opacity-val", "g-secondary-opacity", "g-secondary-opacity-val",
            "g-extra-opacity", "g-extra-opacity-val", "g-show-main", "g-show-secondary", "g-show-extra",
            "g-play", "g-reset-view", "g-refresh", "g-zoom-in", "g-zoom-out",
            "g-status", "g-total-text", "g-loader", "g-tooltip", "g-details",
            "g-stat-nodes", "g-stat-drawn", "g-stat-frozen",
            "g-stat-physics", "g-stat-draw",
        ];
        for (const id of ids) {
            this.els[id] = document.getElementById(id);
        }
    }

    load() {
        const raw = localStorage.getItem(globalThis.GRAPH_STORAGE_PREFIX + "settings");
        let saved = {};
        if (raw) {
            try { saved = JSON.parse(raw); } catch (_e) { saved = {}; }
        }
        const cfg = this.config;
        const set = (id, key, scope, fromUI, toUI, savedKey = key) => {
            const el = this.els[id];
            if (!el) return;
            const current = scope ? scope[key] : cfg[key];
            const value = saved[savedKey] ?? (toUI ? toUI(current) : current);
            el.value = value;
            const internal = fromUI ? fromUI(value) : Number(value);
            if (scope) scope[key] = internal;
            else cfg[key] = internal;
        };
        const fromAccel = (v) => Number(v) / GRAPH_ACCEL_SCALE;
        const toAccel = (v) => Number(v) * GRAPH_ACCEL_SCALE;
        const fromRigidity = (v) => Number(v) / 100;
        const toRigidity = (v) => Number(v) * 100;
        const fromSpeed = (v) => Number(v) / GRAPH_SPEED_SCALE;
        const toSpeed = (v) => Number(v) * GRAPH_SPEED_SCALE;
        set("g-link-length", "linkBaseLength");
        set("g-link-score-mult", "linkScoreMultiplier");
        set("g-main-rigidity", "main", cfg.rigidity, fromRigidity, toRigidity, "mainRigidity");
        set("g-secondary-rigidity", "secondary", cfg.rigidity, fromRigidity, toRigidity, "secondaryRigidity");
        set("g-extra-rigidity", "extra", cfg.rigidity, fromRigidity, toRigidity, "extraRigidity");
        set("g-repulsion-strength", "repulsionStrength", null, fromAccel, toAccel);
        set("g-repulsion-radius", "repulsionRadius");
        set("g-collision-strength", "collisionStrength");
        set("g-buoyancy", "buoyancy", null, fromRigidity, toRigidity);
        set("g-damping", "velocityDecay");
        set("g-max-velocity", "maxVelocity", null, fromSpeed, toSpeed);
        set("g-area", "areaPerNode");
        set("g-min-radius", "minNodeRadius");
        set("g-node-base-size", "nodeBaseSize");
        set("g-node-link-mult", "nodeLinkScale", null, linkScaleFromSlider, linkScaleToSlider);
        set("g-max-link-length", "maxLinkLength");
        set("g-main-opacity", "main", cfg.opacity, fromRigidity, toRigidity, "mainOpacity");
        set("g-secondary-opacity", "secondary", cfg.opacity, fromRigidity, toRigidity, "secondaryOpacity");
        set("g-extra-opacity", "extra", cfg.opacity, fromRigidity, toRigidity, "extraOpacity");

        const checks = [
            ["g-enable-damping", "dampingEnabled", cfg.dampingEnabled],
            ["g-enable-clamp", "clampEnabled", cfg.clampEnabled],
            ["g-freeze", "freezeEnabled", cfg.freezeEnabled],
            ["g-collisions", "collisionsEnabled", cfg.collisionsEnabled],
            ["g-hide-long-links", "hideLongLinks", cfg.hideLongLinks],
            ["g-hide-small-nodes", "hideSmallNodes", cfg.hideSmallNodes],
            ["g-show-main", "showMain", cfg.show.main],
            ["g-show-secondary", "showSecondary", cfg.show.secondary],
            ["g-show-extra", "showExtra", cfg.show.extra],
        ];
        for (const [id, key, fallback] of checks) {
            const el = this.els[id];
            if (!el) continue;
            el.checked = saved[key] ?? fallback;
        }
        this._applyChecks();
        if (this.els["g-score-mode"] && saved.scoreMode) this.els["g-score-mode"].value = saved.scoreMode;
        if (this.els["g-node-type"] && saved.nodeType) this.els["g-node-type"].value = saved.nodeType;
        if (this.els["g-score-min"] && saved.scoreMin !== undefined) this.els["g-score-min"].value = saved.scoreMin;
        if (this.els["g-score-max"] && saved.scoreMax !== undefined) this.els["g-score-max"].value = saved.scoreMax;
        if (this.els["g-links-min"] && saved.linksMin !== undefined) this.els["g-links-min"].value = saved.linksMin;
        if (this.els["g-links-max"] && saved.linksMax !== undefined) this.els["g-links-max"].value = saved.linksMax;
        if (this.els["g-max-nodes"] && saved.maxNodes !== undefined) this.els["g-max-nodes"].value = saved.maxNodes;
        this._updateLabels();
        this._updateFilterLabels();
    }

    save() {
        const cfg = this.config;
        const payload = {
            linkBaseLength: cfg.linkBaseLength,
            linkScoreMultiplier: cfg.linkScoreMultiplier,
            mainRigidity: cfg.rigidity.main * 100,
            secondaryRigidity: cfg.rigidity.secondary * 100,
            extraRigidity: cfg.rigidity.extra * 100,
            repulsionStrength: cfg.repulsionStrength * GRAPH_ACCEL_SCALE,
            repulsionRadius: cfg.repulsionRadius,
            collisionStrength: cfg.collisionStrength,
            buoyancy: cfg.buoyancy * 100,
            velocityDecay: cfg.velocityDecay,
            maxVelocity: cfg.maxVelocity * GRAPH_SPEED_SCALE,
            areaPerNode: cfg.areaPerNode,
            minNodeRadius: cfg.minNodeRadius,
            nodeBaseSize: cfg.nodeBaseSize,
            nodeLinkScale: linkScaleToSlider(cfg.nodeLinkScale),
            maxLinkLength: cfg.maxLinkLength,
            mainOpacity: cfg.opacity.main * 100,
            secondaryOpacity: cfg.opacity.secondary * 100,
            extraOpacity: cfg.opacity.extra * 100,
            dampingEnabled: cfg.dampingEnabled,
            clampEnabled: cfg.clampEnabled,
            freezeEnabled: cfg.freezeEnabled,
            collisionsEnabled: cfg.collisionsEnabled,
            hideLongLinks: cfg.hideLongLinks,
            hideSmallNodes: cfg.hideSmallNodes,
            showMain: cfg.show.main,
            showSecondary: cfg.show.secondary,
            showExtra: cfg.show.extra,
            scoreMode: this.els["g-score-mode"]?.value,
            nodeType: this.els["g-node-type"]?.value,
            scoreMin: this.els["g-score-min"]?.value,
            scoreMax: this.els["g-score-max"]?.value,
            linksMin: this.els["g-links-min"]?.value,
            linksMax: this.els["g-links-max"]?.value,
            maxNodes: this.els["g-max-nodes"]?.value,
        };
        localStorage.setItem(globalThis.GRAPH_STORAGE_PREFIX + "settings", JSON.stringify(payload));
    }

    _applyChecks() {
        const cfg = this.config;
        cfg.dampingEnabled = !!this.els["g-enable-damping"]?.checked;
        cfg.clampEnabled = !!this.els["g-enable-clamp"]?.checked;
        cfg.freezeEnabled = !!this.els["g-freeze"]?.checked;
        cfg.collisionsEnabled = !!this.els["g-collisions"]?.checked;
        cfg.hideLongLinks = !!this.els["g-hide-long-links"]?.checked;
        cfg.hideSmallNodes = !!this.els["g-hide-small-nodes"]?.checked;
        cfg.show.main = !!this.els["g-show-main"]?.checked;
        cfg.show.secondary = !!this.els["g-show-secondary"]?.checked;
        cfg.show.extra = !!this.els["g-show-extra"]?.checked;
    }

    _updateLabels() {
        const cfg = this.config;
        const text = (id, value) => {
            const el = this.els[id];
            if (el) el.textContent = value;
        };
        text("g-link-length-val", `${cfg.linkBaseLength} px`);
        text("g-link-score-mult-val", `${cfg.linkScoreMultiplier.toFixed(1)}×`);
        text("g-main-rigidity-val", `${Math.round(cfg.rigidity.main * 100)}%`);
        text("g-secondary-rigidity-val", `${Math.round(cfg.rigidity.secondary * 100)}%`);
        text("g-extra-rigidity-val", `${Math.round(cfg.rigidity.extra * 100)}%`);
        text("g-repulsion-strength-val", `${Math.round(cfg.repulsionStrength * GRAPH_ACCEL_SCALE)} px/s²`);
        text("g-repulsion-radius-val", `${cfg.repulsionRadius} px`);
        text("g-collision-strength-val", `${cfg.collisionStrength.toFixed(2)}×`);
        text("g-buoyancy-val", `${Math.round(cfg.buoyancy * 100)}%`);
        text("g-damping-val", `${cfg.velocityDecay.toFixed(2)} per tick`);
        text("g-max-velocity-val", `${Math.round(cfg.maxVelocity * GRAPH_SPEED_SCALE).toLocaleString("en-US")} px/s`);
        text("g-area-val", `${cfg.areaPerNode} px²`);
        text("g-min-radius-val", `${cfg.minNodeRadius.toFixed(1)} px`);
        text("g-node-base-size-val", `${cfg.nodeBaseSize} px`);
        text("g-node-link-mult-val", `${cfg.nodeLinkScale.toFixed(1)}×`);
        text("g-max-link-length-val", `${cfg.maxLinkLength} px`);
        text("g-main-opacity-val", `${Math.round(cfg.opacity.main * 100)}%`);
        text("g-secondary-opacity-val", `${Math.round(cfg.opacity.secondary * 100)}%`);
        text("g-extra-opacity-val", `${Math.round(cfg.opacity.extra * 100)}%`);
    }

    readFilters() {
        const cubic = (pos, max) => Math.round(Math.pow(Number(pos) / 25, 3) * max);
        const maxNodesPos = Number(this.els["g-max-nodes"]?.value ?? 50);
        return {
            minScore: Number(this.els["g-score-min"]?.value ?? 0),
            maxScore: Number(this.els["g-score-max"]?.value ?? 1),
            scoreMode: this.els["g-score-mode"]?.value ?? "in",
            nodeType: this.els["g-node-type"]?.value ?? "all",
            minLinks: cubic(this.els["g-links-min"]?.value ?? 0, this.model.maxDegree),
            maxLinks: cubic(this.els["g-links-max"]?.value ?? 25, this.model.maxDegree),
            maxNodes: maxNodesPos >= 50 ? 0 : Math.round(Math.pow(maxNodesPos / 50, 3) * this.model.nodeCount),
        };
    }

    bind() {
        const ranges = [
            ["g-link-length", (v) => { this.config.linkBaseLength = v; this.model.refreshRestLengths(this.config); }, "g-link-length-val", (v) => `${v} px`],
            ["g-link-score-mult", (v) => { this.config.linkScoreMultiplier = v; this.model.refreshRestLengths(this.config); }, "g-link-score-mult-val", (v) => `${Number(v).toFixed(1)}×`],
            ["g-main-rigidity", (v) => { this.config.rigidity.main = v / 100; }, "g-main-rigidity-val", (v) => `${Math.round(v)}%`],
            ["g-secondary-rigidity", (v) => { this.config.rigidity.secondary = v / 100; }, "g-secondary-rigidity-val", (v) => `${Math.round(v)}%`],
            ["g-extra-rigidity", (v) => { this.config.rigidity.extra = v / 100; }, "g-extra-rigidity-val", (v) => `${Math.round(v)}%`],
            ["g-repulsion-strength", (v) => { this.config.repulsionStrength = v / GRAPH_ACCEL_SCALE; }, "g-repulsion-strength-val", (v) => `${Math.round(v)} px/s²`],
            ["g-repulsion-radius", (v) => { this.config.repulsionRadius = v; this.view.physics?._ensureGrid(); }, "g-repulsion-radius-val", (v) => `${v} px`],
            ["g-collision-strength", (v) => { this.config.collisionStrength = v; }, "g-collision-strength-val", (v) => `${Number(v).toFixed(2)}×`],
            ["g-buoyancy", (v) => { this.config.buoyancy = v / 100; }, "g-buoyancy-val", (v) => `${Math.round(v)}%`],
            ["g-damping", (v) => { this.config.velocityDecay = v; }, "g-damping-val", (v) => `${Number(v).toFixed(2)} per tick`],
            ["g-max-velocity", (v) => { this.config.maxVelocity = v / GRAPH_SPEED_SCALE; }, "g-max-velocity-val", (v) => `${Math.round(v).toLocaleString("en-US")} px/s`],
            ["g-area", (v) => { this.config.areaPerNode = v; this.view.resizeModel(); }, "g-area-val", (v) => `${v} px²`],
            ["g-min-radius", (v) => { this.config.minNodeRadius = v; }, "g-min-radius-val", (v) => `${v.toFixed(1)} px`],
            ["g-node-base-size", (v) => { this.config.nodeBaseSize = v; this.view.resizeModel(); }, "g-node-base-size-val", (v) => `${v} px`],
            ["g-node-link-mult", (v) => { this.config.nodeLinkScale = linkScaleFromSlider(v); this.view.resizeModel(); }, "g-node-link-mult-val", (v) => `${linkScaleFromSlider(v).toFixed(1)}×`],
            ["g-max-link-length", (v) => { this.config.maxLinkLength = v; }, "g-max-link-length-val", (v) => `${v} px`],
            ["g-main-opacity", (v) => { this.config.opacity.main = v / 100; }, "g-main-opacity-val", (v) => `${Math.round(v)}%`],
            ["g-secondary-opacity", (v) => { this.config.opacity.secondary = v / 100; }, "g-secondary-opacity-val", (v) => `${Math.round(v)}%`],
            ["g-extra-opacity", (v) => { this.config.opacity.extra = v / 100; }, "g-extra-opacity-val", (v) => `${Math.round(v)}%`],
        ];
        for (const [id, apply, labelId, format] of ranges) {
            const el = this.els[id];
            if (!el) continue;
            el.addEventListener("input", () => {
                apply(Number(el.value));
                const label = this.els[labelId];
                if (label) label.textContent = format(Number(el.value));
                this._debouncedSave();
            });
        }
        const filterIds = ["g-score-min", "g-score-max", "g-score-mode", "g-links-min", "g-links-max", "g-node-type", "g-max-nodes"];
        for (const id of filterIds) {
            const el = this.els[id];
            if (!el) continue;
            el.addEventListener("input", () => {
                this._updateFilterLabels();
                this.view.applyFilters();
                this._debouncedSave();
            });
        }
        const checkIds = ["g-enable-damping", "g-enable-clamp", "g-freeze", "g-collisions", "g-hide-long-links", "g-hide-small-nodes", "g-show-main", "g-show-secondary", "g-show-extra"];
        for (const id of checkIds) {
            const el = this.els[id];
            if (!el) continue;
            el.addEventListener("change", () => {
                this._applyChecks();
                this._debouncedSave();
            });
        }
        this.els["g-play"]?.addEventListener("click", () => this.view.togglePlay());
        this.els["g-reset-view"]?.addEventListener("click", () => this.view.renderer.resetView());
        this.els["g-refresh"]?.addEventListener("click", () => this.view.reload());
        this.els["g-zoom-in"]?.addEventListener("click", () => this.view.zoom(1.2));
        this.els["g-zoom-out"]?.addEventListener("click", () => this.view.zoom(1 / 1.2));
    }

    _updateFilterLabels() {
        const min = Number(this.els["g-score-min"]?.value ?? 0);
        const max = Number(this.els["g-score-max"]?.value ?? 1);
        const label = this.els["g-score-val"];
        if (label) label.textContent = `${min.toFixed(2)} - ${max.toFixed(2)}`;
        const cubic = (pos) => Math.round(Math.pow(Number(pos) / 25, 3) * this.model.maxDegree);
        const linkLabel = this.els["g-links-val"];
        if (linkLabel) {
            linkLabel.textContent = `${cubic(this.els["g-links-min"]?.value ?? 0)} - ${cubic(this.els["g-links-max"]?.value ?? 25)}`;
        }
        const maxPos = Number(this.els["g-max-nodes"]?.value ?? 50);
        const nodesLabel = this.els["g-max-nodes-val"];
        if (nodesLabel) {
            nodesLabel.textContent = maxPos >= 50 ? "All" : String(Math.round(Math.pow(maxPos / 50, 3) * this.model.nodeCount));
        }
    }

    updateHud(physicsStats, rendererStats, filteredCount) {
        const set = (id, value) => {
            const el = this.els[id];
            if (el) el.textContent = value;
        };
        let frozen = 0;
        for (let i = 0; i < this.model.nodeCount; i++) {
            if (this.model.frozen[i]) frozen++;
        }
        set("g-stat-nodes", String(filteredCount));
        const counts = this.model.typeCounts;
        set(
            "g-total-text",
            `Nodes ${this.model.nodeCount.toLocaleString()} · Total links ${this.model.linkCount.toLocaleString()} (main ${counts[0].toLocaleString()} / secondary ${counts[1].toLocaleString()} / extra ${counts[2].toLocaleString()})`
        );
        set("g-stat-drawn", String(rendererStats.drawnNodes));
        set("g-stat-frozen", String(frozen));
        set("g-stat-physics", physicsStats.total.toFixed(1));
        set("g-stat-draw", this.view.renderer._drawMs.toFixed(1));
        const camera = this.view.renderer.camera;
        set("g-coords", `x ${camera.position.x.toFixed(0)}, y ${camera.position.y.toFixed(0)}`);
        set("g-zoom", `${camera.zoom.toFixed(3)}x`);
    }
};
