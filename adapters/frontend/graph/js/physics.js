globalThis.GraphPhysics = class {
    constructor(model, config) {
        this.model = model;
        this.config = config;
        this.stats = { link: 0, collision: 0, node: 0, integrate: 0, total: 0 };
        this._heads = new Int32Array(0);
        this._next = new Int32Array(model.nodeCount);
        this._cellSize = 32;
        this._cols = 1;
        this._rows = 1;
        this._ensureGrid();
    }

    _ensureGrid() {
        const model = this.model;
        let cellSize = Math.max(16, this.config.repulsionRadius, this.config.nodeBaseSize * 4);
        let cols = Math.ceil((model.halfMap * 2) / cellSize) + 1;
        while (cols * cols > 2000000) {
            cellSize *= 2;
            cols = Math.ceil((model.halfMap * 2) / cellSize) + 1;
        }
        this._cellSize = cellSize;
        this._cols = cols;
        this._rows = cols;
        const needed = cols * cols;
        if (this._heads.length !== needed) {
            this._heads = new Int32Array(needed);
        }
    }

    tick() {
        const start = performance.now();
        const model = this.model;
        const cfg = this.config;
        const n = model.nodeCount;
        const { x, y, vx, vy, fx, fy, frozen, drawn } = model;
        const active = cfg.freezeEnabled ? drawn : model.filtered;

        for (let i = 0; i < n; i++) {
            if (!frozen[i]) {
                fx[i] = 0;
                fy[i] = 0;
            }
        }

        const linkStart = performance.now();
        for (let l = 0; l < model.linkCount; l++) {
            const type = model.linkType[l];
            if (!cfg.show[globalThis.GRAPH_LINK_TYPES[type]]) {
                continue;
            }
            const s = model.linkSource[l];
            const t = model.linkTarget[l];
            if ((frozen[s] && frozen[t]) || !active[s] && !active[t]) {
                continue;
            }
            const dx = x[t] - x[s];
            const dy = y[t] - y[s];
            const dist2 = dx * dx + dy * dy;
            const dist = Math.sqrt(dist2) || 0.001;
            const nx = dx / dist;
            const ny = dy / dist;
            const rest = model.restLength[l];
            const rigidity = cfg.rigidity[globalThis.GRAPH_LINK_TYPES[type]];
            const delta = dist - rest;
            const errorMagnitude = cfg.linkErrorExponent === 1
                ? Math.abs(delta)
                : Math.pow(Math.abs(delta), cfg.linkErrorExponent);
            const spring = Math.sign(delta) * errorMagnitude * rigidity;
            const mag = spring * 0.5;
            if (!frozen[s]) {
                fx[s] += nx * mag;
                fy[s] += ny * mag;
            }
            if (!frozen[t]) {
                fx[t] -= nx * mag;
                fy[t] -= ny * mag;
            }
        }
        this.stats.link = performance.now() - linkStart;

        const collisionStart = performance.now();
        this._collisions(active);
        this.stats.collision = performance.now() - collisionStart;

        const nodeStart = performance.now();
        const half = model.halfMap;
        for (let i = 0; i < n; i++) {
            if (frozen[i] || !active[i]) {
                continue;
            }
            const targetY = (model.score[i] * 2 - 1) * (half - model.radius[i]);
            const deltaY = targetY - y[i];
            fy[i] += deltaY * cfg.buoyancy;
        }
        this.stats.node = performance.now() - nodeStart;

        const integrateStart = performance.now();
        const decay = cfg.dampingEnabled ? 1 - cfg.velocityDecay : 1;
        const maxV = cfg.clampEnabled ? cfg.maxVelocity : Infinity;
        for (let i = 0; i < n; i++) {
            if (frozen[i] || !active[i]) {
                continue;
            }
            let nvx = (vx[i] + fx[i]) * decay;
            let nvy = (vy[i] + fy[i]) * decay;
            if (nvx > maxV) nvx = maxV;
            else if (nvx < -maxV) nvx = -maxV;
            if (nvy > maxV) nvy = maxV;
            else if (nvy < -maxV) nvy = -maxV;
            vx[i] = nvx;
            vy[i] = nvy;
            x[i] += nvx;
            y[i] += nvy;
            fx[i] = 0;
            fy[i] = 0;
        }
        this.stats.integrate = performance.now() - integrateStart;
        this.stats.total = performance.now() - start;
    }

    _collisions(active) {
        const model = this.model;
        const cfg = this.config;
        const { x, y, fx, fy, frozen, radius } = model;
        const heads = this._heads;
        const next = this._next;
        const cols = this._cols;
        const cell = this._cellSize;
        const half = model.halfMap;
        const origin = -half;
        const repRadius = cfg.repulsionRadius;
        const repRadius2 = repRadius * repRadius;
        const repStrength = cfg.repulsionStrength;
        heads.fill(-1);

        for (let i = 0; i < model.nodeCount; i++) {
            if (frozen[i] || !active[i]) continue;
            const cx = Math.min(cols - 1, Math.max(0, Math.floor((x[i] - origin) / cell)));
            const cy = Math.min(cols - 1, Math.max(0, Math.floor((y[i] - origin) / cell)));
            const key = cy * cols + cx;
            next[i] = heads[key];
            heads[key] = i;
        }

        for (let i = 0; i < model.nodeCount; i++) {
            if (frozen[i] || !active[i]) continue;
            const cx = Math.min(cols - 1, Math.max(0, Math.floor((x[i] - origin) / cell)));
            const cy = Math.min(cols - 1, Math.max(0, Math.floor((y[i] - origin) / cell)));
            for (let ox = -1; ox <= 1; ox++) {
                const nx = cx + ox;
                if (nx < 0 || nx >= cols) continue;
                for (let oy = -1; oy <= 1; oy++) {
                    const ny = cy + oy;
                    if (ny < 0 || ny >= cols) continue;
                    let j = heads[ny * cols + nx];
                    while (j !== -1) {
                        if (j > i) {
                            const dx = x[i] - x[j];
                            const dy = y[i] - y[j];
                            const dist2 = dx * dx + dy * dy;
                            const minDist = radius[i] + radius[j] + 1;
                            if (dist2 > 0.0001 && dist2 < Math.max(repRadius2, minDist * minDist)) {
                                const dist = Math.sqrt(dist2);
                                let pairX = 0;
                                let pairY = 0;
                                if (dist2 < repRadius2) {
                                    const rep = repStrength * (repRadius - dist) / repRadius;
                                    pairX += (dx / dist) * rep;
                                    pairY += (dy / dist) * rep;
                                }
                                if (cfg.collisionsEnabled && dist < minDist) {
                                    const push = ((minDist - dist) / dist) * cfg.collisionStrength;
                                    pairX += dx * push;
                                    pairY += dy * push;
                                }
                                fx[i] += pairX;
                                fy[i] += pairY;
                                if (!frozen[j] && active[j]) {
                                    fx[j] -= pairX;
                                    fy[j] -= pairY;
                                }
                            }
                        }
                        j = next[j];
                    }
                }
            }
            const border = half - radius[i];
            if (x[i] > border) fx[i] -= (x[i] - border) * 0.2;
            else if (x[i] < -border) fx[i] += (-border - x[i]) * 0.2;
            if (y[i] > border) fy[i] -= (y[i] - border) * 0.2;
            else if (y[i] < -border) fy[i] += (-border - y[i]) * 0.2;
        }
    }
};
