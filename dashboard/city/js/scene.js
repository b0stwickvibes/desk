// The bayfront: glass towers on quays, a waterfront arena, a lit downtown behind, dusk over the bay.
import { makeSpire } from './spire.js';
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { Reflector } from 'three/addons/objects/Reflector.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

const C = {
  warm: 0xffd59a, cool: 0x8f97c8, jade: 0x4fe0a6, cinnabar: 0xff4d42, amber: 0xffa63d,
  cyan: 0x2fe6ff, magenta: 0xff2fa8, violet: 0x9a5cff, blue: 0x4a78ff, green: 0x3dffa8, orange: 0xff8a3d,
};

// Two arrangements: a wide arc for laptops; for phones, two towers behind and two in front,
// each in its own column so none hides another.
const LAYOUTS = {
  wide: { 'ibs-qqq': [-12.5, -2], 'ibs-spy': [-6.2, -7], 'month-tlt': [6, -7], 'vol-spy': [12, -2], house: [-5.1, 8], lot: [4.7, 8] },
  tall: { 'ibs-qqq': [-4.6, -17], 'ibs-spy': [4.6, -17], 'month-tlt': [-7.3, 0], 'vol-spy': [7.3, 0], house: [-2.6, 21], lot: [4.6, 22] },
};
// Two crew members stand in the city: the record keeper's lighthouse and the judge's lamp jetty.
// [x, z, turn, half-width as the camera sees it]
const SPOTS = {
  wide: { yearly: [0, -2, 0, 2.3], keeper: [17.4, 2.5, 0, 1.2], judge: [-11.5, 8.2, 0, 5.2] },
  tall: { yearly: [0, 4, 0, 2.3], keeper: [10.5, -12.5, 0, 1.2], judge: [-7, 10, -0.35, 5.2] },
};
const JUDGE_LAMPS = 50;
// Camera tilt down, in radians: shallow, so the sky and the skyline stay in the picture.
const PITCH = { wide: 0.105, tall: 0.215 };

let seed = 7;
const rnd = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;

function canvasTexture(w, h, draw) {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  return t;
}

// A wall of windows: 8 by 8 to a tile, some lit, the rest dark glass. The tile's corner stays dark for roofs.
const windows = (base, lit, share) => canvasTexture(128, 128, (g, w, h) => {
  g.fillStyle = base;
  g.fillRect(0, 0, w, h);
  for (let y = 0; y < 8; y++) {
    for (let x = 0; x < 8; x++) {
      const on = rnd() < share;
      g.fillStyle = on ? lit[Math.floor(rnd() * lit.length)] : 'rgba(120,130,220,0.12)';
      g.fillRect(x * 16 + 4, y * 16 + 4, 10, 8);
    }
  }
});

// A continuous curtain wall. Suites share lighting across neighbouring panes.
// Keep the office pattern independent of the random sequence used for the city.
function curtainWall(atrium) {
  return canvasTexture(512, 1024, (g, w, h) => {
    let state = atrium ? 89 : 163;
    const next = () => (state = state * 16807 % 2147483647) / 2147483647;
    const sky = g.createLinearGradient(0, 0, w, 0);
    ['#102346', '#447ca5', '#24436e', '#101837', '#263862', '#a06b79', '#222f58', '#102346'].forEach((c, i) => sky.addColorStop(i / 7, c));
    g.fillStyle = sky;
    g.fillRect(0, 0, w, h);
    for (let y = 0; y < h; y += 32) {
      let remaining = 0, light;
      for (let x = 0; x < w; x += 32) {
        if (--remaining <= 0) {
          remaining = 1 + Math.floor(next() * 4);
          light = next() < (atrium ? 0.87 : 0.35) ? ['#fff1ce','#ffd392','#ffbd78','#dceaff'][Math.floor(next() * 4)] : null;
        }
        if (light) {
          g.fillStyle = light;
          g.fillRect(x, y + 2, 32, 23);
          g.fillStyle = '#ffffffaa';
          g.fillRect(x, y + 2, 32, 4);
          g.fillStyle = '#1a173252';
          g.fillRect(x, y + 5, 32, Math.floor(next() * 13));
          g.fillStyle = '#161634b0';
          g.fillRect(x + 3, y + 18, 18, 8);
        } else {
          g.fillStyle = next() < 0.45 ? '#739fd91a' : '#03082340';
          g.fillRect(x, y, 32, 32);
        }
        g.fillStyle = '#090e23';
        g.fillRect(x, y, 2, 32);
        g.fillRect(x, y + 25, 32, 7);
        g.fillStyle = '#b2cfff66';
        g.fillRect(x, y + 26, 32, 1);
        if (x % 128 === 0) g.fillRect(x + 2, y, 2, 32);
      }
    }
  });
}
const glassTex = curtainWall(false);
const floorsTex = curtainWall(true);

// The arena's skin: a crossing lattice of coloured light.
const latticeTex = canvasTexture(256, 128, (g, w, h) => {
  g.fillStyle = '#140a2c';
  g.fillRect(0, 0, w, h);
  g.lineWidth = 3;
  const colours = ['#ff4fb4', '#ffffff', '#a968ff', '#53e4ff'];
  for (let i = -8; i < 16; i++) {
    g.strokeStyle = colours[(i + 8) % 4];
    g.beginPath();
    g.moveTo(i * 32, 0);
    g.lineTo(i * 32 + 64, h);
    g.moveTo(i * 32 + 64, 0);
    g.lineTo(i * 32 + 16, h);
    g.stroke();
  }
});

const glowDot = canvasTexture(64, 64, (g) => {
  const r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  r.addColorStop(0, 'rgba(255,255,255,1)');
  r.addColorStop(0.4, 'rgba(255,255,255,0.35)');
  r.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = r;
  g.fillRect(0, 0, 64, 64);
});

const streakTex = canvasTexture(64, 256, (g, w, h) => {
  for (let y = 0; y < h; y += 7) {
    const fade = (1 - y / h) ** 1.4;
    const width = w * (0.35 + rnd() * 0.6) * (1 - y / h / 2);
    g.fillStyle = `rgba(255,255,255,${0.75 * fade})`;
    g.fillRect((w - width) / 2 + (rnd() - 0.5) * 12, y, width, 2 + rnd() * 2);
  }
});

const std = (color, extra = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.6, flatShading: true, ...extra });
const neon = (color, k = 1.5) => new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(k) });
const steel = std(0x8b86b8, { metalness: 0.5, roughness: 0.35 });
const concrete = std(0x2b2350);
const dark = std(0x120e2c);

function mesh(geo, mat, x = 0, y = 0, z = 0, parent) {
  const m = new THREE.Mesh(geo, mat);
  m.position.set(x, y, z);
  parent?.add(m);
  return m;
}

// Boxes and drums whose windows keep one size however big the wall is (4 world units to a tile).
function block(w, h, d) {
  const geo = new THREE.BoxGeometry(w, h, d);
  const uv = geo.attributes.uv;
  const across = [d, d, w, w, w, w];
  for (let i = 0; i < uv.count; i++) {
    const face = Math.floor(i / 4);
    if (face === 2 || face === 3) uv.setXY(i, 0.005, 0.005);
    else uv.setXY(i, (uv.getX(i) * across[face]) / 4, (uv.getY(i) * h) / 4);
  }
  return geo;
}
function drum(rTop, rBottom, h, sides) {
  const geo = new THREE.CylinderGeometry(rTop, rBottom, h, sides, 1, true);
  const uv = geo.attributes.uv;
  const around = Math.max(1, Math.round((Math.PI * 2 * rBottom) / 4));
  for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * around, (uv.getY(i) * h) / 4);
  return geo;
}

const glassMat = () => std(0xbdd9ff, { map: glassTex, emissiveMap: glassTex, emissive: new THREE.Color(C.warm), emissiveIntensity: 0.3, metalness: 0.35, roughness: 0.3 });

function facade(w, h, d, row = 0) {
  const geo = block(w, h, d);
  const uv = geo.attributes.uv;
  for (let i = 0; i < uv.count; i++) {
    const face = Math.floor(i / 4);
    if (face === 2 || face === 3) uv.setXY(i, 0.001, 0.001);
    else uv.setXY(i, uv.getX(i) * 1.25 + face / 8, uv.getY(i) * 0.375 + row / 32);
  }
  return geo;
}

function edges(g, mat, w, d, y0, h, x = 0, t = 0.052) {
  const parts = [];
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) parts.push(new THREE.BoxGeometry(t, h, t).translate(sx * w / 2, h / 2, sz * d / 2));
  for (const sz of [-1, 1]) parts.push(new THREE.BoxGeometry(w, t, t).translate(0, h, sz * d / 2));
  for (const sx of [-1, 1]) parts.push(new THREE.BoxGeometry(t, t, d).translate(sx * w / 2, h, 0));
  mesh(mergeGeometries(parts), mat, x, y0, 0, g);
}

function needle(g, mat, x, y, h) {
  mesh(new THREE.CylinderGeometry(0.03, 0.09, h, 6), steel, x, y + h / 2, 0, g);
  mesh(new THREE.OctahedronGeometry(0.2), mat, x, y + h, 0, g);
}

// ---- four towers, four silhouettes ----

function steppedTower(g, glow) {
  const trim = neon(C.cyan, 0.95);
  let y = 0.4;
  [[2.8, 5.2], [2.38, 3.3], [1.82, 1.5], [1.12, 0.9]].forEach(([w, h], i) => {
    mesh(facade(w, h, w * 0.8, i * 7), glow, 0, y + h / 2, 0, g);
    edges(g, trim, w, w * 0.8, y, h);
    mesh(new THREE.BoxGeometry(w + 0.1, 0.095, w * 0.8 + 0.1), steel, 0, y + h - 0.09, 0, g);
    y += h;
  });
  needle(g, trim, 0, y, 1.3);
  return y + 1.5;
}

function twinSpires(g, glow) {
  const trim = neon(C.magenta);
  let top = 0;
  [[-0.72, 10.4], [0.72, 9.2]].forEach(([x, h]) => {
    mesh(facade(1.05, h, 1.2, x > 0 ? 8 : 0), glow, x, 0.4 + h / 2, 0, g);
    edges(g, trim, 1.05, 1.2, 0.4, h, x);
    mesh(new THREE.CylinderGeometry(0.2, 0.72, 1.2, 4), steel, x, h + 1, 0, g).rotation.y = Math.PI / 4;
    mesh(new THREE.BoxGeometry(0.38, 0.12, 0.38), trim, x, h + 1.6, 0, g);
    needle(g, trim, x, 0.4 + h + 1.2, 1.2);
    top = Math.max(top, 0.4 + h + 2.6);
  });
  // an unseen box round the pair, so a tap between the two slim spires still counts
  mesh(new THREE.BoxGeometry(2.6, 10.4, 1.3), new THREE.MeshBasicMaterial({ visible: false }), 0, 5.6, 0, g);
  for (const y of [3.6, 6.8]) {
    mesh(new THREE.BoxGeometry(0.5, 0.34, 0.7), steel, 0, y, 0, g);
    mesh(new THREE.BoxGeometry(0.5, 0.06, 0.74), trim, 0, y + 0.2, 0, g);
  }
  return top;
}

function bandTower(g, glow, five) {
  const trim = neon(C.violet);
  mesh(facade(2.2, 9.8, 1.7), glow, 0, 5.3, 0, g);
  edges(g, trim, 2.2, 1.7, 0.4, 9.8, 0, 0.05);
  // five light bands, bottom to top: one for each of the month's last five market days
  for (let i = 0; i < 5; i++) {
    const m = std(0x57468f, { emissive: new THREE.Color(C.warm), emissiveIntensity: 0.08 });
    five.push(m);
    const y = 2 + i * 1.75;
    mesh(new THREE.BoxGeometry(2.54, 0.14, 2.04), steel, 0, y - 0.16, 0, g);
    mesh(new THREE.BoxGeometry(2.56, 0.22, 2.06), m, 0, y, 0, g);
  }
  // a slanted crown
  mesh(new THREE.BoxGeometry(2.3, 0.085, 1.8), trim, 0, 10.65, 0, g).rotation.z = 0.22;
  mesh(facade(1.65, 0.56, 1.4), glow, 0, 10.45, 0, g);
  needle(g, trim, 0.7, 10.6, 1.2);
  return 12;
}

function atriumTower(g, glow) {
  const H = 9.4;
  const trim = neon(C.blue, 2);
  const shell = new THREE.MeshBasicMaterial({ map: glassTex, color: 0x8fb4ff, transparent: true, opacity: 0.31, depthWrite: false, side: THREE.DoubleSide });
  mesh(drum(1.45, 1.45, H, 32), shell, 0, 0.5 + H / 2, 0, g);
  const column = mesh(drum(1.15, 1.15, 1, 24), glow, 0, 0.5, 0, g);
  const cap = mesh(new THREE.CylinderGeometry(1.2, 1.2, 0.12, 24), neon(0xfff0c8, 1.3), 0, 0.5, 0, g);
  // a ring at every quarter, so the fill can be read off the tower
  for (let i = 0; i <= 4; i++) mesh(new THREE.TorusGeometry(1.47, i % 4 ? 0.035 : 0.09, 6, 32), trim, 0, 0.5 + (H * i) / 4, 0, g).rotation.x = Math.PI / 2;
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * Math.PI * 2 + Math.PI / 8;
    mesh(new THREE.CylinderGeometry(0.035, 0.035, H, 4), i % 2 ? steel : trim, Math.sin(a) * 1.47, 0.5 + H / 2, Math.cos(a) * 1.47, g);
  }
  mesh(new THREE.CylinderGeometry(1.14, 1.14, 0.54, 32), steel, 0, H + 0.77, 0, g);
  mesh(new THREE.CylinderGeometry(1.28, 1.28, 0.08, 32), trim, 0, H + 1.04, 0, g);
  mesh(new THREE.CylinderGeometry(0.66, 1.1, 0.16, 32), dark, 0, H + 1.14, 0, g);
  needle(g, trim, 0, H + 1.2, 1.1);
  return { top: H + 2.5, column, cap, height: H };
}

function arena(g, glow) {
  const skin = (mesh_) => (mesh_.scale.set(1.18, mesh_.scale.y, 0.92), mesh_);
  skin(mesh(new THREE.CylinderGeometry(2.95, 2.6, 1.5, 40, 1, true), glow, 0, 1.15, 0, g));
  skin(mesh(new THREE.SphereGeometry(2.95, 40, 8, 0, Math.PI * 2, 0, Math.PI / 2), glow, 0, 1.9, 0, g)).scale.y = 0.3;
  skin(mesh(new THREE.TorusGeometry(2.97, 0.09, 6, 64), neon(C.magenta, 1.3), 0, 1.92, 0, g)).rotation.x = Math.PI / 2;
  skin(mesh(new THREE.TorusGeometry(1.3, 0.06, 6, 48), neon(C.cyan, 1.3), 0, 2.93, 0, g)).rotation.x = Math.PI / 2;
  const palm = palmShape();
  for (const [x, z, k] of [[-3.55, 0.5, 0.62], [3.55, 0.3, 0.55], [-3, 1.9, 0.45]]) mesh(palm, palmMat, x, 0.35, z, g).scale.setScalar(k);
  return 3.4;
}

function emptyLot(g) {
  const paint = std(0xf2b134, { emissive: new THREE.Color(0x5a3200) });
  const post = std(0x7d74a8);
  mesh(new THREE.BoxGeometry(3, 0.1, 2.4), std(0x6a4a4a), 0, 0.42, 0, g);
  for (let x = -1.6; x <= 1.61; x += 0.8) for (const z of [-1.25, 1.25]) mesh(new THREE.BoxGeometry(0.07, 0.8, 0.07), post, x, 0.8, z, g);
  for (const y of [0.75, 1.15]) {
    for (const z of [-1.25, 1.25]) mesh(new THREE.BoxGeometry(3.2, 0.05, 0.05), post, 0, y, z, g);
    for (const x of [-1.6, 1.6]) mesh(new THREE.BoxGeometry(0.05, 0.05, 2.5), post, x, y, 0, g);
  }
  // a tower crane
  for (const x of [-0.95, -0.65]) mesh(new THREE.BoxGeometry(0.07, 4.6, 0.07), paint, x, 2.7, -0.3, g);
  for (let y = 0.8; y < 4.9; y += 0.45) mesh(new THREE.BoxGeometry(0.42, 0.05, 0.05), paint, -0.8, y, -0.3, g).rotation.z = 0.7;
  mesh(new THREE.BoxGeometry(3.6, 0.14, 0.14), paint, 0.4, 5.05, -0.3, g);
  mesh(new THREE.BoxGeometry(0.5, 0.34, 0.34), dark, -1.3, 4.9, -0.3, g);
  mesh(new THREE.CylinderGeometry(0.015, 0.015, 2.1, 4), steel, 1.6, 3.95, -0.3, g);
  mesh(new THREE.BoxGeometry(0.34, 0.22, 0.34), paint, 1.6, 2.85, -0.3, g);
  mesh(new THREE.SphereGeometry(0.1, 8, 6), neon(C.orange, 2), -0.8, 5.3, -0.3, g);
  return 3.5;
}

function quay(g, r, rim) {
  mesh(new THREE.CylinderGeometry(r, r + 0.15, 0.55, 32), concrete, 0, 0.1, 0, g);
  mesh(new THREE.TorusGeometry(r, 0.06, 6, 48), neon(rim, 1.2), 0, 0.38, 0, g).rotation.x = Math.PI / 2;
}

function beam() {
  const mat = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    uniforms: { color: { value: new THREE.Color(C.amber) }, strength: { value: 0 } },
    vertexShader: 'varying vec2 v; void main(){ v=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }',
    fragmentShader: 'uniform vec3 color; uniform float strength; varying vec2 v; void main(){ gl_FragColor=vec4(color, strength*pow(max(1.-v.y,0.),1.6)); }',
  });
  return new THREE.Mesh(new THREE.CylinderGeometry(1.3, 0.3, 14, 24, 1, true), mat);
}

// The record keeper's lighthouse: a lamp that sweeps while the data file is being rewritten on time.
function lighthouse(g) {
  quay(g, 1.05, C.orange);
  const wall = std(0xe9e2ff, { emissive: new THREE.Color(0x4a3a80), emissiveIntensity: 0.55 });
  mesh(new THREE.CylinderGeometry(0.32, 0.62, 3.7, 12), wall, 0, 2.2, 0, g);
  for (const [y, r] of [[1.25, 0.56], [2.45, 0.44]]) mesh(new THREE.CylinderGeometry(r - 0.04, r + 0.04, 0.5, 12), neon(C.magenta, 0.9), 0, y, 0, g);
  mesh(new THREE.CylinderGeometry(0.58, 0.5, 0.12, 12), dark, 0, 4.1, 0, g);
  const lampMat = neon(C.warm, 2.6);
  const lamp = mesh(new THREE.CylinderGeometry(0.25, 0.25, 0.5, 10), lampMat, 0, 4.4, 0, g);
  mesh(new THREE.ConeGeometry(0.44, 0.5, 10), dark, 0, 4.9, 0, g);
  const sweep = new THREE.Group();
  sweep.position.y = 4.4;
  const beams = [0, Math.PI].map((turn) => {
    const arm = new THREE.Group();
    const b = beam();
    b.geometry = new THREE.CylinderGeometry(1.2, 0.08, 9, 16, 1, true).translate(0, 4.5, 0);
    b.rotation.z = -Math.PI / 2;
    b.material.uniforms.color.value.set(C.warm);
    b.material.uniforms.strength.value = 0.3;
    b.raycast = () => {}; // light is not something to tap: a beam crossing a tower must not steal its tap
    arm.rotation.y = turn;
    arm.add(b);
    sweep.add(arm);
    return b;
  });
  g.add(sweep);
  mesh(new THREE.BoxGeometry(1.3, 5.2, 1.3), new THREE.MeshBasicMaterial({ visible: false }), 0, 2.7, 0, g);
  return { top: 5.3, lamp, lampMat, sweep, beams };
}

// The judge's jetty: fifty lamps, one lit for each finished dip-buyer trade, and a pair of scales at the far end.
function jetty(g) {
  const L = 8;
  mesh(new THREE.BoxGeometry(L, 0.14, 0.85), concrete, -0.8, 0.3, 0, g);
  for (let x = -4.4; x <= 2.9; x += 1.8) mesh(new THREE.BoxGeometry(0.16, 0.4, 0.6), dark, x, 0.1, 0, g);
  const lamps = new THREE.InstancedMesh(new THREE.SphereGeometry(0.115, 6, 5), new THREE.MeshBasicMaterial({ color: 0xffffff }), JUDGE_LAMPS);
  const at = new THREE.Matrix4();
  for (let i = 0; i < JUDGE_LAMPS; i++) {
    lamps.setMatrixAt(i, at.makeTranslation(-4.55 + Math.floor(i / 2) * 0.31, 0.5, i % 2 ? 0.36 : -0.36));
    lamps.setColorAt(i, new THREE.Color(0x6a58b0));
  }
  g.add(lamps);
  const end = new THREE.Group();
  end.position.x = 4;
  quay(end, 0.95, C.cyan);
  const trim = neon(C.cyan, 1.2);
  mesh(new THREE.CylinderGeometry(0.05, 0.09, 2, 6), steel, 0, 1.4, 0, end);
  mesh(new THREE.BoxGeometry(1.7, 0.07, 0.07), trim, 0, 2.3, 0, end);
  mesh(new THREE.OctahedronGeometry(0.16), trim, 0, 2.55, 0, end);
  for (const x of [-0.8, 0.8]) {
    mesh(new THREE.CylinderGeometry(0.012, 0.012, 0.7, 4), steel, x, 1.95, 0, end);
    mesh(new THREE.CylinderGeometry(0.3, 0.16, 0.09, 12), trim, x, 1.58, 0, end);
  }
  g.add(end);
  // one unseen tap target, close round the scales; the deck is tapped only where it is drawn, so it takes no tap meant for a tower behind
  mesh(new THREE.BoxGeometry(1.9, 2.8, 1.2), new THREE.MeshBasicMaterial({ visible: false }), 4, 1.4, 0, g);
  return { top: 2.8, lamps, trim };
}

// The sale boat: its hull and cabin take the colour of the result.
function launch(color) {
  const g = new THREE.Group();
  const hull = std(0xfff4e0, { emissive: new THREE.Color(color), emissiveIntensity: 0.9 });
  mesh(new THREE.BoxGeometry(1.3, 0.28, 0.6), hull, 0, 0.2, 0, g);
  mesh(new THREE.ConeGeometry(0.3, 0.55, 4), hull, 0.92, 0.2, 0, g).rotation.z = -Math.PI / 2;
  mesh(new THREE.BoxGeometry(0.55, 0.32, 0.42), hull, -0.2, 0.5, 0, g);
  return g;
}

// ---- the mainland: seawall, palms, downtown, a bay bridge, a wheel and two searchlights ----

const shoreZ = (x) => -28 + Math.min(20, (x / 34) ** 2 * 14);

function dots(scene, points, color, r, k = 1.6) {
  const m = new THREE.InstancedMesh(new THREE.SphereGeometry(r, 6, 4), neon(color, k), points.length);
  const at = new THREE.Matrix4();
  points.forEach(([x, y, z], i) => m.setMatrixAt(i, at.makeTranslation(x, y, z)));
  scene.add(m);
}

function palmShape() {
  const parts = [];
  const trunk = new THREE.CylinderGeometry(0.09, 0.18, 4.2, 5, 4);
  const p = trunk.attributes.position;
  for (let i = 0; i < p.count; i++) p.setX(i, p.getX(i) + ((p.getY(i) + 2.1) / 4.2) ** 2 * 0.6);
  trunk.translate(0, 2.1, 0);
  parts.push(trunk.toNonIndexed());
  for (let i = 0; i < 8; i++) {
    const frond = new THREE.PlaneGeometry(2.3, 0.55, 6, 1);
    const f = frond.attributes.position;
    for (let j = 0; j < f.count; j++) {
      const t = (f.getX(j) + 1.15) / 2.3;
      f.setXYZ(j, f.getX(j) + 1.15, f.getY(j) * (1 - t * 0.85), 0);
      f.setZ(j, f.getY(j));
      f.setY(j, Math.sin(t * 2.6) * 0.6 - t * 0.35);
    }
    frond.rotateY((i / 8) * Math.PI * 2 + 0.3);
    frond.translate(0.6, 4.2, 0);
    parts.push(frond.toNonIndexed());
  }
  return mergeGeometries(parts);
}
const palmMat = new THREE.MeshBasicMaterial({ color: 0x0a0418, side: THREE.DoubleSide, fog: false });

function palms(scene) {
  const geo = palmShape();
  const spots = [];
  for (let x = -62; x <= 62; x += 2.7) spots.push([x + (rnd() - 0.5) * 1.4, shoreZ(x) - 1.2 - rnd()]);
  const m = new THREE.InstancedMesh(geo, palmMat, spots.length);
  const o = new THREE.Object3D();
  spots.forEach(([x, z], i) => {
    o.position.set(x, 0.5, z);
    o.rotation.y = rnd() * 6;
    o.scale.setScalar(1 + rnd() * 0.55);
    o.updateMatrix();
    m.setMatrixAt(i, o.matrix);
  });
  scene.add(m);
}

function mainland(scene) {
  const shape = new THREE.Shape();
  shape.moveTo(-110, -shoreZ(-110));
  for (let x = -106; x <= 110; x += 4) shape.lineTo(x, -shoreZ(x));
  shape.lineTo(110, 130);
  shape.lineTo(-110, 130);
  const land = new THREE.Mesh(new THREE.ShapeGeometry(shape), new THREE.MeshBasicMaterial({ color: 0x140b2e }));
  land.rotation.x = -Math.PI / 2;
  land.position.y = 0.45;
  scene.add(land);

  // the seawall and the bayfront walk, with its lamps
  const lamps = [];
  for (let x = -108; x < 108; x += 1.5) {
    const z = shoreZ(x);
    const next = shoreZ(x + 1.5);
    const wall = mesh(new THREE.BoxGeometry(Math.hypot(1.5, next - z), 0.7, 0.3), concrete, x + 0.75, 0.3, (z + next) / 2, scene);
    wall.rotation.y = -Math.atan2(next - z, 1.5);
    lamps.push([x, 0.85, z - 0.2]);
  }
  dots(scene, lamps, C.orange, 0.12, 2);

  // downtown: many plainer towers, merged by wall colour
  const walls = [
    windows('#150c33', ['#ffd48a', '#ffbe6e', '#fff0c8'], 0.42),
    windows('#110d35', ['#9fe8ff', '#cfd8ff', '#ffd48a'], 0.36),
    windows('#1e0b36', ['#ff9fd2', '#ffc27a', '#c9a6ff'], 0.36),
  ];
  const bodies = walls.map(() => []);
  const trims = [C.cyan, C.magenta, C.violet, C.green].map((color) => ({ color, parts: [] }));
  const roofLights = [];
  for (let row = 0; row < 5; row++) {
    // wide enough that a full turn of the camera still finds city at the edges
    for (let x = -108; x <= 108; x += 3.3 + rnd() * 2.4) {
      const w = 1.7 + rnd() * 1.9;
      const d = 1.6 + rnd() * 1.8;
      const centre = 1 - Math.min(1, Math.abs(x) / 70);
      // an opening low in the middle right lets the sunset through
      const gap = Math.abs(x - 14) < 13 ? 0.55 : 1;
      const h = (row === 0 ? 1.4 + rnd() * 2.2 : 2 + row * 0.9 + rnd() * rnd() * 10 + centre * 3 * rnd()) * gap;
      const z = shoreZ(x) - 4 - row * 7 - rnd() * 3;
      const kind = Math.floor(rnd() * walls.length);
      bodies[kind].push(block(w, h, d).translate(x, 0.45 + h / 2, z));
      if (h > 7 && rnd() > 0.45) bodies[kind].push(block(w * 0.6, 1.6, d * 0.6).translate(x, 0.45 + h + 0.8, z));
      if (rnd() > 0.62) {
        const trim = trims[Math.floor(rnd() * trims.length)].parts;
        trim.push(new THREE.BoxGeometry(w + 0.08, 0.14, d + 0.08).translate(x, 0.45 + h, z));
        if (rnd() > 0.5) trim.push(new THREE.BoxGeometry(0.1, h * 0.9, 0.1).translate(x + w / 2, 0.45 + h / 2, z + d / 2));
      }
      if (h > 10 && rnd() > 0.5) roofLights.push([x, h + 2.6, z]);
    }
  }
  bodies.forEach((parts, i) => scene.add(new THREE.Mesh(mergeGeometries(parts), new THREE.MeshBasicMaterial({ map: walls[i], color: 0xa596c4 }))));
  for (const { color, parts } of trims) if (parts.length) scene.add(new THREE.Mesh(mergeGeometries(parts), neon(color, 0.85)));
  dots(scene, roofLights, C.magenta, 0.14, 1.4);
  palms(scene);
}

function bayBridge(scene) {
  const lamps = [];
  const under = [];
  const rise = (x) => 0.7 + 1.1 * Math.max(0, 1 - (x / 20) ** 2);
  for (let x = -27; x < 27; x += 1.5) {
    const y = rise(x);
    const dy = rise(x + 1.5) - y;
    mesh(new THREE.BoxGeometry(1.6, 0.18, 1), concrete, x + 0.75, y + dy / 2, -23, scene).rotation.z = Math.atan2(dy, 1.5);
    lamps.push([x, y + 0.35, -22.5]);
    if (Math.round(x + 27) % 6 === 0) {
      mesh(new THREE.BoxGeometry(0.4, y, 0.7), dark, x, y / 2, -23, scene);
      under.push([x, 0.3, -22.55]);
    }
  }
  dots(scene, lamps, C.orange, 0.09, 2);
  dots(scene, under, C.magenta, 0.16, 2);
  return rise;
}

function wheel(scene) {
  const g = new THREE.Group();
  const spin = new THREE.Group();
  const R = 3.9;
  mesh(new THREE.TorusGeometry(R, 0.09, 6, 56), neon(C.cyan, 1), 0, 0, 0, spin);
  mesh(new THREE.TorusGeometry(R * 0.82, 0.04, 4, 56), neon(C.violet, 1), 0, 0, 0, spin);
  for (let i = 0; i < 8; i++) mesh(new THREE.BoxGeometry(R * 2, 0.04, 0.04), neon(C.violet, 0.7), 0, 0, 0, spin).rotation.z = (i / 8) * Math.PI;
  for (let i = 0; i < 16; i++) {
    const a = (i / 16) * Math.PI * 2;
    mesh(new THREE.SphereGeometry(0.19, 6, 4), neon(i % 2 ? C.magenta : C.warm, 1.5), Math.cos(a) * R, Math.sin(a) * R, 0, spin);
  }
  g.add(spin);
  for (const s of [-1, 1]) mesh(new THREE.BoxGeometry(0.16, 6, 0.16), steel, s * 1.2, -2.6, 0, g).rotation.z = s * 0.4;
  scene.add(g);
  return { g, spin, place: (x) => g.position.set(x, 5.2, shoreZ(x) - 1.5) };
}

function searchlights(scene) {
  return [[-6, C.cyan, 0.1], [19, C.violet, -0.26]].map(([x, color, lean]) => {
    const light = beam();
    light.geometry = new THREE.CylinderGeometry(1.1, 0.12, 50, 16, 1, true).translate(0, 25, 0);
    light.material.uniforms.color.value.set(color);
    light.material.uniforms.strength.value = 0.5;
    light.position.set(x, 1, -60);
    light.rotation.z = lean;
    scene.add(light);
    return { light, lean };
  });
}

// The bay mirrors the city; ripples break the picture into long streaks.
const WATER = {
  name: 'Bay',
  uniforms: { color: { value: null }, tDiffuse: { value: null }, textureMatrix: { value: null }, t: { value: 0 } },
  vertexShader: 'uniform mat4 textureMatrix; varying vec4 v; varying vec3 w; void main(){ v=textureMatrix*vec4(position,1.); w=(modelMatrix*vec4(position,1.)).xyz; gl_Position=projectionMatrix*viewMatrix*vec4(w,1.); }',
  fragmentShader: `uniform sampler2D tDiffuse; uniform float t; varying vec4 v; varying vec3 w; void main(){
    vec2 uv = v.xy / v.w;
    float a = sin(w.z*2.3 + sin(w.x*.6 + t*.4)*1.7 + t*.9);
    float b = sin(w.z*5.1 - w.x*1.3 - t*1.3);
    uv.x += (a*.0025 + b*.0015);
    vec3 r = vec3(0.); float sum = 0.;
    for (int i = -6; i <= 6; i++) {
      float k = 1. - abs(float(i))/7.;
      r += texture2D(tDiffuse, uv + vec2(b*.0012, float(i)*.007 + a*.003)).rgb * k;
      sum += k;
    }
    r /= sum;
    vec3 eye = normalize(cameraPosition - w);
    float graze = pow(1. - clamp(eye.y,0.,1.), 4.);
    vec3 c = vec3(.006,.004,.030) + r * (.42 + .4*graze) * (.72 + .28*smoothstep(-.5,.7,a*b));
    c += smoothstep(.8, 1., a*b) * vec3(.045,.012,.085);
    gl_FragColor = vec4(c, 1.);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }`,
};

export function createScene(host, { reducedMotion, onPick, onFrame, onUserMove, onHover, onRoomPick }) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.1;
  renderer.domElement.setAttribute('aria-hidden', 'true');
  host.prepend(renderer.domElement);

  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x4a1a55, 65, 190);
  const camera = new THREE.PerspectiveCamera(36, 1, 0.5, 400);

  scene.add(new THREE.HemisphereLight(0xd98cff, 0x140c34, 1.3));
  const sun = new THREE.DirectionalLight(0xff7a5c, 1.6);
  sun.position.set(-30, 10, -20);
  scene.add(sun);
  const fill = new THREE.DirectionalLight(0x6fa8ff, 0.7);
  fill.position.set(20, 20, 30);
  scene.add(fill);

  // dusk sky: orange at the horizon, up through hot pink into deep violet, with lit cloud streaks
  const sky = new THREE.Mesh(
    new THREE.SphereGeometry(220, 32, 24),
    new THREE.ShaderMaterial({
      side: THREE.BackSide, depthWrite: false, fog: false, uniforms: { t: { value: 0 } },
      vertexShader: 'varying vec3 p; void main(){ p=position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }',
      fragmentShader: `varying vec3 p; uniform float t;
      float hash(vec2 q){ return fract(sin(dot(q, vec2(127.1,311.7))) * 43758.5453); }
      float noise(vec2 q){ vec2 i=floor(q), f=fract(q); f=f*f*(3.-2.*f);
        return mix(mix(hash(i),hash(i+vec2(1,0)),f.x), mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x), f.y); }
      void main(){
        vec3 n = normalize(p);
        float h = clamp(n.y, 0., 1.);
        float az = atan(n.x, -n.z);
        vec3 c = mix(vec3(1.0,.40,.055), vec3(1.,.22,.19), smoothstep(.035, .105, h));
        c = mix(c, vec3(.43,.12,.34), smoothstep(.085, .165, h));
        c = mix(c, vec3(.066,.083,.27), smoothstep(.14, .25, h));
        c = mix(c, vec3(.012,.006,.075), smoothstep(.24, .65, h));
        vec2 q = vec2(az*7. + h*9., h*40.);
        float cloud = noise(q) * .52 + noise(q*2.7) * .28 + noise(q*6.3) * .14 + noise(q*14.) * .06;
        float band = smoothstep(.02,.05,h) * (1.-smoothstep(.16,.32,h));
        c = mix(c, mix(vec3(1.0,.34,.30), vec3(.86,.23,.39), smoothstep(.04,.14,h)), smoothstep(.54,.78,cloud) * band * .85);
        float glow = distance(n * vec3(1.,2.6,1.), normalize(vec3(.22,.0,-1.)));
        c += vec3(1.0,.36,.08) * exp(-glow*5.) * .8;
        vec2 sp = vec2(az * 46., h * 70.);
        float s = hash(floor(sp));
        float star = step(.962, s) * smoothstep(.24, .5, h) * (1. - smoothstep(.0, .3, length(fract(sp) - .5)));
        c += vec3(.9, .86, 1.) * star * (.5 + .5 * sin(t * 1.7 + s * 90.));
        gl_FragColor = vec4(c, 1.);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
    }),
  );
  scene.add(sky);

  mainland(scene);
  const bridgeRise = bayBridge(scene);
  // traffic on the bridge: headlights one way, tail lights the other
  const carGeo = new THREE.SphereGeometry(0.1, 6, 5);
  const cars = Array.from({ length: 16 }, (_, i) => {
    const out = i % 2 === 0;
    return { m: mesh(carGeo, neon(out ? 0xfff2d0 : C.cinnabar, 2.4), 0, 0, out ? -22.72 : -23.28, scene), dir: out ? 1 : -1, at: rnd() * 54, speed: 1.6 + rnd() * 1.4 };
  });
  cars.forEach((c) => c.m.position.set(c.at - 27, bridgeRise(c.at - 27) + 0.32, c.m.position.z));
  const bigWheel = wheel(scene);
  const skyBeams = searchlights(scene);

  const water = new Reflector(new THREE.CircleGeometry(170, 64), { textureWidth: 1024, textureHeight: 1024, clipBias: 0.003, shader: WATER, multisample: 0 });
  water.rotation.x = -Math.PI / 2;
  scene.add(water);

  // small boats out on the bay, each carrying one warm light
  const floaters = [[-19, -9], [-9, -14], [0.5, -15], [10, -13], [19, -8], [-17, 6], [18, 8], [-8, 13], [14, -19], [-25, -13]].map(([x, z]) => {
    const boat = new THREE.Group();
    mesh(new THREE.BoxGeometry(1.1, 0.16, 0.34), std(0xc8bfe8), 0, 0.1, 0, boat);
    mesh(new THREE.SphereGeometry(0.11, 8, 6), neon(C.warm, 2.2), 0.2, 0.34, 0, boat);
    boat.position.set(x, 0, z);
    boat.rotation.y = rnd() - 0.5;
    scene.add(boat);
    return { m: boat, x, phase: rnd() * 6 };
  });

  // an airship drifting over downtown: decoration only, it carries no reading
  const airship = new THREE.Group();
  const envelope = mesh(new THREE.SphereGeometry(1, 20, 12), std(0x3a2d6e, { emissive: new THREE.Color(0x7a3a9a), emissiveIntensity: 0.5, flatShading: false }), 0, 0, 0, airship);
  envelope.scale.set(3.1, 0.85, 0.85);
  mesh(new THREE.BoxGeometry(0.9, 0.22, 0.3), dark, 0.2, -0.95, 0, airship);
  for (const r of [0, Math.PI / 2]) mesh(new THREE.BoxGeometry(0.7, 1.1, 0.04), dark, -2.7, 0, 0, airship).rotation.x = r;
  const airshipLamp = mesh(new THREE.SphereGeometry(0.1, 8, 6), neon(C.cinnabar, 2.6), 0.2, -1.12, 0, airship);
  mesh(new THREE.SphereGeometry(0.07, 6, 5), neon(C.warm, 2.2), 3.1, 0, 0, airship);
  airship.position.set(-22, 15, -34);
  scene.add(airship);

  // gulls wheeling over the bay, a ferry crossing in front, and now and then a shooting star: decoration only, none carries a reading
  const wingGeo = new THREE.PlaneGeometry(0.5, 0.16).rotateX(-Math.PI / 2).translate(0.25, 0, 0);
  const wingMat = new THREE.MeshBasicMaterial({ color: 0xe9e2ff, side: THREE.DoubleSide });
  // with motion off they would hang still in a row and read as a marker, so they are left out
  const gulls = Array.from({ length: reducedMotion ? 0 : 7 }, (_, i) => {
    const g = new THREE.Group();
    const wings = [1, -1].map((s) => {
      const w = mesh(wingGeo, wingMat, 0, 0, 0, g);
      w.scale.x = s;
      return w;
    });
    g.position.set(-6 + i * 0.9, 9 + (i % 3) * 0.5, 4 - (i % 2) * 0.8);
    scene.add(g);
    return { g, wings, phase: rnd() * 6, r: 9 + rnd() * 5, h: 8.5 + rnd() * 3, lag: i * 0.22 };
  });
  const ferry = new THREE.Group();
  mesh(new THREE.BoxGeometry(3.2, 0.4, 0.9), std(0xd9d2f2), 0, 0.22, 0, ferry);
  mesh(new THREE.BoxGeometry(2.2, 0.36, 0.7), std(0x2a2350), -0.1, 0.6, 0, ferry);
  mesh(new THREE.BoxGeometry(2.1, 0.1, 0.72), neon(C.warm, 1.6), -0.1, 0.6, 0, ferry);
  mesh(new THREE.SphereGeometry(0.09, 6, 5), neon(C.cyan, 2.4), 1.5, 0.55, 0, ferry);
  ferry.position.set(-30, 0, 15);
  scene.add(ferry);
  const star = mesh(new THREE.PlaneGeometry(9, 0.14),
    new THREE.MeshBasicMaterial({ map: glowDot, color: 0xfff2e0, transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending, fog: false, side: THREE.DoubleSide }), 0, 36, -150, scene);
  star.rotation.z = -0.5;

  const chopper = new THREE.Group();
  mesh(new THREE.BoxGeometry(0.9, 0.3, 0.32), std(0x2a2350), 0, 0, 0, chopper);
  mesh(new THREE.BoxGeometry(0.7, 0.08, 0.08), std(0x2a2350), -0.7, 0.05, 0, chopper);
  const rotor = mesh(new THREE.BoxGeometry(1.7, 0.03, 0.1), std(0x9088b8), 0, 0.2, 0, chopper);
  const chopperLamp = mesh(new THREE.SphereGeometry(0.12, 8, 6), neon(C.cinnabar, 2.6), 0, -0.22, 0, chopper);
  chopper.position.set(30, 17, -6);
  scene.add(chopper);

  // ---- the plots ----
  const plots = {};
  const pickables = [];
  let inside = null; // { room, id } while the picture shows the inside of a tower
  const bridges = new THREE.Group();
  scene.add(bridges);

  const frameGeo = new THREE.EdgesGeometry(new THREE.BoxGeometry(0.62, 0.26, 0.22));
  const frameMat = new THREE.LineBasicMaterial({ color: new THREE.Color(0xb9a8ff).multiplyScalar(1.5) });
  function makePlot(id, build, quayR, rim) {
    const g = new THREE.Group();
    quay(g, quayR, rim);
    let glow = glassMat();
    const five = [];
    let column = null;
    let columnHeight = 0;
    let cap = null;
    let top;
    if (id === 'month-tlt') top = build(g, glow, five);
    else if (id === 'vol-spy') {
      glow = std(0x6a5a90, { map: floorsTex, emissiveMap: floorsTex, emissive: new THREE.Color(C.warm), emissiveIntensity: 0.3 });
      ({ top, column, cap, height: columnHeight } = build(g, glow));
    } else if (id === 'house') {
      glow = std(0x6a5aa0, { map: latticeTex, emissiveMap: latticeTex, emissive: new THREE.Color(0xffffff), emissiveIntensity: 1.1, flatShading: false });
      top = build(g, glow);
    } else top = build(g, glow);
    g.traverse((o) => (o.userData.id = id));
    // the tower's own light strips, so they can go down when the bot missed its run or the market was shut
    const trims = new Map();
    g.traverse((o) => o.material?.isMeshBasicMaterial && o.material.visible && !o.material.transparent && trims.set(o.material, o.material.color.clone()));
    pickables.push(g); // the empty plot takes a tap too: it shows its label

    const select = mesh(new THREE.TorusGeometry(quayR + 0.4, 0.09, 6, 64), neon(0xbff6ff, 1.8), 0, 0.45, 0, g);
    select.rotation.x = Math.PI / 2;
    select.visible = false;

    const streak = new THREE.Mesh(
      new THREE.PlaneGeometry(2.8, 8),
      new THREE.MeshBasicMaterial({ map: streakTex, color: C.amber, transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending }),
    );
    streak.rotation.x = -Math.PI / 2;
    streak.position.set(0, 0.04, quayR + 3.6);
    g.add(streak);

    const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowDot, color: C.amber, transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending }));
    halo.position.y = top * 0.55;
    halo.scale.set(8, 12, 1);
    g.add(halo);

    let light = null, ring = null, flag = null, boat = null, confetti = null;
    if (id !== 'house' && id !== 'lot') {
      light = beam();
      light.position.y = top + 7;
      g.add(light);
      ring = new THREE.Group();
      mesh(new THREE.TorusGeometry(2.2, 0.11, 6, 48), neon(C.amber, 1.7), 0, 0, 0, ring).rotation.x = Math.PI / 2;
      for (let i = 0; i < 3; i++) {
        const a = (i / 3) * Math.PI * 2;
        mesh(new THREE.OctahedronGeometry(0.24), neon(0xffe0a8, 1.5), Math.cos(a) * 2.2, 0, Math.sin(a) * 2.2, ring);
      }
      ring.position.y = top * 0.72;
      g.add(ring);
      flag = new THREE.Group();
      mesh(new THREE.CylinderGeometry(0.09, 0.09, 4.2, 6), steel, 0, 2.1, 0, flag);
      const cloth = new THREE.Shape([new THREE.Vector2(0, 0), new THREE.Vector2(2.4, -0.7), new THREE.Vector2(0, -1.5)]);
      mesh(new THREE.ShapeGeometry(cloth), new THREE.MeshBasicMaterial({ color: new THREE.Color(1.1, 0.0, 0.015), side: THREE.DoubleSide }), 0.05, 4.2, 0, flag);
      flag.position.set(1.4, 0.3, 1.5);
      flag.scale.setScalar(0.8);
      flag.rotation.z = -0.2;
      g.add(flag);
      boat = launch(C.jade);
      scene.add(boat);
      confetti = new THREE.Group();
      const bit = new THREE.PlaneGeometry(0.28, 0.28);
      const bitMat = new THREE.MeshBasicMaterial({ color: C.jade, side: THREE.DoubleSide });
      for (let i = 0; i < 40; i++) {
        const b = mesh(bit, bitMat, (rnd() - 0.5) * 4.4, rnd() * top, (rnd() - 0.5) * 4.4, confetti);
        b.rotation.set(rnd() * 3, rnd() * 3, rnd() * 3);
      }
      g.add(confetti);
      for (const o of [light, ring, flag, boat, confetti]) o.visible = false;
    }
    let beacon = null, pulse = null, drone = null, droneLamp = null;
    // a signal mast: ten blocks, oldest at the foot, one for each of the bot's last ten weekdays
    const mast = [];
    if (ring) {
      const mx = -quayR * 0.74, mz = quayR * 0.58;
      mesh(new THREE.BoxGeometry(0.07, 3.9, 0.07), steel, mx, 2.3, mz, g).userData.id = id;
      for (let i = 0; i < 10; i++) {
        const b = mesh(new THREE.BoxGeometry(0.62, 0.26, 0.22), new THREE.MeshBasicMaterial({ color: 0x40356e }), mx, 0.75 + i * 0.36, mz, g);
        b.userData.id = id;
        b.visible = false;
        // an empty slot is a lit frame, so a mast with no runs yet reads as a gauge waiting, not as a broken one
        b.frame = new THREE.LineSegments(frameGeo, frameMat);
        b.frame.position.copy(b.position);
        b.frame.visible = false;
        b.frame.raycast = () => {};
        g.add(b.frame);
        mast.push(b);
      }
    }
    if (ring) {
      drone = new THREE.Group();
      mesh(new THREE.BoxGeometry(0.55, 0.12, 0.55), std(0x1c1838), 0, 0, 0, drone);
      mesh(new THREE.BoxGeometry(0.9, 0.03, 0.08), std(0x9088b8), 0, 0.09, 0, drone);
      droneLamp = mesh(new THREE.SphereGeometry(0.12, 8, 6), neon(C.cinnabar, 2.8), 0, -0.15, 0, drone);
      // a red cone of light under it, sweeping the tower it was sent to look at
      const scan = beam();
      scan.geometry = new THREE.CylinderGeometry(0.75, 0.04, 2.2, 12, 1, true).translate(0, 1.1, 0);
      scan.rotation.x = Math.PI;
      scan.material.uniforms.color.value.set(C.cinnabar);
      scan.material.uniforms.strength.value = 0.55;
      drone.add(scan);
      drone.scale.setScalar(1.7);
      drone.position.set(quayR + 0.7, top * 0.74, 0);
      drone.visible = false;
      g.add(drone);
      beacon = mesh(new THREE.SphereGeometry(0.13, 8, 6), neon(C.cinnabar, 2.6), 0, top + 0.25, 0, g);
      pulse = mesh(new THREE.RingGeometry(0.93, 1, 72),
        new THREE.MeshBasicMaterial({ color: C.amber, transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide }), 0, 0.5, 0, g);
      pulse.rotation.x = -Math.PI / 2;
    }
    scene.add(g);
    // the banded tower keeps its windows low so the five bands read first
    const windowScale = five.length ? 0.55 : 1;
    plots[id] = { id, g, trims, glow, five, windowScale, column, columnHeight, cap, top, select, streak, halo, light, ring, flag, boat, confetti, quayR, state: null, beacon, pulse, drone, droneLamp, pulseAt: -9, phase: rnd() * 6, mast, mastKey: '', mastAt: null, mastTo: [] };
  }

  makePlot('ibs-qqq', steppedTower, 2.4, C.cyan);
  makePlot('ibs-spy', twinSpires, 2.4, C.magenta);
  makePlot('month-tlt', bandTower, 2.4, C.violet);
  makePlot('vol-spy', atriumTower, 2.4, C.blue);
  makePlot('house', arena, 3.9, C.orange);
  makePlot('lot', emptyLot, 2.3, C.orange);

  // ---- the crew in the city ----
  const spire = makeSpire(scene);
  pickables.push(spire.group);
  const spots = { yearly: { g: spire.group, get top() { return spire.height; } } };
  function setYearly(record) {
    spire.setData(record);
    if (!inside && !userMoved && viewName === 'skyline') resize();
    dirty = true;
  }
  for (const [id, build] of [['keeper', lighthouse], ['judge', jetty]]) {
    const g = new THREE.Group();
    const parts = build(g);
    g.traverse((o) => (o.userData.id = id));
    pickables.push(g);
    scene.add(g);
    spots[id] = { id, g, rx: 1, ...parts };
  }
  let keeperBad = false;

  function buildBridges() {
    bridges.traverse((o) => o.geometry?.dispose());
    bridges.clear();
    const h = plots.house.g.position;
    const lamp = new THREE.SphereGeometry(0.1, 8, 6);
    const lampMat = neon(C.orange, 2);
    for (const p of Object.values(plots)) {
      if (p.id === 'house') continue;
      const to = p.g.position;
      const dir = new THREE.Vector3().subVectors(to, h);
      const len = dir.length();
      dir.normalize();
      const a = h.clone().addScaledVector(dir, 3.6);
      const span = len - 3.6 - p.quayR * 0.9;
      if (span <= 0) continue;
      const mid = a.clone().addScaledVector(dir, span / 2);
      const deck = mesh(new THREE.BoxGeometry(0.75, 0.14, span), concrete, mid.x, 0.26, mid.z, bridges);
      deck.rotation.y = Math.atan2(dir.x, dir.z);
      if (p.id === 'lot') continue;
      for (let s = 0.7; s < span; s += 1.3) {
        const at = a.clone().addScaledVector(dir, s);
        for (const side of [-0.42, 0.42]) mesh(lamp, lampMat, at.x + dir.z * side, 0.46, at.z - dir.x * side, bridges);
      }
    }
  }

  // ---- camera ----
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enablePan = false;
  controls.enableDamping = !reducedMotion;
  const TILT = [0.5, 1.62];
  [controls.minPolarAngle, controls.maxPolarAngle] = TILT;
  controls.minAzimuthAngle = -1.2;
  controls.maxAzimuthAngle = 1.2;
  // OrbitControls blocks all touch scrolling; give up-and-down swipes back to the page
  renderer.domElement.style.touchAction = 'pan-y';
  let userMoved = false;
  let layoutName = null;
  let size = { w: 1, h: 1 };
  // how far the picture is slid up or down, so the water fills the foot and the sky the head
  let slide = 0;

  // the slide belongs to the skyline view only; other viewpoints look straight at their subject
  let slideK = 1;
  let fitDist = 60;
  let viewName = 'skyline';
  let baseAz = 0;
  let fly = null;
  let swayT0 = 0; // the idle sway starts from the middle each time a view is taken up, so it never has to catch up
  const applySlide = () => camera.setViewOffset(size.w, size.h, 0, (slide * slideK * size.h) / 2, size.w, size.h);

  /** Where the camera stands for a named view, or for one building. Angles in radians, from straight ahead and from straight up. */
  function viewpoint(name) {
    const p = plots[name] ?? spots[name];
    if (p) {
      const { x, z } = p.g.position;
      return { target: new THREE.Vector3(x, p.top * 0.45, z), az: x * 0.022, polar: spots[name] ? 1.2 : 1.3, dist: Math.max(17, p.top * 2.3 + 8), slide: 0 };
    }
    return {
      skyline: { target: new THREE.Vector3(0, 4, 0), az: 0, polar: Math.PI / 2 - PITCH[layoutName], dist: fitDist, slide: 1 },
      helicopter: { target: new THREE.Vector3(0, 3, layoutName === 'tall' ? 2 : 0), az: 0.42, polar: 0.74, dist: fitDist * 1.5, slide: 0 },
      waterline: { target: new THREE.Vector3(0, 5.5, 0), az: -0.32, polar: 1.62, dist: fitDist * 0.8, slide: 0 },
      bridge: { target: new THREE.Vector3(0, 4, 0), az: 1.02, polar: 1.34, dist: fitDist * 0.9, slide: 0 },
      // close and high, looking across the tower tops toward the sunset
      rooftop: layoutName === 'tall'
        ? { target: new THREE.Vector3(0, 5, -4), az: -0.16, polar: 0.98, dist: fitDist * 0.98, slide: 0 }
        : { target: new THREE.Vector3(0, 5, -1), az: -0.4, polar: 0.98, dist: fitDist * 0.86, slide: 0 },
      // a slow swing from one side of the bay to the other
      drift: { target: new THREE.Vector3(0, 4, 0), az: 0, polar: 1.3, dist: fitDist * 0.95, slide: 0 },
    }[name];
  }
  const standAt = (v) => v.target.clone().add(
    new THREE.Vector3(Math.sin(v.polar) * Math.sin(v.az), Math.cos(v.polar), Math.sin(v.polar) * Math.cos(v.az)).multiplyScalar(v.dist));

  function setView(name, instant = false) {
    const v = viewpoint(name);
    if (!v) return;
    viewName = name;
    baseAz = v.az;
    userMoved = false;
    controls.minDistance = 8;
    controls.maxDistance = fitDist * 1.7;
    [controls.minPolarAngle, controls.maxPolarAngle] = TILT; // a touch narrows these to the current tilt
    if (instant || reducedMotion) {
      fly = null;
      swayT0 = null;
      camera.position.copy(standAt(v));
      controls.target.copy(v.target);
      slideK = v.slide;
      applySlide();
      controls.update();
    } else {
      fly = { t0: clock.getElapsedTime(), p0: camera.position.clone(), q0: controls.target.clone(), s0: slideK, p1: standAt(v), q1: v.target, s1: v.slide };
    }
    dirty = true;
  }

  function fit() {
    const tall = layoutName === 'tall';
    const target = new THREE.Vector3(0, 4, 0);
    const pitch = PITCH[layoutName];
    const dir = new THREE.Vector3(0, Math.sin(pitch), Math.cos(pitch));
    [controls.minPolarAngle, controls.maxPolarAngle] = TILT;
    // room kept for the labels above the tallest tower and under the nearest quay
    const hi = 1 - (2 * (size.w <= 700 ? 132 : 95)) / size.h;
    const lo = -1 + (2 * (size.w <= 700 ? 128 : 150)) / size.h;
    const points = [];
    for (const p of Object.values(plots)) {
      const { x, z } = p.g.position;
      const r = p.quayR * 0.9;
      points.push([x - r, 0, z], [x + r, 0, z], [x, 0, z + r * 0.7], [x, p.top, z]);
    }
    for (const p of Object.values(spots)) {
      const { x, z } = p.g.position;
      points.push([x - p.rx, 0, z], [x + p.rx, 0, z], [x, p.top, z]);
    }
    camera.clearViewOffset();
    const v = new THREE.Vector3();
    let dist = 24;
    let minY = 0;
    let maxY = 0;
    for (; dist < 140; dist += 0.5) {
      camera.position.copy(target).addScaledVector(dir, dist);
      camera.lookAt(target);
      camera.updateMatrixWorld();
      let wide = 0;
      minY = Infinity;
      maxY = -Infinity;
      for (const p of points) {
        v.set(...p).project(camera);
        wide = Math.max(wide, Math.abs(v.x));
        minY = Math.min(minY, v.y);
        maxY = Math.max(maxY, v.y);
      }
      if (wide < 0.95 && maxY - minY <= hi - lo) break;
    }
    slide = lo - minY + Math.max(0, hi - lo - (maxY - minY)) * 0.3;
    fitDist = dist;
    applySlide();
    controls.target.copy(target);
    controls.minDistance = dist * 0.6;
    controls.maxDistance = dist * 1.25;
    controls.update();
  }

  const composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: 4 }));
  composer.addPass(new RenderPass(scene, camera));
  composer.addPass(new UnrealBloomPass(new THREE.Vector2(256, 256), 0.55, 0.5, 0.82));
  composer.addPass(new OutputPass());

  let dirty = true;
  function resize() {
    const w = host.clientWidth;
    const h = host.clientHeight;
    if (!w || !h) return;
    size = { w, h };
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h, false);
    composer.setPixelRatio(renderer.getPixelRatio());
    composer.setSize(w, h);
    const next = w / h < 0.85 ? 'tall' : 'wide';
    if (next !== layoutName) {
      layoutName = next;
      userMoved = false;
      for (const [id, [x, z]] of Object.entries(LAYOUTS[next])) plots[id].g.position.set(x, 0, z);
      for (const [id, [x, z, turn, rx]] of Object.entries(SPOTS[next])) {
        spots[id].g.position.set(x, 0, z);
        spots[id].g.rotation.y = turn;
        spots[id].rx = rx;
      }
      bigWheel.place(next === 'tall' ? -6.5 : -15);
      // the phone layout has no open water in the picture for it to cross, so there it is left out
      ferry.visible = next !== 'tall';
      // the cyan searchlight rises between towers on either screen, never looking like one bot's beam
      skyBeams[0].light.position.x = next === 'tall' ? 2.5 : -6;
      buildBridges();
    }
    if (!userMoved) {
      fit();
      if (viewName !== 'skyline') setView(viewName, true);
    } else applySlide();
    inside?.room.resize(w, h);
    dirty = true;
  }
  new ResizeObserver(resize).observe(host);
  resize();

  controls.addEventListener('start', () => {
    userMoved = true;
    fly = null;
    onUserMove?.();
  });
  controls.addEventListener('change', () => (dirty = true));

  // A finger may turn the city sideways, never tilt it: an up-and-down swipe is for scrolling the page.
  renderer.domElement.addEventListener('pointerdown', (e) => {
    const touch = e.pointerType === 'touch';
    const tilt = controls.getPolarAngle();
    controls.minPolarAngle = touch ? tilt : TILT[0];
    controls.maxPolarAngle = touch ? tilt : TILT[1];
  }, { capture: true });

  // ---- picking: a tap counts only if the pointer barely moved ----
  const ray = new THREE.Raycaster();
  let down = null;
  renderer.domElement.addEventListener('pointerdown', (e) => (down = { x: e.clientX, y: e.clientY }));
  const pointAt = (e) => {
    const r = renderer.domElement.getBoundingClientRect();
    return new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  };
  const hitAt = (e) => {
    ray.setFromCamera(pointAt(e), camera);
    return ray.intersectObjects(pickables, true).find((h) => h.object.isMesh && (h.object.visible || h.object.frame?.visible) && h.object.userData.id)?.object.userData.id ?? null;
  };
  // a mouse resting on a building shows its label; inside a room it only changes the pointer
  let hoverAt = 0;
  let hovered = null;
  renderer.domElement.addEventListener('pointermove', (e) => {
    if (e.pointerType !== 'mouse' || e.buttons || performance.now() - hoverAt < 60) return;
    hoverAt = performance.now();
    const id = inside ? inside.room.pick(pointAt(e))?.id ?? null : hitAt(e);
    renderer.domElement.style.cursor = id && id !== 'window' && id !== 'clock' ? 'pointer' : '';
    if (inside || id === hovered) return;
    hovered = id;
    onHover?.(id);
  });
  renderer.domElement.addEventListener('pointerleave', () => {
    if (hovered) onHover?.((hovered = null));
  });
  renderer.domElement.addEventListener('pointerup', (e) => {
    if (!down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 6) return;
    if (inside) {
      const hit = inside.room.pick(pointAt(e));
      if (hit) onRoomPick?.(hit.id, hit.uv);
      return;
    }
    const r = renderer.domElement.getBoundingClientRect();
    ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), camera);
    const hit = ray.intersectObjects(pickables, true).find((h) => h.object.isMesh && (h.object.visible || h.object.frame?.visible) && h.object.userData.id); // an empty mast slot still takes a tap for its tower
    if (hit) onPick(hit.object.userData.id, hit.object.userData.year);
  });

  // ---- what each state looks like (every state also has words on its label) ----
  const LOOK = {
    resting: { lamp: 0.22, tint: C.warm, halo: 0.02 },
    watching: { lamp: 0.6, tint: C.warm, halo: 0.1, ring: true },
    holding: { lamp: 1.15, tint: C.warm, halo: 0.18, beam: C.amber, strength: 0.6 },
    win: { lamp: 1.2, tint: 0x9dffd0, halo: 0.34, beam: C.jade, strength: 0.85, boat: C.jade, halocolor: C.jade },
    even: { lamp: 1.05, tint: C.warm, halo: 0.22, beam: C.amber, strength: 0.75, boat: C.amber },
    loss: { lamp: 0.95, tint: 0xff7a62, halo: 0.28, beam: C.cinnabar, strength: 0.85, boat: C.cinnabar, halocolor: C.cinnabar },
    missed: { lamp: 0.05, tint: C.cool, halo: 0, flag: true },
    shut: { lamp: 0.09, tint: C.cool, halo: 0 },
    norecord: { lamp: 0.09, tint: C.cool, halo: 0 },
  };

  function setState(state) {
    for (const b of state.bots) {
      const p = plots[b.id];
      if (!p) continue;
      // a sale at exactly 0.00% is neither a win nor a loss: amber
      const key = b.state === 'sold' ? (b.soldPct > 0 ? 'win' : b.soldPct < 0 ? 'loss' : 'even') : b.state;
      const look = LOOK[key] ?? LOOK.norecord;
      // a ring spreads over the water the moment a tower buys or sells
      const traded = key === 'win' || key === 'loss' || key === 'even' || (key === 'holding' && b.position?.days === 0);
      if (p.state && p.state !== key && traded && p.pulse) {
        p.pulseAt = clock.getElapsedTime();
        p.pulse.material.color.set(look.beam);
      }
      p.state = key;
      const trimLevel = key === 'missed' || key === 'shut' || key === 'norecord' ? 0.3 : key === 'resting' ? 0.75 : 1;
      p.trims.forEach((full, m) => m.color.copy(full).multiplyScalar(trimLevel));
      p.glow.emissive.set(look.tint);
      p.base = look.lamp * p.windowScale;
      p.glow.emissiveIntensity = p.base;
      p.halo.material.opacity = look.halo;
      p.halo.material.color.set(look.halocolor ?? C.amber);
      p.streak.material.opacity = look.lamp * 0.28;
      p.streak.material.color.set(look.beam ?? C.amber);
      p.ring.visible = !!look.ring;
      p.flag.visible = !!look.flag;
      // the atrium shows its level with the light inside, so it needs no beam
      p.light.visible = !!look.beam && !p.column;
      if (look.beam) {
        p.light.material.uniforms.color.value.set(look.beam);
        p.light.material.uniforms.strength.value = look.strength;
      }
      p.boat.visible = !!look.boat;
      p.confetti.visible = key === 'win';
      if (look.boat) p.boat.traverse((o) => o.material?.emissive?.set(look.boat));
      if (p.column) {
        const level = b.target ?? b.lastTarget ?? 0;
        const h = Math.max(0.15, (p.columnHeight * level) / 100);
        p.column.scale.y = h;
        p.column.position.y = 0.5 + h / 2;
        p.cap.position.y = 0.5 + h;
        p.column.visible = p.cap.visible = level > 0;
        // the cap dims with the fill on a shut or missed day
        p.cap.material.color.set(look.tint).multiplyScalar(Math.min(1.3, 0.25 + look.lamp));
      }
      if (p.five.length) {
        const lit = b.state === 'holding' ? Math.min(5, (b.position?.days ?? 0) + 1) : b.state === 'sold' ? 5 : 0;
        p.five.forEach((m, i) => {
          m.emissive.set(i < lit ? look.tint : C.violet);
          m.emissiveIntensity = i < lit ? 1.5 : 0.2;
        });
      }
    }
    const h = plots.house;
    h.glow.emissiveIntensity = state.shut ? 0.12 : 1.1;
    h.halo.material.opacity = state.shut ? 0 : 0.14;
    h.halo.material.color.set(C.magenta);
    h.streak.material.opacity = state.shut ? 0.04 : 0.3;
    h.streak.material.color.set(C.magenta);
    dirty = true;
  }

  /** The dispatcher sends a drone to circle each tower named here. */
  function setPatrol(ids) {
    for (const p of Object.values(plots)) if (p.drone) p.drone.visible = ids.includes(p.id);
    dirty = true;
  }

  /** Each bot's last weekdays, oldest first: 'missed' is red; 'norecord' and a bot that logged the market as shut are empty frames; the rest are green. */
  function setHistory(runs) {
    const now = clock.getElapsedTime();
    for (const [id, run] of Object.entries(runs)) {
      const p = plots[id];
      if (!p?.mast.length) continue;
      const key = run.join();
      if (key === p.mastKey) continue;
      p.mastKey = key;
      const dim = (x) => x === 'norecord' || x === 'shut';
      p.mastTo = run.slice(-10).map((x) => new THREE.Color(x === 'missed' ? C.cinnabar : dim(x) ? 0x40356e : C.jade).multiplyScalar(x === 'missed' ? 1.7 : dim(x) ? 1 : 1.25));
      p.mast.forEach((b, i) => {
        // a day with no record is an empty slot: the frame alone, with no block in it
        const empty = dim(run.slice(-10)[i]);
        b.visible = i < p.mastTo.length && !empty;
        b.frame.visible = i < p.mastTo.length && empty;
        if (b.visible) b.material.color.copy(p.mastTo[i]).multiplyScalar(reducedMotion ? 1 : 0.15);
      });
      p.mastAt = reducedMotion ? null : now;
    }
    dirty = true;
  }

  /** The record keeper's lamp and the judge's lamps. */
  function setCrew({ keeper, trades, needed }) {
    keeperBad = keeper !== 'ok';
    const k = spots.keeper;
    k.lampMat.color.set(keeperBad ? C.cinnabar : C.warm).multiplyScalar(2.6);
    k.lamp.visible = true;
    for (const b of k.beams) b.visible = !keeperBad;
    const j = spots.judge;
    // fifty lamps stand for the number needed, whatever that number is
    const lit = Math.min(JUDGE_LAMPS, Math.floor((JUDGE_LAMPS * trades) / needed));
    const on = new THREE.Color(C.warm).multiplyScalar(2.3);
    const off = new THREE.Color(0x6a58b0);
    for (let i = 0; i < JUDGE_LAMPS; i++) j.lamps.setColorAt(i, i < lit ? on : off);
    j.lamps.instanceColor.needsUpdate = true;
    j.trim.color.set(trades >= needed ? C.jade : C.cyan).multiplyScalar(1.2);
    dirty = true;
  }

  function select(id) {
    for (const p of Object.values(plots)) p.select.visible = p.id === id;
    dirty = true;
  }

  const anchor = new THREE.Vector3();
  function project(id) {
    const p = plots[id] ?? spots[id];
    anchor.set(p.g.position.x, p.top + 0.3, p.g.position.z);
    // The arena and the empty lot are labelled in front, and on a phone so are the two near towers.
    const tall = layoutName === 'tall';
    const below = id === 'house' || id === 'lot' || (tall && (id === 'month-tlt' || id === 'vol-spy'));
    if (below) anchor.set(p.g.position.x, 0.1, p.g.position.z + p.quayR * 0.8);
    // the judge's label hangs by the scales at the jetty's end, not over the middle of the deck
    if (id === 'judge') p.g.localToWorld(anchor.set(4, tall ? 0.1 : p.top + 0.3, 0));
    if (id === 'judge' && tall) anchor.z += 1.3;
    anchor.project(camera);
    const hidden = anchor.z > 1 || Math.abs(anchor.x) > 1.02 || Math.abs(anchor.y) > 1.02;
    const pos = { x: ((anchor.x + 1) / 2) * size.w, y: ((1 - anchor.y) / 2) * size.h, below: below || (id === 'judge' && tall), hidden };
    if (id === 'yearly' && spire.targets.length && !hidden) {
      // Keep other labels off the selectable floors and beacon, including during a camera move.
      const base = anchor.copy(p.g.position).project(camera);
      const x = (base.x + 1) * size.w / 2;
      const y = (1 - base.y) * size.h / 2;
      const r = 1.8 * camera.projectionMatrix.elements[5] * size.h / (2 * p.g.position.distanceTo(camera.position));
      pos.bounds = { x: Math.min(x, pos.x) - r, y: pos.y, width: Math.abs(x - pos.x) + 2 * r, height: Math.max(0, y - pos.y) };
    }
    return pos;
  }

  function animate(t) {
    spire.tick(t);
    water.material.uniforms.t.value = t;
    sky.material.uniforms.t.value = t;
    for (const c of cars) {
      const x = ((((c.at + t * c.speed * c.dir) % 54) + 54) % 54) - 27;
      c.m.position.x = x;
      c.m.position.y = bridgeRise(x) + 0.32;
    }
    chopper.position.set(Math.cos(t * 0.09) * 30, 17 + Math.sin(t * 0.4) * 0.8, -6 + Math.sin(t * 0.09) * 15);
    chopper.rotation.y = -t * 0.09 + Math.PI / 2;
    rotor.rotation.y = t * 22;
    chopperLamp.visible = (t * 1.5) % 1 < 0.22;
    airship.position.set(((t * 0.55 + 38) % 120) - 60, 15 + Math.sin(t * 0.3) * 0.4, -34);
    airshipLamp.visible = (t * 0.9) % 1 < 0.25;
    for (const b of gulls) {
      const a = t * 0.25 + b.lag;
      b.g.position.set(-2 + Math.cos(a) * b.r, b.h + Math.sin(t * 0.6 + b.phase) * 0.4, 2 + Math.sin(a) * b.r * 0.6);
      b.g.rotation.y = -a;
      const flap = Math.sin(t * 7 + b.phase) * 0.6;
      b.wings[0].rotation.z = flap;
      b.wings[1].rotation.z = -flap;
    }
    ferry.position.x = ((t * 0.8 + 80) % 220) - 110; // it turns round beyond the ends of the shore, past what any view shows
    // one shooting star every eleven seconds, from a different place each time
    const sk = (t % 11) / 0.9;
    star.material.opacity = sk < 1 ? Math.sin(sk * Math.PI) * 0.9 : 0;
    if (sk < 1) star.position.set(((Math.floor(t / 11) * 37) % 120) - 60 + sk * 19, 36 - sk * 10.5, -150);
    bigWheel.spin.rotation.z = t * 0.06;
    skyBeams.forEach(({ light, lean }, i) => (light.rotation.z = lean + Math.sin(t * 0.11 + i * 2) * 0.07));
    for (const f of floaters) {
      f.m.position.x = f.x + Math.sin(t * 0.15 + f.phase) * 0.9;
      f.m.position.y = Math.sin(t * 1.3 + f.phase) * 0.03;
    }
    spots.keeper.sweep.rotation.y = t * 0.55;
    spots.keeper.lamp.visible = !keeperBad || (t * 1.2) % 1 < 0.55;
    for (const p of Object.values(plots)) {
      if (!p.ring) continue;
      if (p.mastAt !== null) {
        // the blocks light one after another, foot to head
        const k = (t - p.mastAt) / 0.07;
        p.mastTo.forEach((c, i) => p.mast[i].material.color.copy(c).multiplyScalar(Math.max(0.15, Math.min(1, k - i))));
        if (k > p.mastTo.length) p.mastAt = null;
      }
      p.ring.rotation.y = t * 0.6;
      p.beacon.visible = (t * 0.8 + p.phase) % 1 < 0.3;
      if (p.drone.visible) {
        const a = t * 0.7 + p.phase;
        p.drone.position.set(Math.cos(a) * (p.quayR + 0.7), p.top * 0.74 + Math.sin(t * 2) * 0.15, Math.sin(a) * (p.quayR + 0.7));
        p.drone.rotation.y = -a;
        p.droneLamp.visible = (t * 2.2) % 1 < 0.5;
      }
      const k = (t - p.pulseAt) / 2;
      p.pulse.material.opacity = k >= 0 && k < 1 ? (1 - k) * 0.9 : 0;
      p.pulse.scale.setScalar(p.quayR * (1 + Math.max(0, k) * 3.4));
      // a tower whose run failed has a fault in its lights
      if (p.state === 'missed') p.glow.emissiveIntensity = p.base + (Math.sin(t * 8 + p.phase * 9) > 0.93 ? 0.45 * p.windowScale : 0);
      if (p.state === 'watching') p.glow.emissiveIntensity = p.base + Math.sin(t * 2.4) * 0.2 * p.windowScale;
      if (p.boat.visible) sail(p, (t * 0.09) % 1);
      if (p.confetti.visible) {
        p.confetti.children.forEach((b, i) => {
          b.position.y = (((i * 0.618) % 1) * p.top - t * 0.9 + p.top * 100) % p.top;
          b.rotation.x = t * 1.4 + i;
        });
      }
    }
  }

  // a launch carries each sale back to the counting house
  function sail(p, k) {
    const from = p.g.position;
    const to = plots.house.g.position;
    const dir = new THREE.Vector3().subVectors(to, from).normalize();
    const a = from.clone().addScaledVector(dir, p.quayR + 0.8);
    const b = to.clone().addScaledVector(dir, -4.7);
    p.boat.position.lerpVectors(a, b, k);
    p.boat.position.x += dir.z * 1.2;
    p.boat.position.z -= dir.x * 1.2;
    p.boat.rotation.y = Math.atan2(-dir.z, dir.x);
  }

  const clock = new THREE.Clock();
  let lastT = 0;
  let slowFrames = 0;
  renderer.setAnimationLoop(() => {
    const t = clock.getElapsedTime();
    // a machine that cannot keep up gets a lighter picture, once
    slowFrames = t - lastT > 0.034 ? slowFrames + 1 : Math.max(0, slowFrames - 1);
    const dt = Math.min(0.1, t - lastT);
    lastT = t;
    if (slowFrames > 90 && renderer.getPixelRatio() > 1) {
      renderer.setPixelRatio(1);
      composer.setPixelRatio(1);
      composer.setSize(size.w, size.h);
      slowFrames = -1e9;
    }
    if (inside) {
      // inside a tower: the city is still drawn, from that tower, onto the room's window
      if (!reducedMotion) animate(t);
      else if (!dirty && !inside.fresh) return;
      const own = plots[inside.id].g;
      own.visible = false;
      renderer.setRenderTarget(windowTarget);
      renderer.render(scene, windowCamera);
      renderer.setRenderTarget(null);
      own.visible = true;
      inside.room.update(t, dt);
      renderer.render(inside.room.scene, inside.room.camera);
      inside.fresh = false;
      dirty = false;
      onFrame(size);
      return;
    }
    if (!reducedMotion) {
      // a slow sway until the viewer takes the camera
      if (fly) {
        const k = Math.min(1, (t - fly.t0) / (fly.dur ?? 1.7));
        // 'push' starts softly and is still moving when the lift doors meet; 'out' lands gently; a view change eases both ways
        const e = fly.ease === 'push' ? 2.2 * k * k - 1.2 * k * k * k : fly.ease === 'out' ? 1 - (1 - k) ** 3 : k < 0.5 ? 4 * k * k * k : 1 - (-2 * k + 2) ** 3 / 2;
        camera.position.lerpVectors(fly.p0, fly.p1, e);
        controls.target.lerpVectors(fly.q0, fly.q1, e);
        slideK = fly.s0 + (fly.s1 - fly.s0) * e;
        applySlide();
        if (k === 1) {
          fly = null;
          swayT0 = t;
        }
      } else if (!userMoved) {
        // wider round one building or crew member than across the whole skyline
        const drift = viewName === 'drift';
        swayT0 ??= t;
        const want = baseAz + Math.sin((t - swayT0) * (drift ? 0.06 : 0.12)) * (drift ? (layoutName === 'tall' ? 0.5 : 0.95) : plots[viewName] || spots[viewName] ? 0.2 : 0.07);
        const offset = camera.position.clone().sub(controls.target);
        // eased toward the sway, so the camera never jumps when a flight ends
        offset.applyAxisAngle(THREE.Object3D.DEFAULT_UP, (want - Math.atan2(offset.x, offset.z)) * (1 - Math.exp(-dt * 1.6)));
        camera.position.copy(controls.target).add(offset);
      }
      controls.update();
      animate(t);
    } else if (!dirty) return;
    else {
      for (const p of Object.values(plots)) if (p.boat?.visible) sail(p, 0.45);
    }
    dirty = false;
    composer.render();
    onFrame(size);
  });

  // ---- rooms: the same renderer draws the inside of a tower, with the city on its window ----
  const windowTarget = new THREE.WebGLRenderTarget(1184, 352, { type: THREE.HalfFloatType });
  const windowCamera = new THREE.PerspectiveCamera(30, 1184 / 352, 0.5, 400);
  /** Where the camera ends its push in: close, nearly level, looking at the floor the room is on. The same from any starting view. */
  function doorstep(id) {
    const v = viewpoint(id);
    const p = plots[id];
    if (!v || !p) return null;
    const target = new THREE.Vector3(v.target.x, Math.max(5, p.top * 0.62), v.target.z);
    return { target, pos: standAt({ target, az: v.az, polar: 1.42, dist: Math.max(9, v.dist * 0.36) }) };
  }
  /** A short push up to a tower, on the way in. */
  function approach(id, seconds) {
    const d = doorstep(id);
    if (!d || reducedMotion) return;
    fly = { t0: clock.getElapsedTime(), dur: seconds, ease: 'push', p0: camera.position.clone(), q0: controls.target.clone(), s0: slideK, p1: d.pos, q1: d.target, s1: slideK };
    controls.minDistance = 1; // the doorstep is closer than the skyline's limit
    dirty = true;
  }
  /** On the way out: the camera starts at the doorstep and pulls back to the tower's own view. */
  function depart(id, seconds) {
    setView(id, true);
    const d = doorstep(id);
    if (!d || reducedMotion) return;
    fly = { t0: clock.getElapsedTime(), dur: seconds, ease: 'out', p0: d.pos, q0: d.target, s0: slideK, p1: camera.position.clone(), q1: controls.target.clone(), s1: slideK };
    camera.position.copy(d.pos);
    controls.target.copy(d.target);
    dirty = true;
  }
  function enterRoom(room, id) {
    const p = plots[id];
    if (!p) return;
    const { x, z } = p.g.position;
    // from about two thirds of the way up, looking inland over the bay bridge toward the sunset
    windowCamera.position.set(x, Math.max(5, p.top * 0.62), z);
    windowCamera.lookAt(x * 0.25 + 3, 5.5, -30);
    windowCamera.updateMatrixWorld();
    room.setWindow(windowTarget.texture);
    room.resize(size.w, size.h);
    inside = { room, id, fresh: true };
    controls.enabled = false;
    renderer.domElement.style.cursor = '';
    dirty = true;
  }
  function exitRoom() {
    inside = null;
    controls.enabled = true;
    dirty = true;
  }
  /** Ask for one more picture: with motion off, nothing is drawn until something changes. */
  const redraw = () => {
    dirty = true;
    if (inside) inside.fresh = true;
  };

  return { setYearly, setState, select, project, setView, setPatrol, setHistory, setCrew, approach, depart, enterRoom, exitRoom, redraw, get inRoom() { return !!inside; } };
}
