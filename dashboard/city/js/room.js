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
  // warm light from the window on the worker's edge, cool light from the monitors on its face
  const rim = new THREE.PointLight(0xffb070, 9, 9, 1.6);
  rim.position.set(0.6, 2.7, -3.4);
  const face = new THREE.PointLight(0x7fb8ff, 3.2, 3.2, 1.6);
  face.position.set(0, 1.75, -1.85);
  scene.add(rim, face);
  // a soft dark patch where something stands on the floor or the desk
  const shadeMat = new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.4, depthWrite: false });
  const shade = (x, y, z, rx, rz = rx) => {
    const m = mesh(new THREE.CircleGeometry(1, 24), shadeMat, x, y, z, scene);
    m.rotation.x = -Math.PI / 2;
    m.scale.set(rx, rz, 1);
    return m;
  };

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

  // ---- wall clock, beside the window (whole in the side view, out of the view from behind): shows the time the day's last log line was written ----
  const clock = screen(256, 256);
  pickable(mesh(new THREE.CircleGeometry(0.34, 40), new THREE.MeshBasicMaterial({ map: clock.texture, toneMapped: false }), 4.9, 2.35, -3.95, scene), 'clock');
  mesh(new THREE.TorusGeometry(0.35, 0.02, 6, 48), trim, 4.9, 2.35, -3.94, scene);

  // ---- desk ----
  const deskMat = std(0x2b2156, { metalness: 0.3, roughness: 0.5 });
  mesh(new THREE.BoxGeometry(4.7, 0.08, 1.35), deskMat, 0, 0.95, -1.95, scene);
  mesh(new THREE.BoxGeometry(4.7, 0.03, 0.03), trim, 0, 0.95, -1.27, scene);
  for (const x of [-2.2, 2.2]) mesh(new THREE.BoxGeometry(0.08, 0.92, 1.2), deskMat, x, 0.46, -1.95, scene);
  mesh(new THREE.BoxGeometry(0.95, 0.025, 0.3), std(0x15102e), -0.16, 1.0, -1.45, scene); // keys
  for (const x of [-2.2, 2.2]) shade(x, 0.013, -1.95, 0.16, 0.7);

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
    g.name = id;
    shade(x, 0.995, -2.33, 0.3, 0.2);
    scene.add(g);
    monitors[id] = { g, ...s };
  }

  // the desk button: pressing it replays the day's recorded decision
  const button = new THREE.Group();
  button.name = 'button';
  button.position.set(0.52, 0.99, -1.3); // within the worker's reach, elbow still bent
  button.scale.setScalar(0.72);
  shade(0.52, 0.995, -1.3, 0.22);
  mesh(new THREE.CylinderGeometry(0.2, 0.22, 0.05, 6), std(0x0d0a22), 0, 0.025, 0, button);
  const cap = mesh(new THREE.CylinderGeometry(0.13, 0.15, 0.08, 20), glow(0xffa63d, 1.1), 0, 0.09, 0, button);
  pickable(mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.3, 8), new THREE.MeshBasicMaterial({ visible: false }), 0, 0.12, 0, button), 'button');
  scene.add(button);

  // ---- the desk prop: what this desk is about ----
  const props = new THREE.Group();
  props.name = 'props';
  props.position.set(-1.72, 0.99, -1.5); // at the left end of the desk, clear of the scanner as seen from behind the worker
  shade(-1.72, 0.995, -1.5, 0.55, 0.16);
  scene.add(props);
  // dip desk: a rail from 0 to 1 with the buy and sell lines marked, and a rider at the day's reading
  const rail = new THREE.Group();
  mesh(new THREE.BoxGeometry(0.9, 0.035, 0.07), std(0x40356e), 0, 0.05, 0, rail);
  mesh(new THREE.BoxGeometry(0.18, 0.04, 0.075), glow(0x6ee7b0, 0.9), -0.36, 0.052, 0, rail); // under 0.20: buy
  mesh(new THREE.BoxGeometry(0.18, 0.04, 0.075), glow(0xff9a4a, 0.9), 0.36, 0.052, 0, rail); // over 0.80: sell
  const rider = mesh(new THREE.ConeGeometry(0.055, 0.14, 4), glow(0xffffff, 1.2), 0, 0.16, 0, rail);
  rider.rotation.x = Math.PI;
  // calendar desk: a small month calendar on a stand; the bottom row is the month's last five market days, lit while held
  const five = new THREE.Group();
  const fiveMats = [];
  const sheet = new THREE.Group();
  sheet.position.set(0, 0.2, 0);
  sheet.rotation.x = -0.32;
  mesh(new THREE.BoxGeometry(0.6, 0.42, 0.02), std(0x15102e), 0, 0, -0.012, sheet);
  mesh(new THREE.BoxGeometry(0.6, 0.035, 0.03), trim, 0, 0.2, 0, sheet); // the binding
  for (let row = 0; row < 4; row++) {
    for (let i = 0; i < 5; i++) {
      const m = glow(0x40356e, row === 3 ? 1 : 0.6);
      if (row === 3) fiveMats.push(m);
      mesh(new THREE.BoxGeometry(0.09, 0.065, 0.012), m, -0.22 + i * 0.11, 0.12 - row * 0.085, 0.004, sheet);
    }
  }
  mesh(new THREE.BoxGeometry(0.58, 0.008, 0.008), trim, 0, -0.092, 0.012, sheet); // the line above the month-end window
  five.add(sheet);
  mesh(new THREE.BoxGeometry(0.5, 0.02, 0.2), std(0x15102e), 0, 0.01, -0.03, five);
  // sizing desk: a glass tube filled to the target share of the book, with a ring at each quarter
  const tube = new THREE.Group();
  tube.scale.y = 0.75;
  mesh(new THREE.CylinderGeometry(0.11, 0.11, 0.6, 20, 1, true), new THREE.MeshBasicMaterial({ color: 0x8fb4ff, transparent: true, opacity: 0.14, side: THREE.DoubleSide, depthWrite: false }), 0, 0.32, 0, tube);
  const fill = mesh(new THREE.CylinderGeometry(0.085, 0.085, 1, 20), glow(0xffd59a, 0.95), 0, 0.02, 0, tube);
  for (let i = 0; i <= 4; i++) mesh(new THREE.TorusGeometry(0.115, i % 4 ? 0.006 : 0.012, 4, 24), trim, 0, 0.02 + 0.15 * i, 0, tube).rotation.x = Math.PI / 2;
  props.add(rail, five, tube);

  // ---- the worker: a harbour clerk with a lantern for a head, a peaked cap and a headset ----
  const worker = new THREE.Group();
  worker.position.set(0, 0, -0.72);
  scene.add(worker);
  worker.name = 'worker';
  // a chair with a cushion and a back
  const chairMat = std(0x0d0a22);
  mesh(new THREE.BoxGeometry(0.56, 0.09, 0.5), std(0x3a2f6e, { roughness: 0.9 }), 0, 0.63, 0.02, worker); // cushion
  mesh(new THREE.BoxGeometry(0.6, 0.03, 0.54), chairMat, 0, 0.575, 0.02, worker);
  const seatBack = mesh(new THREE.BoxGeometry(0.5, 0.56, 0.07), std(0x3a2f6e, { roughness: 0.9 }), 0, 1.02, 0.33, worker);
  seatBack.rotation.x = 0.12;
  mesh(new THREE.BoxGeometry(0.06, 0.34, 0.05), chairMat, 0, 0.74, 0.31, worker);
  mesh(new THREE.CylinderGeometry(0.04, 0.04, 0.55, 8), std(0x40356e, { metalness: 0.6 }), 0, 0.29, 0.02, worker);
  for (let i = 0; i < 5; i++) {
    const leg = mesh(new THREE.BoxGeometry(0.05, 0.035, 0.34), chairMat, 0, 0.03, 0.02, worker);
    leg.rotation.y = (i / 5) * Math.PI * 2;
    leg.translateZ(0.17);
  }
  shade(0, 0.014, -0.7, 0.52);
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
  // a visor round the front of the lantern, lit cool by the monitors
  const visor = mesh(new THREE.CylinderGeometry(0.215, 0.2, 0.11, 6, 1, true, Math.PI / 2, Math.PI),
    new THREE.MeshStandardMaterial({ color: 0x0d1a33, emissive: 0x4aa8ff, emissiveIntensity: 0.55, metalness: 0.6, roughness: 0.2, side: THREE.DoubleSide, flatShading: true }), 0, 0.03, 0, head);
  visor.rotation.y = Math.PI / 6;
  // arms: an upper arm, a forearm and a mitten hand, placed by where the hand should be
  const UP = 0.33, FORE = 0.3, PALM = 0.07; // the middle of the hand is FORE + PALM from the elbow
  const skin = std(0xe9e2ff);
  const arms = [-1, 1].map((sx) => {
    const upper = new THREE.Group();
    upper.position.set(sx * 0.3, 0.6, -0.02);
    mesh(new THREE.SphereGeometry(0.072, 8, 6), coat, 0, 0, 0, upper);
    mesh(new THREE.CylinderGeometry(0.062, 0.052, UP, 8), coat, 0, -UP / 2, 0, upper);
    const fore = new THREE.Group();
    fore.position.y = -UP;
    mesh(new THREE.SphereGeometry(0.056, 8, 6), coat, 0, 0, 0, fore);
    mesh(new THREE.CylinderGeometry(0.05, 0.042, FORE, 8), coat, 0, -FORE / 2, 0, fore);
    mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.03, 8), trim, 0, -FORE + 0.02, 0, fore); // cuff
    mesh(new THREE.BoxGeometry(0.1, 0.13, 0.05), skin, 0, -FORE - PALM, 0, fore);
    mesh(new THREE.BoxGeometry(0.035, 0.07, 0.045), skin, -sx * 0.066, -FORE - 0.05, 0, fore); // thumb, on the inside
    upper.add(fore);
    torso.add(upper);
    return { upper, fore, sx };
  });
  const DOWN = new THREE.Vector3(0, -1, 0);
  const v1 = new THREE.Vector3(), v2 = new THREE.Vector3(), v3 = new THREE.Vector3(), qi = new THREE.Quaternion();
  /** Bend an arm so the middle of its hand is at `target` (in the torso's own space), elbow down and a little out. */
  function reach(arm, target) {
    const a = UP, b = FORE + PALM;
    const d = v1.copy(target).sub(arm.upper.position);
    const D = Math.min(a + b - 0.005, Math.max(0.12, d.length()));
    d.normalize();
    const alpha = Math.acos(Math.min(1, Math.max(-1, (a * a + D * D - b * b) / (2 * a * D))));
    const pole = v2.set(arm.sx * 0.5, -1, 0.35);
    pole.addScaledVector(d, -pole.dot(d)).normalize();
    const u = v3.copy(d).multiplyScalar(Math.cos(alpha)).addScaledVector(pole, Math.sin(alpha));
    arm.upper.quaternion.setFromUnitVectors(DOWN, u);
    const w = v2.copy(d).multiplyScalar(D).addScaledVector(u, -a).normalize().applyQuaternion(qi.copy(arm.upper.quaternion).invert());
    arm.fore.quaternion.setFromUnitVectors(DOWN, w);
  }
  // a steady fault sign on the desk, lit only after a failed run
  const fault = new THREE.Group();
  fault.position.set(0, 0.99, -1.98); // between the two monitors, under them
  fault.scale.setScalar(0.7);
  const sign = mesh(new THREE.CylinderGeometry(0.15, 0.15, 0.03, 3), glow(0xff7b6b, 1.15), 0, 0.2, 0, fault);
  sign.rotation.x = Math.PI / 2;
  sign.rotation.z = Math.PI; // point up
  mesh(new THREE.BoxGeometry(0.03, 0.09, 0.012), std(0x1a0a14), 0, 0.215, 0.022, fault);
  mesh(new THREE.BoxGeometry(0.03, 0.03, 0.012), std(0x1a0a14), 0, 0.14, 0.022, fault);
  mesh(new THREE.CylinderGeometry(0.1, 0.12, 0.04, 8), std(0x0d0a22), 0, 0.02, 0, fault);
  fault.visible = false;
  scene.add(fault);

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
      // high enough behind the worker that its head sits under the monitors, not across them
      room: { pos: new THREE.Vector3(0, 3.3 + 0.03 * back, back), look: new THREE.Vector3(0, 1.72, -2.3) },
      // the worker in profile on the left, the button under its hand, the chart on the right, the bay between and above the screens
      side: { pos: new THREE.Vector3(narrow ? 3.9 : 3.4, 1.55, -0.5), look: new THREE.Vector3(0.66, 1.45, -1.72) },
      scanner: mon('scanner'),
      chart: mon('chart'),
      results: facing(wallG.position.clone(), new THREE.Vector3(1, 0, 0), WALL.w + 0.1, WALL.h + 0.2),
    }[name];
  }
  let viewName = 'room';
  let move = null;
  let sway = 0;
  let outside = 1; // how bright the window is: turned down while a screen is read close up
  // ways round: between the two monitors over the desk on the screen side of the head; to and from the wall by way of a
  // pulled-back three-quarter view; between the side view and a monitor round behind the chair
  const VIA = {
    screens: { p: new THREE.Vector3(0, 2.7, -2.0) },
    wall: { p: new THREE.Vector3(0.8, 2.5, 3.0), q: new THREE.Vector3(1.0, 1.4, -1.5) },
    round: { p: new THREE.Vector3(1.5, 2.3, 0.6) },
  };
  const isMon = (n) => n === 'scanner' || n === 'chart';
  const closeUp = (n) => isMon(n) || n === 'results';
  function route(from, to) {
    if (from === to) return null;
    if (isMon(from) && isMon(to)) return VIA.screens;
    if (from === 'results' || to === 'results') return VIA.wall;
    if ((from === 'side' && isMon(to)) || (to === 'side' && isMon(from))) return VIA.round;
    return null;
  }
  const bend = (out3, a, c, b, e) => out3.copy(a).multiplyScalar((1 - e) * (1 - e)).addScaledVector(c, 2 * e * (1 - e)).addScaledVector(b, e * e);
  const look = new THREE.Vector3(0, 1.75, -2.3);
  function setView(name, instant = false) {
    const v = viewpoint(name);
    if (!v) return;
    const via = route(viewName, name);
    viewName = name;
    props.visible = name !== 'scanner' && name !== 'chart'; // nothing stands between the eye and a monitor read close up
    if (instant || reducedMotion) {
      move = null;
      outside = closeUp(name) ? 0.42 : 1;
      windowMat.color.setScalar(outside);
      camera.position.copy(v.pos);
      look.copy(v.look);
      camera.lookAt(look);
    } else {
      // a move that is interrupted starts again from wherever the camera is
      move = { t0: null, p0: camera.position.clone(), q0: look.clone(), p1: v.pos, q1: v.look, c: via?.p ?? null, cq: via?.q ?? null, span: via ? 1.35 : null, long: name === 'room' && camera.position.z < -2 };
    }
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
  let act = null; // a one-off movement: 'nod', 'stamp', 'press', 'glance' (input to outcome) or 'drop' (once, after a failed run)
  // where each hand rests, in the torso's own space: on the keys, in the lap, at the sides
  const HANDS = {
    work: [new THREE.Vector3(-0.3, 0.37, -0.64), new THREE.Vector3(0.1, 0.37, -0.64)],
    slump: [new THREE.Vector3(-0.14, 0.15, -0.3), new THREE.Vector3(0.14, 0.15, -0.3)],
    rest: [new THREE.Vector3(-0.16, 0.17, -0.3), new THREE.Vector3(0.16, 0.17, -0.3)],
    off: [new THREE.Vector3(-0.2, 0.13, -0.24), new THREE.Vector3(0.2, 0.13, -0.24)],
  };
  const BODY = {
    work: { lean: 0.06, pitch: 0.05, yaw: -0.15 },
    slump: { lean: 0.3, pitch: 0.5, yaw: 0 },
    rest: { lean: -0.16, pitch: -0.12, yaw: 0.3 },
    off: { lean: 0.02, pitch: 0.22, yaw: 0 },
  };
  const now = { lean: 0.06, pitch: 0.05, yaw: 0, hands: [HANDS.work[0].clone(), HANDS.work[1].clone()] };
  const capTop = new THREE.Vector3(), handAt = [new THREE.Vector3(), new THREE.Vector3()];
  function setPose(next, lamp, { mic = 0x52e5ff } = {}) {
    pose = next;
    const off = next === 'off';
    lampMat.color.set(lamp).multiplyScalar(off ? 0.12 : next === 'rest' ? 0.45 : 1.2);
    lampLight.color.set(lamp);
    lampLight.intensity = off ? 0 : next === 'rest' ? 0.5 : 1.4;
    micMat.color.set(mic).multiplyScalar(off ? 0.15 : 1.3);
    fault.visible = next === 'slump'; // steady, never flashing
    if (reducedMotion) settle(1);
  }
  const react = (kind) => {
    if (!reducedMotion) act = { kind, t0: null };
  };
  function settle(k, t = 0) {
    const want = BODY[pose];
    // a slow look from one screen to the other while it works, and only while the room itself is on show
    const idle = !reducedMotion && pose === 'work' && !closeUp(viewName);
    now.lean += (want.lean - now.lean) * k;
    now.pitch += (want.pitch - now.pitch) * k;
    now.yaw += ((idle ? Math.sin(t * 0.35) * 0.22 : want.yaw) - now.yaw) * k;
    now.hands[0].lerp(HANDS[pose][0], k);
    now.hands[1].lerp(HANDS[pose][1], k);
  }
  const ramp = (a, b, x) => Math.min(1, Math.max(0, (x - a) / (b - a)));
  const smooth = (x) => x * x * (3 - 2 * x);
  const SPAN = { nod: 1.1, glance: 1.5, drop: 1.0, stamp: 1.3, press: 1.4 };

  function update(t, dt) {
    if (move) {
      move.t0 ??= t;
      const span = move.span ?? (move.long ? 2.4 : 1.1);
      const k = Math.min(1, (t - move.t0) / span);
      const e = move.out ? 1 - (1 - k) ** 3 : k < 0.5 ? 4 * k * k * k : 1 - (-2 * k + 2) ** 3 / 2;
      if (move.c) bend(camera.position, move.p0, move.c, move.p1, e);
      else camera.position.lerpVectors(move.p0, move.p1, e);
      if (move.cq) bend(look, move.q0, move.cq, move.q1, e);
      else look.lerpVectors(move.q0, move.q1, e);
      if (k === 1) move = null;
    }
    // the camera breathes a little when it is standing back, never when a screen is being read
    const still = reducedMotion || move || closeUp(viewName);
    // the sway fades in and out, so the view never snaps sideways when a move ends
    sway += ((still ? 0 : 1) - sway) * (1 - Math.exp(-dt * 1.5));
    out.copy(look);
    out.x += Math.sin(t * 0.25) * 0.12 * sway;
    camera.lookAt(out);
    // the bay outside is turned down while a screen is read, so it does not compete with the text
    outside += ((closeUp(viewName) ? 0.42 : 1) - outside) * (1 - Math.exp(-dt * 4));
    windowMat.color.setScalar(outside);
    // with motion off the pose is already settled by setPose; it is still put on the figure, just without any movement
    if (!reducedMotion) settle(1 - Math.exp(-dt * 3), t);
    else t = 0;
    let lean = now.lean, pitch = now.pitch, yaw = now.yaw, press = 0, toButton = 0, hover = 0, lift = 0;
    if (act) {
      act.t0 ??= t;
      const k = (t - act.t0) / SPAN[act.kind];
      if (k >= 1) act = null;
      else if (act.kind === 'nod') pitch += Math.sin(k * Math.PI * 4) * 0.16 * (1 - k);
      else if (act.kind === 'glance') yaw = now.yaw * (1 - Math.sin(k * Math.PI)) + Math.sin(k * Math.PI * 2) * 0.42; // to the scanner, then across to the chart
      else if (act.kind === 'drop') pitch += Math.sin(k * Math.PI) * 0.28; // the head goes down once and comes back
      else if (act.kind === 'stamp') lift = Math.sin(Math.min(1, k * 1.6) * Math.PI); // the right hand lifts and comes down on the desk
      else {
        // press: turn to the button, lean, reach over it, come down on the cap, hold, let go, sit back
        toButton = smooth(ramp(0, 0.38, k)) * (1 - smooth(ramp(0.72, 1, k)));
        hover = 1 - smooth(ramp(0.36, 0.46, k)) + smooth(ramp(0.66, 0.74, k));
        press = k > 0.46 && k < 0.66 ? 1 : 0;
        yaw += (-0.5 - yaw) * toButton;
        pitch += 0.3 * toButton;
        lean += 0.12 * toButton;
      }
    }
    const breathe = pose === 'off' ? 0 : Math.sin(t * 1.5) * 0.008;
    torso.rotation.x = -lean;
    torso.scale.y = 1 + breathe;
    head.rotation.set(-pitch, yaw, 0);
    cap.position.y = 0.09 - press * 0.03;
    // fingers on the keys now and then while it works
    const typing = pose === 'work' && !act && !closeUp(viewName) && Math.sin(t * 0.9) > 0.55;
    handAt[0].copy(now.hands[0]);
    handAt[1].copy(now.hands[1]);
    if (typing) {
      handAt[0].y += Math.abs(Math.sin(t * 11)) * 0.025;
      handAt[1].y += Math.abs(Math.cos(t * 11)) * 0.025;
    }
    handAt[1].y += lift * 0.26;
    if (toButton) {
      // the middle of the hand ends just above the cap, and on it while it is down
      torso.updateWorldMatrix(true, false);
      cap.getWorldPosition(capTop);
      capTop.y += 0.04 + 0.035 + hover * 0.09;
      handAt[1].lerp(torso.worldToLocal(capTop), toButton);
    }
    reach(arms[0], handAt[0]);
    reach(arms[1], handAt[1]);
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
    parts: { worker, props, button, fault, desk: scene },
    screens: { scanner: monitors.scanner, chart: monitors.chart, wall: board, clock },
    setWindow: (texture) => { windowMat.map = texture; windowMat.needsUpdate = true; },
    get view() { return viewName; },
  };
}
