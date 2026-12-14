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
        this.searchGroups = null;
        this._debouncedSearch = Utils.debounce(() => this.search(), 300);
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
            modalParameters: document.getElementById("modal-parameters"),
            modalParametersContent: document.getElementById("modal-parameters-content"),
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

        const debouncedSearch = this._debouncedSearch;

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
        this.els.galleryCommonBtn?.addEventListener("click", () => this.showCommonProperties());
        this.els.commonClose?.addEventListener("click", () => this.closeCommonProperties());
        this.els.commonPanel?.addEventListener("click", (e) => {
            if (e.target === this.els.commonPanel) this.closeCommonProperties();
        });

        if (this.els.modalClose) {
            this.els.modalClose.onclick = () => this.closeModal();
        }
        if (this.els.modalFilename) {
            this.els.modalFilename.onclick = () => {
                const filename = this.els.modalFilename.textContent.trim();
                if (filename) {
                    this.addParameterToSearch("filename", filename, 1, 1.5);
                }
            };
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
        this.searchGroups = new GallerySearchGroups(this.els.searchGroups, this.els.addSearchGroup, {
            onInput: (isRange) => {
                this.saveFilters();
                if (!isRange) {
                    this._debouncedSearch();
                }
            },
            onChange: () => {
                this.saveFilters();
                this._debouncedSearch();
            },
            onStructural: () => {
                this.saveFilters();
                this.search();
            },
            onSaveOnly: () => this.saveFilters(),
        });
        this.loadFilters();
        this.attachEventListeners();
        this.setupInfiniteScroll();
        await this.search();
    }

    destroy() {
        this.searchGroups?.destroy();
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
                this.searchGroups.setGroups(savedGroups);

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
            groups: this.searchGroups.readGroupsForStorage(),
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

    clearSelections() {
        this.commonSelection = [];
        this.selectedImages = [];
        this.closeCommonProperties();
        this.updateCommonButton();
        document.querySelectorAll(".common-select").forEach((button) => {
            button.textContent = "+";
            button.classList.remove("bg-cyan-600");
        });
        if (this.els.modal && !this.els.modal.classList.contains("hidden")) {
            this.closeModal();
        }
        this.updateSelectionUI();
    }

    async search() {
        this.clearSelections();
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
                groups: this.searchGroups.readGroupsForQuery(),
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

    _parameterChip(item) {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = `min-h-[36px] bg-white/5 border rounded px-2 py-1 text-left ${item.partial ? "border-gray-500/60 text-gray-300" : "border-emerald-500/60 text-gray-100"}`;
        chip.textContent = `${item.type}: ${item.name} [${Number(item.min_weight).toFixed(1)}-${Number(item.max_weight).toFixed(1)}]`;
        chip.title = item.partial ? "Partial prompt overlap — click to add to search" : "Click to add to search";
        chip.onclick = () => this.addParameterToSearch(item.type, item.name, item.min_weight, item.max_weight);
        return chip;
    }

    _metadataChip(label) {
        const chip = document.createElement("span");
        chip.className = "bg-white/5 border border-white/10 rounded px-2 py-1 text-gray-200";
        chip.textContent = label;
        return chip;
    }

    _appendChipSection(content, title, chips) {
        const box = document.createElement("div");
        const heading = document.createElement("div");
        heading.className = "text-[10px] uppercase tracking-widest text-purple-400 font-bold mb-2";
        heading.textContent = title;
        box.appendChild(heading);
        const body = document.createElement("div");
        body.className = "flex flex-wrap gap-2";
        for (const chip of chips) {
            body.appendChild(chip);
        }
        if (!chips.length) {
            const empty = document.createElement("div");
            empty.className = "text-gray-500 italic";
            empty.textContent = "none";
            body.appendChild(empty);
        }
        box.appendChild(body);
        content.appendChild(box);
    }

    renderCommonProperties(result) {
        const content = this.els.commonContent;
        if (!content) return;
        content.replaceChildren();
        this._appendChipSection(
            content,
            `Shared parameters (${result.files} images)`,
            (result.parameters || []).map((item) => this._parameterChip(item))
        );
        this._appendChipSection(
            content,
            "Shared metadata",
            Object.entries(result.metadata || {}).map(([key, value]) => this._metadataChip(`${key}: ${value}`))
        );
    }

    async _getImageInfo(filename) {
        return api._get(`/gallery/image/${encodeURIComponent(filename)}`);
    }

    async loadImageParameters(filename) {
        const content = this.els.modalParametersContent;
        const wrap = this.els.modalParameters;
        if (!content || !wrap) return;
        wrap.classList.add("hidden");
        content.replaceChildren();
        try {
            const result = await this._getImageInfo(filename);
            if (this.els.modalFilename?.textContent !== filename) {
                return;
            }
            content.replaceChildren();
            this._appendChipSection(
                content,
                "Parameters",
                (result.parameters || []).map((item) => this._parameterChip(item))
            );
            this._appendChipSection(
                content,
                "Metadata",
                Object.entries(result.metadata || {}).map(([key, value]) => this._metadataChip(`${key}: ${value}`))
            );
            wrap.classList.remove("hidden");
        } catch (e) {
            wrap.classList.add("hidden");
            galleryLogger.error("Image parameters failed", e);
        }
    }

    addParameterToSearch(kind, name, minWeight, maxWeight) {
        this.closeModal();
        this.closeCommonProperties();
        const group = this.searchGroups.addGroup({
            connector: "and",
            terms: [{
                kind,
                term: name,
                min_weight: Number(minWeight),
                max_weight: Number(maxWeight),
                limit_weight: false,
                connector: "and",
                negate: false,
                enabled: true,
            }],
        });
        this.saveFilters();
        this.search();
        group?.scrollIntoView({ behavior: "smooth", block: "center" });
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
            if (this.commonSelection.includes(img.filename)) {
                selectButton.textContent = "✓";
                selectButton.classList.add("bg-cyan-600");
            }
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
        this.loadImageParameters(img.filename);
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
