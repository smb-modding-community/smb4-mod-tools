// The Texture Tool's 3D view (three.js r159, classic build: the window loads pages over file://, so no ES modules).
// Shows every place a picture is used (coloured, plain light) inside a faint grey park outline. Surroundings and
// pieces are separate groups so later switches (no park / dimmed real park, game light) can swap one alone.
// API: View3D.mount(el), setOutline(pos, tri), setPiece(places, url), setImage(url), clearPiece(), next(), prev(),
// go(i), reset(), closeUp(on) (gear: player-sized, plain light from the front), onPlace(fn(i, n)), setStickers([{quad, png}]), focus(quad, fromAbove). pos/uv/tri are Float32Array /
// Uint32Array (Y-up metres, home plate at 0); a quad is 4 corners [x, y, z], the picture's bottom-left first.
(function () {
  let renderer, scene, camera, box, outline, pieces, material, flatMat, litMat, close = false, places = [], cur = -1, url = null, placeCb = null;
  let stickers, marker, stickerList = [];
  const stickerTex = new Map();                    // picture data URL -> texture (kept while the URL is in use)
  const target = new THREE.Vector3();
  const orbit = { theta: 0, phi: 1.1, dist: 120 };
  let frameReq = 0;

  function render() {
    if (frameReq) return;
    frameReq = requestAnimationFrame(() => {
      frameReq = 0;
      const s = Math.sin(orbit.phi);
      camera.position.set(target.x + orbit.dist * s * Math.sin(orbit.theta), target.y + orbit.dist * Math.cos(orbit.phi),
        target.z + orbit.dist * s * Math.cos(orbit.theta));
      camera.lookAt(target);
      renderer.render(scene, camera);
    });
  }

  function resize() {
    const w = box.clientWidth || 1, h = box.clientHeight || 1;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    render();
  }

  function wireControls(el) {
    let drag = null;
    el.addEventListener("contextmenu", (e) => e.preventDefault());
    el.addEventListener("pointerdown", (e) => {
      drag = { x: e.clientX, y: e.clientY, pan: e.button !== 0 || e.shiftKey };
      el.setPointerCapture(e.pointerId);
    });
    el.addEventListener("pointerup", () => { drag = null; });
    el.addEventListener("pointermove", (e) => {
      if (!drag) return;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      drag.x = e.clientX; drag.y = e.clientY;
      if (drag.pan) {                                    // move the point we turn around, in the view plane
        const k = orbit.dist / (box.clientHeight || 1);
        const right = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 0);
        const up = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 1);
        target.addScaledVector(right, -dx * k).addScaledVector(up, dy * k);
      } else {
        orbit.theta -= dx * 0.008;
        orbit.phi = Math.min(Math.PI - 0.05, Math.max(0.05, orbit.phi - dy * 0.008));
      }
      render();
    });
    el.addEventListener("wheel", (e) => {
      e.preventDefault();
      orbit.dist = Math.min(close ? 8 : 3000, Math.max(close ? 0.12 : 1.5, orbit.dist * Math.pow(1.0015, e.deltaY)));
      render();
    }, { passive: false });
  }

  function geometry(pos, tri, uv) {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    if (uv) g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    g.setIndex(new THREE.BufferAttribute(tri, 1));
    g.computeBoundingSphere();
    if (close) g.computeVertexNormals();
    return g;
  }

  function clearGroup(grp) {
    for (const m of grp.children.slice()) {
      m.geometry.dispose();
      if (m.material !== material && m.material.dispose) m.material.dispose();
      grp.remove(m);
    }
  }

  function quadGeometry(q) {
    return geometry(new Float32Array(q.flat()), new Uint32Array([0, 1, 2, 0, 2, 3]),
      new Float32Array([0, 1, 1, 1, 1, 0, 0, 0]));         // bottom-left, bottom-right, top-right, top-left; v down
  }

  function loadTexture(src, done) {
    new THREE.TextureLoader().load(src, (tex) => {
      tex.flipY = false;                               // UVs already point into the upright picture
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
      done(tex);
    });
  }

  function drawStickers() {
    clearGroup(stickers);
    for (const s of stickerList) {
      if (!s.quad) continue;
      const mat = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, transparent: true, alphaTest: 0.05,
        depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
        map: stickerTex.get(s.png) || null, color: stickerTex.get(s.png) ? 0xffffff : 0x29b6f6 });
      stickers.add(new THREE.Mesh(quadGeometry(s.quad), mat));
    }
    render();
  }

  // Look at a sphere from the field side: the camera stands between home plate (origin) and the place.
  function frame(sphere, phi, view) {
    target.copy(sphere.center);
    if (close) {                                       // gear: from the front, a little to the side
      [orbit.theta, orbit.phi] = view || [0.35, 1.4];
      orbit.dist = Math.max(sphere.radius * (view ? 4 : 3), 0.2);
      render();
      return;
    }
    const out = new THREE.Vector2(sphere.center.x, sphere.center.z);
    orbit.theta = out.length() > 1 ? Math.atan2(-out.x, -out.y) : 0.6;
    orbit.phi = phi || 1.15;
    orbit.dist = Math.max(sphere.radius * 1.7, 16);       // small boards: keep some park around them
    render();
  }

  function sphereOf(meshes) {
    const b = new THREE.Box3();
    for (const m of meshes) b.expandByObject(m);
    return b.isEmpty() ? new THREE.Sphere(new THREE.Vector3(), 120) : b.getBoundingSphere(new THREE.Sphere());
  }

  const V = {
    mount(el) {
      box = el;
      renderer = new THREE.WebGLRenderer({ antialias: true });
      renderer.setPixelRatio(window.devicePixelRatio || 1);
      el.appendChild(renderer.domElement);
      renderer.domElement.style.cssText = "width:100%;height:100%;display:block;touch-action:none;cursor:grab";
      scene = new THREE.Scene();
      scene.background = new THREE.Color(0x0c1938);
      camera = new THREE.PerspectiveCamera(45, 1, 0.3, 6000);
      outline = new THREE.Group();                     // surroundings: the grey park
      pieces = new THREE.Group();                      // the picked picture's places
      stickers = new THREE.Group();                    // the pack's stickers (setStickers)
      marker = new THREE.Group();                      // gold frame round the spot in focus
      scene.add(outline, pieces, stickers, marker);
      flatMat = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, alphaTest: 0.5, color: 0xffffff });
      litMat = new THREE.MeshLambertMaterial({ side: THREE.DoubleSide, color: 0xffffff });
      material = flatMat;
      const sun = new THREE.DirectionalLight(0xffffff, 1.8);
      sun.position.set(0.5, 0.8, 1);
      scene.add(new THREE.AmbientLight(0xffffff, 1.5), sun);
      wireControls(renderer.domElement);
      new ResizeObserver(resize).observe(el);
      resize();
      V.setStickers(stickerList);                      // stickers handed over before the view was made
    },
    closeUp(on) {
      if (close === on) return;
      clearGroup(pieces);
      clearGroup(outline);
      places = [];
      cur = -1;
      close = on;
      if (material.map) { material.map.dispose(); material.map = null; material.needsUpdate = true; }
      url = null;
      material = on ? litMat : flatMat;
      camera.near = on ? 0.02 : 0.3;
      camera.updateProjectionMatrix();
    },
    setOutline(pos, tri) {
      clearGroup(outline);
      if (!pos) { render(); return; }                  // bat and ball: nothing round them
      const m = new THREE.Mesh(geometry(pos, tri), new THREE.MeshBasicMaterial({
        color: 0xb4c0d8, transparent: true, opacity: 0.09, depthWrite: false, side: THREE.DoubleSide }));
      m.renderOrder = -1;                              // drawn first and never hides the coloured pieces
      outline.add(m);
      if (!places.length) frame(sphereOf(outline.children));
      render();
    },
    // An entry may have view: [theta, phi] (where the camera stands for it) or rest: true (shown, never stepped to).
    setPiece(list, imageUrl) {
      clearGroup(pieces);
      places = [];
      for (const p of list) {
        const m = new THREE.Mesh(geometry(p.pos, p.tri, p.uv), material);
        m.userData.view = p.view;
        pieces.add(m);
        if (!p.rest) places.push(m);
      }
      cur = -1;
      if (!imageUrl && material.map) { material.map.dispose(); material.map = null; material.needsUpdate = true; url = null; }
      V.setImage(imageUrl);
      V.reset();
    },
    clearPiece() {
      clearGroup(pieces);
      places = [];
      cur = -1;
      if (placeCb) placeCb(-1, 0);
      frame(sphereOf(outline.children));
    },
    setImage(imageUrl) {
      if (!imageUrl || imageUrl === url) return;
      url = imageUrl;
      new THREE.TextureLoader().load(imageUrl, (tex) => {
        if (url !== imageUrl) { tex.dispose(); return; }
        tex.wrapS = tex.wrapT = THREE.RepeatWrapping;  // walls repeat their picture along their length
        tex.flipY = false;                             // UVs already point into the upright picture
        tex.colorSpace = THREE.SRGBColorSpace;
        tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
        const old = material.map;
        material.map = tex;
        material.needsUpdate = true;
        if (old) old.dispose();
        render();
      });
    },
    // The pack's stickers as flat pictures; a sticker without a quad (its spot can't be read) is left out.
    setStickers(list) {
      stickerList = list || [];
      const want = new Set(stickerList.map((s) => s.png));
      for (const [src, tex] of stickerTex) if (!want.has(src)) { tex.dispose(); stickerTex.delete(src); }
      if (!renderer) return;
      for (const src of want) {
        if (!src || stickerTex.has(src)) continue;
        stickerTex.set(src, null);
        loadTexture(src, (tex) => {
          if (!stickerTex.has(src)) { tex.dispose(); return; }
          stickerTex.set(src, tex);
          drawStickers();
        });
      }
      drawStickers();
    },
    // A gold frame round one quad (a sticker or a wall spot) and the camera on it; null takes the frame away.
    focus(quad, fromAbove) {
      clearGroup(marker);
      if (!quad) { render(); return; }
      const pts = quad.concat([quad[0]]).map((p) => new THREE.Vector3(p[0], p[1], p[2]));
      const g = new THREE.BufferGeometry().setFromPoints(pts);
      g.computeBoundingSphere();
      const line = new THREE.Line(g, new THREE.LineBasicMaterial({ color: 0xf5c542, depthTest: false }));
      line.renderOrder = 2;
      marker.add(line);
      const around = g.boundingSphere.clone();
      around.radius *= 2.5;                            // keep some park round it
      frame(around, fromAbove ? 0.55 : 1.25);
    },
    next() { V.go(cur + 1); },
    prev() { V.go(cur - 1); },
    go(i) {
      if (!places.length) return;
      cur = (i + places.length) % places.length;
      frame(places[cur].geometry.boundingSphere, 0, places[cur].userData.view);
      if (placeCb) placeCb(cur, places.length);
    },
    reset() {
      cur = -1;
      frame(sphereOf(places.length ? places : outline.children), 0, places.length === 1 ? places[0].userData.view : undefined);
      if (placeCb) placeCb(-1, places.length);
    },
    onPlace(fn) { placeCb = fn; },
    resize() { if (renderer) resize(); },
  };
  window.View3D = V;
})();
