globalThis.GraphMapView = class {
    constructor() {
        this.logger = FrontendLogger.create("external_modules.graph.view");
        this.config = JSON.parse(JSON.stringify(globalThis.GRAPH_DEFAULTS));
        this.playing = false;
        this.selected = [];
        this._detailsLinkIndex = -1;
        this._listeners = [];
    }

    async init() {
        this.container = document.getElementById("graph-container");
        this.viewport = document.getElementById("g-viewport");
        if (!this.container || !this.viewport) return;
        await this.loadData();
    }

    async loadData() {
        const loader = document.getElementById("g-loader");
        if (loader) loader.classList.remove("hidden");
        try {
            const payload = await api._get("/maps/graph-data");
            this._build(payload);
            if (loader) loader.classList.add("hidden");
        } catch (e) {
            this.logger.error("Failed to load graph data", e);
            if (loader) loader.textContent = "Failed to load graph data";
        }
    }

    _build(payload) {
        if (this.renderer) this.renderer.destroy();
        this.model = new globalThis.GraphModel(payload, this.config);
        this.model.refreshRestLengths(this.config);
        this.physics = new globalThis.GraphPhysics(this.model, this.config);
        this.renderer = new globalThis.GraphRenderer(this.viewport, this.model, this.config);
        this.controls = new globalThis.GraphControls(this);
        this.controls.cache();
        this.controls.load();
        this.controls.bind();
        this.resizeModel();
        this.physics._ensureGrid();
        this.renderer.resetView();
        this._bindViewport();
        this.applyFilters();
        this._onResize = () => {
            this.renderer.resize();
        };
        window.addEventListener("resize", this._onResize);
        this._listeners.push([window, "resize", this._onResize]);
        this.renderer.startLoop(() => {
            if (this.playing) {
                this.physics.tick();
                this._updateLinkDetails();
            }
            this.controls.updateHud(this.physics.stats, this.renderer._stats, this.model.filtered.reduce((a, b) => a + b, 0));
        });
    }

    _bindViewport() {
        const canvas = this.renderer.canvas;
        this._onPointerMove = (event) => {
            if (event.pointerType === "touch") return;
            const node = this.renderer.pickNode(event);
            const tip = this.controls.els["g-tooltip"];
            if (!tip) return;
            if (node < 0) {
                tip.classList.add("hidden");
                return;
            }
            const model = this.model;
            tip.textContent = `${model.ids[node]} | score ${model.score[node].toFixed(3)} | links ${model.degree[node]}`;
            tip.classList.remove("hidden");
            const rect = canvas.getBoundingClientRect();
            tip.style.left = `${event.clientX - rect.left + 12}px`;
            tip.style.top = `${event.clientY - rect.top + 12}px`;
        };
        this._onPointerLeave = () => {
            const tip = this.controls.els["g-tooltip"];
            if (tip) tip.classList.add("hidden");
        };
        this._onPointerDown = (event) => {
            if (event.button !== 0 && event.pointerType !== "touch") return;
            this._pointerStart = {
                id: event.pointerId,
                x: event.clientX,
                y: event.clientY,
                time: performance.now(),
            };
        };
        this._onPointerUp = (event) => {
            const start = this._pointerStart;
            this._pointerStart = null;
            if (!start || start.id !== event.pointerId) return;
            const dx = event.clientX - start.x;
            const dy = event.clientY - start.y;
            if (dx * dx + dy * dy > 144 || performance.now() - start.time > 600) return;
            this._onClick(event);
        };
        this._onClick = (event) => {
            const node = this.renderer.pickNode(event);
            if (node >= 0) {
                this._setPlaying(false);
                this.selected = [node];
                router.setSelectedCount(1);
                this.renderer.focusNode(node);
                this.renderer.setHighlightedChain(this.model.mainChainId[node]);
                this.renderer.setHighlightedNode(node);
                this._detailsLinkIndex = -1;
                this._showNodeDetails(node);
                return;
            }
            const link = this.renderer.pickLink(event);
            if (link >= 0) {
                const source = this.model.linkSource[link];
                const target = this.model.linkTarget[link];
                this._setPlaying(false);
                this.renderer.focusPoint(
                    (this.model.x[source] + this.model.x[target]) / 2,
                    (this.model.y[source] + this.model.y[target]) / 2
                );
                this.renderer.setHighlightedChain(this.model.mainChainId[source]);
                this.renderer.setHighlightedNode(source);
                this._showLinkDetails(link);
                return;
            }
            const details = this.controls.els["g-details"];
            if (details) details.classList.add("hidden");
            this._detailsLinkIndex = -1;
            this.renderer.setHighlightedChain(-1);
            this.renderer.setHighlightedNode(-1);
        };
        canvas.addEventListener("pointermove", this._onPointerMove);
        canvas.addEventListener("pointerleave", this._onPointerLeave);
        canvas.addEventListener("pointerdown", this._onPointerDown);
        window.addEventListener("pointerup", this._onPointerUp);
        this._listeners.push([canvas, "pointermove", this._onPointerMove]);
        this._listeners.push([canvas, "pointerleave", this._onPointerLeave]);
        this._listeners.push([canvas, "pointerdown", this._onPointerDown]);
        this._listeners.push([window, "pointerup", this._onPointerUp]);
    }

    _setPlaying(playing) {
        this.playing = playing;
        const btn = this.controls?.els["g-play"];
        if (btn) btn.textContent = playing ? "Pause" : "Play";
    }

    _chainCounts(chainId) {
        const members = chainId >= 0 ? this.model.chains[chainId] : null;
        if (!members) return { nodes: 0, main: 0 };
        let main = 0;
        for (const [nodeIndex, isMain] of members) {
            if (isMain || this.model.mainChainId[nodeIndex] === chainId) main++;
        }
        return { nodes: members.length, main };
    }

    _chainLabel(index) {
        const chainId = this.model.mainChainId[index];
        const counts = this._chainCounts(chainId);
        return `Main chain: ${chainId} (${counts.nodes} nodes / ${counts.main} main)`;
    }

    _showNodeDetails(index) {
        const panel = this.controls.els["g-details"];
        if (!panel) return;
        const model = this.model;
        const filename = model.ids[index];
        const encoded = encodeURIComponent(filename);
        panel.innerHTML = `<div class="font-bold text-white truncate">${filename}</div>
            <div>Score: ${model.score[index].toFixed(3)}</div>
            <div>Links: ${model.degree[index]}</div>
            <div>${this._chainLabel(index)}</div>`;
        const image = document.createElement("img");
        image.className = "w-full h-32 object-contain rounded mt-2 bg-black/40";
        image.alt = filename;
        image.src = `/images/${encoded}?score=${model.score[index]}`;
        image.onerror = () => {
            image.onerror = null;
            image.src = `/output/ranked/${encoded}`;
        };
        panel.appendChild(image);
        const button = document.createElement("button");
        button.textContent = "Add to comparison";
        button.className = "mt-2 w-full px-2 py-1 rounded bg-purple-600 text-white";
        button.onclick = () => this.addToSelection(index);
        panel.appendChild(button);
        panel.classList.remove("hidden");
    }

    addToSelection(index) {
        if (this.selected.includes(index)) return;
        if (this.selected.length >= 2) this.selected.shift();
        this.selected.push(index);
        router.setSelectedCount(this.selected.length);
    }

    _showLinkDetails(index) {
        const panel = this.controls.els["g-details"];
        if (!panel) return;
        const model = this.model;
        const s = model.linkSource[index];
        const t = model.linkTarget[index];
        const dx = model.x[t] - model.x[s];
        const dy = model.y[t] - model.y[s];
        const currentLength = Math.sqrt(dx * dx + dy * dy);
        panel.innerHTML = `<div class="font-bold text-white">${globalThis.GRAPH_LINK_TYPES[model.linkType[index]]} link</div>
            <div class="truncate">${model.ids[s]}</div><div class="truncate">${model.ids[t]}</div>
            <div>Target length: ${model.restLength[index].toFixed(1)} px</div>
            <div>Current length: <span id="g-current-length">${currentLength.toFixed(1)}</span> px</div>
            <div>${this._chainLabel(s)}</div>`;
        this._detailsLinkIndex = index;
        panel.classList.remove("hidden");
    }

    _updateLinkDetails() {
        const index = this._detailsLinkIndex;
        if (index < 0) return;
        const label = document.getElementById("g-current-length");
        if (!label) return;
        const model = this.model;
        const s = model.linkSource[index];
        const t = model.linkTarget[index];
        const dx = model.x[t] - model.x[s];
        const dy = model.y[t] - model.y[s];
        label.textContent = Math.sqrt(dx * dx + dy * dy).toFixed(1);
    }

    toggleSelection(index) {
        const at = this.selected.indexOf(index);
        if (at >= 0) this.selected.splice(at, 1);
        else {
            if (this.selected.length >= 2) this.selected.shift();
            this.selected.push(index);
        }
        router.setSelectedCount(this.selected.length);
    }

    compareSelected() {
        if (this.selected.length < 2) return;
        const left = encodeURIComponent(this.model.ids[this.selected[0]]);
        const right = encodeURIComponent(this.model.ids[this.selected[1]]);
        window.location.hash = `#compare?left=${left}&right=${right}`;
    }

    applyFilters() {
        if (!this.model || !this.controls) return;
        const filters = this.controls.readFilters();
        const count = this.model.applyFilters(filters);
        this.model.refreshRestLengths(this.config);
        this.controls._updateFilterLabels();
        if (this.controls.els["g-status"]) {
            this.controls.els["g-status"].textContent = `${count} / ${this.model.nodeCount} nodes`;
        }
    }

    resizeModel() {
        if (!this.model) return;
        const cfg = this.config;
        this.model.updateMapSize();
        for (let i = 0; i < this.model.nodeCount; i++) {
            this.model.radius[i] = cfg.nodeBaseSize
                + cfg.nodeBaseSize * this.model.degree[i] * cfg.nodeLinkScale;
        }
        this.model.refreshRestLengths(cfg);
        if (this.renderer) this.renderer.updateBorder();
        if (this.physics) this.physics._ensureGrid();
    }

    togglePlay() {
        this._setPlaying(!this.playing);
    }

    zoom(factor) {
        if (!this.renderer) return;
        this.renderer.camera.zoom = Math.max(0.01, this.renderer.camera.zoom * factor);
        this.renderer.camera.updateProjectionMatrix();
        this.renderer.controls.update();
    }

    reload() {
        this.selected = [];
        router.setSelectedCount(0);
        this.loadData();
    }

    destroy() {
        for (const [target, event, handler] of this._listeners) {
            target.removeEventListener(event, handler);
        }
        this._listeners = [];
        if (this.renderer) this.renderer.destroy();
        this.renderer = null;
        this.playing = false;
    }
};

window.Sections = window.Sections || {};
window.Sections.chains = globalThis.GraphMapView;
