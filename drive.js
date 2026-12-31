/* 3D driving game: bus, truck or car. Set window.GAME before this script. */
(function () {
  var G = window.GAME || { type: "bus", title: "Bus Game" };
  var scene = new THREE.Scene();
  scene.background = new THREE.Color(0x87ceeb);
  scene.fog = new THREE.Fog(0x87ceeb, 60, 180);
  var camera = new THREE.PerspectiveCamera(70, 1, 0.1, 300);
  var renderer;
  try { renderer = new THREE.WebGLRenderer({ antialias: true }); }
  catch (e) { document.body.textContent = "এই ফোনে 3D (WebGL) চলছে না।"; return; }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  document.body.appendChild(renderer.domElement);
  function resize() {
    renderer.setSize(innerWidth, innerHeight);
    camera.aspect = innerWidth / innerHeight;
    camera.updateProjectionMatrix();
  }
  addEventListener("resize", resize); resize();
  scene.add(new THREE.HemisphereLight(0xffffff, 0x446644, 0.75));

  var sun = new THREE.DirectionalLight(0xfff2d6, 0.55);
  sun.position.set(18, 30, 12); sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  var s = sun.shadow.camera; s.left = -35; s.right = 35; s.top = 40; s.bottom = -60;
  scene.add(sun);
  renderer.shadowMap.enabled = true;
  function box(w, h, d, color, x, y, z, parent) {
    var m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshLambertMaterial({ color: color }));
    m.position.set(x, y, z); (parent || scene).add(m);
    m.castShadow = h > 0.3; m.receiveShadow = true; return m;
  }
  function grain(repeatX, repeatY) {      // asphalt / soil texture painted in code
    var c = document.createElement("canvas"); c.width = c.height = 128;
    var g = c.getContext("2d"); g.fillStyle = "#e6e6e6"; g.fillRect(0, 0, 128, 128);
    for (var i = 0; i < 2600; i++) {
      var v = 150 + Math.random() * 105 | 0;
      g.fillStyle = "rgb(" + v + "," + v + "," + v + ")"; g.fillRect(Math.random() * 128, Math.random() * 128, 2, 2);
    }
    var t = new THREE.CanvasTexture(c);
    t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(repeatX, repeatY); return t;
  }
  var ground = box(400, 0.1, 600, 0x3f8f3f, 0, -0.1, -200);
  var roadShape = new THREE.PlaneGeometry(14, 600, 1, 300);      // a ribbon that can bend
  roadShape.rotateX(-Math.PI / 2); roadShape.translate(0, 0.06, -200);
  var road = new THREE.Mesh(roadShape, new THREE.MeshLambertMaterial({ color: 0x444444 }));
  road.receiveShadow = true; road.frustumCulled = false; scene.add(road);
  var roadX = Float32Array.from({ length: roadShape.attributes.position.count }, function (_, i) { return roadShape.attributes.position.getX(i); });
  var travelled = 0, heading = 0, lane = 0;
  function curve(s) { return 14 * Math.sin(s / 45) + 4 * Math.sin(s / 19); }
  function slope(s) { return 14 / 45 * Math.cos(s / 45) + 4 / 19 * Math.cos(s / 19); }
  function sharpness(s) { return -14 / 2025 * Math.sin(s / 45) - 4 / 361 * Math.sin(s / 19); }
  function bend(z) { return curve(travelled - z) - curve(travelled) + slope(travelled) * z; }
  ground.material.map = grain(80, 120); road.material.map = grain(3, 120);
  var areas = [
    { name: "শহর", ground: 0x3f8f3f, road: 0x444444, sky: 0x87ceeb },
    { name: "গ্রাম", ground: 0x7cb342, road: 0x8d6e63, sky: 0xb3e5fc },
    { name: "মরুভূমি", ground: 0xe0b96a, road: 0x6d5f52, sky: 0xffcc80 },
    { name: "বরফ এলাকা", ground: 0xeceff1, road: 0x546e7a, sky: 0xcfd8dc },
    { name: "সমুদ্র সেতু", ground: 0x1565c0, road: 0x616161, sky: 0x90caf9, sea: true },
    { name: "বৃষ্টির পাহাড়", ground: 0x33691e, road: 0x263238, sky: 0x90a4ae, rain: true }
  ];
  var scroll = [];
  function item(mesh) { scroll.push(mesh); return mesh; }
  for (var i = 0; i < 25; i++) {
    item(box(0.25, 0.05, 4, 0xffffff, -2.3, 0.08, -i * 8));
    item(box(0.25, 0.05, 4, 0xffffff, 2.3, 0.08, -i * 8));
    var side = i % 2 ? 1 : -1, h = 3 + (i * 7) % 9;
    item(box(5, h, 5, [0xd9a066, 0xc0504d, 0x1e88e5, 0xe8d8b0, 0x8e24aa, 0x00acc1, 0xf06292, 0x7cb342][i % 8], side * 13, h / 2, -i * 8));
    var roof = new THREE.Mesh(new THREE.ConeGeometry(3.6, 2, 4), new THREE.MeshLambertMaterial({ color: [0xb71c1c, 0x4e342e, 0x1a237e, 0x1b5e20][(i * 3) % 4] }));
    roof.position.set(side * 13, h + 1, -i * 8); roof.rotation.y = Math.PI / 4; scene.add(roof); item(roof);
    item(box(0.12, 1.8, 1.1, 0x5d4037, side * 10.42, 0.9, -i * 8));
    item(box(0.4, 1.6, 0.4, 0x6d4c41, -side * 9.5, 0.8, -i * 8));
    var crown = new THREE.Mesh(new THREE.SphereGeometry(1.5, 8, 6), new THREE.MeshLambertMaterial({ color: 0x2e7d32 }));
    crown.position.set(-side * 9.5, 2.6, -i * 8); scene.add(crown); item(crown);
    for (var f = 1; f < h - 1; f += 1.6) item(box(0.1, 0.8, 3.6, 0x263238, side * 10.45, f + 0.4, -i * 8));
    item(box(1.6, 0.25, 8, 0xb0bec5, side * 7.8, 0.12, -i * 8));
  }
  function vehicle(type, color) {
    var v = new THREE.Group();
    if (type === "bike") {
      box(0.5, 0.6, 2, color, 0, 0.9, 0, v);
      box(0.7, 1.1, 0.5, 0x263238, 0, 1.75, 0.2, v);
      box(0.6, 0.6, 0.6, 0xffcc80, 0, 2.6, 0.1, v);
      [-1, 1].forEach(function (z) { box(0.3, 0.9, 0.9, 0x111111, 0, 0.45, z, v); });
      scene.add(v); return v;
    }
    var len = type === "car" ? 4 : 7, high = type === "car" ? 1 : 2.6;
    if (type === "truck") {
      box(2.6, 2, 2, color, 0, 1.6, -2.5, v);
      box(2.7, 2.6, 4.6, 0xcccccc, 0, 1.9, 1, v);
    } else {
      box(2.6, high, len, color, 0, high / 2 + 0.6, 0, v);
      box(2.65, high * 0.3, len * 0.8, 0x223344, 0, high * 0.75 + 0.6, 0, v);
      if (type === "car") box(2, 0.7, 2, color, 0, 1.95, 0.3, v);
      if (type === "bus") {
        box(2.7, 0.18, len + 0.1, 0xffe082, 0, high + 0.65, 0, v);
        box(2.66, 0.25, len + 0.02, 0xc62828, 0, 1.45, 0, v);
        for (var w = -2; w <= 2; w++) box(2.7, high * 0.32, 0.14, color, 0, high * 0.75 + 0.6, w * 1.2, v);
        [-1.34, 1.34].forEach(function (x) {
          [[0xffffff, 0.6], [0xc62828, 1.5], [0x37474f, 2.4]].forEach(function (s) {
            box(0.04, 0.35, 3, s[0], x, 1.5, s[1] - 1.8, v).rotation.x = -0.45;
          });
        });
        box(2.3, 1.3, 0.05, 0x223344, 0, 2.4, -len / 2 - 0.02, v);
        [-1.6, 1.6].forEach(function (x) { box(0.2, 0.7, 0.3, 0x111111, x, 2.3, -len / 2, v); });
        [-0.8, 0.8].forEach(function (x) { box(0.45, 0.25, 0.05, 0xfff59d, x, 1, -len / 2 - 0.03, v); });
      }
      box(2.1, high * 0.3, 0.05, 0x223344, 0, high * 0.75 + 0.6, len / 2 + 0.02, v);
      [-0.9, 0.9].forEach(function (x) { box(0.4, 0.3, 0.05, 0xdd1111, x, 0.95, len / 2 + 0.03, v); });
    }
    [-1.3, 1.3].forEach(function (x) {
      [-len * 0.32, len * 0.32].forEach(function (z) { box(0.4, 1, 1, 0x111111, x, 0.5, z, v); });
    });
    scene.add(v); return v;
  }
  var model = null, fuel = 100;
  function dress(group, color) {      // swap the box bus for the 3D model, painted in the chosen colour
    if (!model) return;
    var size = new THREE.Box3().setFromObject(group).getSize(new THREE.Vector3());
    var m = model.clone(true), s = new THREE.Box3().setFromObject(m).getSize(new THREE.Vector3());
    m.rotation.y = (s.x > s.z ? Math.PI / 2 : 0) + Math.PI;
    var turned = new THREE.Box3().setFromObject(m).getSize(new THREE.Vector3());
    m.scale.multiplyScalar(size.x / turned.x);
    var box = new THREE.Box3().setFromObject(m), c = box.getCenter(new THREE.Vector3());
    m.position.set(group.position.x - c.x, -box.min.y, group.position.z - c.z);
    m.position.sub(group.position);
    m.traverse(function (o) {
      if (!o.isMesh) return;
      o.castShadow = true;
      o.material = o.material.clone();
      o.material.metalness = 0.1;
      var k = o.material.color;
      if (k.r > 0.15 && k.g < k.r * 0.4 && k.b < k.r * 0.4) k.setHex(color);
    });
    while (group.children.length) group.remove(group.children[0]);
    group.add(m);
  }
  var racing = G.type === "car" || G.type === "bike";
  var player = vehicle(G.type, G.type === "truck" ? 0x1565c0 : racing ? 0xd32f2f : G.type === "bike" ? 0x00897b : 0xf9a825);
  var traffic = [0, 1, 2, 3].map(function (n) {
    var c = vehicle(["car", "bus", "truck", "car"][n], [0x7b1fa2, 0x00897b, 0xf9a825, 0x5d4037][n]);
    c.position.set([-4.6, 0, 4.6][n % 3], 0, -40 - n * 35); return c;
  });
  for (var p = 0; p < 50; p++) {
    var sx = p % 2 ? 7.1 : -7.1, pz = -Math.floor(p / 2) * 8;
    item(box(0.3, 0.6, 2, p % 4 < 2 ? 0xfdd835 : 0x212121, sx, 0.3, pz));
    item(box(0.08, 0.3, 8, 0xb0bec5, sx, 0.75, pz));
    if (p % 8 < 2) {
      item(box(0.15, 6, 0.15, 0x78909c, sx * 1.12, 3, pz));
      item(box(1.6, 0.12, 0.3, 0xfff59d, sx * 1.02, 6, pz));
    }
  }
  for (var m = 0; m < 12; m++) {
    var hill = new THREE.Mesh(new THREE.ConeGeometry(22, 18 + m % 4 * 6, 7), new THREE.MeshLambertMaterial({ color: 0x546e7a }));
    hill.position.set((m % 2 ? 1 : -1) * (45 + m % 3 * 8), 8, -40 - Math.floor(m / 2) * 30); scene.add(hill);
  }
  var rain = [];
  for (var r = 0; r < 120; r++) rain.push(box(0.03, 0.8, 0.03, 0xdce9f5, Math.random() * 24 - 12, Math.random() * 14, -Math.random() * 50));
  rain.forEach(function (d) { d.visible = false; });
  var cab = false;
  document.getElementById("V").addEventListener("click", function () {
    cab = !cab; document.getElementById("cab").style.display = cab ? "block" : "none";
  });
  Array.prototype.forEach.call(document.querySelectorAll("#start [data-a]"), function (b) {
    b.addEventListener("click", function () { startArea = +b.dataset.a; area = areas[startArea]; });
  });
  var goal = box(4, 0.2, 9, 0xffee00, 4.6, 0.15, -120);
  var people = [0, 1, 2].map(function (n) { return box(0.5, 1.6, 0.4, [0x1e88e5, 0xe91e63, 0x43a047][n], 7.8, 1, -120); });
  var coins = [0, 1, 2, 3].map(function (n) {
    var c = new THREE.Mesh(new THREE.CylinderGeometry(0.7, 0.7, 0.2, 16), new THREE.MeshLambertMaterial({ color: 0xffc107 }));
    c.rotation.x = Math.PI / 2; c.position.set([-4.6, 0, 4.6][n % 3], 1.2, -25 - n * 45); scene.add(c); return c;
  });
  var paint = 0xf9a825;
  if (window.BUS_MODEL && THREE.GLTFLoader) {
    var bytes = Uint8Array.from(atob(window.BUS_MODEL), function (c) { return c.charCodeAt(0); });
    new THREE.GLTFLoader().parse(bytes.buffer, "", function (g) {
      model = g.scene; dress(player, paint);
      var fill = new THREE.DirectionalLight(0xffffff, 0.35); fill.position.set(8, 6, 20); scene.add(fill);
    }, function (e) { console.warn("bus model", e); });    // the box bus stays if this fails
  }
  var area = areas[0], startArea = 0, money = 0, trips = 0, riders = 0, started = false, audio, engine, volume;
  function sound() {
    try {
      audio = new (window.AudioContext || window.webkitAudioContext)();
      engine = audio.createOscillator(); volume = audio.createGain();
      engine.type = "sawtooth"; volume.gain.value = 0.02;
      engine.connect(volume); volume.connect(audio.destination); engine.start();
    } catch (e) { audio = null; }
  }
  function beep(freq, time) {
    if (!audio) return;
    var o = audio.createOscillator(), g = audio.createGain();
    o.frequency.value = freq; g.gain.value = 0.15; o.connect(g); g.connect(audio.destination);
    o.start(); o.stop(audio.currentTime + time);
  }
  document.getElementById("H").addEventListener("pointerdown", function () { beep(330, 0.5); });
  Array.prototype.forEach.call(document.querySelectorAll("#start [data-c]"), function (b) {
    b.addEventListener("click", function () {
      var old = player.position.clone();
      scene.remove(player); player = vehicle(G.type, +b.dataset.c); player.position.copy(old); paint = +b.dataset.c; dress(player, paint);
    });
  });
  document.getElementById("go").addEventListener("click", function () {
    started = true; document.getElementById("start").style.display = "none"; sound();
  });

  var hud = document.getElementById("hud"), msg = document.getElementById("msg");
  var keys = {}, speed = 0, score = 0, debt = 0, dry = 0, wait = 0, hurt = 0, over = false;
  var best = 0;
  try { best = +localStorage.getItem("best") || 0; } catch (e) {}
  [["L", "ArrowLeft"], ["R", "ArrowRight"], ["B", " "], ["A", "ArrowUp"]].forEach(function (p) {
    var el = document.getElementById(p[0]);
    el.addEventListener("pointerdown", function (e) { e.preventDefault(); el.setPointerCapture(e.pointerId); keys[p[1]] = 1; });
    ["pointerup", "pointercancel", "lostpointercapture"].forEach(function (n) {
      el.addEventListener(n, function () { keys[p[1]] = 0; });
    });
  });
  var steer = 0, gear = 1, paused = false, signal = "", lamps = false, el = function (i) { return document.getElementById(i); };
  var pad = el("S"), grab = null;
  // hold the left side of the wheel to turn left, the right side to turn right; slide to adjust
  function aim(e) { var r = pad.getBoundingClientRect(); steer = Math.max(-1, Math.min(1, (e.clientX - r.left - r.width / 2) / (r.width * 0.35))); }
  pad.addEventListener("pointerdown", function (e) { e.preventDefault(); pad.setPointerCapture(e.pointerId); grab = 1; aim(e); });
  pad.addEventListener("pointermove", function (e) { if (grab !== null) aim(e); });
  ["pointerup", "pointercancel", "lostpointercapture"].forEach(function (n) { pad.addEventListener(n, function () { grab = null; }); });
  el("T").addEventListener("click", function () {
    var arrows = el("L").style.display === "none";
    el("L").style.display = el("R").style.display = arrows ? "block" : "none";
    pad.style.display = arrows ? "none" : "block"; grab = null; steer = 0;
  });
  el("GD").addEventListener("click", function () { gear = 1; });
  el("GR").addEventListener("click", function () { gear = -1; });
  el("P").addEventListener("click", function () {
    paused = !paused; el("P").textContent = paused ? "▶" : "⏸";
    if (audio) { if (paused) audio.suspend(); else audio.resume(); }
  });
  el("N").addEventListener("click", function () { lamps = !lamps; });
  el("H2").addEventListener("pointerdown", function () { beep(220, 0.8); beep(277, 0.8); });
  [["IL", "left"], ["HZ", "both"], ["IR", "right"]].forEach(function (p) {
    el(p[0]).addEventListener("click", function () { signal = signal === p[1] ? "" : p[1]; });
  });
  addEventListener("keydown", function (e) { keys[e.key] = 1; });
  addEventListener("keyup", function (e) { keys[e.key] = 0; });
  document.getElementById("OIL").addEventListener("click", function () {
    if (!started || over || paused || fuel > 75) return;
    if (money >= 50) money -= 50;          // pay with coins
    else if (debt === 0) debt = 50;        // no coins: borrow once, repaid from later earnings
    else return;
    fuel += 25; dry = 0; beep(880, 0.2);
  });
  var open = { DR: false, LG: false, HD: false }, owned = {}, radio = null, lookBack = false, toastTimer;
  function doorOpen() { return open.DR || open.LG || open.HD; }
  function toast(text) {
    el("toast").textContent = text; el("toast").style.display = "block";
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { el("toast").style.display = "none"; }, 2500);
  }
  var parts = new THREE.Group(); scene.add(parts);      // door, luggage lid and engine hood
  function lid(w, h, d, color, x, y, z) { var m = box(w, h, d, color, x, y, z, parts); m.visible = false; return m; }
  var panels = { DR: lid(1.1, 2.4, 0.1, 0x90caf9, 2.1, 1.6, -2.4), LG: lid(1.4, 0.1, 2.4, 0xb0bec5, 2.2, 1.5, 0.3), HD: lid(2.4, 0.1, 1.3, 0x78909c, 0, 2.3, 4.3) };
  ["DR", "LG", "HD"].forEach(function (id) {
    if (racing) el(id).style.display = "none";
    el(id).addEventListener("click", function () {
      if (Math.abs(speed) > 1) return toast("আগে গাড়ি থামান");
      open[id] = !open[id]; panels[id].visible = open[id]; el(id).classList.toggle("on", open[id]); beep(520, 0.15);
    });
  });
  el("W").addEventListener("click", function () {
    var on = el("wip").style.display !== "block"; el("wip").style.display = on ? "block" : "none"; el("W").classList.toggle("on", on);
  });
  el("RD").addEventListener("click", function () {
    if (radio) { clearInterval(radio); radio = null; }
    else { var n = 0; radio = setInterval(function () { if (!paused && !over) beep([262, 330, 392, 523, 392, 330][n++ % 6], 0.18); }, 320); }
    el("RD").classList.toggle("on", !!radio);
  });
  el("H3").addEventListener("pointerdown", function () { beep(440, 0.9); beep(554, 0.9); beep(659, 0.9); });
  el("EYE").addEventListener("click", function () { lookBack = !lookBack; el("EYE").classList.toggle("on", lookBack); });
  el("CM").addEventListener("click", function () {      // a clean view for a phone screenshot
    var hidden = document.querySelectorAll("button:not(#start button), #S, #hud, #map, #bar");
    hidden.forEach(function (n) { n.style.visibility = "hidden"; });
    setTimeout(function () { hidden.forEach(function (n) { n.style.visibility = ""; }); }, 3000);
  });
  [["WF", "Wi-Fi", 200], ["AC", "AC", 150]].forEach(function (p) {
    el(p[0]).addEventListener("click", function () {
      if (owned[p[0]]) return toast(p[1] + " চালু আছে");
      if (money < p[2]) return toast("YOU DO NOT HAVE " + p[1].toUpperCase() + " FEATURE IN YOUR BUS. দাম ৳" + p[2]);
      money -= p[2]; owned[p[0]] = true; el(p[0]).classList.add("on"); toast(p[1] + " কেনা হলো");
    });
  });
  var chart = el("map").getContext("2d");
  function drawMap() {
    chart.clearRect(0, 0, 90, 90); chart.strokeStyle = "#ddd"; chart.lineWidth = 7; chart.beginPath();
    for (var d = 0; d <= 140; d += 7) chart.lineTo(45 + bend(-d) * 0.8, 70 - d * 0.45);
    chart.stroke(); chart.fillStyle = "#f44";
    traffic.forEach(function (c) { if (c.position.z < 0 && c.position.z > -140) chart.fillRect(43 + (bend(c.position.z) + c.position.x) * 0.8, 70 + c.position.z * 0.45, 4, 4); });
    chart.fillStyle = "#ffeb3b"; chart.fillRect(42 + lane * 0.8, 68, 6, 9);
  }
  function draw() {      // bend the world only while drawing, so the game logic stays in straight lanes
    var moved = scroll.concat(traffic, coins, people, [goal]).map(function (o) {
      var x = o.position.x, turn = o.rotation.y, z = o.position.z;
      o.position.x = x + bend(z);
      if (o.rotation.x === 0) o.rotation.y = turn - Math.atan(slope(travelled - z) - slope(travelled));
      return [o, x, turn];
    });
    var at = roadShape.attributes.position;
    for (var i = 0; i < at.count; i++) at.setX(i, roadX[i] + bend(at.getZ(i)));
    at.needsUpdate = true;
    parts.position.copy(player.position); parts.rotation.y = player.rotation.y;
    drawMap();
    renderer.render(scene, camera);
    moved.forEach(function (m) { m[0].position.x = m[1]; m[0].rotation.y = m[2]; });
  }
  msg.addEventListener("click", function () { if (over) location.reload(); });

  var last = 0;
  function loop(now) {
    requestAnimationFrame(loop);
    var dt = Math.min((now - last) / 1000, 0.05); last = now;
    var on = Math.floor(now / 350) % 2 === 0;
    el("IL").classList.toggle("blink", on && (signal === "left" || signal === "both"));
    el("IR").classList.toggle("blink", on && (signal === "right" || signal === "both"));
    if (started && !over && !paused) {
      var max = racing ? 45 : 30;
      if (keys.ArrowDown) gear = -1;
      else if (keys.ArrowUp) gear = gear || 1;
      var gas = keys.ArrowUp || keys.ArrowDown, drag = keys[" "] ? 30 : 5;
      if (gas) speed += gear * 14 * dt;
      if (!gas || keys[" "]) speed -= Math.sign(speed) * Math.min(Math.abs(speed), drag * dt);
      speed = Math.max(-8, Math.min(max, speed));
      fuel = Math.max(0, fuel - Math.abs(speed) * dt * 0.04);
      var turn = (keys.ArrowRight ? 1 : 0) - (keys.ArrowLeft ? 1 : 0) || steer;
      el("GD").style.background = gear > 0 ? "#fff" : "#0008";
      el("GR").style.background = gear < 0 ? "#fff" : "#0008";
      if (doorOpen() ) speed = 0;
      heading += turn * 1.3 * dt * Math.max(-1, Math.min(1, speed / 6)) - sharpness(travelled) * speed * dt;
      if (!turn) heading -= heading * 0.4 * dt;
      heading = Math.max(-0.6, Math.min(0.6, heading));
      lane += Math.sin(heading) * speed * dt;
      if (Math.abs(lane) > 5.5) { lane = Math.sign(lane) * 5.5; heading *= 0.9; speed *= 1 - 0.8 * dt; }   // scraping the barrier
      travelled += speed * dt;
      var half = G.type === "bike" ? 1 : G.type === "car" ? 2 : 2.8;    // the pivot is at the rear axle
      player.position.x = lane + half * Math.sin(heading);
      player.position.z = half * (1 - Math.cos(heading));
      player.rotation.y = -heading;
      [ground, road].forEach(function (o) {
        var t = o.material.map; t.offset.y = (t.offset.y + speed * dt * t.repeat.y / 600) % 1;
      });
      scroll.forEach(function (m) { m.position.z += speed * dt; if (m.position.z > 16) m.position.z -= 200; else if (m.position.z < -184) m.position.z += 200; });
      hurt -= dt;
      traffic.forEach(function (c) {
        c.position.z += (speed - 10) * dt;
        if (c.position.z > 20 || c.position.z < -220) {
          c.position.z = -150 - Math.random() * 60;
          c.position.x = [-4.6, 0, 4.6][Math.random() * 3 | 0];
        }
        var reach = racing ? 4 : 5.5;
        if (hurt <= 0 && Math.abs(c.position.z) < reach && Math.abs(c.position.x - player.position.x) < 2.4) {
          hurt = 2; speed = 0; beep(90, 0.4);
        }
      });
      goal.position.z += speed * dt;
      var inside = Math.abs(goal.position.z) < 5 && Math.abs(goal.position.x - player.position.x) < 2;
      if (inside && (racing || Math.abs(speed) < 2) && (G.type !== "bus" || open.DR)) wait += dt; else wait = 0;
      if (wait > (racing ? 0 : 1.2)) {
        score += racing ? 1 : 10; money += 50; trips++;
        if (G.type === "bus") {          // some passengers leave, new ones board and pay
          var leaving = Math.ceil(riders / 2), boarding = 3 + Math.floor(Math.random() * 6);
          riders = Math.min(40, riders - leaving + boarding); money += boarding * 10;
          var litres = Math.min(100 - fuel, money / 2);      // fill up at the stop, ৳2 per 1%
          fuel += litres; money -= Math.round(litres * 2);
        } else fuel = Math.min(100, fuel + 40);
        beep(880, 0.2); wait = 0; goal.position.z = -160;
        goal.position.x = [-4.6, 4.6][Math.random() * 2 | 0];
      }
      if (goal.position.z > 20) goal.position.z = -160;
      people.forEach(function (m, n) {
        m.visible = G.type === "bus";
        m.position.set(goal.position.x > 0 ? 7.8 : -7.8, 1, goal.position.z - 2 + n * 2);
      });
      coins.forEach(function (c) {
        c.position.z += speed * dt; c.rotation.z += 3 * dt;
        var got = Math.abs(c.position.z) < 3 && Math.abs(c.position.x - player.position.x) < 1.8;
        if (got) { money += 10; beep(1200, 0.08); }
        if (got || c.position.z > 20) { c.position.z = -170 - Math.random() * 40; c.position.x = [-4.6, 0, 4.6][Math.random() * 3 | 0]; }
      });
      var night = lamps || Math.floor(trips / 3) % 2 === 1;   // evening after every third stop
      area = areas[(startArea + Math.floor(trips / 2)) % areas.length];   // a new road after every second stop
      ground.material.color.set(area.ground); road.material.color.set(area.road);
      scene.background.set(night ? 0x14213d : area.sky); scene.fog.color.copy(scene.background);
      scroll.forEach(function (o) { if (Math.abs(o.position.x) > 8.5) o.visible = !area.sea; });
      rain.forEach(function (d) {
        d.visible = !!area.rain; d.position.y -= 22 * dt; if (d.position.y < 0) d.position.y += 14;
      });
      if (wait > 0 && G.type === "bus") people.forEach(function (q) {
        q.position.x += (player.position.x + 1.6 - q.position.x) * Math.min(wait, 1);
      });
      if (audio) engine.frequency.value = 50 + Math.abs(speed) * 4;
      if (debt > 0 && money > 0) { var pay = Math.min(debt, money); debt -= pay; money -= pay; }
      // an empty tank leaves 8 seconds to buy or borrow, if that is still possible
      if (fuel <= 0) { speed = 0; dry += dt; } else dry = 0;
      if (fuel <= 0 && (dry > 8 || (money < 50 && debt > 0))) {
        over = true;
        best = Math.max(best, score);
        try { localStorage.setItem("best", best); } catch (e) {}
        speed = 0;
        msg.textContent = "তেল শেষ! Game Over! Score " + score + " — আবার খেলতে চাপুন";
        msg.style.display = "block";
      }
    }
    var task = G.type === "bus" ? "হলুদ স্টপে থেমে 🚪 দরজা খুলুন" : G.type === "truck" ? "হলুদ জায়গায় মাল নামান" : "হলুদ বোনাস ধরুন";
    hud.textContent = area.name + " | ৳" + money + " | Score " + score + " | Best " + best + " | ⛽ " + Math.round(fuel) + "% | " + Math.round(speed * 3) + " km/h\n" + task + (G.type === "bus" ? " | যাত্রী " + riders + "/40" : "") + (debt ? " | ধার ৳" + debt : "") + (fuel <= 0 && !over ? " | তেল শেষ! " + Math.ceil(8 - dry) + " সেকেন্ডে তেল নিন" : fuel < 20 ? " | তেল কম!" : "");
    player.visible = hurt <= 0 || Math.floor(now / 100) % 2 === 0;
    if (cab && !over) {
      player.visible = false;
      camera.position.set(player.position.x - 0.5, 3.4, lookBack ? 4 : -3.6);
      camera.lookAt(player.position.x - 0.5 + Math.sin(heading) * 26 * (lookBack ? -1 : 1), 2.6, lookBack ? 30 : -30);
      document.getElementById("wheel").style.transform = "rotate(" + ((keys.ArrowRight ? 1 : 0) - (keys.ArrowLeft ? 1 : 0) || steer) * 100 + "deg)";
    } else {
      camera.position.set(player.position.x * 0.6, 8, lookBack ? -16 : 13);
      camera.lookAt(player.position.x * 0.6, 1, lookBack ? 6 : -10);
    }
    el("S").firstElementChild.style.transform = "rotate(" + steer * 120 + "deg)";
    if (grab === null) steer *= Math.max(0, 1 - 6 * dt);   // the wheel returns to centre
    if (over && audio) volume.gain.value = 0;
    draw();
  }
  requestAnimationFrame(loop);
})();
