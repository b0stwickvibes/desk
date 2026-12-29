import { gapCents } from './yearly-data.js';
import * as THREE from 'three';

const SIDES = 32;
const STEP = 2 * Math.PI / SIDES;
const STOREY = 2.45;
const INK = 0x171431, GOLD = 0xf2bd59, IVORY = 0xffedac;

// One pickable mesh per storey. Even the inlaid glass and cornice pick the same year.
function facets() {
  const points = [], colours = [];
  const colour = new THREE.Color();
  function triangle(a, b, c, paint, light) {
    points.push(...a, ...b, ...c);
    colour.setHex(paint).multiplyScalar(light);
    for (let i = 0; i < 3; i++) colours.push(colour.r, colour.g, colour.b);
  }
  function band(y, r, top, radius, paint, strength = 1) {
    for (let i = 0; i < SIDES; i++) {
      const vertex = (j, h, size) => [Math.sin((j - 0.5) * STEP) * size, h, Math.cos((j - 0.5) * STEP) * size];
      const a = vertex(i, y, r), b = vertex(i + 1, y, r);
      const c = vertex(i + 1, top, radius), d = vertex(i, top, radius);
      const k = strength * (0.75 + 0.25 * Math.cos(STEP * i + 0.65));
      if (r) triangle(a, b, c, paint, k);
      if (radius) triangle(a, c, d, paint, k);
    }
  }
  function finish() {
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(points, 3));
    geo.setAttribute('color', new THREE.Float32BufferAttribute(colours, 3));
    return geo;
  }
  return { band, triangle, finish };
}

function quay(vacant) {
  const { band, finish } = facets();
  band(-0.22, 2.3, 0.29, 2.3, INK);
  band(0.29, 2.3, 0.4, 2.25, GOLD, 1.7);
  band(0.4, 2.25, 0.52, 2.06, 0x665179);
  band(0.52, 2.06, 0.52, 1.74, INK);
  band(0.52, 1.74, 0.56, 1.64, GOLD);
  if (vacant) {
    band(0.56, 1.64, 0.56, 0, 0x31294c);
  } else {
    band(0.56, 1.64, 0.8, 1.76, 0x785130);
  }
  return finish();
}

// Each annual suite wraps the shaft in a single curved skin. Batch the glazing,
// balcony edges and vertical light rails into the same pickable geometry.
function storey(direction, tier) {
  const { band, triangle, finish } = facets();
  const lit = direction > 0;
  const radius = [1.76, 1.52, 1.29][tier];
  const rim = lit ? IVORY : direction < 0 ? 0x544873 : 0xac9cb8;
  band(0, radius, 0.08, radius, INK);
  band(0.08, radius, STOREY, radius, 0x0c152c);
  band(STOREY - 0.13, radius + 0.035, STOREY - 0.05, radius + 0.035, rim, lit ? 2.1 : 1);
  band(STOREY - 0.05, radius + 0.035, STOREY, 0, INK);
  for (let i = 0; i < SIDES; i++) {
    const angle = i * STEP;
    const point = (u, y, r) => [r * Math.sin(angle + u * STEP), y, r * Math.cos(angle + u * STEP)];
    function panel(left, right, bottom, top, r, paint, power) {
      const a = point(left, bottom, r), b = point(right, bottom, r);
      const c = point(right, top, r), d = point(left, top, r);
      triangle(a,b,c,paint,power);
      triangle(a,c,d,paint,power);
    }
    const reflection = Math.pow(Math.abs(Math.sin(angle + 0.52)), 8);
    for (let row = 0; row < 5; row++) {
      const y = 0.1 + row * 0.45;
      const occupied = (i * 7 + row * 13 + i * row * 4 + tier * 7 + i*i) % 19 < (lit ? 6 : 2);
      const glass = i % 16 < 8 ? 0x385ca1 : 0x654677;
      panel(-0.46, 0.46, y, y + 0.35, radius + 0.01,
        occupied ? (row % 2 ? 0xffc084 : 0xffda9a) : glass,
        occupied ? (lit ? 0.82 : 0.24) : (0.2 + reflection * 0.9) * (lit ? 1 : 0.48));
      panel(-0.5, 0.5, y + 0.36, y + 0.39, radius + 0.02, 0x9a9bd9, lit ? 0.64 : 0.22);
    }
    if ([3, 6, 10, 13].includes(i % 16)) {
      panel(-0.48, 0.48, 0, STOREY, radius + 0.05, 0x752966, 0.9);
      panel(-0.24, 0.24, 0, STOREY, radius + 0.065, i % 2 ? 0xff39bc : 0xff86b8, lit ? 3.1 : 1.45);
    }
  }
  return finish();
}

function crown() {
  const { band, finish } = facets();
  band(0, 1.29, 0.15, 1.37, GOLD);
  band(0.15, 1.37, 0.74, 1.37, 0x14234c);
  band(0.74, 1.37, 0.83, 1.39, 0xff6dcc, 2);
  band(0.83, 1.39, 0.92, 1.04, INK);
  band(0.92, 1.04, 1.48, 1.04, 0x494275);
  band(1.48, 1.04, 1.56, 1.05, GOLD, 2);
  band(1.56, 1.05, 1.64, 0.08, INK);
  band(1.64, 0.08, 2.7, 0.025, GOLD);
  return finish();
}

export function makeSpire(parent) {
  const group = new THREE.Group();
  parent.add(group);
  const targets = [];
  const surface = new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide });
  const light = new THREE.MeshBasicMaterial({ color: IVORY });
  const gem = new THREE.OctahedronGeometry(0.36);
  const orbit = new THREE.TorusGeometry(0.78, 0.024, 6, 40);
  const roof = crown();
  const base = [quay(true), quay(false)];
  const panels = [0, 1, 2].map(tier => [-1, 0, 1].map(dir => storey(dir, tier)));
  let beacon = null, height = 0.56;
  function place(geometry, y, material = surface) {
    const mesh = new THREE.Mesh(geometry, material);
    mesh.userData.id = 'yearly';
    mesh.position.y = y;
    group.add(mesh);
    return mesh;
  }
  function setData(data) {
    group.clear();
    targets.length = 0;
    beacon = null;
    height = 0.56;
    const running = data?.status === 'running' && data.floors?.length;
    place(base[running ? 1 : 0], 0);
    if (!running) return;
    let y = 0.8;
    for (const [index, floor] of data.floors.entries()) {
      const tier = Math.floor(3 * index / data.floors.length);
      const direction = Math.sign(gapCents(floor.value_now, floor.index_value_now));
      const mesh = place(panels[tier][direction + 1], y);
      mesh.userData.year = floor.year;
      targets.push(mesh);
      y += STOREY;
    }
    place(roof, y);
    height = y + 3;
    if (gapCents(data.total_value_now, data.total_index_value_now) > 0) {
      beacon = place(gem, y + 2.71, light);
      beacon.scale.y = 1.55;
      const halo = new THREE.Mesh(orbit, light);
      halo.rotation.x = Math.PI / 2.4;
      halo.raycast = () => {};
      beacon.add(halo);
      light.color.setHex(IVORY).multiplyScalar(3.4);
      height = y + 3.27;
    }
  }
  function tick(t) {
    if (!beacon) return;
    beacon.rotation.y = t * 0.55;
    light.color.setHex(IVORY).multiplyScalar(3.4 + 1.2 * Math.cos(t * 2));
  }
  setData(null);
  return { group, targets, setData, tick, get height() { return height; } };
}
