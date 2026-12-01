globalThis.GraphRenderer = class {
    constructor(container, model, config) {
        this.container = container;
        this.model = model;
        this.config = config;
        this.logger = FrontendLogger.create("external_modules.graph.renderer");
        this._ready = false;
        this._loopActive = false;
        this._highlightChain = -1;
        this._highlightNode = -1;
        this._chainMember = new Uint8Array(model.nodeCount);
        this._chainMainMember = new Uint8Array(model.nodeCount);
        this._orangeNodeFlag = new Uint8Array(model.nodeCount);
        this._nodeDrawMap = new Int32Array(model.nodeCount);
        this._linkDrawMap = [
            new Int32Array(model.linkCount),
            new Int32Array(model.linkCount),
            new Int32Array(model.linkCount),
        ];
        this._drawMs = 0;
        this._stats = { drawnNodes: 0, drawnLinks: 0 };

        this.renderer = new THREE.WebGLRenderer({ antialias: false, alpha: false });
        this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
        container.appendChild(this.renderer.domElement);

        this.scene = new THREE.Scene();
        this.scene.background = new THREE.Color("#151521");
        this.camera = new THREE.OrthographicCamera(-1, 1, 1, -1, -1000, 1000);
        this.camera.position.z = 500;
        this.controls = new THREE.OrbitControls(this.camera, this.renderer.domElement);
        this.controls.enableRotate = false;
        this.controls.enableDamping = false;
        this.camera.up.set(0, 1, 0);
        this.camera.rotation.set(0, 0, 0);
        this.controls.screenSpacePanning = true;
        this.controls.mouseButtons = { LEFT: THREE.MOUSE.PAN, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.PAN };
        this.controls.touches = { ONE: THREE.TOUCH.PAN, TWO: THREE.TOUCH.DOLLY_PAN };
        this.controls.addEventListener("change", () => this._onControlsChange?.());

        this.raycaster = new THREE.Raycaster();
        this.pointer = new THREE.Vector2();
        this._buildPoints();
        this._buildHighlightNodes();
        this._buildDirectHighlightNodes();
        this._buildChainMemberNodes();
        this._buildLinks();
        this._buildHighlightLinks();
        this._buildDirectHighlightLinks();
        this._buildChainMemberLinks();
        this._buildBorder();
        this.resize();
        this._ready = true;
    }

    get canvas() {
        return this.renderer.domElement;
    }

    _buildPoints() {
        const n = this.model.nodeCount;
        this._pointsPos = new Float32Array(n * 3);
        this._pointsColor = new Float32Array(n * 3);
        this._pointsSize = new Float32Array(n);
        this._pointsAlpha = new Float32Array(n);
        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute("position", new THREE.BufferAttribute(this._pointsPos, 3).setUsage(THREE.DynamicDrawUsage));
        geometry.setAttribute("color", new THREE.BufferAttribute(this._pointsColor, 3).setUsage(THREE.DynamicDrawUsage));
        geometry.setAttribute("size", new THREE.BufferAttribute(this._pointsSize, 1).setUsage(THREE.DynamicDrawUsage));
        geometry.setAttribute("alpha", new THREE.BufferAttribute(this._pointsAlpha, 1).setUsage(THREE.DynamicDrawUsage));
        const material = new THREE.ShaderMaterial({
            uniforms: { uScale: { value: 1 } },
            vertexShader: `
                attribute float size; attribute float alpha; attribute vec3 color;
                varying vec3 vColor; varying float vAlpha; uniform float uScale;
                void main() {
                    vColor = color; vAlpha = alpha;
                    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
                    gl_PointSize = max(1.0, size * uScale);
                }`,
            fragmentShader: `
                varying vec3 vColor; varying float vAlpha;
                void main() {
                    vec2 d = gl_PointCoord - vec2(0.5);
                    float r = length(d);
                    if (r > 0.5) discard;
                    gl_FragColor = vec4(vColor, vAlpha * smoothstep(0.5, 0.35, r));
                }`,
            transparent: true,
            depthTest: false,
            depthWrite: false,
        });
        this.points = new THREE.Points(geometry, material);
        this.points.frustumCulled = false;
        this.points.renderOrder = 30;
        this.scene.add(this.points);
        this.raycaster.params.Points.threshold = 12;
    }

    _buildHighlightNodes() {
        const n = this.model.nodeCount;
        this._hlNodePos = new Float32Array(n * 3);
        this._hlNodeSize = new Float32Array(n);
        this._hlNodeAlpha = new Float32Array(n);
        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute("position", new THREE.BufferAttribute(this._hlNodePos, 3).setUsage(THREE.DynamicDrawUsage));
        geometry.setAttribute("size", new THREE.BufferAttribute(this._hlNodeSize, 1).setUsage(THREE.DynamicDrawUsage));
        geometry.setAttribute("alpha", new THREE.BufferAttribute(this._hlNodeAlpha, 1).setUsage(THREE.DynamicDrawUsage));
        const material = new THREE.ShaderMaterial({
            uniforms: { uScale: { value: 1 }, uColor: { value: new THREE.Color(0xfb923c) } },
            vertexShader: `
                attribute float size; attribute float alpha;
                varying float vAlpha; uniform float uScale;
                void main() {
                    vAlpha = alpha;
                    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
                    gl_PointSize = max(3.0, size * uScale);
                }`,
            fragmentShader: `
                uniform vec3 uColor; varying float vAlpha;
                void main() {
                    vec2 d = gl_PointCoord - vec2(0.5);
                    if (length(d) > 0.5) discard;
                    gl_FragColor = vec4(uColor, vAlpha);
                }`,
            transparent: true,
            depthTest: false,
            depthWrite: false,
        });
        this.highlightNodes = new THREE.Points(geometry, material);
        this.highlightNodes.frustumCulled = false;
        this.highlightNodes.renderOrder = 29;
        this.highlightNodes.visible = false;
        this.scene.add(this.highlightNodes);
    }

    _buildHighlightLinks() {
        this._hlLinkPos = new Float32Array(this.model.linkCount * 18);
        this._hlLinkAlpha = new Float32Array(this.model.linkCount * 6);
        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute("position", new THREE.BufferAttribute(this._hlLinkPos, 3).setUsage(THREE.DynamicDrawUsage));
        geometry.setAttribute("alpha", new THREE.BufferAttribute(this._hlLinkAlpha, 1).setUsage(THREE.DynamicDrawUsage));
        const material = new THREE.ShaderMaterial({
            uniforms: { uColor: { value: new THREE.Color(0xfb923c) } },
            vertexShader: `
                attribute float alpha; varying float vAlpha;
                void main() { vAlpha = alpha; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
            fragmentShader: `
                uniform vec3 uColor; varying float vAlpha;
                void main() { gl_FragColor = vec4(uColor, vAlpha); }`,
            transparent: true,
            depthTest: false,
            depthWrite: false,
        });
        this.highlightLinks = new THREE.LineSegments(geometry, material);
        this.highlightLinks.frustumCulled = false;
        this.highlightLinks.renderOrder = 31;
        this.highlightLinks.visible = false;
        this.scene.add(this.highlightLinks);
    }

    _buildDirectHighlightNodes() {
        const n = this.model.nodeCount;
        this._directNodeFlag = new Uint8Array(n);
        this._directNodePos = new Float32Array(n * 3);
        this._directNodeSize = new Float32Array(n);
        this._directNodeAlpha = new Float32Array(n);
        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute("position", new THREE.BufferAttribute(this._directNodePos, 3).setUsage(THREE.DynamicDrawUsage));
        geometry.setAttribute("size", new THREE.BufferAttribute(this._directNodeSize, 1).setUsage(THREE.DynamicDrawUsage));
        geometry.setAttribute("alpha", new THREE.BufferAttribute(this._directNodeAlpha, 1).setUsage(THREE.DynamicDrawUsage));
        const material = new THREE.ShaderMaterial({
            uniforms: { uScale: { value: 1 }, uColor: { value: new THREE.Color(0x22d3ee) } },
            vertexShader: `
                attribute float size; attribute float alpha;
                varying float vAlpha; uniform float uScale;
                void main() {
                    vAlpha = alpha;
                    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
                    gl_PointSize = max(3.0, size * uScale);
                }`,
            fragmentShader: `
                uniform vec3 uColor; varying float vAlpha;
                void main() {
                    if (length(gl_PointCoord - vec2(0.5)) > 0.5) discard;
                    gl_FragColor = vec4(uColor, vAlpha);
                }`,
            transparent: true,
            depthTest: false,
            depthWrite: false,
        });
        this.directNodes = new THREE.Points(geometry, material);
        this.directNodes.frustumCulled = false;
        this.directNodes.renderOrder = 28;
        this.directNodes.visible = false;
        this.scene.add(this.directNodes);
    }

    _buildDirectHighlightLinks() {
        this._directLinkPos = new Float32Array(this.model.linkCount * 12);
        this._directLinkAlpha = new Float32Array(this.model.linkCount * 4);
        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute("position", new THREE.BufferAttribute(this._directLinkPos, 3).setUsage(THREE.DynamicDrawUsage));
        geometry.setAttribute("alpha", new THREE.BufferAttribute(this._directLinkAlpha, 1).setUsage(THREE.DynamicDrawUsage));
        const material = new THREE.ShaderMaterial({
            uniforms: { uColor: { value: new THREE.Color(0x22d3ee) } },
            vertexShader: `
                attribute float alpha; varying float vAlpha;
                void main() { vAlpha = alpha; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
            fragmentShader: `
                uniform vec3 uColor; varying float vAlpha;
                void main() { gl_FragColor = vec4(uColor, vAlpha); }`,
            transparent: true,
            depthTest: false,
            depthWrite: false,
        });
        this.directLinks = new THREE.LineSegments(geometry, material);
        this.directLinks.frustumCulled = false;
        this.directLinks.renderOrder = 25;
        this.directLinks.visible = false;
        this.scene.add(this.directLinks);
    }

    _buildChainMemberNodes() {
        const n = this.model.nodeCount;
        this._orangeNodePos = new Float32Array(n * 3);
        this._orangeNodeSize = new Float32Array(n);
        this._orangeNodeAlpha = new Float32Array(n);
        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute("position", new THREE.BufferAttribute(this._orangeNodePos, 3).setUsage(THREE.DynamicDrawUsage));
        geometry.setAttribute("size", new THREE.BufferAttribute(this._orangeNodeSize, 1).setUsage(THREE.DynamicDrawUsage));
        geometry.setAttribute("alpha", new THREE.BufferAttribute(this._orangeNodeAlpha, 1).setUsage(THREE.DynamicDrawUsage));
        const material = new THREE.ShaderMaterial({
            uniforms: { uScale: { value: 1 }, uColor: { value: new THREE.Color(0xfacc15) } },
            vertexShader: `
                attribute float size; attribute float alpha;
                varying float vAlpha; uniform float uScale;
                void main() {
                    vAlpha = alpha;
                    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
                    gl_PointSize = max(3.0, size * uScale);
                }`,
            fragmentShader: `
                uniform vec3 uColor; varying float vAlpha;
                void main() {
                    if (length(gl_PointCoord - vec2(0.5)) > 0.5) discard;
                    gl_FragColor = vec4(uColor, vAlpha);
                }`,
            transparent: true,
            depthTest: false,
            depthWrite: false,
        });
        this.chainMemberNodes = new THREE.Points(geometry, material);
        this.chainMemberNodes.frustumCulled = false;
        this.chainMemberNodes.renderOrder = 27;
        this.chainMemberNodes.visible = false;
        this.scene.add(this.chainMemberNodes);
    }

    _buildChainMemberLinks() {
        this._orangeLinkPos = new Float32Array(this.model.linkCount * 12);
        this._orangeLinkAlpha = new Float32Array(this.model.linkCount * 4);
        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute("position", new THREE.BufferAttribute(this._orangeLinkPos, 3).setUsage(THREE.DynamicDrawUsage));
        geometry.setAttribute("alpha", new THREE.BufferAttribute(this._orangeLinkAlpha, 1).setUsage(THREE.DynamicDrawUsage));
        const material = new THREE.ShaderMaterial({
            uniforms: { uColor: { value: new THREE.Color(0xfacc15) } },
            vertexShader: `
                attribute float alpha; varying float vAlpha;
                void main() { vAlpha = alpha; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
            fragmentShader: `
                uniform vec3 uColor; varying float vAlpha;
                void main() { gl_FragColor = vec4(uColor, vAlpha); }`,
            transparent: true,
            depthTest: false,
            depthWrite: false,
        });
        this.chainMemberLinks = new THREE.LineSegments(geometry, material);
        this.chainMemberLinks.frustumCulled = false;
        this.chainMemberLinks.renderOrder = 24;
        this.chainMemberLinks.visible = false;
        this.scene.add(this.chainMemberLinks);
    }

    _buildLinks() {
        this.linkGroups = [];
        const colors = [0xffffff, 0x22d3ee, 0x6b7280];
        for (let type = 0; type < 3; type++) {
            const pos = new Float32Array(this.model.linkCount * 6);
            const alpha = new Float32Array(this.model.linkCount * 2);
            const geometry = new THREE.BufferGeometry();
            geometry.setAttribute("position", new THREE.BufferAttribute(pos, 3).setUsage(THREE.DynamicDrawUsage));
            geometry.setAttribute("alpha", new THREE.BufferAttribute(alpha, 1).setUsage(THREE.DynamicDrawUsage));
            const material = new THREE.ShaderMaterial({
                uniforms: { uColor: { value: new THREE.Color(colors[type]) } },
                vertexShader: `
                    attribute float alpha; varying float vAlpha;
                    void main() { vAlpha = alpha; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
                fragmentShader: `
                    uniform vec3 uColor; varying float vAlpha;
                    void main() { gl_FragColor = vec4(uColor, vAlpha); }`,
                transparent: true,
                depthTest: false,
                depthWrite: false,
            });
            const lines = new THREE.LineSegments(geometry, material);
            lines.frustumCulled = false;
            lines.renderOrder = 20 - type;
            lines.userData.linkMap = this._linkDrawMap[type];
            this.scene.add(lines);
            this.linkGroups.push({ lines, pos, alpha });
        }
        this.raycaster.params.Line.threshold = 6;
    }

    _buildBorder() {
        const half = this.model.halfMap;
        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute(
            "position",
            new THREE.Float32BufferAttribute([
                -half, -half, 0,
                half, -half, 0,
                half, half, 0,
                -half, half, 0,
            ], 3)
        );
        const material = new THREE.LineBasicMaterial({
            color: 0x8b5cf6,
            transparent: true,
            opacity: 0.55,
            depthTest: false,
        });
        this.border = new THREE.LineLoop(geometry, material);
        this.border.frustumCulled = false;
        this.border.renderOrder = 0;
        this.scene.add(this.border);
    }

    updateBorder() {
        const half = this.model.halfMap;
        const attribute = this.border.geometry.attributes.position;
        attribute.array.set([
            -half, -half, 0,
            half, -half, 0,
            half, half, 0,
            -half, half, 0,
        ]);
        attribute.needsUpdate = true;
    }

    resize() {
        const w = Math.max(1, this.container.clientWidth);
        const h = Math.max(1, this.container.clientHeight);
        const halfW = w / 2;
        const halfH = h / 2;
        this.camera.left = -halfW;
        this.camera.right = halfW;
        this.camera.top = halfH;
        this.camera.bottom = -halfH;
        this.camera.updateProjectionMatrix();
        this.renderer.setSize(w, h, false);
    }

    _setCameraCenter(x, y) {
        this.controls.target.set(x, y, 0);
        this.camera.position.set(x, y, 500);
        this.camera.up.set(0, 1, 0);
        this.camera.rotation.set(0, 0, 0);
        this.controls.update();
    }

    resetView() {
        const half = this.model.halfMap + 100;
        this.camera.zoom = Math.min(
            this.container.clientWidth / (2 * half),
            this.container.clientHeight / (2 * half)
        );
        this.camera.zoom = Math.max(0.01, this.camera.zoom);
        this.camera.updateProjectionMatrix();
        this._setCameraCenter(0, 0);
    }

    focusNode(index) {
        this._setCameraCenter(this.model.x[index], this.model.y[index]);
    }

    focusPoint(x, y) {
        this._setCameraCenter(x, y);
    }

    setHighlightedChain(chainId) {
        this._highlightChain = chainId;
        this._chainMember.fill(0);
        this._chainMainMember.fill(0);
        const members = chainId >= 0 ? this.model.chains[chainId] : null;
        if (!members) return;
        for (const [nodeIndex, isMain] of members) {
            this._chainMember[nodeIndex] = 1;
            if (isMain || this.model.mainChainId[nodeIndex] === chainId) {
                this._chainMainMember[nodeIndex] = 1;
            }
        }
    }

    setHighlightedNode(nodeIndex) {
        this._highlightNode = nodeIndex;
    }

    _scoreColor(score) {
        const t = Math.min(1, Math.max(0, score));
        if (t < 0.5) {
            const k = t * 2;
            return [1, 0.3 + 0.7 * k, 0.3];
        }
        const k = (t - 0.5) * 2;
        return [1 - 0.5 * k, 1, 0.3 + 0.5 * k];
    }

    _updateBuffers() {
        const model = this.model;
        const cfg = this.config;
        const zoom = this.camera.zoom;
        const centerX = this.controls.target.x;
        const centerY = this.controls.target.y;
        const halfW = (this.camera.right - this.camera.left) / (2 * zoom);
        const halfH = (this.camera.top - this.camera.bottom) / (2 * zoom);
        const scale = zoom * this.renderer.getPixelRatio();
        const highlightedNode = this._highlightNode;
        let drawnNodes = 0;
        let hlNodes = 0;
        let directNodes = 0;
        let directLinks = 0;
        let orangeNodes = 0;
        let orangeLinks = 0;
        this._directNodeFlag.fill(0);
        this._orangeNodeFlag.fill(0);

        for (let i = 0; i < model.nodeCount; i++) {
            const dx = model.x[i] - centerX;
            const dy = model.y[i] - centerY;
            const screenSize = model.radius[i] * 2 * zoom;
            const inView = model.filtered[i]
                && Math.abs(dx) <= halfW
                && Math.abs(dy) <= halfH
                && (!cfg.hideSmallNodes || screenSize >= cfg.minNodeRadius);
            model.drawn[i] = inView ? 1 : 0;
            model.frozen[i] = cfg.freezeEnabled && !inView ? 1 : 0;
            if (!inView) continue;
            const p = drawnNodes * 3;
            this._pointsPos[p] = model.x[i];
            this._pointsPos[p + 1] = model.y[i];
            this._pointsPos[p + 2] = 0;
            const nodeColor = this._scoreColor(model.score[i]);
            this._pointsColor[p] = nodeColor[0];
            this._pointsColor[p + 1] = nodeColor[1];
            this._pointsColor[p + 2] = nodeColor[2];
            this._pointsSize[drawnNodes] = model.radius[i] * 2;
            const sizeFade = cfg.hideSmallNodes
                ? Math.min(1, (screenSize - cfg.minNodeRadius) / cfg.minNodeRadius)
                : 1;
            const edgeFade = Math.min(
                1,
                (halfW - Math.abs(dx)) / (halfW * 0.15),
                (halfH - Math.abs(dy)) / (halfH * 0.15)
            );
            this._pointsAlpha[drawnNodes] = Math.max(0.2, Math.min(1, sizeFade * edgeFade));
            this._nodeDrawMap[drawnNodes] = i;
            drawnNodes++;

            if (this._chainMainMember[i]) {
                const hp = hlNodes * 3;
                this._hlNodePos[hp] = model.x[i];
                this._hlNodePos[hp + 1] = model.y[i];
                this._hlNodePos[hp + 2] = 0;
                this._hlNodeSize[hlNodes] = model.radius[i] * 2 + 8 / zoom;
                this._hlNodeAlpha[hlNodes] = 0.9;
                hlNodes++;
            } else if (this._chainMember[i] && !this._orangeNodeFlag[i]) {
                const at = orangeNodes * 3;
                this._orangeNodePos[at] = model.x[i];
                this._orangeNodePos[at + 1] = model.y[i];
                this._orangeNodePos[at + 2] = 0;
                this._orangeNodeSize[orangeNodes] = model.radius[i] * 2 + 6 / zoom;
                this._orangeNodeAlpha[orangeNodes] = 0.85;
                this._orangeNodeFlag[i] = 1;
                orangeNodes++;
            }
        }
        const pointGeom = this.points.geometry;
        pointGeom.setDrawRange(0, drawnNodes);
        pointGeom.attributes.position.needsUpdate = true;
        pointGeom.attributes.color.needsUpdate = true;
        pointGeom.attributes.size.needsUpdate = true;
        pointGeom.attributes.alpha.needsUpdate = true;
        this.points.material.uniforms.uScale.value = scale;
        const hlPointGeom = this.highlightNodes.geometry;
        hlPointGeom.setDrawRange(0, hlNodes);
        hlPointGeom.attributes.position.needsUpdate = true;
        hlPointGeom.attributes.size.needsUpdate = true;
        hlPointGeom.attributes.alpha.needsUpdate = true;
        this.highlightNodes.material.uniforms.uScale.value = scale;
        this.highlightNodes.visible = hlNodes > 0;

        const counts = [0, 0, 0];
        let hlLinks = 0;
        for (let l = 0; l < model.linkCount; l++) {
            const s = model.linkSource[l];
            const t = model.linkTarget[l];
            if (!model.drawn[s] && !model.drawn[t]) continue;
            const dx = model.x[t] - model.x[s];
            const dy = model.y[t] - model.y[s];
            const length = Math.sqrt(dx * dx + dy * dy) || 0.001;
            const screenLength = length * zoom;
            const type = model.linkType[l];

            if (this._chainMainMember[s] && this._chainMainMember[t]) {
                const nx = -dy / length;
                const ny = dx / length;
                const offset = 1.5 / zoom;
                for (let k = -1; k <= 1; k++) {
                    const at = (hlLinks * 6 + (k + 1) * 2) * 3;
                    const ox = nx * offset * k;
                    const oy = ny * offset * k;
                    this._hlLinkPos[at] = model.x[s] + ox;
                    this._hlLinkPos[at + 1] = model.y[s] + oy;
                    this._hlLinkPos[at + 2] = 0;
                    this._hlLinkPos[at + 3] = model.x[t] + ox;
                    this._hlLinkPos[at + 4] = model.y[t] + oy;
                    this._hlLinkPos[at + 5] = 0;
                    this._hlLinkAlpha[hlLinks * 6 + (k + 1) * 2] = 1;
                    this._hlLinkAlpha[hlLinks * 6 + (k + 1) * 2 + 1] = 1;
                }
                hlLinks++;
            } else if (this._chainMember[s] && this._chainMember[t]) {
                const nx = -dy / length;
                const ny = dx / length;
                const offset = 1.5 / zoom;
                for (let copy = 0; copy < 2; copy++) {
                    const shift = copy === 0 ? -1 : 1;
                    const at = (orangeLinks * 4 + copy * 2) * 3;
                    this._orangeLinkPos[at] = model.x[s] + nx * offset * shift;
                    this._orangeLinkPos[at + 1] = model.y[s] + ny * offset * shift;
                    this._orangeLinkPos[at + 2] = 0;
                    this._orangeLinkPos[at + 3] = model.x[t] + nx * offset * shift;
                    this._orangeLinkPos[at + 4] = model.y[t] + ny * offset * shift;
                    this._orangeLinkPos[at + 5] = 0;
                    this._orangeLinkAlpha[orangeLinks * 4 + copy * 2] = 0.85;
                    this._orangeLinkAlpha[orangeLinks * 4 + copy * 2 + 1] = 0.85;
                }
                orangeLinks++;
            }

            if (
                highlightedNode >= 0
                && (s === highlightedNode || t === highlightedNode)
                && !(this._chainMember[s] && this._chainMember[t])
            ) {
                const nx = -dy / length;
                const ny = dx / length;
                const offset = 1.5 / zoom;
                for (let copy = 0; copy < 2; copy++) {
                    const shift = copy === 0 ? -1 : 1;
                    const at = (directLinks * 4 + copy * 2) * 3;
                    this._directLinkPos[at] = model.x[s] + nx * offset * shift;
                    this._directLinkPos[at + 1] = model.y[s] + ny * offset * shift;
                    this._directLinkPos[at + 2] = 0;
                    this._directLinkPos[at + 3] = model.x[t] + nx * offset * shift;
                    this._directLinkPos[at + 4] = model.y[t] + ny * offset * shift;
                    this._directLinkPos[at + 5] = 0;
                    this._directLinkAlpha[directLinks * 4 + copy * 2] = 1;
                    this._directLinkAlpha[directLinks * 4 + copy * 2 + 1] = 1;
                }
                const other = s === highlightedNode ? t : s;
                if (model.drawn[other] && !this._directNodeFlag[other]) {
                    const at = directNodes * 3;
                    this._directNodePos[at] = model.x[other];
                    this._directNodePos[at + 1] = model.y[other];
                    this._directNodePos[at + 2] = 0;
                    this._directNodeSize[directNodes] = model.radius[other] * 2 + 6 / zoom;
                    this._directNodeAlpha[directNodes] = 0.9;
                    this._directNodeFlag[other] = 1;
                    directNodes++;
                }
                directLinks++;
            }

            if (!cfg.show[globalThis.GRAPH_LINK_TYPES[type]]) continue;
            if (cfg.hideLongLinks && screenLength > cfg.maxLinkLength) continue;
            const group = this.linkGroups[type];
            const at = counts[type] * 6;
            group.pos[at] = model.x[s];
            group.pos[at + 1] = model.y[s];
            group.pos[at + 2] = 0;
            group.pos[at + 3] = model.x[t];
            group.pos[at + 4] = model.y[t];
            group.pos[at + 5] = 0;
            const fade = cfg.hideLongLinks ? 1 - screenLength / cfg.maxLinkLength : 1;
            const alpha = cfg.opacity[globalThis.GRAPH_LINK_TYPES[type]] * (0.35 + 0.65 * fade);
            group.alpha[counts[type] * 2] = alpha;
            group.alpha[counts[type] * 2 + 1] = alpha;
            group.lines.userData.linkMap[counts[type]] = l;
            counts[type]++;
        }
        for (let type = 0; type < 3; type++) {
            const group = this.linkGroups[type];
            group.lines.geometry.setDrawRange(0, counts[type] * 2);
            group.lines.geometry.attributes.position.needsUpdate = true;
            group.lines.geometry.attributes.alpha.needsUpdate = true;
            group.lines.visible = counts[type] > 0;
        }
        const hlLinkGeom = this.highlightLinks.geometry;
        hlLinkGeom.setDrawRange(0, hlLinks * 6);
        hlLinkGeom.attributes.position.needsUpdate = true;
        hlLinkGeom.attributes.alpha.needsUpdate = true;
        this.highlightLinks.visible = hlLinks > 0;
        const directPointGeom = this.directNodes.geometry;
        directPointGeom.setDrawRange(0, directNodes);
        directPointGeom.attributes.position.needsUpdate = true;
        directPointGeom.attributes.size.needsUpdate = true;
        directPointGeom.attributes.alpha.needsUpdate = true;
        this.directNodes.material.uniforms.uScale.value = scale;
        this.directNodes.visible = directNodes > 0;
        const directLinkGeom = this.directLinks.geometry;
        directLinkGeom.setDrawRange(0, directLinks * 4);
        directLinkGeom.attributes.position.needsUpdate = true;
        directLinkGeom.attributes.alpha.needsUpdate = true;
        this.directLinks.visible = directLinks > 0;
        const orangePointGeom = this.chainMemberNodes.geometry;
        orangePointGeom.setDrawRange(0, orangeNodes);
        orangePointGeom.attributes.position.needsUpdate = true;
        orangePointGeom.attributes.size.needsUpdate = true;
        orangePointGeom.attributes.alpha.needsUpdate = true;
        this.chainMemberNodes.material.uniforms.uScale.value = scale;
        this.chainMemberNodes.visible = orangeNodes > 0;
        const orangeLinkGeom = this.chainMemberLinks.geometry;
        orangeLinkGeom.setDrawRange(0, orangeLinks * 4);
        orangeLinkGeom.attributes.position.needsUpdate = true;
        orangeLinkGeom.attributes.alpha.needsUpdate = true;
        this.chainMemberLinks.visible = orangeLinks > 0;
        this._stats.drawnNodes = drawnNodes;
        this._stats.drawnLinks = counts[0] + counts[1] + counts[2];
    }

    render() {
        const start = performance.now();
        this.controls.update();
        this._updateBuffers();
        this.renderer.render(this.scene, this.camera);
        this._drawMs = performance.now() - start;
    }

    startLoop(tick) {
        if (this._loopActive) return;
        this._loopActive = true;
        const loop = () => {
            if (!this._loopActive) return;
            tick();
            this.render();
            this._frame = requestAnimationFrame(loop);
        };
        this._frame = requestAnimationFrame(loop);
    }

    stopLoop() {
        this._loopActive = false;
        if (this._frame) cancelAnimationFrame(this._frame);
        this._frame = null;
    }

    _pointerPixels(event) {
        const rect = this.renderer.domElement.getBoundingClientRect();
        return { x: event.clientX - rect.left, y: event.clientY - rect.top };
    }

    _worldToScreen(x, y) {
        const zoom = this.camera.zoom;
        const left = this.camera.position.x + this.camera.left / zoom;
        const top = this.camera.position.y + this.camera.top / zoom;
        return { x: (x - left) * zoom, y: (top - y) * zoom };
    }

    pickNode(event) {
        const pointer = this._pointerPixels(event);
        const zoom = this.camera.zoom;
        const model = this.model;
        let best = -1;
        let bestDistance = Infinity;
        for (let drawIndex = 0; drawIndex < this._stats.drawnNodes; drawIndex++) {
            const nodeIndex = this._nodeDrawMap[drawIndex];
            const screen = this._worldToScreen(model.x[nodeIndex], model.y[nodeIndex]);
            const dx = screen.x - pointer.x;
            const dy = screen.y - pointer.y;
            const distance = Math.sqrt(dx * dx + dy * dy);
            const radiusPixels = model.radius[nodeIndex] * zoom;
            const tolerance = event.pointerType === "touch" ? 22 : 14;
            if (distance <= Math.max(tolerance, radiusPixels + 6) && distance < bestDistance) {
                best = nodeIndex;
                bestDistance = distance;
            }
        }
        return best;
    }

    pickLink(event) {
        const pointer = this._pointerPixels(event);
        let best = -1;
        let bestDistance = event.pointerType === "touch" ? 18 : 12;
        for (const group of this.linkGroups) {
            if (!group.lines.visible) continue;
            const segments = group.lines.geometry.drawRange.count / 2;
            for (let drawIndex = 0; drawIndex < segments; drawIndex++) {
                const at = drawIndex * 6;
                const a = this._worldToScreen(group.pos[at], group.pos[at + 1]);
                const b = this._worldToScreen(group.pos[at + 3], group.pos[at + 4]);
                const vx = b.x - a.x;
                const vy = b.y - a.y;
                const lengthSquared = vx * vx + vy * vy;
                const t = lengthSquared > 0
                    ? Math.max(0, Math.min(1, ((pointer.x - a.x) * vx + (pointer.y - a.y) * vy) / lengthSquared))
                    : 0;
                const dx = pointer.x - (a.x + vx * t);
                const dy = pointer.y - (a.y + vy * t);
                const distance = Math.sqrt(dx * dx + dy * dy);
                if (distance < bestDistance) {
                    bestDistance = distance;
                    best = group.lines.userData.linkMap[drawIndex] ?? -1;
                }
            }
        }
        return best;
    }

    destroy() {
        this.stopLoop();
        this.controls.dispose();
        this.points.geometry.dispose();
        this.points.material.dispose();
        this.highlightNodes.geometry.dispose();
        this.highlightNodes.material.dispose();
        this.highlightLinks.geometry.dispose();
        this.highlightLinks.material.dispose();
        this.directNodes.geometry.dispose();
        this.directNodes.material.dispose();
        this.directLinks.geometry.dispose();
        this.directLinks.material.dispose();
        this.chainMemberNodes.geometry.dispose();
        this.chainMemberNodes.material.dispose();
        this.chainMemberLinks.geometry.dispose();
        this.chainMemberLinks.material.dispose();
        for (const group of this.linkGroups) {
            group.lines.geometry.dispose();
            group.lines.material.dispose();
        }
        this.border.geometry.dispose();
        this.border.material.dispose();
        this.renderer.dispose();
        if (this.renderer.domElement.parentNode === this.container) {
            this.container.removeChild(this.renderer.domElement);
        }
    }
};
