/**
 * Gallery search-group editor: grouped weighted terms over prompt, model,
 * LoRA and filename parameters. Owned by GalleryView, which supplies the
 * save/search callbacks; this module owns only the search DOM and its state.
 */

const searchLogger = FrontendLogger.create("external_modules.gallery.frontend.search");

class GallerySearchGroups {
    constructor(groupsEl, addButtonEl, callbacks) {
        this.groupsEl = groupsEl;
        this.callbacks = callbacks;
        this._sortables = [];

        this.groupsEl?.addEventListener("input", (event) => {
            this.callbacks.onInput(event.target.type === "range");
        });
        this.groupsEl?.addEventListener("change", () => {
            this.callbacks.onChange();
        });
        addButtonEl?.addEventListener("click", () => {
            this.addGroup();
            this.callbacks.onSaveOnly();
        });
        this._initOuterSortable();
    }

    destroy() {
        for (const sortable of this._sortables) {
            sortable.destroy();
        }
        this._sortables = [];
    }

    setGroups(groups) {
        for (const group of groups) {
            this.addGroup(group);
        }
        this.updateConnectors();
    }

    _readGroups() {
        if (!this.groupsEl) {
            return [];
        }
        const clamp = (value) => Math.min(2, Math.max(-3, parseFloat(value) || 0));
        return Array.from(this.groupsEl.querySelectorAll(".search-group"))
            .map((group) => {
                const terms = Array.from(group.querySelectorAll(".term-row"))
                    .flatMap((row) => {
                        const kind = row.querySelector(".term-kind").value;
                        const values = kind === "prompt" || kind === "filename"
                            ? [row.querySelector(".term-input").value.trim()].filter(Boolean)
                            : Array.from(row.querySelector(".term-select").selectedOptions).map((option) => option.value);
                        const min = clamp(row.querySelector(".term-min").value);
                        const max = clamp(row.querySelector(".term-max").value);
                        const connector = row.querySelector(".term-connector").value;
                        const negate = row.querySelector(".term-negate-btn")?.getAttribute("aria-pressed") === "true";
                        const enabled = row.querySelector(".term-enabled")?.checked !== false;
                        const limitWeight = row.querySelector(".term-weight-limit")?.checked === true;
                        return values.map((term) => ({
                            kind,
                            term,
                            min_weight: Math.min(min, max),
                            max_weight: Math.max(min, max),
                            limit_weight: limitWeight,
                            connector,
                            negate,
                            enabled,
                        }));
                    });
                return {
                    connector: group.querySelector(".group-connector")?.value || "and",
                    enabled: group.querySelector(".group-enabled")?.checked !== false,
                    collapsed: group.querySelector(".group-terms")?.classList.contains("hidden") || false,
                    terms,
                };
            })
            .filter((group) => group.terms.length > 0);
    }

    readGroupsForStorage() {
        return this._readGroups();
    }

    readGroupsForQuery() {
        return this._readGroups()
            .filter((group) => group.enabled)
            .map((group) => ({
                connector: group.connector,
                terms: group.terms
                    .filter((term) => term.enabled)
                    .map((term) => ({
                        kind: term.kind,
                        term: term.term,
                        min_weight: term.limit_weight && term.kind !== "filename" ? term.min_weight : null,
                        max_weight: term.limit_weight && term.kind !== "filename" ? term.max_weight : null,
                        connector: term.connector,
                        negate: term.negate,
                    })),
            }))
            .filter((group) => group.terms.length > 0);
    }

    addGroup(saved = {}) {
        const group = document.createElement("div");
        group.className = "search-group w-full flex flex-col gap-2 rounded-lg border border-white/10 bg-dark-800/30 p-3";
        group.innerHTML = `
            <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex flex-wrap items-center gap-2">
                    <button type="button" class="group-drag-handle drag-handle w-10 h-10 rounded border border-white/10 text-gray-400" title="Drag to reorder group" aria-label="Drag to reorder group">⠿</button>
                    <label class="flex items-center justify-center w-10 h-10 cursor-pointer" title="Enable group">
                        <input type="checkbox" class="group-enabled w-5 h-5 accent-purple-500" checked>
                    </label>
                    <button type="button" class="group-collapse w-10 h-10 rounded border border-white/10 text-gray-300" title="Collapse group" aria-expanded="true">▾</button>
                    <span class="group-join-wrap">
                        <span class="text-[9px] uppercase text-gray-500">Join</span>
                        <select class="group-connector bg-dark-900 border border-gray-700 rounded px-2 py-1 text-xs text-white" title="Joins this group with the previous group">
                            <option value="and">AND</option>
                            <option value="or">OR</option>
                        </select>
                    </span>
                </div>
                <button type="button" class="group-remove w-10 h-10 rounded border border-white/10 text-gray-400 hover:text-white" title="Remove group" aria-label="Remove group">×</button>
            </div>
            <div class="group-terms flex flex-col gap-2"></div>
            <button type="button" class="group-add-term w-fit px-2 py-1 text-xs rounded border border-purple-500/30 text-purple-300">+ Add term</button>
        `;
        group.querySelector(".group-connector").value = saved.connector || "and";
        const container = group.querySelector(".group-terms");
        const collapseButton = group.querySelector(".group-collapse");
        const applyCollapsed = (collapsed) => {
            container.classList.toggle("hidden", collapsed);
            collapseButton.textContent = collapsed ? "▸" : "▾";
            collapseButton.setAttribute("aria-expanded", String(!collapsed));
        };
        applyCollapsed(!!saved.collapsed);
        collapseButton.onclick = () => applyCollapsed(!container.classList.contains("hidden"));
        const groupEnabled = group.querySelector(".group-enabled");
        groupEnabled.checked = saved.enabled !== false;
        const applyGroupEnabled = () => container.classList.toggle("opacity-50", !groupEnabled.checked);
        groupEnabled.addEventListener("change", applyGroupEnabled);
        applyGroupEnabled();
        group.querySelector(".group-add-term").onclick = () => {
            this.addTermRow(container);
            this.callbacks.onSaveOnly();
        };
        group.querySelector(".group-remove").onclick = () => {
            container._sortable?.destroy();
            this._sortables = this._sortables.filter((sortable) => sortable !== container._sortable);
            group.remove();
            this.updateConnectors();
            this.callbacks.onStructural();
        };
        this.groupsEl.appendChild(group);
        const terms = saved.terms?.length ? saved.terms : saved.term ? [saved.term] : [{}];
        for (const term of terms) {
            this.addTermRow(container, term);
        }
        this._initTermsSortable(container);
        this.updateConnectors();
        return group;
    }

    addTermRow(container, saved = {}) {
        const row = document.createElement("div");
        row.className = "term-row flex flex-wrap items-center gap-2 w-full rounded-lg border border-white/5 bg-dark-800/40 p-2";
        const listId = `search-term-options-${Math.random().toString(36).slice(2)}`;
        row.innerHTML = `
            <button type="button" class="term-drag-handle drag-handle w-10 h-10 shrink-0 rounded border border-white/10 text-gray-400" title="Drag to reorder term" aria-label="Drag to reorder term">⠿</button>
            <label class="flex items-center justify-center w-10 h-10 shrink-0 cursor-pointer" title="Enable term">
                <input type="checkbox" class="term-enabled w-5 h-5 accent-purple-500" checked>
            </label>
            <select class="term-kind h-10 w-24 shrink-0 bg-dark-900 border border-gray-700 rounded px-2 text-xs text-white" title="Term type">
                <option value="prompt">Prompt</option>
                <option value="filename">Filename</option>
                <option value="model">Model</option>
                <option value="lora">LoRA</option>
            </select>
            <span class="term-join-wrap shrink-0">
                <select class="term-connector h-10 w-16 bg-dark-900 border border-gray-700 rounded px-1 text-xs text-white" title="Joins this term with the previous term in the group">
                    <option value="and">AND</option>
                    <option value="or">OR</option>
                </select>
            </span>
            <button type="button" class="term-negate-btn h-10 px-2 shrink-0 rounded border border-white/10 text-[10px] font-bold text-gray-400" title="Exclude images matching this term" aria-pressed="false">NOT</button>
            <label class="term-weight-limit-wrap flex items-center gap-1 h-10 px-1 shrink-0 cursor-pointer text-[10px] text-gray-300" title="Limit matching to a weight range">
                <input type="checkbox" class="term-weight-limit w-5 h-5 accent-purple-500"> Limit
            </label>
            <button type="button" class="term-remove ml-auto w-10 h-10 shrink-0 rounded border border-white/10 text-gray-400 hover:text-white" title="Remove term" aria-label="Remove term">×</button>
            <div class="term-input-wrap basis-full">
                <input class="term-input h-10 bg-dark-900 border border-gray-700 rounded px-2 text-sm text-white w-full" list="${listId}" placeholder="term" autocomplete="off">
                <datalist id="${listId}"></datalist>
            </div>
            <div class="term-select-wrap basis-full hidden">
                <span class="term-select-label block text-[9px] uppercase text-gray-500 mb-1">Select one or more</span>
                <select class="term-select bg-dark-900 border border-gray-700 rounded px-2 py-1 text-xs text-white w-full" multiple size="4"></select>
            </div>
            <div class="term-weight-wrap basis-full hidden">
                <div class="flex items-center gap-2">
                    <span class="text-[10px] text-gray-400 shrink-0">Weight</span>
                    <div class="term-weight-sliders relative h-6 flex-1">
                        <div class="slider-track"></div>
                        <input class="range-slider term-min" type="range" min="-3" max="2" step="0.05" value="1" title="Minimum weight">
                        <input class="range-slider term-max" type="range" min="-3" max="2" step="0.05" value="1.5" title="Maximum weight">
                    </div>
                    <span class="term-weight-display text-[10px] text-gray-300 shrink-0"></span>
                </div>
            </div>
        `;
        const savedTerms = saved.values?.length ? saved.values : saved.terms?.length ? saved.terms : saved.term ? [saved.term] : [];
        const kind = saved.kind || "prompt";
        row.querySelector(".term-kind").value = kind;
        row.querySelector(".term-input").value = kind === "prompt" || kind === "filename" ? (savedTerms[0] || "") : "";
        row.querySelector(".term-min").value = saved.min_weight ?? 1;
        row.querySelector(".term-max").value = saved.max_weight ?? 1.5;
        row.querySelector(".term-connector").value = saved.connector || "and";
        const negateButton = row.querySelector(".term-negate-btn");
        const applyNegate = () => {
            const negated = negateButton.getAttribute("aria-pressed") === "true";
            negateButton.classList.toggle("border-red-400/60", negated);
            negateButton.classList.toggle("bg-red-500/20", negated);
            negateButton.classList.toggle("text-red-200", negated);
            negateButton.classList.toggle("border-white/10", !negated);
            negateButton.classList.toggle("text-gray-400", !negated);
        };
        negateButton.setAttribute("aria-pressed", String(!!saved.negate));
        negateButton.onclick = () => {
            negateButton.setAttribute("aria-pressed", String(negateButton.getAttribute("aria-pressed") !== "true"));
            applyNegate();
            this.callbacks.onChange();
        };
        applyNegate();
        const termEnabled = row.querySelector(".term-enabled");
        termEnabled.checked = saved.enabled !== false;
        const applyTermEnabled = () => row.classList.toggle("opacity-50", !termEnabled.checked);
        termEnabled.addEventListener("change", applyTermEnabled);
        applyTermEnabled();
        row._savedTerms = savedTerms;
        row.querySelector(".term-remove").onclick = () => {
            row.remove();
            this.updateConnectors();
            this.callbacks.onStructural();
        };
        const minInput = row.querySelector(".term-min");
        const maxInput = row.querySelector(".term-max");
        const limitInput = row.querySelector(".term-weight-limit");
        // New terms include every weight; only an explicit range (saved terms,
        // legacy saves) starts out limited.
        limitInput.checked = saved.limit_weight ?? (saved.min_weight != null || saved.max_weight != null);
        const updateWeight = (changed) => {
            if (parseFloat(minInput.value) > parseFloat(maxInput.value)) {
                (changed === "min" ? maxInput : minInput).value = changed === "min" ? minInput.value : maxInput.value;
            }
        };
        const applyWeightLimit = () => {
            const limited = limitInput.checked;
            const kindNow = row.querySelector(".term-kind").value;
            row.querySelector(".term-weight-wrap").classList.toggle("hidden", !limited || kindNow === "filename");
            minInput.disabled = !limited;
            maxInput.disabled = !limited;
            row.querySelector(".term-weight-display").textContent =
                `${parseFloat(minInput.value).toFixed(1)} - ${parseFloat(maxInput.value).toFixed(1)}`;
        };
        limitInput.addEventListener("change", applyWeightLimit);
        minInput.addEventListener("input", () => { updateWeight("min"); applyWeightLimit(); });
        maxInput.addEventListener("input", () => { updateWeight("max"); applyWeightLimit(); });
        updateWeight();
        applyWeightLimit();

        const kindSelect = row.querySelector(".term-kind");
        kindSelect.addEventListener("change", () => {
            this.applyTermKind(row);
            this.loadTermOptions(row);
        });
        row.querySelector(".term-input").addEventListener("input", () => {
            const kindNow = kindSelect.value;
            if (kindNow === "prompt" || kindNow === "filename") {
                this.loadTermOptions(row);
            }
        });
        container.appendChild(row);
        this.applyTermKind(row);
        this.updateConnectors();
        this.loadTermOptions(row);
        return row;
    }

    updateConnectors() {
        if (!this.groupsEl) return;
        Array.from(this.groupsEl.querySelectorAll(".search-group")).forEach((group, groupIndex) => {
            // The first group/term has nothing to join, so hide its Join control.
            group.querySelector(".group-join-wrap")?.classList.toggle("hidden", groupIndex === 0);
            Array.from(group.querySelectorAll(".term-row")).forEach((row, termIndex) => {
                row.querySelector(".term-join-wrap")?.classList.toggle("hidden", termIndex === 0);
            });
        });
    }

    applyTermKind(row) {
        const kind = row.querySelector(".term-kind").value;
        const isText = kind === "prompt" || kind === "filename";
        row.querySelector(".term-input-wrap")?.classList.toggle("hidden", !isText);
        row.querySelector(".term-select-wrap")?.classList.toggle("hidden", isText);
        row.querySelector(".term-weight-limit-wrap")?.classList.toggle("hidden", kind === "filename");
        const limitPressed = row.querySelector(".term-weight-limit")?.checked === true;
        row.querySelector(".term-weight-wrap")?.classList.toggle("hidden", kind === "filename" || !limitPressed);
        row.querySelector(".term-input").placeholder = kind === "filename" ? "filename" : "term";
        row.querySelector(".term-select-label").textContent =
            isText ? "" : `${kind === "model" ? "Models" : "LoRAs"} — select one or more`;
    }

    async loadTermOptions(row) {
        const kind = row.querySelector(".term-kind").value;
        const isText = kind === "prompt" || kind === "filename";
        const prefix = isText ? row.querySelector(".term-input").value.trim() : "";
        try {
            const result = await api._get(
                `/gallery/options?kind=${encodeURIComponent(kind)}&prefix=${encodeURIComponent(prefix)}`
            );
            if (isText) {
                const datalist = row.querySelector("datalist");
                datalist.replaceChildren(
                    ...result.options.map((value) => {
                        const option = document.createElement("option");
                        option.value = value;
                        return option;
                    })
                );
                return;
            }
            const select = row.querySelector(".term-select");
            const selected = new Set(
                Array.from(select.selectedOptions).map((option) => option.value).concat(row._savedTerms || [])
            );
            const options = result.options.map((value) => {
                const option = document.createElement("option");
                option.value = value;
                option.textContent = value;
                option.selected = selected.has(value);
                return option;
            });
            if (!options.length) {
                const empty = document.createElement("option");
                empty.disabled = true;
                empty.textContent = "No options indexed — rebuild the database";
                options.push(empty);
            }
            select.replaceChildren(...options);
            row._savedTerms = [];
        } catch (e) {
            searchLogger.error("Term options failed", e);
        }
    }

    _sortableOptions(extra) {
        return {
            animation: 150,
            // Long-press starts a touch drag so scrolling and taps stay normal;
            // mouse drags start immediately.
            delayOnTouchOnly: true,
            delay: 150,
            touchStartThreshold: 4,
            fallbackOnBody: true,
            swapThreshold: 0.65,
            onEnd: () => this._afterReorder(),
            ...extra,
        };
    }

    _createSortable(element, options) {
        if (!window.Sortable) {
            return null;
        }
        const sortable = new window.Sortable(element, options);
        this._sortables.push(sortable);
        return sortable;
    }

    _initOuterSortable() {
        if (!this.groupsEl) return;
        this._createSortable(this.groupsEl, this._sortableOptions({
            draggable: ".search-group",
            handle: ".group-drag-handle",
        }));
    }

    _initTermsSortable(container) {
        container._sortable = this._createSortable(container, this._sortableOptions({
            group: "gallery-terms",
            draggable: ".term-row",
            handle: ".term-drag-handle",
        }));
    }

    _afterReorder() {
        this.updateConnectors();
        this.callbacks.onStructural();
    }
}
