import { gapCents } from './yearly-data.js';
import * as THREE from 'three';

const STEP = Math.PI / 4;
const STOREY = 1.9;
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
    for (let i = 0; i < 8; i++) {
      const vertex = (j, h, size) => [Math.sin((j - 0.5) * STEP) * size, h, Math.cos((j - 0.5) * STEP) * size];
      const a = vertex(i, y, r), b = vertex(i + 1, y, r);
      const c = vertex(i + 1, top, radius), d = vertex(i, top, radius);
      const k = strength * (0.75 + 0.25 * Math.cos(STEP * i + 0.65));
      if (r) triangle(a, b, c, paint, k);
      if (radius) triangle(a, c, d, paint, k * 0.8);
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
    band(0.56, 1.64, 0.8, 1.5, 0x785130);
  }
  return finish();
}

function storey(direction) {
  const { band, triangle, finish } = facets();
  const lit = direction > 0;
  const pane = lit ? 0xffb528 : direction < 0 ? 0x443d67 : 0x827da4;
  const inlay = lit ? IVORY : direction < 0 ? 0xb18c77 : 0xd5c9de;
  band(0, 1.5, 0.12, 1.71, GOLD);
  band(0.12, 1.71, 0.26, 1.51, INK);
  band(0.26, 1.51, 1.68, 1.51, pane, lit ? 1.25 : 0.8);
  band(1.68, 1.51, 1.8, 1.71, inlay, lit ? 2 : 0.6);
  band(1.8, 1.71, STOREY, 1.5, INK);

  // Brass mullions flank an up or down chevron. A tie gets a level bar.
  for (let i = 0; i < 8; i++) {
    const s = Math.sin(i * STEP), c = Math.cos(i * STEP);
    const at = (x, y) => [1.412 * s + x * c, y, 1.412 * c - x * s];
    for (const side of [-1, 1]) {
      const a = at(0.46 * side, 0.26), b = at(0.58 * side, 0.26);
      const d = at(0.46 * side, 1.68), e = at(0.58 * side, 1.68);
      triangle(a, b, e, INK, 1);
      triangle(a, d, e, GOLD, 0.8);
      const tip = 0.9 + 0.22 * direction, edge = 0.9 - 0.22 * direction;
      const p = at(0, tip), q = at(0.46 * side, edge);
      const r = at(0.46 * side, edge + 0.18), t = at(0, tip + 0.18);
      triangle(p, q, r, inlay, lit ? 2.4 : 0.8);
      triangle(p, r, t, inlay, lit ? 2.4 : 0.8);
    }
  }
  return finish();
}

function crown() {
  const { band, triangle, finish } = facets();
  band(0, 1.5, 0.42, 1.2, GOLD);
  band(0.42, 1.2, 0.55, 1.2, INK);
  band(0.55, 1.2, 1.55, 0.5, 0xbd8843);
  band(1.55, 0.5, 1.68, 0.53, GOLD);
  band(1.68, 0.53, 2.4, 0.14, 0x70512f);
  band(2.4, 0.14, 2.7, 0, GOLD);
  // Eight tapered fins fold around the needle, like a cut jewel in its setting.
  for (let i = 0; i < 8; i++) {
    const s = Math.sin(i * STEP), c = Math.cos(i * STEP);
    const peak = [0.75 * s, i % 2 ? 1.65 : 2.04, 0.75 * c];
    const toe = [1.49 * s, 0.12, 1.49 * c];
    const ridge = [1.25 * s, 0.84, 1.25 * c];
    for (const side of [-1, 1]) {
      const edge = [1.06 * s + 0.24 * side * c, 0.52, 1.06 * c - 0.24 * side * s];
      triangle(toe, ridge, edge, INK, 1);
      triangle(edge, peak, ridge, side < 0 ? GOLD : 0x714928, 1.15);
    }
  }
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
  const panels = [storey(-1), storey(0), storey(1)];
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
    for (const floor of data.floors) {
      const direction = Math.sign(gapCents(floor.value_now, floor.index_value_now));
      const mesh = place(panels[direction + 1], y);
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
