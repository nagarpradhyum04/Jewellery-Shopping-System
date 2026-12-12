// LUXE JEWELS - Interactive 3D Jewellery Design Analyzer (Three.js + OrbitControls + RoomEnvironment)

(function () {
    const METAL_PRESETS = {
        Gold22K: { color: 0xf5c443, metalness: 0.96, roughness: 0.14, label: '22K Yellow Gold' },
        Gold18K: { color: 0xe6be6a, metalness: 0.94, roughness: 0.16, label: '18K Champagne Gold' },
        RoseGold: { color: 0xe5a28c, metalness: 0.93, roughness: 0.17, label: '18K Rose Gold' },
        Silver: { color: 0xebeff5, metalness: 0.97, roughness: 0.11, label: '925 Sterling Silver' },
        Platinum: { color: 0xd9dfe8, metalness: 0.96, roughness: 0.13, label: '950 Platinum' }
    };

    const GEM_PRESETS = {
        Diamond: { color: 0xf4fbff, emissive: 0x162433, roughness: 0.03, metalness: 0.05, transmission: 0.88, ior: 2.417, opacity: 0.92 },
        Ruby: { color: 0xd90b38, emissive: 0x290009, roughness: 0.06, metalness: 0.08, transmission: 0.72, ior: 1.77, opacity: 0.94 },
        Emerald: { color: 0x0ea858, emissive: 0x022111, roughness: 0.06, metalness: 0.08, transmission: 0.72, ior: 1.58, opacity: 0.94 },
        Sapphire: { color: 0x1e5bf0, emissive: 0x041236, roughness: 0.05, metalness: 0.08, transmission: 0.75, ior: 1.77, opacity: 0.94 }
    };

    function detectJewelType(item) {
        const text = `${item.item_name || ''} ${item.category_name || ''} ${item.description || ''}`.toLowerCase();
        if (text.includes('ring') || text.includes('band') || text.includes('solitaire')) return 'ring';
        if (text.includes('necklace') || text.includes('haar') || text.includes('choker') || text.includes('pendant')) return 'necklace';
        if (text.includes('bracelet') || text.includes('bangle') || text.includes('kada')) return 'bracelet';
        if (text.includes('anklet') || text.includes('payal') || text.includes('chain')) return 'anklet';
        if (text.includes('earring') || text.includes('stud') || text.includes('jhumka')) return 'earring';
        return 'ring';
    }

    function detectMetalKey(item) {
        const metal = (item.metal_type || '').toLowerCase();
        const purity = (item.purity || '').toLowerCase();
        if (metal.includes('silver')) return 'Silver';
        if (metal.includes('platinum')) return 'Platinum';
        if (metal.includes('rose')) return 'RoseGold';
        if (purity.includes('18')) return 'Gold18K';
        return 'Gold22K';
    }

    function detectGemKey(item) {
        const text = `${item.item_name || ''} ${item.category_name || ''} ${item.description || ''}`.toLowerCase();
        if (text.includes('ruby')) return 'Ruby';
        if (text.includes('emerald')) return 'Emerald';
        if (text.includes('sapphire')) return 'Sapphire';
        return 'Diamond';
    }

    class Jewel3DViewer {
        constructor(canvasEl, options = {}) {
            this.canvas = canvasEl;
            this.autoRotate = options.autoRotate !== undefined ? options.autoRotate : true;
            this.wireframe = false;
            this.explodeAmount = 0;
            this.metalKey = 'Gold22K';
            this.gemKey = 'Diamond';
            this.designType = 'ring';
            this.disposables = [];
            this.explodableParts = [];

            this._initScene();
            this._animate();
        }

        _initScene() {
            const width = this.canvas.clientWidth || 640;
            const height = this.canvas.clientHeight || 390;

            this.scene = new THREE.Scene();

            this.camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 100);
            this.camera.position.set(0, 1.9, 5.2);

            this.renderer = new THREE.WebGLRenderer({
                canvas: this.canvas,
                antialias: true,
                alpha: true,
                powerPreference: 'high-performance'
            });
            this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
            this.renderer.setSize(width, height, false);
            this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
            this.renderer.toneMappingExposure = 1.25;
            this.renderer.outputEncoding = THREE.sRGBEncoding;

            // Studio Environment reflections
            if (THREE.RoomEnvironment) {
                const pmrem = new THREE.PMREMGenerator(this.renderer);
                this.envRT = pmrem.fromScene(new THREE.RoomEnvironment(), 0.04);
                this.scene.environment = this.envRT.texture;
                pmrem.dispose();
            }

            // Studio Lights
            this.ambientLight = new THREE.AmbientLight(0xffffff, 0.45);
            this.scene.add(this.ambientLight);

            this.keyLight = new THREE.DirectionalLight(0xfff3d6, 2.2);
            this.keyLight.position.set(4, 6, 4);
            this.scene.add(this.keyLight);

            this.rimLight = new THREE.DirectionalLight(0x9ec5ff, 1.35);
            this.rimLight.position.set(-5, 3, -4);
            this.scene.add(this.rimLight);

            this.underLight = new THREE.PointLight(0xd4af37, 1.1, 12);
            this.underLight.position.set(0, -2.2, 2.5);
            this.scene.add(this.underLight);

            // Turntable pedestal ring
            const pedestalGeo = new THREE.CylinderGeometry(2.1, 2.3, 0.08, 64);
            const pedestalMat = new THREE.MeshStandardMaterial({
                color: 0x12121a,
                metalness: 0.75,
                roughness: 0.28
            });
            this.pedestal = new THREE.Mesh(pedestalGeo, pedestalMat);
            this.pedestal.position.y = -1.65;
            this.scene.add(this.pedestal);

            const rimGeo = new THREE.TorusGeometry(2.12, 0.018, 12, 80);
            const rimMat = new THREE.MeshStandardMaterial({ color: 0xd4af37, metalness: 0.95, roughness: 0.15 });
            const rim = new THREE.Mesh(rimGeo, rimMat);
            rim.rotation.x = Math.PI / 2;
            rim.position.y = -1.61;
            this.scene.add(rim);

            // Sparkle starfield around the piece
            const sparkCount = 65;
            const sparkPos = new Float32Array(sparkCount * 3);
            for (let i = 0; i < sparkCount; i++) {
                const angle = Math.random() * Math.PI * 2;
                const radius = 1.6 + Math.random() * 2.2;
                sparkPos[i * 3] = Math.cos(angle) * radius;
                sparkPos[i * 3 + 1] = (Math.random() - 0.35) * 3.0;
                sparkPos[i * 3 + 2] = Math.sin(angle) * radius;
            }
            const sparkGeo = new THREE.BufferGeometry();
            sparkGeo.setAttribute('position', new THREE.BufferAttribute(sparkPos, 3));
            const sparkMat = new THREE.PointsMaterial({
                color: 0xf6de8a,
                size: 0.04,
                transparent: true,
                opacity: 0.75
            });
            this.sparkles = new THREE.Points(sparkGeo, sparkMat);
            this.scene.add(this.sparkles);

            // OrbitControls
            this.controls = new THREE.OrbitControls(this.camera, this.canvas);
            this.controls.enableDamping = true;
            this.controls.dampingFactor = 0.06;
            this.controls.minDistance = 2.2;
            this.controls.maxDistance = 9.5;
            this.controls.autoRotate = this.autoRotate;
            this.controls.autoRotateSpeed = 1.8;

            this.jewelGroup = new THREE.Group();
            this.scene.add(this.jewelGroup);

            // ResizeObserver for crisp layout transitions
            this.resizeObserver = new ResizeObserver(() => this.resize());
            this.resizeObserver.observe(this.canvas);
        }

        resize() {
            const w = this.canvas.clientWidth;
            const h = this.canvas.clientHeight;
            if (!w || !h) return;
            this.camera.aspect = w / h;
            this.camera.updateProjectionMatrix();
            this.renderer.setSize(w, h, false);
        }

        _makeMetalMaterial() {
            const p = METAL_PRESETS[this.metalKey] || METAL_PRESETS.Gold22K;
            const mat = new THREE.MeshStandardMaterial({
                color: p.color,
                metalness: p.metalness,
                roughness: p.roughness,
                envMapIntensity: 1.45,
                wireframe: this.wireframe
            });
            this.disposables.push(mat);
            return mat;
        }

        _makeGemMaterial(overrideKey) {
            const g = GEM_PRESETS[overrideKey || this.gemKey] || GEM_PRESETS.Diamond;
            const mat = new THREE.MeshPhysicalMaterial({
                color: g.color,
                emissive: g.emissive,
                roughness: g.roughness,
                metalness: g.metalness,
                transmission: this.wireframe ? 0 : g.transmission,
                ior: g.ior,
                thickness: 1.2,
                clearcoat: 1.0,
                clearcoatRoughness: 0.03,
                transparent: true,
                opacity: g.opacity,
                flatShading: true,
                wireframe: this.wireframe
            });
            this.disposables.push(mat);
            return mat;
        }

        _createDiamondMesh(scale = 1, gemOverride = null) {
            const group = new THREE.Group();
            const gemMat = this._makeGemMaterial(gemOverride);

            // Brilliant-cut crown + pavilion
            const crownGeo = new THREE.CylinderGeometry(0.28 * scale, 0.45 * scale, 0.18 * scale, 12);
            const crown = new THREE.Mesh(crownGeo, gemMat);
            crown.position.y = 0.09 * scale;

            const pavilionGeo = new THREE.ConeGeometry(0.45 * scale, 0.42 * scale, 12);
            pavilionGeo.rotateX(Math.PI);
            const pavilion = new THREE.Mesh(pavilionGeo, gemMat);
            pavilion.position.y = -0.21 * scale;

            this.disposables.push(crownGeo, pavilionGeo);
            group.add(crown, pavilion);
            return group;
        }

        _registerExplode(mesh, dirVec) {
            mesh.userData.basePos = mesh.position.clone();
            mesh.userData.explodeDir = dirVec.clone();
            this.explodableParts.push(mesh);
        }

        _clearJewel() {
            while (this.jewelGroup.children.length) {
                this.jewelGroup.remove(this.jewelGroup.children[0]);
            }
            this.disposables.forEach((d) => d.dispose && d.dispose());
            this.disposables = [];
            this.explodableParts = [];
        }

        buildJewel(designType, metalKey, gemKey) {
            this.designType = designType || this.designType;
            this.metalKey = metalKey || this.metalKey;
            this.gemKey = gemKey || this.gemKey;

            this._clearJewel();
            const metalMat = this._makeMetalMaterial();

            if (this.designType === 'ring') {
                this._buildRing(metalMat);
            } else if (this.designType === 'necklace') {
                this._buildNecklace(metalMat);
            } else if (this.designType === 'bracelet') {
                this._buildBracelet(metalMat);
            } else if (this.designType === 'anklet') {
                this._buildAnklet(metalMat);
            } else {
                this._buildEarring(metalMat);
            }

            this.setExplode(this.explodeAmount);
        }

        _buildRing(metalMat) {
            // Comfort-fit sculpted ring shank
            const bandGeo = new THREE.TorusGeometry(0.95, 0.135, 32, 96);
            const band = new THREE.Mesh(bandGeo, metalMat);
            band.rotation.y = Math.PI / 2;
            band.position.y = -0.15;
            this.disposables.push(bandGeo);
            this._registerExplode(band, new THREE.Vector3(0, -0.45, 0));
            this.jewelGroup.add(band);

            // Inner comfort bevel accent
            const innerGeo = new THREE.TorusGeometry(0.95, 0.045, 18, 80);
            const inner = new THREE.Mesh(innerGeo, metalMat);
            inner.rotation.y = Math.PI / 2;
            inner.position.y = -0.15;
            this.disposables.push(innerGeo);
            this.jewelGroup.add(inner);

            // Cathedral basket collar
            const colGeo = new THREE.TorusGeometry(0.32, 0.045, 16, 48);
            const col = new THREE.Mesh(colGeo, metalMat);
            col.rotation.x = Math.PI / 2;
            col.position.y = 0.85;
            this.disposables.push(colGeo);
            this._registerExplode(col, new THREE.Vector3(0, 0.3, 0));
            this.jewelGroup.add(col);

            // 6 sculpted prongs
            const prongGroup = new THREE.Group();
            const prongGeo = new THREE.CylinderGeometry(0.025, 0.036, 0.42, 14);
            this.disposables.push(prongGeo);
            for (let i = 0; i < 6; i++) {
                const a = (i / 6) * Math.PI * 2;
                const prong = new THREE.Mesh(prongGeo, metalMat);
                prong.position.set(Math.cos(a) * 0.34, 1.0, Math.sin(a) * 0.34);
                prong.rotation.z = Math.cos(a) * -0.22;
                prong.rotation.x = Math.sin(a) * 0.22;
                prongGroup.add(prong);
            }
            this._registerExplode(prongGroup, new THREE.Vector3(0, 0.45, 0));
            this.jewelGroup.add(prongGroup);

            // Center Solitaire Stone
            const mainGem = this._createDiamondMesh(0.95);
            mainGem.position.y = 1.15;
            this._registerExplode(mainGem, new THREE.Vector3(0, 0.95, 0));
            this.jewelGroup.add(mainGem);

            // Side Pave Diamonds along upper shoulders
            const paveGroup = new THREE.Group();
            for (let side of [-1, 1]) {
                for (let s = 1; s <= 4; s++) {
                    const angle = side * (0.28 + s * 0.14);
                    const smallGem = this._createDiamondMesh(0.18, 'Diamond');
                    smallGem.position.set(0, Math.cos(angle) * 1.08 - 0.15, Math.sin(angle) * 1.08);
                    smallGem.rotation.x = angle;
                    paveGroup.add(smallGem);
                }
            }
            this._registerExplode(paveGroup, new THREE.Vector3(0, 0.25, 0));
            this.jewelGroup.add(paveGroup);
        }

        _buildNecklace(metalMat) {
            // Royal Collar Arc
            const collarGeo = new THREE.TorusGeometry(1.18, 0.075, 24, 96, Math.PI * 1.48);
            const collar = new THREE.Mesh(collarGeo, metalMat);
            collar.rotation.z = -Math.PI * 1.24;
            collar.rotation.x = 0.28;
            collar.position.y = 0.25;
            this.disposables.push(collarGeo);
            this._registerExplode(collar, new THREE.Vector3(0, 0.4, 0));
            this.jewelGroup.add(collar);

            // Cascading gold beads & gemstone stations
            const stationGroup = new THREE.Group();
            const beadGeo = new THREE.SphereGeometry(0.085, 20, 20);
            this.disposables.push(beadGeo);

            for (let i = -5; i <= 5; i++) {
                const t = i * 0.21;
                const x = Math.sin(t) * 1.22;
                const y = -Math.cos(t) * 1.18 + 0.25;
                const z = Math.cos(t) * 0.34 - 0.08;

                const bead = new THREE.Mesh(beadGeo, metalMat);
                bead.position.set(x, y, z);
                stationGroup.add(bead);

                if (i % 2 === 0 && i !== 0) {
                    const drop = this._createDiamondMesh(0.28);
                    drop.position.set(x, y - 0.19, z + 0.05);
                    drop.rotation.x = 0.4;
                    stationGroup.add(drop);
                }
            }
            this._registerExplode(stationGroup, new THREE.Vector3(0, -0.25, 0.35));
            this.jewelGroup.add(stationGroup);

            // Central Royal Medallion Pendant
            const pendantGroup = new THREE.Group();
            const bezelGeo = new THREE.TorusGeometry(0.36, 0.055, 20, 48);
            const bezel = new THREE.Mesh(bezelGeo, metalMat);
            pendantGroup.add(bezel);
            this.disposables.push(bezelGeo);

            const centerGem = this._createDiamondMesh(0.68);
            centerGem.rotation.x = Math.PI / 2;
            pendantGroup.add(centerGem);

            pendantGroup.position.set(0, -1.02, 0.32);
            this._registerExplode(pendantGroup, new THREE.Vector3(0, -0.65, 0.5));
            this.jewelGroup.add(pendantGroup);
        }

        _buildBracelet(metalMat) {
            // Hinged luxury bangle
            const bangleGeo = new THREE.TorusGeometry(1.12, 0.14, 28, 96);
            const bangle = new THREE.Mesh(bangleGeo, metalMat);
            bangle.rotation.x = Math.PI * 0.38;
            this.disposables.push(bangleGeo);
            this._registerExplode(bangle, new THREE.Vector3(0, -0.2, 0));
            this.jewelGroup.add(bangle);

            // Center engraved ridge
            const ridgeGeo = new THREE.TorusGeometry(1.24, 0.035, 16, 96);
            const ridge = new THREE.Mesh(ridgeGeo, metalMat);
            ridge.rotation.x = Math.PI * 0.38;
            this.disposables.push(ridgeGeo);
            this._registerExplode(ridge, new THREE.Vector3(0, 0.25, 0));
            this.jewelGroup.add(ridge);

            // Studded Gemstone Stations around circumference
            const gemsGroup = new THREE.Group();
            for (let i = 0; i < 12; i++) {
                const a = (i / 12) * Math.PI * 2;
                const gem = this._createDiamondMesh(0.24);
                gem.position.set(Math.cos(a) * 1.26, Math.sin(a) * 1.26 * Math.cos(Math.PI * 0.38), Math.sin(a) * 1.26 * Math.sin(Math.PI * 0.38));
                gem.lookAt(gem.position.clone().multiplyScalar(2));
                gem.rotateX(Math.PI / 2);
                gemsGroup.add(gem);
            }
            this._registerExplode(gemsGroup, new THREE.Vector3(0, 0.5, 0));
            this.jewelGroup.add(gemsGroup);
        }

        _buildAnklet(metalMat) {
            // Interlocking Chain Links in graceful oval loop
            const linksGroup = new THREE.Group();
            const linkGeo = new THREE.TorusGeometry(0.14, 0.035, 14, 28);
            this.disposables.push(linkGeo);

            const count = 26;
            for (let i = 0; i < count; i++) {
                const a = (i / count) * Math.PI * 2;
                const link = new THREE.Mesh(linkGeo, metalMat);
                link.position.set(Math.cos(a) * 1.15, Math.sin(a) * 0.32 - 0.1, Math.sin(a) * 0.95);
                link.rotation.y = -a;
                link.rotation.x = i % 2 === 0 ? 0.5 : -0.5;
                linksGroup.add(link);
            }
            this._registerExplode(linksGroup, new THREE.Vector3(0, 0.2, 0));
            this.jewelGroup.add(linksGroup);

            // Ghungroo / Bell Charm Drops
            const charmsGroup = new THREE.Group();
            const bellGeo = new THREE.SphereGeometry(0.09, 18, 18);
            this.disposables.push(bellGeo);

            for (let i = 0; i < 8; i++) {
                const a = (i / 8) * Math.PI * 2;
                const bell = new THREE.Mesh(bellGeo, metalMat);
                bell.position.set(Math.cos(a) * 1.22, Math.sin(a) * 0.32 - 0.34, Math.sin(a) * 1.02);
                charmsGroup.add(bell);
            }
            this._registerExplode(charmsGroup, new THREE.Vector3(0, -0.55, 0));
            this.jewelGroup.add(charmsGroup);
        }

        _buildEarring(metalMat) {
            for (let side of [-0.72, 0.72]) {
                const pair = new THREE.Group();
                pair.position.x = side;

                // Stud top
                const studGeo = new THREE.TorusGeometry(0.18, 0.04, 16, 36);
                const stud = new THREE.Mesh(studGeo, metalMat);
                stud.position.y = 0.75;
                this.disposables.push(studGeo);
                pair.add(stud);

                const topGem = this._createDiamondMesh(0.32);
                topGem.position.set(0, 0.75, 0.08);
                topGem.rotation.x = Math.PI / 2;
                pair.add(topGem);

                // Drop Halo Frame
                const haloGeo = new THREE.TorusGeometry(0.38, 0.045, 18, 48);
                const halo = new THREE.Mesh(haloGeo, metalMat);
                halo.position.y = -0.05;
                this.disposables.push(haloGeo);
                pair.add(halo);

                const dropGem = this._createDiamondMesh(0.75);
                dropGem.position.set(0, -0.05, 0.1);
                dropGem.rotation.x = Math.PI / 2;
                pair.add(dropGem);

                this._registerExplode(pair, new THREE.Vector3(side * 0.5, 0, 0));
                this.jewelGroup.add(pair);
            }
        }

        loadItem(item) {
            const design = detectJewelType(item);
            const metal = detectMetalKey(item);
            const gem = detectGemKey(item);
            this.buildJewel(design, metal, gem);
            return { design, metal, gem };
        }

        setWireframe(enabled) {
            this.wireframe = enabled;
            this.buildJewel(this.designType, this.metalKey, this.gemKey);
        }

        setAutoRotate(enabled) {
            this.autoRotate = enabled;
            this.controls.autoRotate = enabled;
        }

        setExplode(amount) {
            this.explodeAmount = amount;
            this.explodableParts.forEach((part) => {
                if (part.userData.basePos && part.userData.explodeDir) {
                    part.position.copy(part.userData.basePos).addScaledVector(part.userData.explodeDir, amount);
                }
            });
        }

        setCameraPreset(preset) {
            const targets = {
                iso: [0, 1.9, 5.2],
                front: [0, 0.2, 5.2],
                top: [0, 5.4, 0.01],
                side: [5.2, 0.4, 0]
            };
            const pos = targets[preset] || targets.iso;
            this.camera.position.set(pos[0], pos[1], pos[2]);
            this.controls.target.set(0, 0, 0);
            this.controls.update();
        }

        setLighting(mode) {
            if (mode === 'warm') {
                this.keyLight.color.setHex(0xffe6b3);
                this.keyLight.intensity = 2.4;
                this.rimLight.color.setHex(0xffb86c);
            } else if (mode === 'cool') {
                this.keyLight.color.setHex(0xf2f8ff);
                this.keyLight.intensity = 2.3;
                this.rimLight.color.setHex(0x8be9fd);
            } else {
                this.keyLight.color.setHex(0xfff3d6);
                this.keyLight.intensity = 2.9;
                this.rimLight.color.setHex(0xd4af37);
            }
        }

        _animate() {
            this._raf = requestAnimationFrame(() => this._animate());
            const t = performance.now() * 0.001;
            if (this.jewelGroup) {
                this.jewelGroup.position.y = Math.sin(t * 1.4) * 0.06;
            }
            if (this.sparkles) {
                this.sparkles.rotation.y = t * 0.08;
            }
            this.controls.update();
            this.renderer.render(this.scene, this.camera);
        }

        dispose() {
            cancelAnimationFrame(this._raf);
            if (this.resizeObserver) this.resizeObserver.disconnect();
            this._clearJewel();
            this.renderer.dispose();
        }
    }

    window.Jewel3DViewer = Jewel3DViewer;
    window.JEWEL_METAL_PRESETS = METAL_PRESETS;
})();
