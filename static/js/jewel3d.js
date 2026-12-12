// LUXE JEWELS - Photorealistic 3D Jewellery Engine (Three.js r147 + Mirror Glass Pedestal + HD Photo-to-3D)

(function () {
    const METAL_PRESETS = {
        Gold22K: { color: 0xf4c44e, metalness: 0.98, roughness: 0.11, label: '22K Yellow Gold' },
        Gold18K: { color: 0xe6bf70, metalness: 0.97, roughness: 0.12, label: '18K Champagne Gold' },
        RoseGold: { color: 0xe8a894, metalness: 0.96, roughness: 0.13, label: '18K Rose Gold' },
        Silver: { color: 0xf0f4f8, metalness: 0.98, roughness: 0.09, label: '925 Sterling Silver' },
        Platinum: { color: 0xdce2ec, metalness: 0.98, roughness: 0.10, label: '950 Platinum' }
    };

    const GEM_PRESETS = {
        Diamond: { color: 0xf8fcff, emissive: 0x101c28, roughness: 0.02, metalness: 0.04, transmission: 0.92, ior: 2.417, opacity: 0.95 },
        Ruby: { color: 0xe0113f, emissive: 0x2b000a, roughness: 0.04, metalness: 0.06, transmission: 0.78, ior: 1.77, opacity: 0.95 },
        Emerald: { color: 0x10b35e, emissive: 0x022412, roughness: 0.04, metalness: 0.06, transmission: 0.78, ior: 1.58, opacity: 0.95 },
        Sapphire: { color: 0x1e60f5, emissive: 0x04143a, roughness: 0.04, metalness: 0.06, transmission: 0.80, ior: 1.77, opacity: 0.95 }
    };

    function createSparkleTexture() {
        const c = document.createElement('canvas');
        c.width = 128;
        c.height = 128;
        const ctx = c.getContext('2d');
        const g = ctx.createRadialGradient(64, 64, 1, 64, 64, 60);
        g.addColorStop(0, 'rgba(255,255,255,1)');
        g.addColorStop(0.18, 'rgba(255,244,205,0.85)');
        g.addColorStop(0.5, 'rgba(255,230,160,0.18)');
        g.addColorStop(1, 'rgba(255,255,255,0)');
        ctx.fillStyle = g;
        ctx.fillRect(0, 0, 128, 128);

        ctx.strokeStyle = 'rgba(255,255,255,0.9)';
        ctx.lineWidth = 2.2;
        ctx.beginPath();
        ctx.moveTo(64, 8); ctx.lineTo(64, 120);
        ctx.moveTo(8, 64); ctx.lineTo(120, 64);
        ctx.stroke();

        const tex = new THREE.CanvasTexture(c);
        tex.needsUpdate = true;
        return tex;
    }

    function detectJewelType(item) {
        const text = `${item.item_name || ''} ${item.category_name || ''} ${item.description || ''}`.toLowerCase();
        if (text.includes('ring') || text.includes('band') || text.includes('solitaire')) return 'ring';
        if (text.includes('pendant') || text.includes('locket') || text.includes('medallion')) return 'pendant';
        if (text.includes('necklace') || text.includes('haar') || text.includes('choker')) return 'necklace';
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
            this.glassEffect = options.glassEffect !== undefined ? options.glassEffect : true;
            this.explodeAmount = 0;
            this.metalKey = 'Gold22K';
            this.gemKey = 'Diamond';
            this.designType = 'ring';
            this.renderMode = 'cad'; // 'cad' | 'blueprint' | 'photo3d'
            this.currentItem = null;
            this.lastBlueprint = null;
            this.lastPhotoSource = null;
            this.lastPhotoOptions = {};
            this.disposables = [];
            this.explodableParts = [];
            this.glintSprites = [];
            this.sparkleTex = createSparkleTexture();

            this._initScene();
            this._animate();
        }

        _initScene() {
            const width = this.canvas.clientWidth || 640;
            const height = this.canvas.clientHeight || 390;

            this.scene = new THREE.Scene();

            this.camera = new THREE.PerspectiveCamera(36, width / height, 0.1, 100);
            this.camera.position.set(0, 1.35, 5.0);

            this.renderer = new THREE.WebGLRenderer({
                canvas: this.canvas,
                antialias: true,
                alpha: true,
                powerPreference: 'high-performance'
            });
            this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
            this.renderer.setSize(width, height, false);
            this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
            this.renderer.toneMappingExposure = 1.32;
            this.renderer.outputEncoding = THREE.sRGBEncoding;

            if (THREE.RoomEnvironment) {
                const pmrem = new THREE.PMREMGenerator(this.renderer);
                this.envRT = pmrem.fromScene(new THREE.RoomEnvironment(), 0.035);
                this.scene.environment = this.envRT.texture;
                pmrem.dispose();
            }

            // Studio Softbox & Rim Lighting
            this.ambientLight = new THREE.AmbientLight(0xffffff, 0.35);
            this.scene.add(this.ambientLight);

            this.keyLight = new THREE.DirectionalLight(0xfff5de, 2.5);
            this.keyLight.position.set(4.5, 6.5, 4.5);
            this.scene.add(this.keyLight);

            this.fillLight = new THREE.DirectionalLight(0xdde8ff, 1.3);
            this.fillLight.position.set(-4.5, 3.5, 3.5);
            this.scene.add(this.fillLight);

            this.rimLight = new THREE.DirectionalLight(0xffd27d, 1.8);
            this.rimLight.position.set(-2.5, 4.0, -5.0);
            this.scene.add(this.rimLight);

            this.underLight = new THREE.PointLight(0xe8c766, 0.9, 10);
            this.underLight.position.set(0, -1.2, 2.2);
            this.scene.add(this.underLight);

            // Obsidian Mirror Top Surface (creates real reflection underneath the piece)
            const mirrorTopGeo = new THREE.CylinderGeometry(2.02, 2.02, 0.03, 80);
            const mirrorTopMat = new THREE.MeshPhysicalMaterial({
                color: 0x050507,
                metalness: 0.35,
                roughness: 0.04,
                clearcoat: 1.0,
                clearcoatRoughness: 0.02,
                reflectivity: 1.0,
                transparent: true,
                opacity: 0.78
            });
            this.mirrorTop = new THREE.Mesh(mirrorTopGeo, mirrorTopMat);
            this.mirrorTop.position.y = -1.36;
            this.scene.add(this.mirrorTop);

            // Crystal Glass Plinth Base (underneath the mirror top - never fogs the jewel!)
            this.glassPlinthGroup = new THREE.Group();
            const crystalBaseGeo = new THREE.CylinderGeometry(2.02, 2.18, 0.22, 72);
            const crystalBaseMat = new THREE.MeshPhysicalMaterial({
                color: 0xeaf4ff,
                metalness: 0.04,
                roughness: 0.03,
                transmission: 0.92,
                ior: 1.52,
                thickness: 0.65,
                reflectivity: 0.98,
                clearcoat: 1.0,
                clearcoatRoughness: 0.02,
                transparent: true,
                opacity: 0.55
            });
            const crystalBase = new THREE.Mesh(crystalBaseGeo, crystalBaseMat);
            crystalBase.position.y = -1.49;
            this.glassPlinthGroup.add(crystalBase);

            const goldTrimMat = new THREE.MeshStandardMaterial({
                color: 0xe8c766,
                metalness: 0.97,
                roughness: 0.12,
                envMapIntensity: 1.8
            });
            const topBezelGeo = new THREE.TorusGeometry(2.02, 0.016, 14, 96);
            const topBezel = new THREE.Mesh(topBezelGeo, goldTrimMat);
            topBezel.rotation.x = Math.PI / 2;
            topBezel.position.y = -1.36;
            this.glassPlinthGroup.add(topBezel);

            const botBezelGeo = new THREE.TorusGeometry(2.18, 0.018, 14, 96);
            const botBezel = new THREE.Mesh(botBezelGeo, goldTrimMat);
            botBezel.rotation.x = Math.PI / 2;
            botBezel.position.y = -1.60;
            this.glassPlinthGroup.add(botBezel);

            this.glassPlinthGroup.visible = this.glassEffect;
            this.scene.add(this.glassPlinthGroup);

            // Fallback dark base when glass plinth is off
            const solidBaseGeo = new THREE.CylinderGeometry(2.02, 2.14, 0.14, 72);
            const solidBaseMat = new THREE.MeshStandardMaterial({ color: 0x0b0b0e, metalness: 0.6, roughness: 0.25 });
            this.solidBase = new THREE.Mesh(solidBaseGeo, solidBaseMat);
            this.solidBase.position.y = -1.45;
            this.solidBase.visible = !this.glassEffect;
            this.scene.add(this.solidBase);

            // Subtle ambient gold dust particles
            const sparkCount = 45;
            const sparkPos = new Float32Array(sparkCount * 3);
            for (let i = 0; i < sparkCount; i++) {
                const angle = Math.random() * Math.PI * 2;
                const radius = 1.65 + Math.random() * 2.0;
                sparkPos[i * 3] = Math.cos(angle) * radius;
                sparkPos[i * 3 + 1] = (Math.random() - 0.3) * 2.6;
                sparkPos[i * 3 + 2] = Math.sin(angle) * radius;
            }
            const sparkGeo = new THREE.BufferGeometry();
            sparkGeo.setAttribute('position', new THREE.BufferAttribute(sparkPos, 3));
            const sparkMat = new THREE.PointsMaterial({
                color: 0xf6de8a,
                size: 0.032,
                transparent: true,
                opacity: 0.55
            });
            this.sparkles = new THREE.Points(sparkGeo, sparkMat);
            this.scene.add(this.sparkles);

            this.controls = new THREE.OrbitControls(this.camera, this.canvas);
            this.controls.enableDamping = true;
            this.controls.dampingFactor = 0.06;
            this.controls.minDistance = 2.1;
            this.controls.maxDistance = 8.5;
            this.controls.autoRotate = this.autoRotate;
            this.controls.autoRotateSpeed = 1.4;

            this.jewelGroup = new THREE.Group();
            this.scene.add(this.jewelGroup);

            this.reflectionGroup = new THREE.Group();
            this.reflectionGroup.scale.set(1, -1, 1);
            this.reflectionGroup.position.y = -2.72;
            this.scene.add(this.reflectionGroup);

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
            const mat = new THREE.MeshPhysicalMaterial({
                color: p.color,
                metalness: p.metalness,
                roughness: p.roughness,
                clearcoat: 0.35,
                clearcoatRoughness: 0.08,
                reflectivity: 1.0,
                envMapIntensity: 1.85,
                wireframe: this.wireframe
            });
            this.disposables.push(mat);
            return mat;
        }

        _makeGemMaterial(overrideKey) {
            const key = overrideKey && GEM_PRESETS[overrideKey] ? overrideKey : (GEM_PRESETS[this.gemKey] ? this.gemKey : 'Diamond');
            const g = GEM_PRESETS[key];
            const mat = new THREE.MeshPhysicalMaterial({
                color: g.color,
                emissive: g.emissive,
                roughness: g.roughness,
                metalness: g.metalness,
                transmission: this.wireframe ? 0 : g.transmission,
                ior: g.ior,
                thickness: 1.4,
                reflectivity: 1.0,
                specularIntensity: 1.0,
                clearcoat: 1.0,
                clearcoatRoughness: 0.01,
                envMapIntensity: 2.8,
                transparent: true,
                opacity: g.opacity,
                flatShading: true,
                wireframe: this.wireframe
            });
            this.disposables.push(mat);
            return mat;
        }

        _addGlint(parent, x, y, z, size = 0.55) {
            if (this.wireframe) return;
            const mat = new THREE.SpriteMaterial({
                map: this.sparkleTex,
                color: 0xffffff,
                transparent: true,
                opacity: 0.68,
                blending: THREE.AdditiveBlending,
                depthWrite: false
            });
            const sprite = new THREE.Sprite(mat);
            sprite.position.set(x, y, z);
            sprite.scale.set(size, size, 1);
            sprite.userData.baseScale = size;
            sprite.userData.phase = Math.random() * Math.PI * 2;
            this.disposables.push(mat);
            this.glintSprites.push(sprite);
            parent.add(sprite);
        }

        _createDiamondMesh(scale = 1, gemOverride = null, shape = 'round', addGlint = false) {
            const group = new THREE.Group();
            if (scale <= 0 || this.gemKey === 'None') return group;
            const gemMat = this._makeGemMaterial(gemOverride);

            const sides = shape === 'emerald_cut' || shape === 'cushion' ? 4 : (shape === 'oval' ? 18 : 16);

            // Multi-tier brilliant cut: upper table + bezel crown + thin girdle + deep pavilion
            const tableGeo = new THREE.CylinderGeometry(0.24 * scale, 0.34 * scale, 0.09 * scale, sides);
            const tableMesh = new THREE.Mesh(tableGeo, gemMat);
            tableMesh.position.y = 0.135 * scale;

            const crownGeo = new THREE.CylinderGeometry(0.34 * scale, 0.46 * scale, 0.10 * scale, sides);
            const crownMesh = new THREE.Mesh(crownGeo, gemMat);
            crownMesh.position.y = 0.04 * scale;

            const girdleGeo = new THREE.CylinderGeometry(0.46 * scale, 0.46 * scale, 0.03 * scale, sides);
            const girdleMesh = new THREE.Mesh(girdleGeo, gemMat);
            girdleMesh.position.y = -0.025 * scale;

            const pavilionGeo = new THREE.ConeGeometry(0.46 * scale, 0.44 * scale, sides);
            pavilionGeo.rotateX(Math.PI);
            const pavilionMesh = new THREE.Mesh(pavilionGeo, gemMat);
            pavilionMesh.position.y = -0.26 * scale;

            if (shape === 'emerald_cut' || shape === 'cushion') {
                [tableMesh, crownMesh, girdleMesh, pavilionMesh].forEach((m) => { m.rotation.y = Math.PI / 4; });
            }
            if (shape === 'oval' || shape === 'pear') {
                group.scale.set(0.84, 1.0, 1.24);
            }

            this.disposables.push(tableGeo, crownGeo, girdleGeo, pavilionGeo);
            group.add(tableMesh, crownMesh, girdleMesh, pavilionMesh);

            if (addGlint) {
                this._addGlint(group, 0.16 * scale, 0.22 * scale, 0.16 * scale, 0.55 * scale);
            }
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
            while (this.reflectionGroup.children.length) {
                this.reflectionGroup.remove(this.reflectionGroup.children[0]);
            }
            this.disposables.forEach((d) => d.dispose && d.dispose());
            this.disposables = [];
            this.explodableParts = [];
            this.glintSprites = [];
        }

        _syncReflection() {
            while (this.reflectionGroup.children.length) {
                this.reflectionGroup.remove(this.reflectionGroup.children[0]);
            }
            if (!this.jewelGroup || this.wireframe) return;
            const clone = this.jewelGroup.clone(true);
            clone.traverse((child) => {
                if (child.isSprite) {
                    child.visible = false;
                } else if (child.isMesh && child.material) {
                    const m = child.material.clone();
                    m.transparent = true;
                    m.opacity = Math.min(0.32, (m.opacity ?? 1) * 0.34);
                    m.envMapIntensity = 0.5;
                    child.material = m;
                    this.disposables.push(m);
                }
            });
            this.reflectionGroup.add(clone);
        }

        buildJewel(designType, metalKey, gemKey) {
            this.renderMode = 'cad';
            this.lastBlueprint = null;
            this.designType = designType || this.designType;
            this.metalKey = metalKey || this.metalKey;
            this.gemKey = gemKey || this.gemKey;

            this._buildWithParams({
                design_type: this.designType,
                metal_alloy: this.metalKey,
                gem_type: this.gemKey,
                gem_shape: 'round',
                band_thickness: 0.145,
                center_gem_scale: 0.96,
                prong_count: 6,
                halo_ring: true,
                side_stones_count: 10,
                pendant_drops: 3,
                engraved_ridge: true
            });
        }

        buildFromBlueprint(bp) {
            this.renderMode = 'blueprint';
            this.lastBlueprint = bp;
            this.designType = bp.design_type || 'ring';
            this.metalKey = bp.metal_alloy || 'Gold22K';
            this.gemKey = bp.gem_type || 'Diamond';
            this._buildWithParams(bp);
        }

        _buildWithParams(bp) {
            this._clearJewel();
            const metalMat = this._makeMetalMaterial();
            const design = bp.design_type || 'ring';

            if (design === 'ring') {
                this._buildRing(metalMat, bp);
            } else if (design === 'necklace') {
                this._buildNecklace(metalMat, bp);
            } else if (design === 'pendant') {
                this._buildPendant(metalMat, bp);
            } else if (design === 'bracelet') {
                this._buildBracelet(metalMat, bp);
            } else if (design === 'anklet') {
                this._buildAnklet(metalMat, bp);
            } else {
                this._buildEarring(metalMat, bp);
            }

            this.setExplode(this.explodeAmount);
            this._syncReflection();
        }

        _buildRing(metalMat, bp = {}) {
            const bandThick = bp.band_thickness ?? 0.145;
            const gemScale = bp.center_gem_scale ?? 0.96;
            const prongCount = bp.prong_count ?? 6;
            const hasHalo = Boolean(bp.halo_ring);
            const sideStones = Math.min(16, Math.max(0, bp.side_stones_count ?? 10));
            const gemShape = bp.gem_shape || 'round';

            // Sculpted dual-shoulder luxury ring shank
            const outerRailGeo = new THREE.TorusGeometry(0.95, bandThick * 0.42, 24, 96);
            for (let zOff of [-0.095, 0.095]) {
                const rail = new THREE.Mesh(outerRailGeo, metalMat);
                rail.rotation.y = Math.PI / 2;
                rail.position.set(zOff, -0.15, 0);
                this._registerExplode(rail, new THREE.Vector3(zOff * 2.2, -0.45, 0));
                this.jewelGroup.add(rail);
            }
            this.disposables.push(outerRailGeo);

            // Central recessed bridge band
            const coreGeo = new THREE.TorusGeometry(0.93, bandThick * 0.65, 24, 96);
            const core = new THREE.Mesh(coreGeo, metalMat);
            core.rotation.y = Math.PI / 2;
            core.position.y = -0.15;
            this.disposables.push(coreGeo);
            this._registerExplode(core, new THREE.Vector3(0, -0.45, 0));
            this.jewelGroup.add(core);

            if (gemScale > 0 && this.gemKey !== 'None') {
                // Gallery collar & under-basket
                const colRadius = 0.34 * Math.max(0.7, gemScale);
                const colGeo = new THREE.TorusGeometry(colRadius, 0.042, 18, 56);
                const col = new THREE.Mesh(colGeo, metalMat);
                col.rotation.x = Math.PI / 2;
                col.position.y = 0.84;
                this.disposables.push(colGeo);
                this._registerExplode(col, new THREE.Vector3(0, 0.3, 0));
                this.jewelGroup.add(col);

                const lowerColGeo = new THREE.TorusGeometry(colRadius * 0.72, 0.03, 14, 48);
                const lowerCol = new THREE.Mesh(lowerColGeo, metalMat);
                lowerCol.rotation.x = Math.PI / 2;
                lowerCol.position.y = 0.69;
                this.disposables.push(lowerColGeo);
                this.jewelGroup.add(lowerCol);

                if (prongCount > 0) {
                    const prongGroup = new THREE.Group();
                    const prongGeo = new THREE.CylinderGeometry(0.022, 0.034, 0.46, 16);
                    const tipGeo = new THREE.SphereGeometry(0.025, 12, 12);
                    this.disposables.push(prongGeo, tipGeo);
                    for (let i = 0; i < prongCount; i++) {
                        const a = (i / prongCount) * Math.PI * 2;
                        const prong = new THREE.Mesh(prongGeo, metalMat);
                        prong.position.set(Math.cos(a) * colRadius * 1.06, 0.98, Math.sin(a) * colRadius * 1.06);
                        prong.rotation.z = Math.cos(a) * -0.24;
                        prong.rotation.x = Math.sin(a) * 0.24;
                        prongGroup.add(prong);

                        const tip = new THREE.Mesh(tipGeo, metalMat);
                        tip.position.set(Math.cos(a) * colRadius * 1.15, 1.19, Math.sin(a) * colRadius * 1.15);
                        prongGroup.add(tip);
                    }
                    this._registerExplode(prongGroup, new THREE.Vector3(0, 0.45, 0));
                    this.jewelGroup.add(prongGroup);
                }

                const mainGem = this._createDiamondMesh(gemScale, null, gemShape, true);
                mainGem.position.y = 1.13;
                this._registerExplode(mainGem, new THREE.Vector3(0, 0.95, 0));
                this.jewelGroup.add(mainGem);

                if (hasHalo) {
                    const haloGroup = new THREE.Group();
                    const haloRadius = 0.48 * Math.max(0.75, gemScale);
                    const haloTrayGeo = new THREE.TorusGeometry(haloRadius, 0.032, 16, 64);
                    const haloTray = new THREE.Mesh(haloTrayGeo, metalMat);
                    haloTray.rotation.x = Math.PI / 2;
                    haloTray.position.y = 1.04;
                    haloGroup.add(haloTray);
                    this.disposables.push(haloTrayGeo);

                    for (let i = 0; i < 14; i++) {
                        const a = (i / 14) * Math.PI * 2;
                        const hGem = this._createDiamondMesh(0.145, 'Diamond', 'round');
                        hGem.position.set(Math.cos(a) * haloRadius, 1.08, Math.sin(a) * haloRadius);
                        haloGroup.add(hGem);
                    }
                    this._registerExplode(haloGroup, new THREE.Vector3(0, 0.72, 0));
                    this.jewelGroup.add(haloGroup);
                }
            }

            if (sideStones > 0 && this.gemKey !== 'None') {
                const perSide = Math.max(1, Math.floor(sideStones / 2));
                const paveGroup = new THREE.Group();
                for (let side of [-1, 1]) {
                    for (let s = 1; s <= perSide; s++) {
                        const angle = side * (0.28 + s * 0.13);
                        for (let rowX of [-0.055, 0.055]) {
                            const smallGem = this._createDiamondMesh(0.13, 'Diamond');
                            smallGem.position.set(
                                rowX,
                                Math.cos(angle) * (0.95 + bandThick * 0.55) - 0.15,
                                Math.sin(angle) * (0.95 + bandThick * 0.55)
                            );
                            smallGem.rotation.x = angle;
                            paveGroup.add(smallGem);
                        }
                    }
                }
                this._registerExplode(paveGroup, new THREE.Vector3(0, 0.25, 0));
                this.jewelGroup.add(paveGroup);
            }
        }

        _buildNecklace(metalMat, bp = {}) {
            const bandThick = (bp.band_thickness ?? 0.135) * 0.55;
            const drops = Math.max(0, bp.pendant_drops ?? 5);
            const gemScale = bp.center_gem_scale ?? 0.78;
            const gemShape = bp.gem_shape || 'round';

            const collarGeo = new THREE.TorusGeometry(1.18, Math.max(0.045, bandThick), 28, 112, Math.PI * 1.48);
            const collar = new THREE.Mesh(collarGeo, metalMat);
            collar.rotation.z = -Math.PI * 1.24;
            collar.rotation.x = 0.28;
            collar.position.y = 0.25;
            this.disposables.push(collarGeo);
            this._registerExplode(collar, new THREE.Vector3(0, 0.4, 0));
            this.jewelGroup.add(collar);

            const stationGroup = new THREE.Group();
            const beadGeo = new THREE.SphereGeometry(0.08, 22, 22);
            const colletGeo = new THREE.TorusGeometry(0.11, 0.022, 12, 28);
            this.disposables.push(beadGeo, colletGeo);

            for (let i = -5; i <= 5; i++) {
                const t = i * 0.21;
                const x = Math.sin(t) * 1.22;
                const y = -Math.cos(t) * 1.18 + 0.25;
                const z = Math.cos(t) * 0.34 - 0.08;

                const bead = new THREE.Mesh(beadGeo, metalMat);
                bead.position.set(x, y, z);
                stationGroup.add(bead);

                if (drops > 0 && Math.abs(i) <= Math.ceil(drops / 2) && i !== 0) {
                    const collet = new THREE.Mesh(colletGeo, metalMat);
                    collet.position.set(x, y - 0.18, z + 0.05);
                    stationGroup.add(collet);

                    const drop = this._createDiamondMesh(0.25, null, gemShape);
                    drop.position.set(x, y - 0.18, z + 0.07);
                    drop.rotation.x = Math.PI / 2;
                    stationGroup.add(drop);
                }
            }
            this._registerExplode(stationGroup, new THREE.Vector3(0, -0.25, 0.35));
            this.jewelGroup.add(stationGroup);

            if (gemScale > 0) {
                const pendantGroup = new THREE.Group();
                const bezelGeo = new THREE.TorusGeometry(0.38 * Math.max(0.7, gemScale), 0.055, 22, 56);
                const bezel = new THREE.Mesh(bezelGeo, metalMat);
                pendantGroup.add(bezel);
                this.disposables.push(bezelGeo);

                if (this.gemKey !== 'None') {
                    const centerGem = this._createDiamondMesh(0.72 * gemScale, null, gemShape, true);
                    centerGem.rotation.x = Math.PI / 2;
                    pendantGroup.add(centerGem);
                }
                pendantGroup.position.set(0, -1.00, 0.32);
                this._registerExplode(pendantGroup, new THREE.Vector3(0, -0.65, 0.5));
                this.jewelGroup.add(pendantGroup);
            }
        }

        _buildPendant(metalMat, bp = {}) {
            const gemScale = Math.max(0.45, bp.center_gem_scale ?? 1.0);
            const gemShape = bp.gem_shape || 'oval';
            const hasHalo = bp.halo_ring !== false;

            const chainGeo = new THREE.TorusGeometry(1.15, 0.024, 18, 88, Math.PI * 1.3);
            const chain = new THREE.Mesh(chainGeo, metalMat);
            chain.rotation.z = -Math.PI * 1.15;
            chain.position.y = 0.48;
            this.disposables.push(chainGeo);
            this._registerExplode(chain, new THREE.Vector3(0, 0.45, 0));
            this.jewelGroup.add(chain);

            const bailGeo = new THREE.TorusGeometry(0.14, 0.032, 16, 36);
            const bail = new THREE.Mesh(bailGeo, metalMat);
            bail.rotation.y = Math.PI / 2;
            bail.position.set(0, -0.45, 0.04);
            this.disposables.push(bailGeo);
            this.jewelGroup.add(bail);

            const pendantGroup = new THREE.Group();
            const bezelGeo = new THREE.TorusGeometry(0.55 * gemScale, 0.065, 22, 56);
            const bezel = new THREE.Mesh(bezelGeo, metalMat);
            pendantGroup.add(bezel);
            this.disposables.push(bezelGeo);

            if (this.gemKey !== 'None') {
                const centerGem = this._createDiamondMesh(0.95 * gemScale, null, gemShape, true);
                centerGem.rotation.x = Math.PI / 2;
                pendantGroup.add(centerGem);

                if (hasHalo) {
                    for (let i = 0; i < 14; i++) {
                        const a = (i / 14) * Math.PI * 2;
                        const h = this._createDiamondMesh(0.15, 'Diamond', 'round');
                        h.position.set(Math.cos(a) * 0.56 * gemScale, Math.sin(a) * 0.56 * gemScale, 0.05);
                        h.rotation.x = Math.PI / 2;
                        pendantGroup.add(h);
                    }
                }
            }
            pendantGroup.position.set(0, -0.96, 0.05);
            this._registerExplode(pendantGroup, new THREE.Vector3(0, -0.55, 0.35));
            this.jewelGroup.add(pendantGroup);
        }

        _buildBracelet(metalMat, bp = {}) {
            const bandThick = bp.band_thickness ?? 0.14;
            const sideStones = Math.max(6, bp.side_stones_count ?? 12);
            const hasRidge = bp.engraved_ridge !== false;

            const bangleGeo = new THREE.TorusGeometry(1.12, bandThick, 32, 108);
            const bangle = new THREE.Mesh(bangleGeo, metalMat);
            bangle.rotation.x = Math.PI * 0.38;
            this.disposables.push(bangleGeo);
            this._registerExplode(bangle, new THREE.Vector3(0, -0.2, 0));
            this.jewelGroup.add(bangle);

            if (hasRidge) {
                const ridgeGeo = new THREE.TorusGeometry(1.12 + bandThick * 0.85, 0.032, 18, 108);
                const ridge = new THREE.Mesh(ridgeGeo, metalMat);
                ridge.rotation.x = Math.PI * 0.38;
                this.disposables.push(ridgeGeo);
                this._registerExplode(ridge, new THREE.Vector3(0, 0.25, 0));
                this.jewelGroup.add(ridge);
            }

            if (this.gemKey !== 'None' && sideStones > 0) {
                const gemsGroup = new THREE.Group();
                const r = 1.12 + bandThick;
                const colletGeo = new THREE.TorusGeometry(0.12, 0.025, 12, 28);
                this.disposables.push(colletGeo);
                for (let i = 0; i < sideStones; i++) {
                    const a = (i / sideStones) * Math.PI * 2;
                    const px = Math.cos(a) * r;
                    const py = Math.sin(a) * r * Math.cos(Math.PI * 0.38);
                    const pz = Math.sin(a) * r * Math.sin(Math.PI * 0.38);

                    const collet = new THREE.Mesh(colletGeo, metalMat);
                    collet.position.set(px, py, pz);
                    collet.lookAt(px * 2, py * 2, pz * 2);
                    gemsGroup.add(collet);

                    const gem = this._createDiamondMesh(0.22, null, bp.gem_shape || 'round', i % 4 === 0);
                    gem.position.set(px, py, pz);
                    gem.lookAt(px * 2, py * 2, pz * 2);
                    gem.rotateX(Math.PI / 2);
                    gemsGroup.add(gem);
                }
                this._registerExplode(gemsGroup, new THREE.Vector3(0, 0.5, 0));
                this.jewelGroup.add(gemsGroup);
            }
        }

        _buildAnklet(metalMat, bp = {}) {
            const drops = Math.max(4, bp.pendant_drops ?? 8);
            const linksGroup = new THREE.Group();
            const linkGeo = new THREE.TorusGeometry(0.14, 0.035, 16, 32);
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

            const charmsGroup = new THREE.Group();
            const bellGeo = new THREE.SphereGeometry(0.088, 20, 20);
            this.disposables.push(bellGeo);

            for (let i = 0; i < drops; i++) {
                const a = (i / drops) * Math.PI * 2;
                const bell = new THREE.Mesh(bellGeo, metalMat);
                bell.position.set(Math.cos(a) * 1.22, Math.sin(a) * 0.32 - 0.34, Math.sin(a) * 1.02);
                charmsGroup.add(bell);
            }
            this._registerExplode(charmsGroup, new THREE.Vector3(0, -0.55, 0));
            this.jewelGroup.add(charmsGroup);
        }

        _buildEarring(metalMat, bp = {}) {
            const gemScale = bp.center_gem_scale ?? 0.78;
            const gemShape = bp.gem_shape || 'round';
            const hasHalo = Boolean(bp.halo_ring);

            for (let side of [-0.72, 0.72]) {
                const pair = new THREE.Group();
                pair.position.x = side;

                const studGeo = new THREE.TorusGeometry(0.18, 0.04, 18, 40);
                const stud = new THREE.Mesh(studGeo, metalMat);
                stud.position.y = 0.75;
                this.disposables.push(studGeo);
                pair.add(stud);

                if (this.gemKey !== 'None') {
                    const topGem = this._createDiamondMesh(0.32, null, 'round');
                    topGem.position.set(0, 0.75, 0.08);
                    topGem.rotation.x = Math.PI / 2;
                    pair.add(topGem);
                }

                const haloGeo = new THREE.TorusGeometry(0.38 * Math.max(0.8, gemScale), 0.045, 18, 48);
                const halo = new THREE.Mesh(haloGeo, metalMat);
                halo.position.y = -0.05;
                this.disposables.push(haloGeo);
                pair.add(halo);

                if (this.gemKey !== 'None') {
                    const dropGem = this._createDiamondMesh(0.75 * gemScale, null, gemShape, true);
                    dropGem.position.set(0, -0.05, 0.1);
                    dropGem.rotation.x = Math.PI / 2;
                    pair.add(dropGem);

                    if (hasHalo) {
                        for (let i = 0; i < 12; i++) {
                            const a = (i / 12) * Math.PI * 2;
                            const h = this._createDiamondMesh(0.12, 'Diamond', 'round');
                            h.position.set(Math.cos(a) * 0.44 * gemScale, -0.05 + Math.sin(a) * 0.44 * gemScale, 0.08);
                            h.rotation.x = Math.PI / 2;
                            pair.add(h);
                        }
                    }
                }

                this._registerExplode(pair, new THREE.Vector3(side * 0.5, 0, 0));
                this.jewelGroup.add(pair);
            }
        }

        /**
         * High-Definition Real Photo-to-3D Structure:
         * Maps the full-res photograph cleanly onto a smooth sculpted relief mesh with
         * soft-feathered alpha cutout, luminance bump normal map, and a beveled crystal-glass gallery block.
         */
        buildPhotoStructure3D(imageSrc, options = {}) {
            return new Promise((resolve, reject) => {
                const img = new Image();
                img.crossOrigin = 'anonymous';
                img.onload = () => {
                    this.renderMode = 'photo3d';
                    this.lastPhotoSource = imageSrc;
                    this.lastPhotoOptions = options;
                    const detected = this.analyzeImageElement(img);
                    if (options.metalKey && METAL_PRESETS[options.metalKey]) {
                        this.metalKey = options.metalKey;
                    } else {
                        this.metalKey = detected.metal_alloy;
                    }

                    this._clearJewel();

                    // 1. Full-resolution crisp texture (zero pixelation)
                    const texSize = 512;
                    const colorCanvas = document.createElement('canvas');
                    colorCanvas.width = texSize;
                    colorCanvas.height = texSize;
                    const cCtx = colorCanvas.getContext('2d');
                    cCtx.drawImage(img, 0, 0, texSize, texSize);

                    // 2. Smooth anti-aliased alphaMap + bumpMap
                    const maskCanvas = document.createElement('canvas');
                    maskCanvas.width = 256;
                    maskCanvas.height = 256;
                    const mCtx = maskCanvas.getContext('2d');
                    mCtx.drawImage(img, 0, 0, 256, 256);
                    const imgData = mCtx.getImageData(0, 0, 256, 256);
                    const px = imgData.data;

                    const cornerIdx = [0, 255 * 4, 255 * 256 * 4, (255 * 256 + 255) * 4];
                    let bgR = 0, bgG = 0, bgB = 0;
                    cornerIdx.forEach((idx) => {
                        bgR += px[idx]; bgG += px[idx + 1]; bgB += px[idx + 2];
                    });
                    bgR /= 4; bgG /= 4; bgB /= 4;
                    const bgIsDark = (bgR + bgG + bgB) / 3 < 40;

                    const alphaArr = new Uint8ClampedArray(256 * 256 * 4);
                    const bumpArr = new Uint8ClampedArray(256 * 256 * 4);

                    for (let i = 0; i < 256 * 256; i++) {
                        const p = i * 4;
                        const r = px[p], g = px[p + 1], b = px[p + 2], a = px[p + 3] / 255;
                        const dist = Math.hypot(r - bgR, g - bgG, b - bgB);
                        const lum = 0.299 * r + 0.587 * g + 0.114 * b;

                        // Smooth ramp alpha so cutout edges have zero stair-stepping
                        let fg = Math.min(1, Math.max(0, (dist - 16) / 38));
                        if (bgIsDark) {
                            fg = Math.max(fg, Math.min(1, Math.max(0, (lum - 18) / 34)));
                        }
                        const alphaByte = Math.round(fg * a * 255);
                        alphaArr[p] = alphaArr[p + 1] = alphaArr[p + 2] = alphaByte;
                        alphaArr[p + 3] = 255;

                        const bumpVal = Math.round(Math.min(255, (0.55 * lum + 0.45 * Math.min(255, dist)) * fg));
                        bumpArr[p] = bumpArr[p + 1] = bumpArr[p + 2] = bumpVal;
                        bumpArr[p + 3] = 255;
                    }

                    const alphaCanvas = document.createElement('canvas');
                    alphaCanvas.width = 256;
                    alphaCanvas.height = 256;
                    const aCtx = alphaCanvas.getContext('2d');
                    aCtx.putImageData(new ImageData(alphaArr, 256, 256), 0, 0);

                    const bumpCanvas = document.createElement('canvas');
                    bumpCanvas.width = 256;
                    bumpCanvas.height = 256;
                    bumpCanvas.getContext('2d').putImageData(new ImageData(bumpArr, 256, 256), 0, 0);

                    const colorTex = new THREE.CanvasTexture(colorCanvas);
                    colorTex.encoding = THREE.sRGBEncoding;
                    colorTex.anisotropy = Math.min(8, this.renderer.capabilities.getMaxAnisotropy());
                    colorTex.needsUpdate = true;

                    const alphaTex = new THREE.CanvasTexture(alphaCanvas);
                    alphaTex.needsUpdate = true;

                    const bumpTex = new THREE.CanvasTexture(bumpCanvas);
                    bumpTex.needsUpdate = true;

                    // 3. Smooth sculpted 3D relief plane (no missing jagged triangles!)
                    const seg = 84;
                    const depthScale = options.depth ?? 0.36;
                    const frontGeo = new THREE.PlaneGeometry(2.35, 2.35, seg, seg);
                    const posAttr = frontGeo.attributes.position;
                    for (let i = 0; i < posAttr.count; i++) {
                        const vx = posAttr.getX(i);
                        const vy = posAttr.getY(i);
                        const pxX = Math.min(255, Math.max(0, Math.round(((vx / 2.35) + 0.5) * 255)));
                        const pxY = Math.min(255, Math.max(0, Math.round((0.5 - (vy / 2.35)) * 255)));
                        const bVal = bumpArr[(pxY * 256 + pxX) * 4] / 255;
                        posAttr.setZ(i, bVal * depthScale);
                    }
                    frontGeo.computeVertexNormals();

                    const photoMat = new THREE.MeshPhysicalMaterial({
                        map: colorTex,
                        alphaMap: alphaTex,
                        bumpMap: bumpTex,
                        bumpScale: 0.14,
                        metalness: 0.25,
                        roughness: 0.22,
                        clearcoat: 0.85,
                        clearcoatRoughness: 0.08,
                        transparent: true,
                        alphaTest: 0.06,
                        side: THREE.DoubleSide,
                        wireframe: this.wireframe
                    });

                    const photoMesh = new THREE.Mesh(frontGeo, photoMat);
                    photoMesh.position.z = 0.06;
                    this._registerExplode(photoMesh, new THREE.Vector3(0, 0, 0.32));
                    this.jewelGroup.add(photoMesh);

                    // Subtle mirror back-relief for 360° orbit
                    const backMesh = new THREE.Mesh(frontGeo, photoMat);
                    backMesh.rotation.y = Math.PI;
                    backMesh.position.z = -0.06;
                    this._registerExplode(backMesh, new THREE.Vector3(0, 0, -0.32));
                    this.jewelGroup.add(backMesh);

                    this.disposables.push(colorTex, alphaTex, bumpTex, frontGeo, photoMat);

                    // Optional Crystal Glass Gallery Frame behind sculpture when Glass Effect is ON
                    if (this.glassEffect) {
                        const slabGeo = new THREE.BoxGeometry(2.45, 2.45, 0.10);
                        const slabMat = new THREE.MeshPhysicalMaterial({
                            color: 0xeef7ff,
                            transmission: this.wireframe ? 0 : 0.90,
                            ior: 1.52,
                            thickness: 0.35,
                            roughness: 0.04,
                            clearcoat: 1.0,
                            transparent: true,
                            opacity: 0.32,
                            wireframe: this.wireframe
                        });
                        const slab = new THREE.Mesh(slabGeo, slabMat);
                        slab.position.z = 0;
                        this.disposables.push(slabGeo, slabMat);
                        this._registerExplode(slab, new THREE.Vector3(0, 0, -0.55));
                        this.jewelGroup.add(slab);
                    }

                    this.setExplode(this.explodeAmount);
                    this._syncReflection();
                    resolve({ mode: 'photo3d', metal_alloy: this.metalKey, gem_type: detected.gem_type });
                };
                img.onerror = () => reject(new Error('Could not load image for 3D structure generation.'));
                img.src = imageSrc;
            });
        }

        buildPhotoRelief3D(imageSrc, options = {}) {
            return this.buildPhotoStructure3D(imageSrc, options);
        }

        analyzeImageElement(img) {
            const c = document.createElement('canvas');
            c.width = 48;
            c.height = 48;
            const ctx = c.getContext('2d');
            ctx.drawImage(img, 0, 0, 48, 48);
            const data = ctx.getImageData(0, 0, 48, 48).data;

            let warmGold = 0, rose = 0, coolSilver = 0;
            let rubyScore = 0, emeraldScore = 0, sapphireScore = 0;
            for (let i = 0; i < data.length; i += 4) {
                const r = data[i], g = data[i + 1], b = data[i + 2];
                const max = Math.max(r, g, b), min = Math.min(r, g, b);
                if (max > 235 && min > 235) continue;
                if (max < 25) continue;
                if (r > g + 25 && g > b + 20) warmGold++;
                else if (r > g + 35 && b >= g - 15) rose++;
                else if (Math.abs(r - g) < 18 && Math.abs(g - b) < 18) coolSilver++;

                if (r > 150 && g < 70 && b < 90) rubyScore++;
                if (g > 130 && r < 80 && b < 100) emeraldScore++;
                if (b > 150 && r < 80 && g < 110) sapphireScore++;
            }

            let metal_alloy = 'Gold22K';
            if (coolSilver > warmGold && coolSilver > rose) metal_alloy = 'Silver';
            else if (rose > warmGold) metal_alloy = 'RoseGold';

            let gem_type = 'Diamond';
            const maxGem = Math.max(rubyScore, emeraldScore, sapphireScore);
            if (maxGem > 12) {
                if (rubyScore === maxGem) gem_type = 'Ruby';
                else if (emeraldScore === maxGem) gem_type = 'Emerald';
                else gem_type = 'Sapphire';
            }

            const ratio = img.width / Math.max(1, img.height);
            let design_type = 'ring';
            if (ratio < 0.72) design_type = 'pendant';
            else if (ratio > 1.35) design_type = 'bracelet';

            return { design_type, metal_alloy, gem_type };
        }

        exportOBJ(filename = 'luxe-jewel-3d.obj') {
            if (!this.jewelGroup) return;
            this.jewelGroup.updateMatrixWorld(true);
            let output = '# LUXE JEWELS 3D CAD Export\n';
            let vertexOffset = 1;
            const v = new THREE.Vector3();
            const n = new THREE.Vector3();
            const normalMatrix = new THREE.Matrix3();

            this.jewelGroup.traverse((child) => {
                if (!child.isMesh || !child.geometry) return;
                const geom = child.geometry;
                const pos = geom.attributes.position;
                if (!pos) return;
                const norm = geom.attributes.normal;
                normalMatrix.getNormalMatrix(child.matrixWorld);

                output += `o ${child.name || 'part_' + vertexOffset}\n`;
                for (let i = 0; i < pos.count; i++) {
                    v.fromBufferAttribute(pos, i).applyMatrix4(child.matrixWorld);
                    output += `v ${v.x.toFixed(5)} ${v.y.toFixed(5)} ${v.z.toFixed(5)}\n`;
                }
                if (norm) {
                    for (let i = 0; i < norm.count; i++) {
                        n.fromBufferAttribute(norm, i).applyMatrix3(normalMatrix).normalize();
                        output += `vn ${n.x.toFixed(5)} ${n.y.toFixed(5)} ${n.z.toFixed(5)}\n`;
                    }
                }

                const index = geom.index;
                const hasNorm = Boolean(norm);
                const faceToken = (idx) => (hasNorm ? `${idx}//${idx}` : `${idx}`);

                if (index) {
                    for (let i = 0; i < index.count; i += 3) {
                        const a = index.getX(i) + vertexOffset;
                        const b = index.getX(i + 1) + vertexOffset;
                        const c = index.getX(i + 2) + vertexOffset;
                        output += `f ${faceToken(a)} ${faceToken(b)} ${faceToken(c)}\n`;
                    }
                } else {
                    for (let i = 0; i < pos.count; i += 3) {
                        const a = i + vertexOffset;
                        const b = i + 1 + vertexOffset;
                        const c = i + 2 + vertexOffset;
                        output += `f ${faceToken(a)} ${faceToken(b)} ${faceToken(c)}\n`;
                    }
                }
                vertexOffset += pos.count;
            });

            const blob = new Blob([output], { type: 'text/plain;charset=utf-8' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
        }

        loadItem(item, options = {}) {
            this.currentItem = item || null;
            const design = detectJewelType(item || {});
            const metal = detectMetalKey(item || {});
            const gem = detectGemKey(item || {});

            if (options.preferPhoto3D && item && item.image_url) {
                this.designType = design;
                this.metalKey = metal;
                this.gemKey = gem;
                this.buildPhotoStructure3D(item.image_url, { metalKey: metal, depth: 0.36 }).catch(() => {
                    this.buildJewel(design, metal, gem);
                });
                return { design, metal, gem, mode: 'photo3d' };
            }

            this.buildJewel(design, metal, gem);
            return { design, metal, gem, mode: 'cad' };
        }

        setGlassEffect(enabled) {
            this.glassEffect = Boolean(enabled);
            if (this.glassPlinthGroup) this.glassPlinthGroup.visible = this.glassEffect;
            if (this.solidBase) this.solidBase.visible = !this.glassEffect;
            if (this.renderMode === 'photo3d' && this.lastPhotoSource) {
                this.buildPhotoStructure3D(this.lastPhotoSource, this.lastPhotoOptions);
            }
        }

        setWireframe(enabled) {
            this.wireframe = enabled;
            if (this.renderMode === 'blueprint' && this.lastBlueprint) {
                this.buildFromBlueprint(this.lastBlueprint);
            } else if (this.renderMode === 'photo3d' && this.lastPhotoSource) {
                this.buildPhotoStructure3D(this.lastPhotoSource, this.lastPhotoOptions);
            } else {
                this.buildJewel(this.designType, this.metalKey, this.gemKey);
            }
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
            this._syncReflection();
        }

        setCameraPreset(preset) {
            const targets = {
                iso: [0, 1.35, 5.0],
                front: [0, 0.05, 4.9],
                top: [0, 5.1, 0.01],
                side: [5.0, 0.25, 0]
            };
            const pos = targets[preset] || targets.iso;
            this.camera.position.set(pos[0], pos[1], pos[2]);
            this.controls.target.set(0, 0, 0);
            this.controls.update();
        }

        setLighting(mode) {
            if (mode === 'warm') {
                this.keyLight.color.setHex(0xffe8ba);
                this.keyLight.intensity = 2.6;
                this.rimLight.color.setHex(0xffc278);
            } else if (mode === 'cool') {
                this.keyLight.color.setHex(0xf2f8ff);
                this.keyLight.intensity = 2.4;
                this.rimLight.color.setHex(0x8be9fd);
            } else {
                this.keyLight.color.setHex(0xfff5de);
                this.keyLight.intensity = 3.0;
                this.rimLight.color.setHex(0xe8c766);
            }
        }

        _animate() {
            this._raf = requestAnimationFrame(() => this._animate());
            const t = performance.now() * 0.001;
            const bob = Math.sin(t * 1.4) * 0.045;
            if (this.jewelGroup) {
                this.jewelGroup.position.y = bob;
            }
            if (this.reflectionGroup) {
                this.reflectionGroup.position.y = -2.72 - bob;
            }
            if (this.sparkles) {
                this.sparkles.rotation.y = t * 0.07;
            }
            if (this.glintSprites && this.glintSprites.length) {
                for (const s of this.glintSprites) {
                    const pulse = 0.8 + 0.35 * Math.sin(t * 3.2 + (s.userData.phase || 0));
                    const bs = s.userData.baseScale || 0.5;
                    s.scale.set(bs * pulse, bs * pulse, 1);
                }
            }
            this.controls.update();
            this.renderer.render(this.scene, this.camera);
        }

        dispose() {
            cancelAnimationFrame(this._raf);
            if (this.resizeObserver) this.resizeObserver.disconnect();
            this._clearJewel();
            if (this.sparkleTex) this.sparkleTex.dispose();
            this.renderer.dispose();
        }
    }

    window.Jewel3DViewer = Jewel3DViewer;
    window.JEWEL_METAL_PRESETS = METAL_PRESETS;
})();
