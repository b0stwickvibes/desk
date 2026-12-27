// Inside a tower: one worker at a desk with two monitors, a window onto the bay, a wall clock and a results wall.
// The room is the same for every tower; the colour, the desk prop and what the screens say change with the bot.
// Nothing in here knows about the data: main.js hands it canvases to show and a pose to hold.
import * as THREE from 'three';

const std = (color, extra = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.7, flatShading: true, ...extra });
const glow = (color, k = 1) => new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(k), toneMapped: false });

function mesh(geo, mat, x, y, z, parent) {
  const m = new THREE.Mesh(geo, mat);
  m.position.set(x, y, z);
  parent.add(m);
  return m;
}

/** A canvas that is also a texture: main.js draws on it, then calls refresh(). */
function screen(w, h) {
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 8;
  return { canvas, texture, refresh: () => (texture.needsUpdate = true) };
}

const MON = { w: 1.9, h: 1.1875 }; // 16:10, as the 1024x640 canvases
const WALL = { w: 4.8, h: 3 }; // as the 1280x800 canvas

export function createRoom({ reducedMotion }) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0b0720);
  const camera = new THREE.PerspectiveCamera(50, 1, 0.1, 80);
  const picks = [];
  const pickable = (o, id) => {
    o.userData.pick = id;
    picks.push(o);
    return o;
  };

  scene.add(new THREE.HemisphereLight(0xd9ccff, 0x2a1c58, 2.4));
  const key = new THREE.DirectionalLight(0xffc8a0, 1.7);
  key.position.set(-2, 5, 4);
  scene.add(key);

  // ---- shell ----
  const wallMat = std(0x2c2260);
  const floor = mesh(new THREE.PlaneGeometry(13, 11), std(0x1d1542, { roughness: 0.45, metalness: 0.2 }), 0, 0, 0.5, scene);
  floor.rotation.x = -Math.PI / 2;
  mesh(new THREE.PlaneGeometry(13, 11), std(0x100a26), 0, 4.3, 0.5, scene).rotation.x = Math.PI / 2;
  mesh(new THREE.PlaneGeometry(13, 4.3), wallMat, 0, 2.15, -4, scene);
  mesh(new THREE.PlaneGeometry(11, 4.3), wallMat, -6.5, 2.15, 0.5, scene).rotation.y = Math.PI / 2;
  mesh(new THREE.PlaneGeometry(11, 4.3), wallMat, 6.5, 2.15, 0.5, scene).rotation.y = -Math.PI / 2;
  mesh(new THREE.PlaneGeometry(13, 4.3), wallMat, 0, 2.15, 6, scene).rotation.y = Math.PI;

  // the tower's own colour runs round the room as light strips
  const trim = glow(0x52e5ff, 1);
  for (const x of [-6.45, 6.45]) mesh(new THREE.BoxGeometry(0.05, 0.05, 10), trim, x, 0.06, 1, scene);
  mesh(new THREE.BoxGeometry(13, 0.05, 0.05), trim, 0, 4.22, -3.95, scene);
  mesh(new THREE.BoxGeometry(13, 0.05, 0.05), trim, 0, 0.06, -3.95, scene);
  const rug = mesh(new THREE.TorusGeometry(2.7, 0.035, 6, 72), trim, 0, 0.02, -1.1, scene);
  rug.rotation.x = Math.PI / 2;
  mesh(new THREE.CircleGeometry(2.7, 48), std(0x1a123a), 0, 0.012, -1.1, scene).rotation.x = -Math.PI / 2;

  // ---- the window onto the bay: the city itself, drawn from this tower ----
  const WIN = { w: 7.4, h: 2.2, y: 2.3 };
  const windowMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
  pickable(mesh(new THREE.PlaneGeometry(WIN.w, WIN.h), windowMat, 0, WIN.y, -3.97, scene), 'window');
  const frame = std(0x2a2058, { metalness: 0.4, roughness: 0.4 });
  for (const x of [-WIN.w / 2, -WIN.w / 6, WIN.w / 6, WIN.w / 2]) mesh(new THREE.BoxGeometry(0.07, WIN.h + 0.1, 0.08), frame, x, WIN.y, -3.93, scene);
  for (const y of [WIN.y - WIN.h / 2, WIN.y + WIN.h / 2]) mesh(new THREE.BoxGeometry(WIN.w + 0.14, 0.07, 0.08), frame, 0, y, -3.93, scene);
  mesh(new THREE.BoxGeometry(WIN.w + 0.3, 0.06, 0.22), frame, 0, WIN.y - WIN.h / 2 - 0.05, -3.86, scene);

  // ---- wall clock, above the window: shows the time the day's last log line was written ----
  const clock = screen(256, 256);
  pickable(mesh(new THREE.CircleGeometry(0.34, 40), new THREE.MeshBasicMaterial({ map: clock.texture, toneMapped: false }), 0, 3.82, -3.95, scene), 'clock');
  mesh(new THREE.TorusGeometry(0.35, 0.02, 6, 48), trim, 0, 3.82, -3.94, scene);

  // ---- desk ----
  const deskMat = std(0x2b2156, { metalness: 0.3, roughness: 0.5 });
  mesh(new THREE.BoxGeometry(4.7, 0.08, 1.35), deskMat, 0, 0.95, -1.95, scene);
  mesh(new THREE.BoxGeometry(4.7, 0.03, 0.03), trim, 0, 0.95, -1.27, scene);
  for (const x of [-2.2, 2.2]) mesh(new THREE.BoxGeometry(0.08, 0.92, 1.2), deskMat, x, 0.46, -1.95, scene);
  mesh(new THREE.BoxGeometry(0.95, 0.025, 0.3), std(0x15102e), -0.05, 1.0, -1.62, scene); // keys

  const monitors = {};
  for (const [id, x, turn] of [['scanner', -1.08, 0.2], ['chart', 1.08, -0.2]]) {
    const g = new THREE.Group();
    g.position.set(x, 1.72, -2.28);
    g.rotation.y = turn;
    const s = screen(1024, 640);
    mesh(new THREE.BoxGeometry(MON.w + 0.1, MON.h + 0.1, 0.06), std(0x0d0a22), 0, 0, -0.04, g);
    pickable(mesh(new THREE.PlaneGeometry(MON.w, MON.h), new THREE.MeshBasicMaterial({ map: s.texture, toneMapped: false }), 0, 0, 0, g), id);
    mesh(new THREE.CylinderGeometry(0.04, 0.05, 0.2, 8), std(0x0d0a22), 0, -MON.h / 2 - 0.1, -0.05, g);
    mesh(new THREE.CylinderGeometry(0.2, 0.22, 0.03, 16), std(0x0d0a22), 0, -MON.h / 2 - 0.19, -0.05, g);
    scene.add(g);
    monitors[id] = { g, ...s };
  }

  // the desk button: pressing it replays the day's recorded decision
  const button = new THREE.Group();
  button.position.set(0.72, 0.99, -1.55);
  mesh(new THREE.CylinderGeometry(0.2, 0.22, 0.05, 6), std(0x0d0a22), 0, 0.025, 0, button);
  const cap = mesh(new THREE.CylinderGeometry(0.13, 0.15, 0.08, 20), glow(0xffa63d, 1.1), 0, 0.09, 0, button);
  pickable(mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.3, 8), new THREE.MeshBasicMaterial({ visible: false }), 0, 0.12, 0, button), 'button');
  scene.add(button);

  // ---- the desk prop: what this desk is about ----
  const props = new THREE.Group();
  props.position.set(-0.95, 0.99, -1.5);
  scene.add(props);
  // dip desk: a rail from 0 to 1 with the buy and sell lines marked, and a rider at the day's reading
  const rail = new THREE.Group();
  mesh(new THREE.BoxGeometry(0.9, 0.035, 0.07), std(0x40356e), 0, 0.05, 0, rail);
  mesh(new THREE.BoxGeometry(0.18, 0.04, 0.075), glow(0x6ee7b0, 0.9), -0.36, 0.052, 0, rail); // under 0.20: buy
  mesh(new THREE.BoxGeometry(0.18, 0.04, 0.075), glow(0xff9a4a, 0.9), 0.36, 0.052, 0, rail); // over 0.80: sell
  const rider = mesh(new THREE.ConeGeometry(0.055, 0.14, 4), glow(0xffffff, 1.2), 0, 0.16, 0, rail);
  rider.rotation.x = Math.PI;
  // calendar desk: five blocks, one for each day of the month-end window; lit while held
  const five = new THREE.Group();
  const fiveMats = [];
  for (let i = 0; i < 5; i++) {
    const m = glow(0x40356e);
    fiveMats.push(m);
    mesh(new THREE.BoxGeometry(0.14, 0.16, 0.1), m, -0.36 + i * 0.18, 0.1, 0, five);
  }
  mesh(new THREE.BoxGeometry(0.98, 0.02, 0.16), std(0x15102e), 0, 0.01, 0, five);
  // sizing desk: a glass tube filled to the target share of the book, with a ring at each quarter
  const tube = new THREE.Group();
  mesh(new THREE.CylinderGeometry(0.11, 0.11, 0.6, 20, 1, true), new THREE.MeshBasicMaterial({ color: 0x8fb4ff, transparent: true, opacity: 0.14, side: THREE.DoubleSide, depthWrite: false }), 0, 0.32, 0, tube);
  const fill = mesh(new THREE.CylinderGeometry(0.085, 0.085, 1, 20), glow(0xffd59a, 0.95), 0, 0.02, 0, tube);
  for (let i = 0; i <= 4; i++) mesh(new THREE.TorusGeometry(0.115, i % 4 ? 0.006 : 0.012, 4, 24), trim, 0, 0.02 + 0.15 * i, 0, tube).rotation.x = Math.PI / 2;
  props.add(rail, five, tube);

  // ---- the worker: a harbour clerk with a lantern for a head, a peaked cap and a headset ----
  const worker = new THREE.Group();
  worker.position.set(0, 0, -0.72);
  scene.add(worker);
  mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.07, 16), std(0x0d0a22), 0, 0.62, 0, worker); // stool
  mesh(new THREE.CylinderGeometry(0.04, 0.04, 0.6, 8), std(0x40356e, { metalness: 0.6 }), 0, 0.31, 0, worker);
  mesh(new THREE.CylinderGeometry(0.26, 0.3, 0.04, 16), std(0x0d0a22), 0, 0.02, 0, worker);
  const torso = new THREE.Group();
  torso.position.y = 0.66;
  worker.add(torso);
  const coat = std(0x2c3f7a, { roughness: 0.8 });
  mesh(new THREE.CylinderGeometry(0.25, 0.34, 0.62, 10), coat, 0, 0.33, 0, torso);
  mesh(new THREE.CylinderGeometry(0.19, 0.25, 0.1, 10), coat, 0, 0.68, 0, torso);
  const collar = mesh(new THREE.TorusGeometry(0.17, 0.03, 6, 20), trim, 0, 0.74, 0, torso);
  collar.rotation.x = Math.PI / 2;
  const head = new THREE.Group();
  head.position.y = 0.94;
  torso.add(head);
  const lampMat = glow(0xffd59a, 1.2);
  mesh(new THREE.CylinderGeometry(0.2, 0.17, 0.3, 6), lampMat, 0, 0, 0, head); // the lantern
  for (let i = 0; i < 6; i++) {
    const a = (i / 6) * Math.PI * 2 + Math.PI / 6;
    mesh(new THREE.BoxGeometry(0.022, 0.32, 0.022), std(0x0d0a22), Math.sin(a) * 0.195, 0, Math.cos(a) * 0.195, head);
  }
  mesh(new THREE.CylinderGeometry(0.21, 0.21, 0.035, 6), std(0x0d0a22), 0, -0.16, 0, head);
  mesh(new THREE.CylinderGeometry(0.13, 0.23, 0.11, 6), coat, 0, 0.2, 0, head); // cap
  mesh(new THREE.BoxGeometry(0.3, 0.02, 0.16), std(0x0d0a22), 0, 0.155, -0.24, head); // peak, toward the screens
  // headset: a band over the cap, a cup on each side, a boom with a small lamp
  const band = mesh(new THREE.TorusGeometry(0.245, 0.02, 6, 20, Math.PI), std(0x0d0a22), 0, 0.02, 0, head);
  band.scale.y = 1.12;
  for (const sx of [-1, 1]) mesh(new THREE.CylinderGeometry(0.075, 0.075, 0.06, 12), std(0x0d0a22), sx * 0.25, 0, 0, head).rotation.z = Math.PI / 2;
  const boom = mesh(new THREE.CylinderGeometry(0.008, 0.008, 0.26, 4), std(0x0d0a22), -0.2, -0.08, -0.12, head);
  boom.rotation.x = 1.1;
  boom.rotation.z = -0.35;
  const micMat = glow(0x52e5ff, 1.3);
  mesh(new THREE.SphereGeometry(0.022, 8, 6), micMat, -0.155, -0.14, -0.225, head);
  const lampLight = new THREE.PointLight(0xffd59a, 1.4, 5, 1.6);
  lampLight.position.set(0, 0, -0.1);
  head.add(lampLight);
  const arms = [-1, 1].map((sx) => {
    const a = new THREE.Group();
    a.position.set(sx * 0.3, 0.6, -0.02);
    mesh(new THREE.CylinderGeometry(0.055, 0.05, 0.66, 8), coat, 0, -0.33, 0, a);
    mesh(new THREE.SphereGeometry(0.065, 8, 6), std(0xe9e2ff), 0, -0.68, 0, a);
    a.rotation.x = 1.12;
    torso.add(a);
    return a;
  });

  // ---- results wall, on the left ----
  const board = screen(1280, 800);
  const wallG = new THREE.Group();
  wallG.position.set(-6.44, 2.15, 1.6);
  wallG.rotation.y = Math.PI / 2;
  mesh(new THREE.BoxGeometry(WALL.w + 0.14, WALL.h + 0.14, 0.04), std(0x0d0a22), 0, 0, -0.03, wallG);
  pickable(mesh(new THREE.PlaneGeometry(WALL.w, WALL.h), new THREE.MeshBasicMaterial({ map: board.texture, toneMapped: false }), 0, 0, 0, wallG), 'wall');
  mesh(new THREE.BoxGeometry(WALL.w + 0.2, 0.03, 0.03), trim, 0, WALL.h / 2 + 0.1, 0, wallG);
  scene.add(wallG);

  // ---- camera ----
  let aspect = 1.3;
  const out = new THREE.Vector3();
  /** Stand square on to a flat thing so all of it fits, whatever the shape of the picture. */
  function facing(centre, normal, w, h, pad = 1.16) {
    const t = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const d = Math.max((h * pad) / 2 / t, (w * pad) / 2 / (t * aspect));
    return { pos: centre.clone().addScaledVector(normal, d), look: centre.clone() };
  }
  function viewpoint(name) {
    const narrow = aspect < 0.95;
    // far enough back that both monitors are whole, whatever the shape of the picture
    const back = Math.min(5.3, Math.max(1.3, -2.2 + 2.55 / (Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * aspect)));
    const mon = (id) => {
      const g = monitors[id].g;
      return facing(g.position.clone(), new THREE.Vector3(0, 0, 1).applyEuler(g.rotation), MON.w + 0.1, MON.h + 0.1);
    };
    return {
      window: { pos: new THREE.Vector3(0, 2.95, -2.6), look: new THREE.Vector3(0, WIN.y + 0.1, -4) },
      room: { pos: new THREE.Vector3(0, 2.4 + 0.1 * back, back), look: new THREE.Vector3(0, 1.62, -2.3) },
      side: { pos: new THREE.Vector3(narrow ? 5.4 : 4.4, 1.85, narrow ? 0.4 : -0.5), look: new THREE.Vector3(0, 1.45, -1.35) },
      scanner: mon('scanner'),
      chart: mon('chart'),
      results: facing(wallG.position.clone(), new THREE.Vector3(1, 0, 0), WALL.w + 0.1, WALL.h + 0.2),
    }[name];
  }
  let viewName = 'room';
  let move = null;
  let sway = 0;
  const look = new THREE.Vector3(0, 1.75, -2.3);
  function setView(name, instant = false) {
    const v = viewpoint(name);
    if (!v) return;
    viewName = name;
    props.visible = name !== 'scanner' && name !== 'chart'; // nothing stands between the eye and a monitor read close up
    if (instant || reducedMotion) {
      move = null;
      camera.position.copy(v.pos);
      look.copy(v.look);
      camera.lookAt(look);
    } else move = { t0: null, p0: camera.position.clone(), q0: look.clone(), p1: v.pos, q1: v.look, long: name === 'room' && camera.position.z < -2 };
  }
  /** Stepping out of the lift: the camera starts a little back and low and settles into the view. Text is nearly still by half way. */
  function arrive() {
    if (reducedMotion) return;
    const v = viewpoint(viewName);
    const p0 = v.pos.clone().add(v.pos.clone().sub(v.look).normalize().multiplyScalar(0.55));
    p0.y -= 0.14;
    const q0 = v.look.clone();
    q0.y -= 0.06;
    camera.position.copy(p0);
    look.copy(q0);
    sway = 0;
    move = { t0: null, p0, q0, p1: v.pos, q1: v.look, span: 0.45, out: true };
  }
  function resize(w, h) {
    aspect = w / h;
    camera.fov = aspect < 0.95 ? 66 : 50; // a tall picture looks wider, so both monitors still fit
    camera.aspect = aspect;
    camera.updateProjectionMatrix();
    if (!move) setView(viewName, true);
    else Object.assign(move, { p1: viewpoint(viewName).pos, q1: viewpoint(viewName).look });
  }

  // ---- pose ----
  // pose: 'work' at the screens, 'slump' after a failed run, 'rest' on a day the market was closed, 'off' when the log has no line
  let pose = 'work';
  let flicker = false;
  let act = null; // a one-off movement: 'nod', 'stamp' or 'press'
  const now = { lean: 0, pitch: 0, yaw: 0, armR: 1.12, armL: 1.12 };
  function setPose(next, lamp, { mic = 0x52e5ff, flick = false } = {}) {
    pose = next;
    flicker = flick;
    const off = next === 'off';
    lampMat.color.set(lamp).multiplyScalar(off ? 0.12 : next === 'rest' ? 0.45 : 1.2);
    lampLight.color.set(lamp);
    lampLight.intensity = off ? 0 : next === 'rest' ? 0.5 : 1.4;
    micMat.color.set(mic).multiplyScalar(off ? 0.15 : 1.3);
    if (reducedMotion) settle(1);
  }
  const react = (kind) => {
    if (!reducedMotion) act = { kind, t0: null };
  };
  function settle(k, t = 0) {
    const idle = !reducedMotion && pose === 'work';
    const want = {
      work: { lean: 0.06, pitch: 0.05, yaw: idle ? Math.sin(t * 0.35) * 0.22 : -0.15, armR: 1.12, armL: 1.12 },
      slump: { lean: 0.3, pitch: 0.5, yaw: 0, armR: 0.5, armL: 0.5 },
      rest: { lean: -0.16, pitch: -0.12, yaw: 0.3, armR: 0.35, armL: 0.35 },
      off: { lean: 0.02, pitch: 0.22, yaw: 0, armR: 0.3, armL: 0.3 },
    }[pose];
    for (const key of Object.keys(now)) now[key] += (want[key] - now[key]) * k;
  }

  function update(t, dt) {
    if (move) {
      move.t0 ??= t;
      const span = move.span ?? (move.long ? 2.4 : 1.1);
      const k = Math.min(1, (t - move.t0) / span);
      const e = move.out ? 1 - (1 - k) ** 3 : k < 0.5 ? 4 * k * k * k : 1 - (-2 * k + 2) ** 3 / 2;
      camera.position.lerpVectors(move.p0, move.p1, e);
      look.lerpVectors(move.q0, move.q1, e);
      if (k === 1) move = null;
    }
    // the camera breathes a little when it is standing back, never when a screen is being read
    const still = reducedMotion || move || viewName === 'scanner' || viewName === 'chart' || viewName === 'results';
    // the sway fades in and out, so the view never snaps sideways when a move ends
    sway += ((still ? 0 : 1) - sway) * (1 - Math.exp(-dt * 1.5));
    out.copy(look);
    out.x += Math.sin(t * 0.25) * 0.12 * sway;
    camera.lookAt(out);
    // with motion off the pose is already settled by setPose; it is still put on the figure, just without any movement
    if (!reducedMotion) settle(1 - Math.exp(-dt * 3), t);
    else t = 0;
    let nod = 0, armR = now.armR, press = 0;
    if (act) {
      act.t0 ??= t;
      const k = (t - act.t0) / (act.kind === 'nod' ? 1.1 : 1.3);
      if (k >= 1) act = null;
      else if (act.kind === 'nod') nod = Math.sin(k * Math.PI * 4) * 0.16 * (1 - k);
      else {
        // the right arm lifts, then comes down: on the button for a replay, on the desk for a finished trade
        const lift = Math.sin(Math.min(1, k * 1.6) * Math.PI);
        armR = now.armR + lift * (act.kind === 'stamp' ? 1.25 : 0.55);
        press = act.kind === 'press' && k > 0.45 && k < 0.75 ? 1 : 0;
      }
    }
    const breathe = pose === 'off' ? 0 : Math.sin(t * 1.5) * 0.008;
    torso.rotation.x = -now.lean;
    torso.scale.y = 1 + breathe;
    head.rotation.set(-now.pitch - nod, now.yaw, 0);
    // fingers on the keys now and then while it works
    const tap = pose === 'work' && !act && Math.sin(t * 0.9) > 0.55 ? Math.abs(Math.sin(t * 11)) * 0.035 : 0;
    arms[0].rotation.x = now.armL + tap;
    arms[1].rotation.x = armR + (tap ? Math.abs(Math.cos(t * 11)) * 0.035 : 0);
    arms[1].rotation.z = act && act.kind === 'press' ? -0.32 * Math.min(1, (t - act.t0) * 3) : 0;
    cap.position.y = 0.09 - press * 0.03;
    if (flicker && !reducedMotion) lampLight.intensity = Math.sin(t * 9) > 0.6 ? 0.25 : 1.1;
  }

  /** The tower's colour, and which desk prop stands out. */
  function setKind(kind, color) {
    trim.color.set(color);
    coat.color.set(color).multiplyScalar(0.32);
    rail.visible = kind === 'dip';
    five.visible = kind === 'calendar';
    tube.visible = kind === 'sizing';
  }
  /** The desk prop's reading: { ibs } for the rail, { held } days for the blocks, { target } percent for the tube. Null hides the moving part. */
  function setProp({ ibs = null, held = null, target = null, tint = 0xffd59a }) {
    rider.visible = ibs != null;
    if (ibs != null) rider.position.x = -0.45 + 0.9 * Math.max(0, Math.min(1, ibs));
    fiveMats.forEach((m, i) => m.color.set(held != null && i < held ? tint : 0x40356e).multiplyScalar(held != null && i < held ? 1.2 : 1));
    fill.visible = target != null && target > 0;
    if (fill.visible) {
      fill.scale.y = 0.6 * (target / 100);
      fill.position.y = 0.02 + fill.scale.y / 2;
      fill.material.color.set(tint).multiplyScalar(0.95);
    }
  }

  const ray = new THREE.Raycaster();
  /** What a tap at this point of the picture lands on: { id, uv } or null. */
  function pick(ndc) {
    ray.setFromCamera(ndc, camera);
    const hit = ray.intersectObjects(picks, false)[0];
    return hit ? { id: hit.object.userData.pick, uv: hit.uv ? { x: hit.uv.x, y: 1 - hit.uv.y } : null } : null;
  }

  setKind('dip', 0x52e5ff);
  setView('room', true);
  return {
    scene, camera, resize, update, setView, arrive, setPose, react, setKind, setProp, pick,
    screens: { scanner: monitors.scanner, chart: monitors.chart, wall: board, clock },
    setWindow: (texture) => { windowMat.map = texture; windowMat.needsUpdate = true; },
    get view() { return viewName; },
  };
}
