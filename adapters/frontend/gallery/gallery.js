/**
 * Gallery View Logic (SPA Compatible)
 */

const galleryLogger = FrontendLogger.create("external_modules.gallery.frontend.gallery");

// The comparisons slider tops out at 10, which stands for "no upper bound"
// rather than ten comparisons.
const UNLIMITED_COMPARISONS = 10;
const NO_COMPARISON_LIMIT = 999999;

// Older saved filters stored the comparison-based sort values; keep them usable.
const LEGACY_SORT_VALUES = {
    last_compared_desc: "added_desc",
    last_compared_asc: "added_asc",
};

// Slider span per score form. Trueskill scores sit below zero for freshly
// ranked images because the score is mu - 3 sigma (both start at 0).
const SCORE_RANGES = {
    public: { min: 0, max: 1, step: 0.01, decimals: 3 },
    trueskill: { min: -25, max: 50, step: 0.25, decimals: 2 },
    position_score: { min: 0, max: 100, step: 1, decimals: 0 },
};

class GalleryView {
    constructor() {
        this.currentPage = 1;
        this.perPage = 48;
        this.allImages = [];
        this.currentImageIndex = -1;
        this.isLoading = false;
        this.hasMore = true;
        this.els = {};
        this.selectedImages = [];
        this.commonSelection = [];
    }

    // ── API methods ──────────────────────────────────────────────────

    async _getGalleryImages(page, perPage, filters) {
        const params = new URLSearchParams({ page, per_page: perPage });
        if (filters.scoreType) {
            params.set("score_type", filters.scoreType);
        }
        if (filters.scoreMin !== undefined) {
            params.set("score_min", filters.scoreMin);
        }
        if (filters.scoreMax !== undefined) {
            params.set("score_max", filters.scoreMax);
        }
        if (filters.comparisonsMin !== undefined) {
            params.set("comparisons_min", filters.comparisonsMin);
        }
        if (filters.comparisonsMax !== undefined) {
            params.set("comparisons_max", filters.comparisonsMax);
        }
        if (filters.sort) {
            params.set("sort", filters.sort);
        }
        if (filters.groups && filters.groups.length) {
            params.set("filters", JSON.stringify({ groups: filters.groups }));
        }
        return api._get(`/gallery/images?${params.toString()}`);
    }

    async _getImageHistory(filename, scoreType) {
        const params = new URLSearchParams();
        if (scoreType) {
            params.set("score_type", scoreType);
        }
        const query = params.toString();
        return api._get(`/gallery/history/${encodeURIComponent(filename)}${query ? `?${query}` : ""}`);
    }

    cacheElements() {
        this.container = document.getElementById("gallery-container");
        this.els = {
            scoreMin: document.getElementById("score-min"),
            scoreMax: document.getElementById("score-max"),
            scoreType: document.getElementById("score-type"),
            comparisonsMin: document.getElementById("comparisons-min"),
            comparisonsMax: document.getElementById("comparisons-max"),
            scoreDisplay: document.getElementById("score-display"),
            comparisonsDisplay: document.getElementById("comparisons-display"),
            sortFilter: document.getElementById("sort-filter"),
            searchGroups: document.getElementById("search-groups"),
            addSearchGroup: document.getElementById("add-search-group"),
            galleryStatus: document.getElementById("gallery-status"),
            galleryGrid: document.getElementById("gallery-grid"),
            scrollSentinel: document.getElementById("scroll-sentinel"),
            modal: document.getElementById("image-modal"),
            modalImage: document.getElementById("modal-image"),
            modalFilename: document.getElementById("modal-filename"),
            modalMetadata: document.getElementById("modal-metadata"),
            modalClose: document.getElementById("modal-close"),
            modalPrev: document.getElementById("modal-prev"),
            modalNext: document.getElementById("modal-next"),
            modalHistory: document.getElementById("modal-history"),
            modalTags: document.getElementById("modal-tags"),
            tagsContainer: document.getElementById("tags-container"),
            historyWins: document.getElementById("history-wins"),
            historyLosses: document.getElementById("history-losses"),
            modalSelectBtn: document.getElementById("modal-select-btn"),
            galleryCommonWrap: document.getElementById("gallery-common-wrap"),
            galleryCommonBtn: document.getElementById("gallery-common-btn"),
            commonPanel: document.getElementById("common-panel"),
            commonClose: document.getElementById("common-close"),
            commonContent: document.getElementById("common-content"),
        };
    }

    readGroups() {
        if (!this.els.searchGroups) {
            return [];
        }
        const clamp = (value) => Math.min(2, Math.max(-3, parseFloat(value) || 0));
        return Array.from(this.els.searchGroups.querySelectorAll(".search-group"))
            .map((group) => {
                const terms = Array.from(group.querySelectorAll(".term-row"))
                    .flatMap((row) => {
                        const kind = row.querySelector(".term-kind").value;
                        const input = row.querySelector(".term-input");
                        const select = row.querySelector(".term-select");
                        const values = kind === "prompt"
                            ? [input.value.trim()].filter(Boolean)
                            : Array.from(select.selectedOptions).map((option) => option.value);
                        const min = clamp(row.querySelector(".term-min").value);
                        const max = clamp(row.querySelector(".term-max").value);
                        const connector = row.querySelector(".term-connector").value;
                        const negate = row.querySelector(".term-negate").checked;
                        return values.map((term) => ({
                            kind,
                            term,
                            min_weight: Math.min(min, max),
                            max_weight: Math.max(min, max),
                            connector,
                            negate,
                        }));
                    });
                return {
                    connector: group.querySelector(".group-connector")?.value || "and",
                    terms,
                };
            })
            .filter((group) => group.terms.length > 0);
    }

    groupsAsFilters() {
        return this.readGroups();
    }

    addGroup(saved = {}) {
        const group = document.createElement("div");
        group.className = "search-group w-full flex flex-col gap-2 rounded-lg border border-white/10 bg-dark-800/30 p-3";
        group.innerHTML = `
            <div class="flex items-center justify-between gap-2">
                <div class="flex items-center gap-2">
                    <span class="text-[9px] uppercase text-gray-500">Join group</span>
                    <select class="group-connector bg-dark-900 border border-gray-700 rounded px-2 py-1 text-xs text-white">
                        <option value="and">AND</option>
                        <option value="or">OR</option>
                    </select>
                </div>
                <button type="button" class="group-remove px-2 py-1 text-xs rounded border border-white/10 text-gray-400 hover:text-white">Remove group</button>
            </div>
            <div class="group-terms flex flex-col gap-2"></div>
            <button type="button" class="group-add-term w-fit px-2 py-1 text-xs rounded border border-purple-500/30 text-purple-300">+ Add term</button>
        `;
        group.querySelector(".group-connector").value = saved.connector || "and";
        const container = group.querySelector(".group-terms");
        group.querySelector(".group-add-term").onclick = () => {
            this.addTermRow(container);
            this.saveFilters();
        };
        group.querySelector(".group-remove").onclick = () => {
            group.remove();
            this.updateConnectors();
            this.saveFilters();
            this.search();
        };
        this.els.searchGroups.appendChild(group);
        const terms = saved.terms?.length ? saved.terms : saved.term ? [saved.term] : [{}];
        for (const term of terms) {
            this.addTermRow(container, term);
        }
        this.updateConnectors();
        return group;
    }

    addTermRow(container, saved = {}) {
        const row = document.createElement("div");
        row.className = "term-row flex flex-col gap-2 w-full rounded-lg border border-white/5 bg-dark-800/40 p-3 sm:flex-row sm:flex-wrap sm:items-end";
        const listId = `search-term-options-${Math.random().toString(36).slice(2)}`;
        row.innerHTML = `
            <div class="flex flex-col gap-1 w-full sm:w-20">
                <span class="text-[9px] uppercase text-gray-500">Join</span>
                <select class="term-connector bg-dark-900 border border-gray-700 rounded px-2 py-1 text-xs text-white w-full">
                    <option value="and">AND</option>
                    <option value="or">OR</option>
                </select>
            </div>
            <div class="flex flex-col gap-1 w-full sm:w-20">
                <span class="text-[9px] uppercase text-gray-500">NOT</span>
                <label class="flex items-center gap-1 h-8 text-[10px] text-gray-300">
                    <input type="checkbox" class="term-negate accent-purple-500"> Exclude
                </label>
            </div>
            <div class="flex flex-col gap-1 w-full sm:w-24">
                <span class="text-[9px] uppercase text-gray-500">Type</span>
                <select class="term-kind bg-dark-900 border border-gray-700 rounded px-2 py-1 text-xs text-white w-full">
                    <option value="prompt">Prompt</option>
                    <option value="model">Model</option>
                    <option value="lora">LoRA</option>
                </select>
            </div>
            <div class="flex flex-col gap-1 w-full sm:w-auto sm:flex-1">
                <span class="term-input-label text-[9px] uppercase text-gray-500">Term</span>
                <input class="term-input bg-dark-900 border border-gray-700 rounded px-2 py-1 text-xs text-white w-full" list="${listId}" placeholder="term" autocomplete="off">
                <datalist id="${listId}"></datalist>
            </div>
            <div class="flex flex-col gap-1 w-full sm:w-auto">
                <span class="term-select-label text-[9px] uppercase text-gray-500 hidden">Select one or more</span>
                <select class="term-select hidden bg-dark-900 border border-gray-700 rounded px-2 py-1 text-xs text-white w-full sm:w-40" multiple size="4"></select>
            </div>
            <div class="flex flex-col gap-1 w-full sm:flex-1">
                <span class="text-[9px] text-gray-500">Weight <span class="term-weight-display">1.0 - 1.5</span></span>
                <div class="relative h-6 w-full">
                    <div class="slider-track"></div>
                    <input class="range-slider term-min" type="range" min="-3" max="2" step="0.05" value="1" title="Minimum weight">
                    <input class="range-slider term-max" type="range" min="-3" max="2" step="0.05" value="1.5" title="Maximum weight">
                </div>
            </div>
            <button type="button" class="term-remove w-full sm:w-auto px-2 py-1 text-xs rounded border border-white/10 text-gray-400 hover:text-white" title="Remove term">×</button>
        `;
        const savedTerms = saved.values?.length ? saved.values : saved.terms?.length ? saved.terms : saved.term ? [saved.term] : [];
        const kind = saved.kind || "prompt";
        row.querySelector(".term-kind").value = kind;
        row.querySelector(".term-input").value = kind === "prompt" ? (savedTerms[0] || "") : "";
        row.querySelector(".term-min").value = saved.min_weight ?? 1;
        row.querySelector(".term-max").value = saved.max_weight ?? 1.5;
        row.querySelector(".term-connector").value = saved.connector || "and";
        row.querySelector(".term-negate").checked = !!saved.negate;
        row._savedTerms = savedTerms;
        row.querySelector(".term-remove").onclick = () => {
            row.remove();
            this.updateConnectors();
            this.saveFilters();
            this.search();
        };
        const minInput = row.querySelector(".term-min");
        const maxInput = row.querySelector(".term-max");
        const updateWeight = (changed) => {
            if (parseFloat(minInput.value) > parseFloat(maxInput.value)) {
                (changed === "min" ? maxInput : minInput).value = changed === "min" ? minInput.value : maxInput.value;
            }
            row.querySelector(".term-weight-display").textContent =
                `${parseFloat(minInput.value).toFixed(1)} - ${parseFloat(maxInput.value).toFixed(1)}`;
        };
        minInput.addEventListener("input", () => updateWeight("min"));
        maxInput.addEventListener("input", () => updateWeight("max"));
        updateWeight();

        const kindSelect = row.querySelector(".term-kind");
        kindSelect.addEventListener("change", () => {
            this.applyTermKind(row);
            this.loadTermOptions(row);
        });
        row.querySelector(".term-input").addEventListener("input", () => {
            if (kindSelect.value === "prompt") {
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
        if (!this.els.searchGroups) return;
        Array.from(this.els.searchGroups.querySelectorAll(".search-group")).forEach((group, groupIndex) => {
            const groupConnector = group.querySelector(".group-connector");
            if (groupConnector) {
                groupConnector.disabled = groupIndex === 0;
                groupConnector.title = groupIndex === 0
                    ? "The first group has no join operator"
                    : "Joins this group with the previous group";
            }
            Array.from(group.querySelectorAll(".term-row")).forEach((row, termIndex) => {
                const connector = row.querySelector(".term-connector");
                if (!connector) return;
                connector.disabled = termIndex === 0;
                connector.title = termIndex === 0
                    ? "The first term has no join operator"
                    : "Joins this term with the previous term in the group";
            });
        });
    }

    applyTermKind(row) {
        const kind = row.querySelector(".term-kind").value;
        row.querySelector(".term-input").classList.toggle("hidden", kind !== "prompt");
        row.querySelector(".term-select").classList.toggle("hidden", kind === "prompt");
        row.querySelector(".term-select-label").classList.toggle("hidden", kind === "prompt");
        row.querySelector(".term-select-label").textContent =
            kind === "prompt" ? "" : `${kind === "model" ? "Models" : "LoRAs"} — select one or more`;
    }

    async loadTermOptions(row) {
        const kind = row.querySelector(".term-kind").value;
        const prefix = kind === "prompt" ? row.querySelector(".term-input").value.trim() : "";
        try {
            const result = await api._get(
                `/gallery/options?kind=${encodeURIComponent(kind)}&prefix=${encodeURIComponent(prefix)}`
            );
            if (kind === "prompt") {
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
            galleryLogger.error("Term options failed", e);
        }
    }

    activeScoreRange() {
        return SCORE_RANGES[this.els.scoreType?.value] ?? SCORE_RANGES.public;
    }

    setScoreSliderBounds(scoreType) {
        const range = SCORE_RANGES[scoreType] ?? SCORE_RANGES.public;
        ["scoreMin", "scoreMax"].forEach((id) => {
            const el = this.els[id];
            if (!el) {
                return;
            }
            el.min = range.min;
            el.max = range.max;
            el.step = range.step;
        });
    }

    clampScoreToRange(value) {
        const range = this.activeScoreRange();
        const parsed = parseFloat(value);
        if (Number.isNaN(parsed)) {
            return range.min;
        }
        return Math.min(Math.max(parsed, range.min), range.max);
    }

    formatScoreValue(score) {
        const range = this.activeScoreRange();
        if (range.decimals === 0) {
            return String(Math.round(Number(score)));
        }
        return Number(score).toFixed(range.decimals);
    }

    attachEventListeners() {
        const updateRanges = () => {
            if (this.els.scoreMin && this.els.scoreMax) {
                if (parseFloat(this.els.scoreMin.value) > parseFloat(this.els.scoreMax.value)) {
                    this.els.scoreMin.value = this.els.scoreMax.value;
                }
                if (this.els.scoreDisplay) {
                    this.els.scoreDisplay.textContent = `${this.formatScoreValue(this.els.scoreMin.value)} - ${this.formatScoreValue(this.els.scoreMax.value)}`;
                }
            }
            if (this.els.comparisonsMin && this.els.comparisonsMax) {
                if (parseInt(this.els.comparisonsMin.value) > parseInt(this.els.comparisonsMax.value)) {
                    this.els.comparisonsMin.value = this.els.comparisonsMax.value;
                }
                this.els.comparisonsDisplay.textContent = `${this.els.comparisonsMin.value} - ${this.els.comparisonsMax.value}`;
            }
            this.saveFilters();
        };

        const debouncedSearch = Utils.debounce(() => this.search(), 300);

        ["scoreMin", "scoreMax", "comparisonsMin", "comparisonsMax"].forEach((id) => {
            const el = this.els[id];
            if (!el) return;
            el.addEventListener("input", () => updateRanges());
            el.addEventListener("change", () => debouncedSearch());
        });

        this.els.scoreType?.addEventListener("change", () => {
            this.setScoreSliderBounds(this.els.scoreType.value);
            const range = this.activeScoreRange();
            if (this.els.scoreMin) {
                this.els.scoreMin.value = range.min;
            }
            if (this.els.scoreMax) {
                this.els.scoreMax.value = range.max;
            }
            updateRanges(); this.search();
        });
        this.els.sortFilter?.addEventListener("change", () => {
            this.saveFilters(); this.search();
        });
        this.els.searchGroups?.addEventListener("input", (event) => {
            this.saveFilters();
            if (event.target.type !== "range") {
                debouncedSearch();
            }
        });
        this.els.searchGroups?.addEventListener("change", () => {
            this.saveFilters(); debouncedSearch();
        });
        this.els.addSearchGroup?.addEventListener("click", () => {
            this.addGroup();
            this.saveFilters();
        });
        this.els.galleryCommonBtn?.addEventListener("click", () => this.showCommonProperties());
        this.els.commonClose?.addEventListener("click", () => this.closeCommonProperties());
        this.els.commonPanel?.addEventListener("click", (e) => {
            if (e.target === this.els.commonPanel) this.closeCommonProperties();
        });

        if (this.els.modalClose) {
            this.els.modalClose.onclick = () => this.closeModal();
        }
        if (this.els.modalPrev) {
            this.els.modalPrev.onclick = (e) => {
                e.stopPropagation(); this.showPrevImage();
            };
        }
        if (this.els.modalNext) {
            this.els.modalNext.onclick = (e) => {
                e.stopPropagation(); this.showNextImage();
            };
        }

        // Close modal on click outside
        this.els.modal?.addEventListener("click", (e) => {
            if (e.target === this.els.modal) {
                this.closeModal();
            }
        });

        // Key bindings
        this._onKeyDown = (e) => {
            if (this.els.modal && !this.els.modal.classList.contains("hidden")) {
                if (e.key === "ArrowLeft") {
                    this.showPrevImage();
                }
                if (e.key === "ArrowRight") {
                    this.showNextImage();
                }
                if (e.key === "Escape") {
                    this.closeModal();
                }
            }
        };
        document.addEventListener("keydown", this._onKeyDown);

        // Swipe support
        let touchStartX = 0;
        this.els.modal?.addEventListener("touchstart", (e) => {
            touchStartX = e.changedTouches[0].screenX;
        }, { passive: true });
        this.els.modal?.addEventListener("touchend", (e) => {
            const touchEndX = e.changedTouches[0].screenX;
            if (touchStartX - touchEndX > 50) {
                this.showNextImage();
            }
            if (touchEndX - touchStartX > 50) {
                this.showPrevImage();
            }
        }, { passive: true });
    }

    async init() {
        galleryLogger.info("Initializing GalleryView...");
        window.galleryView = this;
        this.cacheElements();
        this.loadFilters();
        this.attachEventListeners();
        this.setupInfiniteScroll();
        await this.search();
    }

    destroy() {
        if (this._onKeyDown) {
            document.removeEventListener("keydown", this._onKeyDown);
            this._onKeyDown = null;
        }
        if (this.observer) {
            this.observer.disconnect();
            this.observer = null;
        }
        if (window.galleryView === this) {
            window.galleryView = null;
        }
    }

    loadFilters() {
        const saved = localStorage.getItem("gallery_filters");
        if (saved) {
            try {
                const filters = JSON.parse(saved);
                const scoreType = filters.scoreType ?? "public";
                const scoreRange = SCORE_RANGES[scoreType] ?? SCORE_RANGES.public;
                if (this.els.scoreType) {
                    this.els.scoreType.value = scoreType;
                }
                this.setScoreSliderBounds(scoreType);
                if (this.els.scoreMin) {
                    this.els.scoreMin.value = this.clampScoreToRange(filters.scoreMin ?? scoreRange.min);
                }
                if (this.els.scoreMax) {
                    this.els.scoreMax.value = this.clampScoreToRange(filters.scoreMax ?? scoreRange.max);
                }
                if (this.els.comparisonsMin) {
                    this.els.comparisonsMin.value = filters.comparisonsMin ?? 0;
                }
                if (this.els.comparisonsMax) {
                    this.els.comparisonsMax.value = filters.comparisonsMax ?? 10;
                }
                if (this.els.sortFilter) {
                    this.els.sortFilter.value = LEGACY_SORT_VALUES[filters.sort] ?? filters.sort ?? "score_desc";
                }
                const savedGroups = filters.groups?.length
                    ? filters.groups
                    : filters.terms?.length
                        ? [{ connector: "and", terms: filters.terms }]
                        : filters.tags
                            ? [{ connector: "and", terms: [{ kind: "prompt", term: filters.tags }] }]
                            : [];
                for (const group of savedGroups) {
                    this.addGroup(group);
                }
                this.updateConnectors();

                // Update displays
                if (this.els.scoreDisplay) {
                    this.els.scoreDisplay.textContent = `${this.formatScoreValue(this.els.scoreMin.value)} - ${this.formatScoreValue(this.els.scoreMax.value)}`;
                }
                if (this.els.comparisonsDisplay) {
                    this.els.comparisonsDisplay.textContent = `${this.els.comparisonsMin.value} - ${this.els.comparisonsMax.value}`;
                }
            } catch (e) {
                galleryLogger.error("Failed to load gallery filters", e);
            }
        }
    }

    saveFilters() {
        const filters = {
            scoreType: this.els.scoreType?.value ?? "public",
            scoreMin: this.els.scoreMin?.value,
            scoreMax: this.els.scoreMax?.value,
            comparisonsMin: this.els.comparisonsMin?.value,
            comparisonsMax: this.els.comparisonsMax?.value,
            sort: this.els.sortFilter?.value,
            groups: this.groupsAsFilters(),
        };
        localStorage.setItem("gallery_filters", JSON.stringify(filters));
    }

    setupInfiniteScroll() {
        if (this.observer) {
            this.observer.disconnect();
        }

        this.observer = new IntersectionObserver((entries) => {
            if (entries[0].isIntersecting && !this.isLoading && this.hasMore) {
                this.loadMore();
            }
        }, { rootMargin: "200px" });

        if (this.els.scrollSentinel) {
            this.observer.observe(this.els.scrollSentinel);
        }
    }

    async search() {
        this.currentPage = 1;
        this.allImages = [];
        this.els.galleryGrid.innerHTML = "";
        this.hasMore = true;
        await this.fetchAndRender();
    }

    async loadMore() {
        if (this.isLoading || !this.hasMore) {
            return;
        }
        this.currentPage++;
        await this.fetchAndRender();
    }

    async fetchAndRender() {
        try {
            this.isLoading = true;
            this.els.scrollSentinel?.classList.remove("opacity-0");

            const filters = {
                scoreType: this.els.scoreType?.value || "public",
                scoreMin: parseFloat(this.els.scoreMin.value),
                scoreMax: parseFloat(this.els.scoreMax.value),
                comparisonsMin: parseInt(this.els.comparisonsMin.value),
                comparisonsMax: parseInt(this.els.comparisonsMax.value) === UNLIMITED_COMPARISONS ? NO_COMPARISON_LIMIT : parseInt(this.els.comparisonsMax.value),
                sort: this.els.sortFilter.value,
                groups: this.groupsAsFilters(),
            };

            const result = await this._getGalleryImages(this.currentPage, this.perPage, filters);
            this.hasMore = (result.images?.length === this.perPage);

            if (result.images?.length > 0) {
                const startIndex = this.allImages.length;
                this.allImages = [...this.allImages, ...result.images];
                this.appendImages(result.images, startIndex);
                this.els.galleryStatus.classList.add("hidden");
                this.updateCount(result.total);
            } else if (this.allImages.length === 0) {
                this.els.galleryStatus.textContent = "No images found matching criteria.";
                this.els.galleryStatus.classList.remove("hidden");
                if (this.els.galleryCount) {
                    this.els.galleryCount.textContent = "0 images found";
                }
            }
        } catch (e) {
            galleryLogger.error("Gallery fetch failed", e);
        } finally {
            this.isLoading = false;
            this.els.scrollSentinel?.classList.add("opacity-0");
        }
    }

    toggleCommonSelection(filename, button) {
        const at = this.commonSelection.indexOf(filename);
        if (at >= 0) this.commonSelection.splice(at, 1);
        else this.commonSelection.push(filename);
        this.updateCommonButton();
        if (button) {
            const active = this.commonSelection.includes(filename);
            button.textContent = active ? "✓" : "+";
            button.classList.toggle("bg-cyan-600", active);
        }
    }

    updateCommonButton() {
        const count = this.commonSelection.length;
        if (this.els.galleryCommonWrap) {
            this.els.galleryCommonWrap.classList.toggle("hidden", count < 2);
        }
        if (this.els.galleryCommonBtn) {
            this.els.galleryCommonBtn.textContent = `Compare ${count} images — common properties`;
        }
    }

    closeCommonProperties() {
        if (!this.els.commonPanel) return;
        this.els.commonPanel.classList.add("hidden");
        this.els.commonPanel.classList.remove("flex");
    }

    async showCommonProperties() {
        if (this.commonSelection.length < 2) return;
        try {
            const result = await api._post("/gallery/common", { files: this.commonSelection });
            this.renderCommonProperties(result);
            this.els.commonPanel?.classList.remove("hidden");
            this.els.commonPanel?.classList.add("flex");
        } catch (e) {
            galleryLogger.error("Common properties failed", e);
        }
    }

    renderCommonProperties(result) {
        const content = this.els.commonContent;
        if (!content) return;
        content.replaceChildren();
        const section = (title, values) => {
            const box = document.createElement("div");
            const heading = document.createElement("div");
            heading.className = "text-[10px] uppercase tracking-widest text-purple-400 font-bold mb-2";
            heading.textContent = title;
            box.appendChild(heading);
            const body = document.createElement("div");
            body.className = "flex flex-wrap gap-2";
            for (const value of values) {
                const chip = document.createElement("span");
                chip.className = "bg-white/5 border border-white/10 rounded px-2 py-1 text-gray-200";
                chip.textContent = value;
                body.appendChild(chip);
            }
            if (!values.length) {
                const empty = document.createElement("div");
                empty.className = "text-gray-500 italic";
                empty.textContent = "none";
                body.appendChild(empty);
            }
            box.appendChild(body);
            content.appendChild(box);
        };
        section(`Shared parameters (${result.files} images)`, (result.parameters || []).map((p) => {
            const item = p;
            return `${item.type}: ${item.name} [${Number(item.min_weight).toFixed(1)}-${Number(item.max_weight).toFixed(1)}]`;
        }));
        section("Shared metadata", Object.entries(result.metadata || {}).map(([key, value]) => `${key}: ${value}`));
    }

    updateCount(total) {
        if (!this.els.galleryCount) {
            this.els.galleryCount = document.createElement("div");
            this.els.galleryCount.id = "gallery-count";
            this.els.galleryCount.className = "text-xs text-purple-400 font-bold mb-4 bg-purple-500/10 px-3 py-1 rounded-full border border-purple-500/20 inline-block";
            this.els.galleryGrid.parentNode.insertBefore(this.els.galleryCount, this.els.galleryGrid);
        }
        this.els.galleryCount.textContent = `Showing ${this.allImages.length} of ${total} images`;
    }

    appendImages(images, startIndex) {
        images.forEach((img, i) => {
            const index = startIndex + i;
            const item = document.createElement("div");
            item.className = "gallery-item bg-dark-800 rounded-xl overflow-hidden cursor-pointer border border-white/5 transition-all duration-300 relative group aspect-square";
            item.innerHTML = `
                <img src="/output/ranked/${encodeURIComponent(img.filename)}" loading="lazy" class="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500">
                <div class="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-transparent opacity-0 group-hover:opacity-100 transition-opacity flex flex-col justify-end p-3">
                    <div class="text-[10px] text-gray-300 truncate">${img.filename}</div>
                </div>
                <div class="absolute top-2 right-2 bg-black/60 backdrop-blur border border-white/10 text-white text-[10px] px-2 py-1 rounded-md font-bold shadow">
                    ${this.formatScoreValue(img.score)}
                </div>
                <button type="button" class="common-select absolute top-2 left-2 w-7 h-7 rounded-md bg-black/70 border border-white/10 text-white text-xs font-bold hover:bg-cyan-600">+</button>
            `;
            const selectButton = item.querySelector(".common-select");
            selectButton.dataset.filename = img.filename;
            selectButton.onclick = (e) => {
                e.stopPropagation();
                this.toggleCommonSelection(img.filename, selectButton);
            };
            item.onclick = () => this.openModal(index);
            this.els.galleryGrid.appendChild(item);
        });
    }

    async openModal(index) {
        this.currentImageIndex = index;
        const img = this.allImages[index];
        if (!img) {
            return;
        }

        this.els.modalImage.src = `/output/ranked/${encodeURIComponent(img.filename)}`;
        this.els.modalFilename.textContent = img.filename;

        this.els.modalMetadata.innerHTML = `
            <div class="bg-white/5 px-3 py-1.5 rounded-lg border border-white/5">
                <span class="text-gray-400 block uppercase text-[8px] tracking-widest mb-0.5">Score</span>
                <span class="text-white font-bold">${this.formatScoreValue(img.score)}</span>
            </div>
            <div class="bg-white/5 px-3 py-1.5 rounded-lg border border-white/5">
                <span class="text-gray-400 block uppercase text-[8px] tracking-widest mb-0.5">Comparisons</span>
                <span class="text-white font-bold">${img.comparison_count ?? 0}</span>
            </div>
        `;

        // Tags
        if (img.prompt_tags) {
            this.els.tagsContainer.textContent = img.prompt_tags;
            this.els.modalTags.classList.remove("hidden");
        } else {
            this.els.modalTags.classList.add("hidden");
        }

        this.els.modal.classList.remove("hidden");
        this.els.modal.classList.add("flex");
        document.body.style.overflow = "hidden";

        this.updateSelectionUI();
        this.loadHistory(img.filename);
    }

    closeModal() {
        this.els.modal.classList.add("hidden");
        this.els.modal.classList.remove("flex");
        document.body.style.overflow = "";
    }

    async loadHistory(filename) {
        this.els.modalHistory.classList.add("hidden");
        this.els.historyWins.innerHTML = "";
        this.els.historyLosses.innerHTML = "";

        try {
            const history = await this._getImageHistory(filename, this.els.scoreType?.value || "public");
            if (!history || (!history.wins?.length && !history.losses?.length)) {
                return;
            }

            const renderItem = item => `
                <div class="history-item flex items-center gap-3 p-2 bg-white/5 rounded-lg border border-white/5 cursor-pointer hover:bg-white/10 hover:border-white/20 transition-all duration-200" data-opponent="${encodeURIComponent(item.opponent)}">
                    <img src="/images/${encodeURIComponent(item.opponent)}" class="w-10 h-10 rounded object-cover border border-white/10" onerror="this.src='/output/ranked/${encodeURIComponent(item.opponent)}'">
                    <div class="flex-1 min-w-0">
                        <div class="text-[10px] text-gray-300 truncate">${item.opponent || "Unknown"}</div>
                        <div class="text-[9px] text-purple-400 font-bold">${this.formatScoreValue(item.opponent_score)}</div>
                    </div>
                </div>
            `;

            if (history.wins?.length) {
                this.els.historyWins.innerHTML = history.wins.map(renderItem)
                    .join("");
            } else {
                this.els.historyWins.innerHTML = "<div class=\"text-center py-4 text-gray-500 text-[10px]\">No wins yet</div>";
            }

            if (history.losses?.length) {
                this.els.historyLosses.innerHTML = history.losses.map(renderItem)
                    .join("");
            } else {
                this.els.historyLosses.innerHTML = "<div class=\"text-center py-4 text-gray-500 text-[10px]\">No losses yet</div>";
            }

            // Add click handlers to history items
            this.els.modalHistory.querySelectorAll(".history-item")
                .forEach((item) => {
                    item.addEventListener("click", () => {
                        const opponent = decodeURIComponent(item.dataset.opponent);
                        this.navigateToImage(opponent);
                    });
                });

            this.els.modalHistory.classList.remove("hidden");
        } catch (e) {
            galleryLogger.error("History load failed", e);
        }
    }

    showNextImage() {
        if (this.currentImageIndex < this.allImages.length - 1) {
            this.openModal(this.currentImageIndex + 1);
        } else if (this.hasMore) {
            this.loadMore()
                .then(() => {
                    if (this.currentImageIndex < this.allImages.length - 1) {
                        this.openModal(this.currentImageIndex + 1);
                    }
                });
        }
    }

    showPrevImage() {
        if (this.currentImageIndex > 0) {
            this.openModal(this.currentImageIndex - 1);
        }
    }

    toggleSelection() {
        if (this.currentImageIndex < 0 || !this.allImages[this.currentImageIndex]) {
            return;
        }

        const filename = this.allImages[this.currentImageIndex].filename;
        const idx = this.selectedImages.indexOf(filename);

        if (idx > -1) {
            this.selectedImages.splice(idx, 1);
        } else {
            if (this.selectedImages.length >= 2) {
                this.selectedImages.shift();
            }
            this.selectedImages.push(filename);
        }

        this.updateSelectionUI();
    }

    updateSelectionUI() {
        const count = this.selectedImages.length;

        router.setSelectedCount(count);

        // Update button text in modal
        if (this.els.modalSelectBtn) {
            const currentFilename = this.currentImageIndex >= 0 && this.allImages[this.currentImageIndex]
                ? this.allImages[this.currentImageIndex].filename
                : null;
            const isSelected = currentFilename && this.selectedImages.includes(currentFilename);
            this.els.modalSelectBtn.textContent = isSelected ? `Deselect (${count}/2)` : `Select (${count}/2)`;
            if (isSelected) {
                this.els.modalSelectBtn.classList.add("ring-2", "ring-pink-400");
            } else {
                this.els.modalSelectBtn.classList.remove("ring-2", "ring-pink-400");
            }
        }
    }

    compareSelected() {
        const [left, right] = this.selectedImages;
        window.location.hash = `#compare?left=${encodeURIComponent(left)}&right=${encodeURIComponent(right)}`;
    }

    navigateToImage(opponentFilename) {
        // Find the image in the current gallery and open its detail
        const index = this.allImages.findIndex(img => img.filename === opponentFilename);
        if (index !== -1) {
            this.openModal(index);
        } else {
            // If not in current view, just show a message
            galleryLogger.info("Image not in current view. Try searching for it.");
        }
    }
}

window.Sections = window.Sections || {};
window.Sections.gallery = GalleryView;
