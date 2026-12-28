// The Texture Tool's 3D view (three.js r159, classic build: the window loads pages over file://, so no ES modules).
// Shows every place a picture is used (coloured, plain light) inside a faint grey park outline. Surroundings and
// pieces are separate groups so later switches (no park / dimmed real park, game light) can swap one alone.
// API: View3D.mount(el), setOutline(pos, tri), setPiece(places, url), setImage(url), clearPiece(), next(), prev(),
// go(i), reset(), closeUp(on, rough) (gear: player-sized, plain light from the front; rough 0..1: with reflections), onPlace(fn(i, n)), setStickers([{quad, png}]), focus(quad, fromAbove). pos/uv/tri are Float32Array /
// Uint32Array (Y-up metres, home plate at 0); a quad is 4 corners [x, y, z], the picture's bottom-left first.
// What shiny things mirror: a grey room with a bright ceiling and a window.
function shineOf(renderer) {
  const room = new THREE.Scene(), gen = new THREE.PMREMGenerator(renderer);
  room.background = new THREE.Color(0x3a4048);
  for (const [x, y, z, w, h] of [[0, 8, 0, 9, 9], [7, 3, 6, 4, 5]]) {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(6, 6, 6), side: THREE.DoubleSide }));
    m.position.set(x, y, z);
    m.lookAt(0, 0, 0);
    room.add(m);
  }
  const map = gen.fromScene(room, 0.02).texture;
  gen.dispose();
  return map;
}

(function () {
  let renderer, scene, camera, box, outline, pieces, material, flatMat, litMat, shinyMat, close = false, rough = 0, places = [], cur = -1, url = null, placeCb = null;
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
    closeUp(on, r) {
      r = (on && r) || 0;
      if (close === on && rough === r) return;
      clearGroup(pieces);
      clearGroup(outline);
      places = [];
      cur = -1;
      close = on;
      if (material.map) { material.map.dispose(); material.map = null; material.needsUpdate = true; }
      url = null;
      rough = r;
      if (r) {
        if (!shinyMat) shinyMat = new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, envMap: shineOf(renderer) });
        shinyMat.roughness = r;
      }
      material = r ? shinyMat : on ? litMat : flatMat;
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
    setPiece(list, imageUrl, keep) {                 // keep: the camera stays (the same piece, a little different)
      const was = cur;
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
      if (keep) { cur = was; render(); } else V.reset();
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

// A whole scene with its own pictures: the "Whole Park" and "On a Player" views. Its own canvas; View3D above stays as it is.
// const s = Scene3D(el); s.add(id, {pos, uv, tri, nrm?}, {color?, mode?, bumps?}); s.picture(id, url, bumpsUrl); s.look([x, y, z], [x, y, z]);
// s.fly(on): drag looks around instead of turning round; W A S D / arrows move, Q E down and up, Shift is faster. s.onPick(fn(id or null)).
window.Scene3D = function (el) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  const canvas = renderer.domElement;
  canvas.style.cssText = "width:100%;height:100%;display:block;touch-action:none;outline-offset:-2px";
  canvas.tabIndex = 0;
  canvas.setAttribute("aria-label", "3D view: drag to turn, scroll to zoom, W A S D to move");
  el.prepend(canvas);
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(50, 1, 0.5, 5000);
  const sky = new THREE.HemisphereLight(0xffffff, 0x9a917f, 1.6), sun = new THREE.DirectionalLight(0xfff4e0, 1.4);
  scene.add(sky, sun, sun.target);
  const items = new Map(), target = new THREE.Vector3(), keys = new Set(), loader = new THREE.TextureLoader();
  let shine = null;                                   // shineOf(), made when the first part needs it
  const at = { theta: 0, phi: 1.2, dist: 10 };        // the camera stands at target + this
  let flying = false, speed = 25, pickFn = null, asked = 0, last = 0;

  const offset = () => new THREE.Vector3().setFromSphericalCoords(at.dist, at.phi, at.theta);
  function render() {
    if (asked) return;
    asked = requestAnimationFrame((now) => {
      asked = 0;
      if (keys.size) move(Math.min((now - last) / 1000, 0.1));
      last = now;
      stand();
      renderer.render(scene, camera);
      if (keys.size) render();
    });
  }
  function stand() {
    camera.position.copy(target).add(offset());
    camera.lookAt(target);
    camera.updateMatrixWorld();
  }
  function move(dt) {
    const step = speed * dt * (keys.has("shift") ? 4 : 1), ahead = offset().normalize().negate();
    const side = new THREE.Vector3().crossVectors(ahead, camera.up).normalize();
    const on = (...k) => k.some((x) => keys.has(x)) ? step : 0;
    target.addScaledVector(ahead, on("w", "arrowup") - on("s", "arrowdown"));
    target.addScaledVector(side, on("d", "arrowright") - on("a", "arrowleft"));
    target.y += on("e") - on("q");
  }
  function resize() {
    const w = el.clientWidth || 1, h = el.clientHeight || 1;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    render();
  }
  new ResizeObserver(resize).observe(el);

  const MOVES = ["w", "a", "s", "d", "q", "e", "shift", "arrowup", "arrowdown", "arrowleft", "arrowright"];
  canvas.addEventListener("keydown", (e) => {
    const k = e.key.toLowerCase();
    if (e.ctrlKey || e.metaKey || e.altKey || !MOVES.includes(k)) return;
    e.preventDefault();
    if (!keys.size) last = performance.now();
    keys.add(k);
    render();
  });
  canvas.addEventListener("keyup", (e) => keys.delete(e.key.toLowerCase()));
  canvas.addEventListener("blur", () => keys.clear());
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());
  let drag = null;
  canvas.addEventListener("pointerdown", (e) => {
    canvas.focus();
    canvas.setPointerCapture(e.pointerId);
    drag = { x: e.clientX, y: e.clientY, pan: e.button === 2 || e.shiftKey, far: 0 };
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    drag.x = e.clientX; drag.y = e.clientY; drag.far += Math.abs(dx) + Math.abs(dy);
    if (drag.pan) {
      const k = at.dist * 0.0015, m = camera.matrix.elements;
      target.addScaledVector(new THREE.Vector3(m[0], m[1], m[2]), -dx * k).addScaledVector(new THREE.Vector3(m[4], m[5], m[6]), dy * k);
    } else {
      const here = target.clone().add(offset()), k = flying ? 0.003 : 0.006;
      at.theta -= dx * k;
      at.phi = Math.min(Math.max(at.phi - dy * k, 0.02), 3.1);
      if (flying) target.copy(here).sub(offset());     // the camera stays, what it looks at moves
    }
    render();
  });
  canvas.addEventListener("pointerup", (e) => {
    const was = drag;
    drag = null;
    if (!was || was.far > 4 || e.button !== 0 || !pickFn) return;
    const r = canvas.getBoundingClientRect(), ray = new THREE.Raycaster();
    stand();
    ray.setFromCamera(new THREE.Vector2((e.clientX - r.left) / r.width * 2 - 1, 1 - (e.clientY - r.top) / r.height * 2), camera);
    const hit = ray.intersectObjects(scene.children.filter((o) => o.isMesh))[0];
    pickFn(hit ? hit.object.userData.id : null);
  });
  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    const k = Math.exp(e.deltaY * 0.001);
    if (flying) target.addScaledVector(offset().normalize(), Math.sign(e.deltaY) * speed * 0.3);
    else at.dist = Math.min(Math.max(at.dist * k, 0.3), 3000);
    render();
  }, { passive: false });

  function texture(url, colour, done) {
    loader.load(url, (t) => {
      t.flipY = false;
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      t.anisotropy = 4;
      if (colour) t.colorSpace = THREE.SRGBColorSpace;
      done(t);
    });
  }
  function drop(id) {
    const m = items.get(id);
    if (!m) return;
    scene.remove(m);
    m.geometry.dispose();
    for (const k of ["map", "normalMap"]) if (m.material[k] && !m.userData.shared) m.material[k].dispose();
    m.material.dispose();
    items.delete(id);
  }

  const me = {
    canvas, resize, drop,
    // o: color [r, g, b] in linear light, mode solid | cut | blend | glow, smooth (use / work out the shape's own shading),
    // rough 0..1 (a smooth part with reflections)
    add(id, g, o) {
      drop(id);
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(g.pos, 3));
      geo.setAttribute("uv", new THREE.BufferAttribute(g.uv, 2));
      geo.setIndex(new THREE.BufferAttribute(g.tri, 1));
      if (g.nrm) geo.setAttribute("normal", new THREE.BufferAttribute(g.nrm, 3));
      else if (o.smooth) geo.computeVertexNormals();
      const set = { side: THREE.DoubleSide, alphaTest: o.mode === "cut" ? 0.4 : 0 };
      if (o.mode === "blend") Object.assign(set, { transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 });
      const mat = o.mode === "glow" ? new THREE.MeshBasicMaterial(set) : o.smooth ? new THREE.MeshStandardMaterial({ ...set, roughness: o.rough || 0.75, envMap: o.rough ? (shine = shine || shineOf(renderer)) : null })
        : new THREE.MeshLambertMaterial({ ...set, flatShading: true });
      if (o.color) mat.color.setRGB(...o.color);
      const mesh = new THREE.Mesh(geo, mat);
      mesh.userData = { id, shared: !!o.shared };
      mesh.renderOrder = o.order || 0;
      items.set(id, mesh);
      scene.add(mesh);
      render();
      return mesh;
    },
    texture,
    paint(id, map, bumps) {
      const m = items.get(id);
      if (!m) return;
      m.material.map = map;
      if (bumps) { m.material.normalMap = bumps; m.material.normalScale.set(1, -1); }
      m.material.needsUpdate = true;
      render();
    },
    show(ids) { for (const [id, m] of items) m.visible = ids.has(id); render(); },
    clear() { for (const id of [...items.keys()]) drop(id); render(); },
    // Camera at one point, looking at another ([x, y, z], Y up). near / far suit the size of what is shown.
    look(from, to, o) {
      const d = new THREE.Vector3(...from).sub(new THREE.Vector3(...to)), s = new THREE.Spherical().setFromVector3(d);
      target.set(...to);
      Object.assign(at, { dist: s.radius, phi: s.phi, theta: s.theta });
      if (o && o.near) { camera.near = o.near; camera.far = o.far; camera.updateProjectionMatrix(); speed = o.speed; }
      render();
    },
    sun(x, y, z) { sun.position.set(x, y, z); render(); },
    // How far something stands from a point in a direction, or null: where the wall is on a foul line.
    reach(from, dir, min) {
      const ray = new THREE.Raycaster(new THREE.Vector3(...from), new THREE.Vector3(...dir).normalize(), min, 400);
      const hit = ray.intersectObjects([...items.values()])[0];
      return hit ? hit.distance : null;
    },
    background(c) { scene.background = new THREE.Color(c); render(); },
    fly(on) { flying = on; canvas.style.cursor = on ? "crosshair" : ""; },
    onPick(fn) { pickFn = fn; },
    info: () => ({ ...renderer.info.render, ...renderer.info.memory }),
    timed() { const t = performance.now(); renderer.render(scene, camera); renderer.getContext().readPixels(0, 0, 1, 1, 6408, 5121, new Uint8Array(4)); return performance.now() - t; },
  };
  me.sun(60, 120, 50);
  resize();
  return me;
};
