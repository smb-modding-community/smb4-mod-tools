// The Texture Tool's 3D view (three.js r159, classic build: the window loads pages over file://, so no ES modules).
// Shows every place a picture is used (coloured, plain light) inside a faint grey park outline. Surroundings and
// pieces are separate groups so later switches (no park / dimmed real park, game light) can swap one alone.
// API: View3D.mount(el), setOutline(pos, tri), setPiece(places, url), setImage(url), clearPiece(), next(), prev(),
// reset(), onPlace(fn(i, n)). pos/uv/tri are Float32Array / Uint32Array (Y-up metres, home plate at 0).
(function () {
  let renderer, scene, camera, box, outline, pieces, material, places = [], cur = -1, url = null, placeCb = null;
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
      orbit.dist = Math.min(3000, Math.max(1.5, orbit.dist * Math.pow(1.0015, e.deltaY)));
      render();
    }, { passive: false });
  }

  function geometry(pos, tri, uv) {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    if (uv) g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    g.setIndex(new THREE.BufferAttribute(tri, 1));
    g.computeBoundingSphere();
    return g;
  }

  function clearGroup(grp) {
    for (const m of grp.children.slice()) { m.geometry.dispose(); grp.remove(m); }
  }

  // Look at a sphere from the field side: the camera stands between home plate (origin) and the place.
  function frame(sphere) {
    target.copy(sphere.center);
    const out = new THREE.Vector2(sphere.center.x, sphere.center.z);
    orbit.theta = out.length() > 1 ? Math.atan2(-out.x, -out.y) : 0.6;
    orbit.phi = 1.15;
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
      scene.add(outline, pieces);
      material = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, alphaTest: 0.5, color: 0xffffff });
      wireControls(renderer.domElement);
      new ResizeObserver(resize).observe(el);
      resize();
    },
    setOutline(pos, tri) {
      clearGroup(outline);
      const m = new THREE.Mesh(geometry(pos, tri), new THREE.MeshBasicMaterial({
        color: 0xb4c0d8, transparent: true, opacity: 0.09, depthWrite: false, side: THREE.DoubleSide }));
      m.renderOrder = -1;                              // drawn first and never hides the coloured pieces
      outline.add(m);
      if (!places.length) frame(sphereOf(outline.children));
      render();
    },
    setPiece(list, imageUrl) {
      clearGroup(pieces);
      places = list.map((p) => {
        const m = new THREE.Mesh(geometry(p.pos, p.tri, p.uv), material);
        pieces.add(m);
        return m;
      });
      cur = -1;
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
    next() { V.go(cur + 1); },
    prev() { V.go(cur - 1); },
    go(i) {
      if (!places.length) return;
      cur = (i + places.length) % places.length;
      frame(places[cur].geometry.boundingSphere);
      if (placeCb) placeCb(cur, places.length);
    },
    reset() {
      cur = -1;
      frame(sphereOf(places.length ? places : outline.children));
      if (placeCb) placeCb(-1, places.length);
    },
    onPlace(fn) { placeCb = fn; },
    resize() { if (renderer) resize(); },
  };
  window.View3D = V;
})();
