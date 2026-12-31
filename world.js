/* Open-world 3D driving: bus, truck or car on one road map. Set window.GAME first. */
(function () {
  var G = window.GAME || { type: "bus" }, BUS = G.type === "bus";
  function el(i) { return document.getElementById(i); }
  function save(k, v) { try { localStorage.setItem(G.type + ":" + k, JSON.stringify(v)); } catch (e) {} }
  function load(k, d) { try { var v = JSON.parse(localStorage.getItem(G.type + ":" + k)); return v === null ? d : v; } catch (e) { return d; } }
  // 50 maps: the road layout is mirrored, stretched and bent differently in each, with its own colours
  var L = Math.max(0, Math.min(49, load("level", 0) | 0));
  var GROUND = [0x55a83c, 0xc9a45c, 0xe8eef2, 0x3f7d3a, 0xb5763f][L % 5], SKY = [0x8ecdf5, 0xffd8a8, 0xcfd8e3, 0x9fc5b0, 0xf4b183][L % 5];
  var renderer;
  try { renderer = new THREE.WebGLRenderer({ antialias: true }); }
  catch (e) { document.body.textContent = "এই ফোনে 3D (WebGL) চলছে না।"; return; }
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.5)); renderer.shadowMap.enabled = true;
  document.body.appendChild(renderer.domElement);
  var scene = new THREE.Scene(); scene.background = new THREE.Color(SKY); scene.fog = new THREE.Fog(SKY, 90, 420);
  var camera = new THREE.PerspectiveCamera(65, 1, 0.3, 900);
  function resize() { renderer.setSize(innerWidth, innerHeight); camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); }
  addEventListener("resize", resize); resize();
  var sky = new THREE.HemisphereLight(0xffffff, 0x557755, 0.75), sun = new THREE.DirectionalLight(0xfff0d0, 0.55);
  sun.castShadow = true; sun.shadow.mapSize.set(1024, 1024);
  var sc = sun.shadow.camera; sc.left = sc.bottom = -45; sc.right = sc.top = 45; scene.add(sky, sun, sun.target);

  var mats = {};
  function mat(c) { return mats[c] || (mats[c] = new THREE.MeshLambertMaterial({ color: c })); }
  function mesh(g, c, x, y, z, parent) {
    var m = new THREE.Mesh(g, mat(c)); m.position.set(x, y, z); m.receiveShadow = true; (parent || scene).add(m); return m;
  }
  function box(w, h, d, c, x, y, z, parent) { var m = mesh(new THREE.BoxGeometry(w, h, d), c, x, y, z, parent); m.castShadow = h > 0.5; return m; }
  function cyl(a, b, h, c, x, y, z, n) { return mesh(new THREE.CylinderGeometry(a, b, h, n || 16), c, x, y, z); }
  function P(px, py) {
    var x = (px - 836) * 0.62, z = (py - 470) * 0.95, k = 1 + (L % 15) * 0.015, bend = L ? 12 + (L % 7) * 5 : 0;
    return new THREE.Vector3((L & 1 ? -1 : 1) * (x * k + bend * Math.sin(z / 110 + L)), 0, (L & 2 ? -1 : 1) * (z * k + bend * Math.sin(x / 140 + 2 * L)));
  }   // picture pixels to world
  function flat(points, c, y) {
    var s = new THREE.Shape(points.map(function (a) { var p = P(a[0], a[1]); return new THREE.Vector2(p.x, -p.z); }));
    mesh(new THREE.ShapeGeometry(s), c, 0, y, 0).rotation.x = -Math.PI / 2;
  }

  // ground, water and sand
  mesh(new THREE.PlaneGeometry(2400, 2400), GROUND, 0, 0, 0).rotation.x = -Math.PI / 2;
  flat([[1150, 135], [1330, 125], [1480, 180], [1500, 245], [1330, 265], [1120, 215]], 0x1e7fd6, 0.04);
  flat([[1800, 150], [1500, 330], [1390, 410], [1290, 490], [1240, 630], [1420, 780], [1540, 1100], [1900, 1100]], 0x1e88d8, 0.05);
  flat([[660, 1010], [1000, 850], [1340, 720], [1420, 780], [1520, 1040]], 0xf0d58c, 0.07);

  // mud patches, water shapes, and the "stuck" test (map coordinates, same as above)
  var MUD = [[[700, 620], [760, 600], [790, 660], [720, 690]], [[180, 640], [260, 625], [285, 690], [200, 705]], [[900, 620], [990, 600], [1010, 680], [920, 700]]];
  MUD.forEach(function (m) { flat(m, 0x6d4c25, 0.06); });
  var LAKE = [[1150, 135], [1330, 125], [1480, 180], [1500, 245], [1330, 265], [1120, 215]];
  var RIVER = [[1800, 150], [1500, 330], [1390, 410], [1290, 490], [1240, 630], [1420, 780], [1540, 1100], [1900, 1100]];
  var SAND = [[660, 1010], [1000, 850], [1340, 720], [1420, 780], [1520, 1040]];
  function inside(x, z, poly) {
    var yes = false;
    for (var i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      var a = P(poly[i][0], poly[i][1]), b = P(poly[j][0], poly[j][1]);
      if ((a.z > z) !== (b.z > z) && x < (b.x - a.x) * (z - a.z) / (b.z - a.z) + a.x) yes = !yes;
    }
    return yes;
  }
  function bog(x, z) {
    if (!offRoad(x, z)) return "";                       // roads and bridges are safe
    var fall = P(960, 60);                               // pool under the waterfall
    if (Math.hypot(x - fall.x, z - fall.z - 32) < 10) return "পানিতে";
    if (!inside(x, z, SAND) && (inside(x, z, LAKE) || inside(x, z, RIVER))) return "পানিতে";
    return MUD.some(function (m) { return inside(x, z, m); }) ? "কাদায়" : "";
  }

  // the road network
  var LINES = [
    [[600, 941], [590, 800], [625, 720], [630, 610], [665, 570], [800, 540], [835, 520], [800, 430], [822, 412]],
    [[835, 520], [900, 540], [1000, 500], [1130, 450], [1330, 330], [1672, 185]],
    [[130, 740], [230, 650], [400, 600], [520, 580], [630, 570], [665, 570]],
    [[130, 740], [230, 850], [500, 815], [700, 850], [900, 830], [1150, 760], [1340, 715], [1150, 740], [960, 790], [760, 815], [640, 790], [625, 720]],
    [[520, 580], [480, 520], [380, 440], [340, 330], [430, 260], [370, 175], [420, 120]],
    [[520, 580], [380, 540], [250, 460], [270, 380], [200, 340], [60, 330]],
    [[822, 412], [780, 300], [765, 240], [740, 200], [800, 160], [900, 110], [880, 55]],
    [[822, 412], [640, 450], [450, 450], [340, 330]],
    [[822, 412], [1000, 420], [1150, 390], [1300, 310], [1400, 250], [1100, 130], [960, 180], [950, 230], [822, 412]],
    [[1000, 500], [1150, 440], [1280, 455], [1450, 530], [1672, 590]],
    // ring road joining every loose end, so no road just stops
    [[420, 120], [640, 70], [880, 55], [1100, 20], [1420, 60], [1672, 185], [1720, 390], [1672, 590], [1570, 870], [1100, 985], [600, 941], [300, 900], [130, 740], [70, 540], [60, 330], [150, 170], [420, 120]]];
  // every map also gets its own extra roads, joining different places
  var seed = L * 97 + 13 + (L === 20 || L === 40 ? 1000 : 0);   // 21 and 41: skip a layout that hit an obstacle
  function pick(n) { seed = (seed * 75 + 74) % 65537; return seed % n; }
  for (var extra = 0, fixed = LINES.length; L && extra < 2 + (L % 4); extra++) {
    var one = LINES[pick(fixed)], two = LINES[pick(fixed)];
    var from = one[pick(one.length)], to = two[pick(two.length)];
    if (Math.hypot(from[0] - to[0], from[1] - to[1]) < 250) continue;
    var bow = pick(240) - 120;
    LINES.push([from, [(from[0] + to[0]) / 2 + bow, (from[1] + to[1]) / 2 - bow], to]);
  }
  var curves = [], samples = [];
  function ribbon(curve, n, w, c, y) {
    var pos = [], idx = [];
    for (var i = 0; i <= n; i++) {
      var p = curve.getPointAt(i / n), t = curve.getTangentAt(i / n), sx = -t.z * w / 2, sz = t.x * w / 2;
      pos.push(p.x + sx, y, p.z + sz, p.x - sx, y, p.z - sz);
      if (i < n) { var a = i * 2; idx.push(a, a + 2, a + 1, a + 1, a + 2, a + 3); }
    }
    var g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setIndex(idx); g.computeVertexNormals();
    var m = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ color: c, side: 2 })); m.receiveShadow = true; scene.add(m);
  }
  LINES.forEach(function (line, k) {
    var c = new THREE.CatmullRomCurve3(line.map(function (a) { return P(a[0], a[1]); }), false, "centripetal");
    var len = c.getLength(), n = Math.ceil(len / 3), y = 0.14 + k * 0.004;
    curves.push(c);
    ribbon(c, n, 13.4, 0xd7d7d0, 0.09 + k * 0.001); ribbon(c, n, 12, 0x3b3f45, y);
    for (var i = 0; i < len; i += 7) {
      var t = c.getTangentAt(i / len), p = c.getPointAt(i / len);
      box(0.25, 0.04, 3, 0xffd633, p.x, y + 0.05, p.z).rotation.y = Math.atan2(t.x, t.z);
    }
    for (i = 0; i <= n; i++) samples.push(c.getPointAt(i / n));
  });
  function offRoad(x, z) {
    var best = 1e9;
    for (var i = 0; i < samples.length; i++) { var dx = samples[i].x - x, dz = samples[i].z - z, d = dx * dx + dz * dz; if (d < best) best = d; }
    return Math.sqrt(best) > 7.5;
  }

  // places
  var solid = [];
  function block(x, z, r) { solid.push([x, z, r]); }
  function free(x, z, gap) { return samples.every(function (s) { return Math.hypot(s.x - x, s.z - z) > gap; }); }
  function label(text, px, py, h, color) {
    var c = document.createElement("canvas"); c.width = 256; c.height = 64;
    var g = c.getContext("2d"); g.fillStyle = color || "#0d3b8e"; g.fillRect(0, 0, 256, 64);
    g.fillStyle = "#fff"; g.font = "bold 28px sans-serif"; g.textAlign = "center"; g.fillText(text, 128, 42);
    var s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c) })), p = P(px, py);
    s.position.set(p.x, h, p.z); s.scale.set(18, 4.5, 1); scene.add(s);
  }
  function building(px, py, w, h, c) {
    var p = P(px, py); if (!free(p.x, p.z, w * 0.75 + 6)) return;
    box(w, h, w, c, p.x, h / 2, p.z); for (var y = 2.5; y < h - 1; y += 3) box(w + 0.2, 1.1, w + 0.2, 0x2b5d8a, p.x, y, p.z);
    box(w / 2, 1.5, w / 2, 0x90a4ae, p.x, h + 0.7, p.z); block(p.x, p.z, w * 0.65);
  }
  [[490, 330, 9, 16], [535, 290, 9, 24], [585, 265, 8, 40], [620, 310, 9, 26], [690, 280, 10, 34], [715, 350, 8, 18], [860, 290, 10, 30],
   [920, 320, 8, 26], [965, 280, 9, 20], [1060, 290, 9, 22], [1125, 320, 9, 18], [710, 230, 8, 28], [880, 210, 8, 24], [560, 360, 8, 14]]
    .forEach(function (a, i) { building(a[0], a[1], a[2], a[3], [0xeceff1, 0xb0c4de, 0x90b4d8, 0xf5f5f5][i % 4]); });
  building(590, 385, 14, 11, 0xf1f1f1); label("SHOPPING MALL", 590, 385, 16, "#c62828");
  building(1030, 375, 14, 12, 0xffffff); label("HOSPITAL", 1030, 375, 17, "#c62828");
  [[40, 365], [110, 385], [190, 395], [215, 365], [30, 405], [100, 430], [180, 300], [110, 285], [290, 290], [350, 370], [320, 400], [300, 520],
   [420, 530], [190, 480], [320, 450], [150, 540], [60, 500], [55, 300], [200, 420], [80, 560]].forEach(function (a, i) {
    var p = P(a[0], a[1]); if (!free(p.x, p.z, 10)) return;
    box(6, 4, 5.4, 0xf5e0bd, p.x, 2, p.z); block(p.x, p.z, 3.8);
    var r = mesh(new THREE.ConeGeometry(5, 3.2, 4), [0xc62828, 0xd84315, 0x6d4c41, 0x1565c0][i % 4], p.x, 5.6, p.z); r.rotation.y = Math.PI / 4;
  });
  // fountain in the middle of the roundabout
  var o = P(822, 412);
  var ring = mesh(new THREE.RingGeometry(6, 18, 48), 0x3b3f45, o.x, 0.2, o.z); ring.rotation.x = -Math.PI / 2;
  for (var a = 0; a < 6.28; a += 0.3) samples.push(new THREE.Vector3(o.x + Math.cos(a) * 12, 0, o.z + Math.sin(a) * 12));
  cyl(5.5, 5.5, 1, 0xd7d7d0, o.x, 0.6, o.z, 32); cyl(4.6, 4.6, 1.2, 0x29b6f6, o.x, 0.7, o.z, 32); cyl(0, 1.4, 7, 0xe1f5fe, o.x, 4.6, o.z); block(o.x, o.z, 6);
  // gas station and parking
  var gas = P(725, 690);
  flat([[670, 620], [860, 620], [890, 750], [700, 765]], 0x70757c, 0.11);
  var g = P(790, 690); box(20, 0.8, 12, 0xffffff, g.x, 7, g.z); box(20.3, 0.7, 12.3, 0xd32f2f, g.x, 6.4, g.z);
  [-6, 0, 6].forEach(function (x) { box(0.6, 6, 0.6, 0xcfd8dc, g.x + x, 3, g.z); box(1.1, 2.2, 1.1, 0xd32f2f, g.x + x, 1.1, g.z + 2.4); block(g.x + x, g.z + 1, 1.4); });
  label("⛽ GAS STATION", 790, 690, 11);
  flat([[250, 720], [350, 635], [570, 645], [540, 785], [310, 765]], 0x565b62, 0.12);
  var colors = [0xffffff, 0xc62828, 0x1565c0, 0x212121, 0xffb300, 0x9e9e9e];
  for (var i = 0; i < 8; i++) [665, 750].forEach(function (py, row) {
    var p = P(340 + i * 26, py); if (!free(p.x, p.z, 9)) return;
    box(3, 1.6, 6, colors[(i + row) % 6], p.x, 1.3, p.z); box(2.7, 1.2, 3, 0x263238, p.x, 2.7, p.z); block(p.x, p.z, 2.6);
  });
  label("🅿 PARKING", 450, 700, 9);
  // lighthouse, pond, bridge, boats
  var q = P(1135, 615);
  for (i = 0; i < 6; i++) cyl(3 - i * 0.25, 3.25 - i * 0.25, 4, i % 2 ? 0xffffff : 0xd32f2f, q.x, 2 + i * 4, q.z);
  cyl(0, 2.2, 3, 0xb71c1c, q.x, 25.5, q.z); block(q.x, q.z, 3.6);
  q = P(1030, 645); cyl(7, 7, 0.3, 0x29b6f6, q.x, 0.2, q.z, 24);
  var bridge = curves[9];
  [0.55, 0.75].forEach(function (u) {
    var p = bridge.getPointAt(u), t = bridge.getTangentAt(u);
    [-1, 1].forEach(function (s) {
      var x = p.x - t.z * 8 * s, z = p.z + t.x * 8 * s; box(1.4, 30, 1.4, 0xeceff1, x, 15, z); block(x, z, 1);
      for (var k = -3; k <= 3; k++) if (k) scene.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(
        [new THREE.Vector3(x, 29, z), new THREE.Vector3(x + t.x * k * 8, 1.5, z + t.z * k * 8)]), new THREE.LineBasicMaterial({ color: 0xffffff })));
    });
  });
  for (i = 0.3; i < 0.95; i += 0.02) {                    // bridge rails
    var bp = bridge.getPointAt(i), bt = bridge.getTangentAt(i);
    [-1, 1].forEach(function (s) { box(0.3, 1.2, 4, 0xc62828, bp.x - bt.z * 6.6 * s, 0.8, bp.z + bt.x * 6.6 * s).rotation.y = Math.atan2(bt.x, bt.z); });
  }
  [[1345, 205], [1400, 660], [1600, 420]].forEach(function (a) { var p = P(a[0], a[1]); box(4, 1.6, 10, 0xffffff, p.x, 0.9, p.z); box(2.6, 1.4, 4, 0x90caf9, p.x, 2.3, p.z); });
  // mountains, waterfall, tunnel
  for (i = 0; i < 17; i++) {
    var x = -520 + i * 66, z = -760 - (i % 3) * 45, h = 70 + (i * 37) % 70;
    mesh(new THREE.ConeGeometry(75, h, 7), 0x5d7d5a, x, h / 2, z); mesh(new THREE.ConeGeometry(25.6, h * 0.34, 7), 0xffffff, x, h * 0.835, z);
  }
  q = P(960, 60); mesh(new THREE.ConeGeometry(30, 55, 8), 0x607d5f, q.x, 27, q.z); box(7, 34, 2, 0xe1f5fe, q.x, 17, q.z + 17).rotation.x = -0.45;
  cyl(10, 10, 0.3, 0x29b6f6, q.x, 0.2, q.z + 32, 24);
  var tunnel = curves[4];
  for (i = 0.8; i <= 0.93; i += 0.012) {
    var tp = tunnel.getPointAt(i), tt = tunnel.getTangentAt(i);
    var arch = mesh(new THREE.TorusGeometry(8.4, 1.6, 6, 18, Math.PI), i < 0.81 || i > 0.91 ? 0xcfd8dc : 0x2e7d32, tp.x, 0, tp.z);
    arch.rotation.y = Math.atan2(tt.x, tt.z);
  }
  label("TUNNEL", 370, 195, 16); label("MOUNTAIN AREA", 850, 90, 30); label("CITY AREA", 785, 280, 42); label("VILLAGE AREA", 185, 345, 14);
  label("LAKE", 1300, 180, 12); label("HIGHWAY", 1460, 285, 14); label("BRIDGE", 1440, 525, 34); label("BEACH", 1280, 850, 10);
  // trees
  var seed = 7; function rnd() { seed = (seed * 16807) % 2147483647; return seed / 2147483647; }
  var trunk = new THREE.CylinderGeometry(0.4, 0.4, 2, 5), leaf = new THREE.IcosahedronGeometry(2);
  for (i = 0, q = 0; i < 4000 && q < 380; i++) {
    var px = rnd() * 1700, py = 100 + rnd() * 880, p = P(px, py);
    if ((px > 1100 && px < 1520 && py < 270) || px > 1230 + (py > 620 ? (py - 620) * 0.9 : 0) || (px > 240 && px < 900 && py > 610 && py < 790) ||
        (px > 460 && px < 1170 && py > 200 && py < 420) || (py > 810 && px > 700) || !free(p.x, p.z, 10)) continue;
    q++; mesh(trunk, 0x6d4c41, p.x, 1, p.z); mesh(leaf, [0x2e7d32, 0x388e3c, 0x1b5e20][q % 3], p.x, 3.4, p.z); block(p.x, p.z, 0.9);
  }

  // vehicles
  function vehicle(type, color) {
    var v = new THREE.Group(), len = type === "car" ? 6 : 11, wide = type === "car" ? 3 : 3.8;
    if (type === "truck") { box(wide, 3.2, 3, color, 0, 2.6, -4, v); box(wide + 0.1, 4, 7.4, 0xcccccc, 0, 3, 1.6, v); box(wide - 0.4, 1.2, 0.1, 0x223344, 0, 3.3, -5.55, v); }
    else {
      var tall = type === "bus" ? 3.8 : 1.5;
      box(wide, tall, len, color, 0, tall / 2 + 0.9, 0, v); box(wide + 0.08, tall * 0.35, len * 0.82, 0x223344, 0, tall * 0.75 + 0.9, 0, v);
      if (type === "car") box(2.6, 1, 3, color, 0, 2.9, 0.4, v);
      box(wide - 0.5, tall * 0.35, 0.08, 0x223344, 0, tall * 0.7 + 0.9, -len / 2 - 0.04, v);
    }
    [-wide / 2, wide / 2].forEach(function (x) { [-len * 0.32, len * 0.32].forEach(function (z) { box(0.6, 1.5, 1.5, 0x111111, x, 0.8, z, v); }); });
    scene.add(v); return v;
  }
  var owned = load("colors", [0xf9a825]), paint = load("paint", 0xf9a825), model = null;
  var player = vehicle(G.type, paint), half = G.type === "car" ? 2.2 : 3.8;
  function dress() {
    scene.remove(player); var old = player; player = vehicle(G.type, paint); player.position.copy(old.position); player.rotation.y = old.rotation.y;
    if (!model) return;
    var m = model.clone(true), s = new THREE.Box3().setFromObject(m).getSize(new THREE.Vector3());
    // the file holds a second, low-detail copy of the same bus: drawing both makes black patches
    var extra = []; m.traverse(function (n) { if (/LOD1/i.test(n.name)) extra.push(n); });
    extra.forEach(function (n) { n.parent.remove(n); });
    var holder = new THREE.Group(); m.rotation.y = (s.x > s.z ? Math.PI / 2 : 0) + Math.PI;
    m.scale.multiplyScalar(11 / Math.max(s.x, s.z));
    var b = new THREE.Box3().setFromObject(m), c = b.getCenter(new THREE.Vector3()); m.position.set(-c.x, -b.min.y, -c.z);
    m.traverse(function (n) {
      if (!n.isMesh) return; n.castShadow = true; n.material = n.material.clone(); n.material.metalness = 0.1;
      if (/vidrio/i.test(n.material.name)) n.material.color.setHex(0x6f9fc4);   // windows look like glass, not black holes
      var k = n.material.color; if (k.r > 0.15 && k.g < k.r * 0.4 && k.b < k.r * 0.4) k.setHex(paint);
    });
    holder.add(m); while (player.children.length) player.remove(player.children[0]); player.add(holder);
  }
  if (BUS && window.BUS_MODEL && THREE.GLTFLoader) {
    var bytes = Uint8Array.from(atob(window.BUS_MODEL), function (c) { return c.charCodeAt(0); });
    new THREE.GLTFLoader().parse(bytes.buffer, "", function (gltf) { model = gltf.scene; dress(); }, function (e) { console.warn(e); });
  }
  var traffic = [0, 1, 2, 3, 6, 8, 9, 1].map(function (k, n) {
    var t = vehicle(n % 3 ? "car" : "truck", colors[(n + 1) % 6]); return { body: t, c: curves[k], u: (n * 0.37) % 1, dir: n % 2 ? 1 : -1 };
  });

  // roadside: lamp posts, people and small shops (never on a road, in water or on another object)
  function empty(x, z, gap) {
    return free(x, z, 8) && !bog(x, z) && solid.every(function (o) { return Math.hypot(o[0] - x, o[1] - z) > o[2] + gap; });
  }
  var placed = 0;
  curves.forEach(function (c) {
    var len = c.getLength();
    for (var d = 12; d < len; d += 38) {
      var p = c.getPointAt(d / len), t = c.getTangentAt(d / len), side = ++placed % 2 ? 1 : -1;
      var at = function (off) { return [p.x - t.z * off * side, p.z + t.x * off * side]; };
      var a = at(9);
      if (empty(a[0], a[1], 1)) { cyl(0.18, 0.18, 6, 0x546e7a, a[0], 3, a[1], 6); box(0.9, 0.35, 0.9, 0xfff59d, a[0], 6.1, a[1]); }
      var h = at(-9);
      if (placed % 3 === 0 && empty(h[0], h[1], 1)) {
        cyl(0.4, 0.55, 1.7, [0xd32f2f, 0x1976d2, 0x7b1fa2][placed % 3], h[0], 0.85, h[1], 6); box(0.7, 0.7, 0.7, 0xd7a57a, h[0], 2.1, h[1]);
      }
      var s = at(14);
      if (placed % 4 === 1 && empty(s[0], s[1], 4)) {
        box(5, 3.4, 5, 0xfff3e0, s[0], 1.7, s[1]); box(5.8, 0.5, 5.8, [0xe53935, 0x43a047, 0xfb8c00, 0x1e88e5][placed % 4], s[0], 3.6, s[1]); block(s[0], s[1], 3.6);
      }
    }
  });

  // each kind of land gets its own things: meadow, desert, snow, forest, red hills
  var LAND = ["সবুজ গ্রাম", "মরুভূমি", "বরফের দেশ", "গভীর বন", "লাল পাহাড়"][L % 5];
  for (i = 0, placed = 0; i < 700 && placed < [30, 70, 70, 140, 60][L % 5]; i++) {
    var lx = (rnd() - 0.5) * 1100, lz = (rnd() - 0.5) * 850, big = 0.8 + rnd() * 1.4;
    if (!empty(lx, lz, 4)) continue;
    placed++;
    if (L % 5 === 1) {            // cactus
      cyl(0.5 * big, 0.6 * big, 4 * big, 0x2e7d32, lx, 2 * big, lz, 7); box(2.2 * big, 0.5 * big, 0.5 * big, 0x2e7d32, lx, 2.6 * big, lz);
    } else if (L % 5 === 4) {     // rocky hill
      mesh(new THREE.ConeGeometry(3 * big, 4 * big, 5), 0x8d5524, lx, 2 * big, lz);
    } else if (L % 5) {           // pine, white on top in the snow
      cyl(0.4, 0.5, 2, 0x6d4c41, lx, 1, lz, 6); mesh(new THREE.ConeGeometry(2.2 * big, 5 * big, 7), L % 5 === 2 ? 0x8fb8a8 : 0x1b5e20, lx, 2 + 2.5 * big, lz);
      if (L % 5 === 2) mesh(new THREE.ConeGeometry(1.1 * big, 1.8 * big, 7), 0xffffff, lx, 2.1 + 4.1 * big, lz);
    } else {                      // flower bush
      box(1.6 * big, big, 1.6 * big, 0x2e7d32, lx, big / 2, lz); box(0.6, 0.4, 0.6, 0xff80ab, lx, big + 0.2, lz);
    }
    block(lx, lz, 1.2 * big);
  }

  // mission for this map: harder on every level
  var need = Math.min(10, 3 + Math.floor(L / 5)), limit = need * Math.max(70, 100 - L), maxHits = Math.max(2, 6 - Math.floor(L / 10));
  var done = 0, hits = 0, clock = 0;
  function finish(text, won) {
    over = true; el("msg").textContent = text; el("msg").style.display = "block";
    if (won) { save("level", (L + 1) % 50); money += 200 + L * 50; save("money", money); save("gems", gems); save("debt", debt); setTimeout(function () { location.reload(); }, 4000); }
    else el("msg").onclick = function () { save("money", money); location.reload(); };
  }

  // state
  var money = load("money", 0), gems = load("gems", 0), debt = load("debt", 0), trips = 0, riders = 0, fuel = 100, speed = 0, heading = 0, steer = 0, gear = 1;
  var rear = new THREE.Vector3(), started = false, paused = false, over = false, wait = 0, dry = 0, bump = 0, cab = false, lookBack = false, lamps = false, signal = "";
  var coins = [], stops = [[0, 0.3], [5, 0.75], [4, 0.3], [6, 0.4], [8, 0.3], [1, 0.75], [9, 0.55], [3, 0.55], [2, 0.3], [7, 0.5]].map(function (a) { return curves[a[0]].getPointAt(a[1]); });
  var target = 0, goal = cyl(5, 5, 0.3, 0xffee00, 0, 0.3, 0, 24);
  var people = [0, 1, 2].map(function (n) { return box(0.8, 2.6, 0.6, [0x1e88e5, 0xe91e63, 0x43a047][n], 0, 1.6, 0); });
  function place() {
    var p = stops[target]; goal.position.set(p.x, 0.3, p.z);
    people.forEach(function (m, n) { m.visible = BUS; m.position.set(p.x + 8, 1.6, p.z - 2 + n * 2); });
  }
  place();
  for (i = 0; i < 40; i++) {
    var cp = curves[i % curves.length].getPointAt(0.15 + 0.7 * rnd()), coin = cyl(0.8, 0.8, 0.2, 0xffc107, cp.x, 2, cp.z);
    coin.rotation.x = Math.PI / 2; coins.push(coin);
  }
  function spawn(k, u) {
    var p = curves[k].getPointAt(u), t = curves[k].getTangentAt(u);
    heading = Math.atan2(t.x, -t.z); rear.set(p.x - Math.sin(heading) * half, 0, p.z + Math.cos(heading) * half); speed = 0; sunk = 0; depth = 0;
  }
  spawn(0, 0.12);
  var sunk = 0, depth = 0;
  function tow() {      // back to the nearest point of a road
    var best = 1e9, k = 0, u = 0;
    curves.forEach(function (c, i) {
      for (var n = 5; n <= 95; n++) {
        var p = c.getPointAt(n / 100), d = Math.hypot(p.x - rear.x, p.z - rear.z);
        if (d < best) { best = d; k = i; u = n / 100; }
      }
    });
    spawn(k, u); sunk = 0; depth = 0; outside = false;
  }
  var AREAS = { 0: [0, 0.12], 1: [5, 0.6], 4: [9, 0.3], 5: [6, 0.45] };
  Array.prototype.forEach.call(document.querySelectorAll("#start [data-a]"), function (b) {
    b.addEventListener("click", function () { var a = AREAS[b.dataset.a]; spawn(a[0], a[1]); toast(b.textContent); });
  });

  var audio, engine, volume, radio = null, toastTimer;
  function beep(f, t) {
    if (!audio) return;
    var osc = audio.createOscillator(), gain = audio.createGain(); osc.frequency.value = f; gain.gain.value = 0.12;
    osc.connect(gain); gain.connect(audio.destination); osc.start(); osc.stop(audio.currentTime + t);
  }
  function toast(text) {
    el("toast").textContent = text; el("toast").style.display = "block";
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { el("toast").style.display = "none"; }, 2600);
  }

  // garage: colours are bought once with coins and can then be swapped for free
  var PRICES = [[0xf9a825, "হলুদ", 0], [0xc62828, "লাল", 500], [0x1565c0, "নীল", 500], [0x2e7d32, "সবুজ", 800], [0x6a1b9a, "বেগুনি", 800], [0xffffff, "সাদা", 1000]];
  function use(color, price) {
    if (owned.indexOf(color) < 0 && !(price === 2000 && owned.indexOf("any") >= 0)) {
      if (money < price) return toast("কয়েন কম: লাগবে ৳" + price + ", আছে ৳" + money);
      money -= price; owned.push(price === 2000 ? "any" : color);
    }
    paint = color; save("colors", owned); save("paint", paint); save("money", money); dress(); garage(); toast("রং বদলানো হলো");
  }
  function garage() {
    var list = el("shop"); list.innerHTML = "<b>🎨 গ্যারেজ — ৳" + money + "</b><br>";
    PRICES.forEach(function (c) {
      var b = document.createElement("button"); b.style.cssText = "position:static;width:92px;height:44px;margin:3px;font-size:14px;border:2px solid " + (paint === c[0] ? "#fff" : "#0000") + ";background:#" + ("00000" + c[0].toString(16)).slice(-6) + ";color:" + (c[0] === 0xffffff ? "#000" : "#fff");
      b.textContent = c[1] + (owned.indexOf(c[0]) >= 0 ? " ✔" : " ৳" + c[2]); b.onclick = function () { use(c[0], c[2]); }; list.appendChild(b);
    });
    var any = document.createElement("input"); any.type = "color"; any.value = "#00bcd4"; any.style.cssText = "width:60px;height:40px;vertical-align:middle";
    var ok = document.createElement("button"); ok.textContent = "যেকোনো রং" + (owned.indexOf("any") >= 0 ? " ✔" : " ৳2000"); ok.style.cssText = "position:static;width:150px;height:40px;font-size:14px;margin:3px";
    ok.onclick = function () { use(parseInt(any.value.slice(1), 16), 2000); };
    var close = document.createElement("button"); close.textContent = "✖ বন্ধ"; close.style.cssText = "position:static;width:90px;height:40px;font-size:14px";
    close.onclick = function () { list.style.display = "none"; };
    list.append(any, ok, close);
  }
  el("garage").addEventListener("click", function () { garage(); el("shop").style.display = "block"; });
  el("CL").addEventListener("click", function () { garage(); el("shop").style.display = el("shop").style.display === "block" ? "none" : "block"; });
  el("go").addEventListener("click", function () {
    started = true; el("start").style.display = "none"; el("shop").style.display = "none";
    try {
      audio = new (window.AudioContext || window.webkitAudioContext)(); engine = audio.createOscillator(); volume = audio.createGain();
      engine.type = "sawtooth"; volume.gain.value = 0.02; engine.connect(volume); volume.connect(audio.destination); engine.start();
    } catch (e) { audio = null; }
  });

  // controls
  var keys = {}, pad = el("S"), grab = null;
  [["L", "ArrowLeft"], ["R", "ArrowRight"], ["B", " "], ["A", "ArrowUp"]].forEach(function (p) {
    var b = el(p[0]);
    b.addEventListener("pointerdown", function (e) { e.preventDefault(); b.setPointerCapture(e.pointerId); keys[p[1]] = 1; });
    ["pointerup", "pointercancel", "lostpointercapture"].forEach(function (n) { b.addEventListener(n, function () { keys[p[1]] = 0; }); });
  });
  // hold the left side of the wheel to turn left, the right side to turn right; slide to adjust
  function aim(e) { var r = pad.getBoundingClientRect(); steer = Math.max(-1, Math.min(1, (e.clientX - r.left - r.width / 2) / (r.width * 0.35))); }
  pad.addEventListener("pointerdown", function (e) { e.preventDefault(); pad.setPointerCapture(e.pointerId); grab = 1; aim(e); });
  pad.addEventListener("pointermove", function (e) { if (grab !== null) aim(e); });
  ["pointerup", "pointercancel", "lostpointercapture"].forEach(function (n) { pad.addEventListener(n, function () { grab = null; }); });
  addEventListener("keydown", function (e) { keys[e.key] = 1; });
  addEventListener("keyup", function (e) { keys[e.key] = 0; });
  function click(id, f) { el(id).addEventListener("click", f); }
  function mark(id, on) { el(id).classList.toggle("on", on); }
  click("T", function () { var arrows = el("L").style.display === "none"; el("L").style.display = el("R").style.display = arrows ? "block" : "none"; pad.style.display = arrows ? "none" : "block"; grab = null; steer = 0; });
  click("GD", function () { if (Math.abs(speed) < 3) gear = 1; else toast("আগে গাড়ি থামান"); });
  click("GR", function () { if (Math.abs(speed) < 3) gear = -1; else toast("আগে গাড়ি থামান"); });
  click("P", function () { paused = !paused; el("P").textContent = paused ? "▶" : "⏸"; if (audio) audio[paused ? "suspend" : "resume"](); });
  click("V", function () { cab = !cab; el("cab").style.display = cab ? "block" : "none"; });
  click("N", function () { lamps = !lamps; mark("N", lamps); });
  [["H", [330]], ["H2", [220, 277]], ["H3", [440, 554, 659]]].forEach(function (h) { el(h[0]).addEventListener("pointerdown", function () { h[1].forEach(function (f) { beep(f, 0.7); }); }); });
  [["IL", "left"], ["HZ", "both"], ["IR", "right"]].forEach(function (p) { click(p[0], function () { signal = signal === p[1] ? "" : p[1]; }); });
  var open = { DR: false, LG: false, HD: false }, bought = {}, parts = new THREE.Group(); scene.add(parts);
  function lid(w, h, d, c, x, y, z) { var m = box(w, h, d, c, x, y, z, parts); m.visible = false; return m; }
  var panels = { DR: lid(1.8, 3.4, 0.15, 0x90caf9, 2.9, 2.4, -3.8), LG: lid(2, 0.15, 3.6, 0xb0bec5, 3, 2.2, 0.5), HD: lid(3.6, 0.15, 2, 0x78909c, 0, 3.8, 6.4) };
  ["DR", "LG", "HD"].forEach(function (id) {
    if (G.type === "car") el(id).style.display = "none";
    click(id, function () { if (Math.abs(speed) > 1) return toast("আগে গাড়ি থামান"); open[id] = !open[id]; panels[id].visible = open[id]; mark(id, open[id]); beep(520, 0.15); });
  });
  click("W", function () { var on = el("wip").style.display !== "block"; el("wip").style.display = on ? "block" : "none"; mark("W", on); });
  click("RD", function () {
    if (radio) { clearInterval(radio); radio = null; } else { var n = 0; radio = setInterval(function () { if (!paused && !over) beep([262, 330, 392, 523, 392, 330][n++ % 6], 0.18); }, 320); }
    mark("RD", !!radio);
  });
  click("EYE", function () { lookBack = !lookBack; mark("EYE", lookBack); });
  click("CM", function () {
    var hidden = document.querySelectorAll("button:not(#start button), #S, #hud, #map, #bar");
    hidden.forEach(function (n) { n.style.visibility = "hidden"; });
    setTimeout(function () { hidden.forEach(function (n) { n.style.visibility = ""; }); }, 3000);
  });
  [["WF", "WIFI", 200], ["AC", "AC", 150]].forEach(function (p) {
    click(p[0], function () {
      if (bought[p[0]]) return toast(p[1] + " চালু আছে");
      if (money < p[2]) return toast("YOU DO NOT HAVE " + p[1] + " FEATURE IN YOUR BUS. দাম ৳" + p[2]);
      money -= p[2]; bought[p[0]] = true; mark(p[0], true); toast(p[1] + " কেনা হলো");
    });
  });
  click("OIL", function () {
    if (!started || over || paused || fuel > 75) return toast("তেল ৭৫%-এর নিচে নামলে নিতে পারবেন");
    var station = Math.hypot(player.position.x - gas.x, player.position.z - gas.z) < 18 && Math.abs(speed) < 2;
    var price = station ? 30 : 50;
    if (money >= price) money -= price; else if (debt === 0) debt = price; else return toast("আগের ধার শোধ হয়নি");
    fuel = station ? 100 : fuel + 25; dry = 0; beep(880, 0.2);
  });
  click("msg", function () { if (over) location.reload(); });

  var chart = el("map").getContext("2d"), mapLines = curves.map(function (c) { return c.getSpacedPoints(30); });
  function mx(x) { return 45 + x * 0.06; }
  function mz(z) { return 45 + z * 0.06; }
  function drawMap() {
    chart.clearRect(0, 0, 90, 90); chart.strokeStyle = "#eee"; chart.lineWidth = 1.5;
    mapLines.forEach(function (l) { chart.beginPath(); l.forEach(function (p) { chart.lineTo(mx(p.x), mz(p.z)); }); chart.stroke(); });
    chart.fillStyle = "#e53935"; chart.fillRect(mx(gas.x) - 2, mz(gas.z) - 2, 4, 4);
    chart.fillStyle = "#ffeb3b"; chart.beginPath(); chart.arc(mx(goal.position.x), mz(goal.position.z), 3.5, 0, 7); chart.fill();
    chart.save(); chart.translate(mx(player.position.x), mz(player.position.z)); chart.rotate(heading);
    chart.fillStyle = "#2196f3"; chart.beginPath(); chart.moveTo(0, -7); chart.lineTo(5, 5); chart.lineTo(-5, 5); chart.fill(); chart.restore();
  }

  var last = 0, frame = 0, outside = false;
  function loop(now) {
    requestAnimationFrame(loop);
    var dt = Math.min((now - last) / 1000, 0.05); last = now;
    var on = Math.floor(now / 350) % 2 === 0;
    el("IL").classList.toggle("blink", on && (signal === "left" || signal === "both"));
    el("IR").classList.toggle("blink", on && (signal === "right" || signal === "both"));
    var turn = (keys.ArrowRight ? 1 : 0) - (keys.ArrowLeft ? 1 : 0) || steer;
    if (started && !over && !paused) {
      if (keys.ArrowDown) gear = -1;
      var pedal = keys.ArrowUp || keys.ArrowDown, stopped = open.DR || open.LG || open.HD || fuel <= 0;
      if (pedal) speed += gear * 14 * dt;
      if (!pedal || keys[" "]) speed -= Math.sign(speed) * Math.min(Math.abs(speed), (keys[" "] ? 30 : 5) * dt);
      if (++frame % 6 === 0) outside = offRoad(player.position.x, player.position.z);
      var max = outside ? 9 : G.type === "car" ? 42 : 30;
      speed = stopped ? 0 : Math.max(-8, Math.min(max, speed));
      if (!sunk) {
        var stuck = bog(player.position.x, player.position.z);
        if (stuck) { hits++; sunk = now; beep(70, 0.6); toast(stuck + " পুঁতে গেছে! ৫ সেকেন্ডে রাস্তায় তোলা হবে"); }
      }
      if (sunk) { speed = 0; depth = Math.min(1.3, depth + dt); if (now - sunk > 5000) tow(); }
      fuel = Math.max(0, fuel - Math.abs(speed) * dt * 0.03);
      // the rear axle follows the heading and the body swings around it, so the front turns first
      heading += turn * 1.15 * dt * Math.max(-1, Math.min(1, speed / 8));
      var ox = rear.x, oz = rear.z;
      rear.x += Math.sin(heading) * speed * dt; rear.z -= Math.cos(heading) * speed * dt;
      var fx = rear.x + Math.sin(heading) * half, fz = rear.z - Math.cos(heading) * half, nose = half + 1.5;
      var hx = fx + Math.sin(heading) * nose * Math.sign(speed), hz = fz - Math.cos(heading) * nose * Math.sign(speed);
      var hit = speed && (solid.some(function (s) { return Math.hypot(s[0] - hx, s[1] - hz) < s[2] + 1; }) ||
                traffic.some(function (t) { return Math.hypot(t.body.position.x - hx, t.body.position.z - hz) < 3.2; }) || Math.abs(fx) > 800 || Math.abs(fz) > 720);
      if (hit) { rear.x = ox; rear.z = oz; speed = -speed * 0.2; if (now - bump > 800) { bump = now; hits++; beep(90, 0.3); } }
      traffic.forEach(function (t) {
        var next = t.u + t.dir * 11 * dt / t.c.getLength();
        if (next > 1 || next < 0) { t.dir = -t.dir; return; }
        var p = t.c.getPointAt(next), d = t.c.getTangentAt(next), x = p.x - d.z * 3 * t.dir, z = p.z + d.x * 3 * t.dir;
        if (Math.hypot(x - player.position.x, z - player.position.z) < 7) return;     // waits for the player
        t.u = next; t.body.position.set(x, 0, z); t.body.rotation.y = Math.atan2(-d.x * t.dir, -d.z * t.dir);
      });
      var at = Math.hypot(player.position.x - goal.position.x, player.position.z - goal.position.z) < 8;
      if (at && Math.abs(speed) < 2 && (!BUS || open.DR)) wait += dt; else wait = 0;
      if (wait > 1.2) {
        trips++; wait = 0; var pay = 100;
        if (BUS) { var leaving = Math.ceil(riders / 2), boarding = 3 + Math.floor(Math.random() * 6); riders = Math.min(40, riders - leaving + boarding); pay += boarding * 10; }
        money += pay; fuel = Math.min(100, fuel + 15); if (trips % 3 === 0) gems++;
        target = (target + 1) % stops.length; place(); beep(880, 0.25); toast("+৳" + pay + (BUS ? " যাত্রী উঠেছে, দরজা বন্ধ করুন" : " কাজ শেষ"));
        if (++done >= need) finish(L === 49 ? "🏆 ৫০টি ম্যাপই শেষ! আবার ১ থেকে শুরু হবে" : "✅ মিশন সফল! ম্যাপ " + (L + 2) + " খুলছে...", true);
      }
      coins.forEach(function (c) {
        c.rotation.z += 3 * dt;
        if (c.visible && Math.hypot(c.position.x - player.position.x, c.position.z - player.position.z) < 4) {
          c.visible = false; money += 10; beep(1200, 0.08); setTimeout(function () { c.visible = true; }, 30000);
        }
      });
      if (debt > 0 && money > 0) { var back = Math.min(debt, money); debt -= back; money -= back; }
      if (fuel <= 0) dry += dt; else dry = 0;
      if (dry > 8 || (fuel <= 0 && money < 30 && debt > 0)) {
        over = true; el("msg").textContent = "তেল শেষ! Game Over! স্টপ " + trips + " — আবার খেলতে চাপুন"; el("msg").style.display = "block";
      }
      clock += dt;
      if (!over && (clock > limit || hits >= maxHits)) finish("❌ মিশন ব্যর্থ: " + (clock > limit ? "সময় শেষ" : "বেশি ধাক্কা") + "। আবার চেষ্টা করতে চাপুন", false);
      if (frame % 120 === 0) { save("money", money); save("gems", gems); save("debt", debt); }
      if (audio) engine.frequency.value = 50 + Math.abs(speed) * 4;
    }
    if (over && audio) volume.gain.value = 0;
    var s = Math.sin(heading), c = -Math.cos(heading);
    player.position.set(rear.x + s * half, -depth, rear.z + c * half); player.rotation.y = -heading;
    parts.position.copy(player.position); parts.rotation.y = player.rotation.y;
    player.visible = !cab;
    var back2 = lookBack ? -1 : 1;
    if (cab) {
      camera.position.set(player.position.x + s * 4, 5, player.position.z + c * 4);
      camera.lookAt(player.position.x + s * 40 * back2, 3.5, player.position.z + c * 40 * back2);
      el("wheel").style.transform = "rotate(" + turn * 100 + "deg)";
    } else {
      camera.position.set(player.position.x - s * 24 * back2, 14, player.position.z - c * 24 * back2);
      camera.lookAt(player.position.x + s * 8 * back2, 2, player.position.z + c * 8 * back2);
    }
    var night = lamps || Math.floor(trips / 4) % 2 === 1;
    scene.background.set(night ? 0x14213d : SKY); scene.fog.color.copy(scene.background); sky.intensity = night ? 0.35 : 0.75;
    sun.position.set(player.position.x + 30, 60, player.position.z + 20); sun.target.position.copy(player.position); sun.intensity = night ? 0.15 : 0.55;
    el("GD").style.background = gear > 0 ? "#fff" : "#0008"; el("GR").style.background = gear < 0 ? "#fff" : "#0008";
    el("S").firstElementChild.style.transform = "rotate(" + steer * 120 + "deg)";
    if (grab === null) steer *= Math.max(0, 1 - 6 * dt);
    el("hud").textContent = "ম্যাপ " + (L + 1) + "/50 " + LAND + " | মিশন " + done + "/" + need + " | ⏱ " + Math.max(0, Math.ceil(limit - clock)) + "s | 💥 " + hits + "/" + maxHits + "\n🟡 " + money + " | 💎 " + gems + " | ⛽ " + Math.round(fuel) + "% | " + Math.round(Math.abs(speed) * 3) + " km/h\n" +
      (BUS ? "হলুদ স্টপে থেমে 🚪 খুলুন | যাত্রী " + riders + "/40" : "ম্যাপের হলুদ বিন্দুতে গিয়ে থামুন") + (debt ? " | ধার ৳" + debt : "") +
      (fuel <= 0 && !over ? " | তেল নিন! " + Math.ceil(8 - dry) : fuel < 20 ? " | তেল কম!" : "");
    drawMap(); renderer.render(scene, camera);
  }
  requestAnimationFrame(loop);
})();
