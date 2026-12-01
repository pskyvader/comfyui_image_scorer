globalThis.GraphModel = class {
    constructor(payload, config) {
        this.config = config;
        this.ids = payload.nodes.map((node) => node.id);
        this.nodeCount = this.ids.length;
        const n = this.nodeCount;

        this.score = new Float32Array(n);
        this.radius = new Float32Array(n);
        this.degree = new Int32Array(n);
        this.isTop = new Uint8Array(n);
        this.isBottom = new Uint8Array(n);
        this.filtered = new Uint8Array(n).fill(1);
        this.drawn = new Uint8Array(n);
        this.frozen = new Uint8Array(n);
        this.x = new Float32Array(n);
        this.y = new Float32Array(n);
        this.vx = new Float32Array(n);
        this.vy = new Float32Array(n);
        this.fx = new Float32Array(n);
        this.fy = new Float32Array(n);
        this.mainChainId = new Int32Array(n).fill(-1);

        const index = new Map(this.ids.map((id, i) => [id, i]));
        const nodes = payload.nodes;
        for (let i = 0; i < n; i++) {
            this.score[i] = Number(nodes[i].score) || 0.5;
            this.isTop[i] = nodes[i].is_top ? 1 : 0;
            this.isBottom[i] = nodes[i].is_bottom ? 1 : 0;
        }

        const mainEdges = new Set();
        const mainChainsByNode = new Map();
        const memberChainsByNode = new Map();
        const addChain = (map, node, chainIndex) => {
            let chains = map.get(node);
            if (!chains) {
                chains = new Set();
                map.set(node, chains);
            }
            chains.add(chainIndex);
        };
        this.chains = [];
        (payload.chains || []).forEach((chain, chainIndex) => {
            const members = [];
            for (const entry of chain.nodes || []) {
                const i = index.get(entry[0]);
                if (i !== undefined) {
                    const isMain = entry[1] ? 1 : 0;
                    members.push([i, isMain]);
                    addChain(memberChainsByNode, i, chainIndex);
                    if (isMain) {
                        this.mainChainId[i] = chainIndex;
                        addChain(mainChainsByNode, i, chainIndex);
                    }
                }
            }
            this.chains.push(members);
            for (let j = 0; j < members.length - 1; j++) {
                const [a, aMain] = members[j];
                const [b, bMain] = members[j + 1];
                if (aMain && bMain) {
                    mainEdges.add(`${a}|${b}`);
                    mainEdges.add(`${b}|${a}`);
                }
            }
        });

        const pairs = new Map();
        for (const edge of payload.edges || []) {
            const s = index.get(edge.source);
            const t = index.get(edge.target);
            if (s === undefined || t === undefined || s === t) {
                continue;
            }
            pairs.set(`${s}|${t}`, [s, t]);
        }
        for (const key of mainEdges) {
            if (!pairs.has(key)) {
                const [s, t] = key.split("|").map(Number);
                pairs.set(key, [s, t]);
            }
        }

        const emptyChains = new Set();
        const links = Array.from(pairs.values()).map(([s, t]) => {
            let type = 2;
            if (mainEdges.has(`${s}|${t}`)) {
                type = 0;
            } else {
                const mainS = mainChainsByNode.get(s) || emptyChains;
                const mainT = mainChainsByNode.get(t) || emptyChains;
                for (const chainIndex of mainS) {
                    if (mainT.has(chainIndex)) {
                        type = 0;
                        break;
                    }
                }
                if (type === 2) {
                    const memberS = memberChainsByNode.get(s) || emptyChains;
                    const memberT = memberChainsByNode.get(t) || emptyChains;
                    for (const chainIndex of mainS) {
                        if (memberT.has(chainIndex)) {
                            type = 1;
                            break;
                        }
                    }
                    if (type === 2) {
                        for (const chainIndex of mainT) {
                            if (memberS.has(chainIndex)) {
                                type = 1;
                                break;
                            }
                        }
                    }
                }
            }
            return { source: s, target: t, type };
        });

        const l = links.length;
        this.linkCount = l;
        this.linkSource = new Int32Array(l);
        this.linkTarget = new Int32Array(l);
        this.linkType = new Uint8Array(l);
        this.restLength = new Float32Array(l);
        this.linkDrawn = new Uint8Array(l);
        this.linkAlpha = new Float32Array(l);
        this.typeCounts = [0, 0, 0];
        for (let i = 0; i < l; i++) {
            const link = links[i];
            this.linkSource[i] = link.source;
            this.linkTarget[i] = link.target;
            this.linkType[i] = link.type;
            this.degree[link.source]++;
            this.degree[link.target]++;
            this.typeCounts[link.type]++;
        }
        this.maxDegree = this.degree.reduce((max, value) => Math.max(max, value), 0) || 1;

        for (let i = 0; i < n; i++) {
            this.radius[i] = config.nodeBaseSize
                + config.nodeBaseSize * this.degree[i] * config.nodeLinkScale;
        }
        this.resetPositions();
    }

    updateMapSize() {
        const size = Math.sqrt(Math.max(1, this.nodeCount) * this.config.areaPerNode);
        this.halfMap = size / 2;
    }

    resetPositions() {
        this.updateMapSize();
        const size = Math.sqrt(Math.max(1, this.nodeCount) * this.config.areaPerNode);
        for (let i = 0; i < this.nodeCount; i++) {
            this.x[i] = (Math.random() - 0.5) * size;
            this.y[i] = (Math.random() - 0.5) * size;
            this.vx[i] = 0;
            this.vy[i] = 0;
            this.fx[i] = 0;
            this.fy[i] = 0;
        }
    }

    applyFilters({ minScore, maxScore, scoreMode, nodeType, minLinks, maxLinks, maxNodes }) {
        this.filtered.fill(0);
        const picked = [];
        for (let i = 0; i < this.nodeCount; i++) {
            const inRange = this.score[i] >= minScore && this.score[i] <= maxScore;
            if (scoreMode === "in" ? !inRange : inRange) {
                continue;
            }
            if (nodeType === "top" && !this.isTop[i]) continue;
            if (nodeType === "bottom" && !this.isBottom[i]) continue;
            if (nodeType === "extremes" && !this.isTop[i] && !this.isBottom[i]) continue;
            if (nodeType === "middle" && (this.isTop[i] || this.isBottom[i])) continue;
            if (this.degree[i] < minLinks || this.degree[i] > maxLinks) continue;
            picked.push(i);
        }
        if (maxNodes > 0 && picked.length > maxNodes) {
            const pool = picked.slice();
            picked.length = 0;
            for (let i = 0; i < maxNodes; i++) {
                const at = Math.floor(Math.random() * (pool.length - i));
                picked.push(pool[at]);
                pool[at] = pool[pool.length - i - 1];
            }
        }
        for (const i of picked) {
            this.filtered[i] = 1;
        }
        return picked.length;
    }

    refreshRestLengths(config) {
        for (let i = 0; i < this.linkCount; i++) {
            const s = this.linkSource[i];
            const t = this.linkTarget[i];
            this.restLength[i] = config.linkBaseLength
                + config.linkBaseLength * Math.abs(this.score[s] - this.score[t]) * config.linkScoreMultiplier
                + this.radius[s] + this.radius[t];
        }
    }
};
