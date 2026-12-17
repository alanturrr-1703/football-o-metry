import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import {
  APERTURE, BandBuilder, FACADE_OFFSET, alongU, beamMatrix, lift, loopAt, roundedLoop, sampleAt, sampleAtU,
} from "./geometry.js";
import {
  GRASS, PITCH_LENGTH, PITCH_WIDTH, adBoardTexture, facadeLedTexture, paving, pitchTexture, roadTexture, windowTexture,
} from "./textures.js";

/*
 * Four tiers, each a stack of rows; upper tiers overhang the one below.
 * band = clear height between a tier's top row and the next tier's first row
 * (where the glazed boxes sit).
 */
const TIERS = [
  { rows: 26, rise: 0.4, run: 0.8, overhang: 0, band: 6.6 },
  { rows: 16, rise: 0.52, run: 0.82, overhang: 6, band: 5.6 },
  { rows: 18, rise: 0.6, run: 0.85, overhang: 7, band: 5.4 },
  { rows: 14, rise: 0.7, run: 0.85, overhang: 6, band: 0 },
];
const AISLES = 64;

/** An open band: quads along a loop, skipping segments whose midpoint matches `skip`. */
function openBand(loop, y0, y1, u, skip) {
  const position = [];
  const uv = [];
  const n = loop.pts.length;
  for (let i = 0; i < n; i += 1) {
    const a = loop.pts[i];
    const b = loop.pts[(i + 1) % n];
    if (skip((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)) continue;
    const quad = [[a, y0, u[i], 0], [b, y0, u[i + 1], 0], [b, y1, u[i + 1], 1], [a, y0, u[i], 0], [b, y1, u[i + 1], 1], [a, y1, u[i], 1]];
    quad.forEach(([p, y, uu, vv]) => {
      position.push(p[0], y, p[1]);
      uv.push(uu, vv);
    });
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(position, 3));
  geometry.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  geometry.computeVertexNormals();
  return geometry;
}

export function materials() {
  return {
    concrete: new THREE.MeshStandardMaterial({ color: 0xe4dfd5, roughness: 0.92, side: THREE.DoubleSide }),
    tread: new THREE.MeshStandardMaterial({ color: 0xd6d2ca, roughness: 0.95, side: THREE.DoubleSide }),
    white: new THREE.MeshStandardMaterial({ color: 0xf7f5f0, roughness: 0.6, side: THREE.DoubleSide }),
    steel: new THREE.MeshStandardMaterial({ color: 0xd9dde2, metalness: 0.92, roughness: 0.26, side: THREE.DoubleSide }),
    darkSteel: new THREE.MeshStandardMaterial({ color: 0x8a9099, metalness: 0.8, roughness: 0.4 }),
    void: new THREE.MeshStandardMaterial({ color: 0x1c222b, roughness: 1 }),
    glass: new THREE.MeshStandardMaterial({
      color: 0x34465a, metalness: 0.55, roughness: 0.14, emissive: 0xffd7a0, emissiveIntensity: 0, side: THREE.DoubleSide,
    }),
    seat: new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.55 }),
  };
}

function seatGeometry() {
  const base = new THREE.BoxGeometry(0.46, 0.07, 0.4).translate(0, 0.42, 0.03);
  const back = new THREE.BoxGeometry(0.46, 0.4, 0.05).rotateX(-0.12).translate(0, 0.66, -0.17);
  const post = new THREE.BoxGeometry(0.06, 0.4, 0.06).translate(0, 0.2, 0);
  return mergeGeometries([base, back, post]);
}

/** Bowl, seats, vomitories, boxes, fascia LED ribbons and concourse slabs. */
export function buildBowl(scene, m) {
  const treads = new BandBuilder();
  const walls = new BandBuilder();
  const glass = new BandBuilder();
  const ribbon = new BandBuilder();
  const rows = [];
  const tiers = [];
  let prev = null;

  TIERS.forEach((tier, t) => {
    const o0 = prev ? prev.end - tier.overhang : 0;
    const y0 = prev ? prev.top + prev.band : 1.1;
    for (let k = 0; k < tier.rows; k += 1) {
      const oa = o0 + k * tier.run;
      const A = loopAt(oa);
      const B = loopAt(oa + tier.run);
      const y = y0 + (k + 1) * tier.rise;
      treads.band(lift(A, y), lift(B, y));
      treads.band(lift(A, y - tier.rise), lift(A, y));
      rows.push({ tier: t, row: k, offset: oa + tier.run * 0.55, y, run: tier.run, rise: tier.rise });
    }
    const end = o0 + tier.rows * tier.run;
    const top = y0 + tier.rows * tier.rise;
    const front = loopAt(o0);
    walls.band(lift(front, prev ? y0 - 2.2 : 0), lift(front, y0 + 1.05));
    if (prev) {
      walls.band(lift(front, y0 - 2.2), lift(loopAt(prev.end), y0 - 2.2));
      const back = loopAt(prev.end - 0.15);
      glass.band(lift(back, prev.top + 0.3), lift(back, y0 - 2.3));
      const fascia = loopAt(o0 - 0.06);
      ribbon.band(lift(fascia, y0 - 1.95), lift(fascia, y0 - 0.55), { u: alongU(fascia, 40) });
    }
    tiers.push({ ...tier, o0, y0, end, top });
    prev = { end, top, band: tier.band };
  });

  // Back wall and the concourse floors behind each tier, seen through the louvres.
  const last = tiers.at(-1);
  const backWall = loopAt(last.end);
  walls.band(lift(backWall, 0), lift(backWall, last.top + 1.4));
  tiers.slice(0, -1).forEach((tier) => {
    walls.band(lift(loopAt(tier.end), tier.top + 0.1), lift(loopAt(FACADE_OFFSET - 0.6), tier.top + 0.1));
  });
  walls.band(lift(loopAt(last.end), last.top + 1.4), lift(loopAt(FACADE_OFFSET - 0.6), last.top + 1.4));
  const glazing = loopAt(FACADE_OFFSET - 1.2);
  glass.band(lift(glazing, 0), lift(glazing, 6.5));

  const addMesh = (geometry, material, cast = true) => {
    const mesh = new THREE.Mesh(geometry, material);
    mesh.castShadow = cast;
    mesh.receiveShadow = true;
    scene.add(mesh);
    return mesh;
  };
  addMesh(treads.build(), m.tread);
  addMesh(walls.build(), m.concrete);
  addMesh(glass.build(), m.glass, false);
  const ribbonTexture = adBoardTexture();
  const ribbonMaterial = new THREE.MeshStandardMaterial({
    color: 0x0e1d33, emissive: 0xffffff, emissiveMap: ribbonTexture, emissiveIntensity: 0.55, roughness: 0.5, side: THREE.DoubleSide,
  });
  addMesh(ribbon.build(), ribbonMaterial, false);

  // Vomitories: dark mouths between aisles, staggered by tier.
  const vomRows = [[11, 15, 0, 2], [3, 6, 1, 4], [4, 7, 3, 4], [3, 5, 1, 4]];
  const voms = [];
  tiers.forEach((tier, t) => {
    const [r0, r1, phase, every] = vomRows[t];
    for (let k = phase; k < AISLES; k += every) {
      voms.push({ tier: t, r0, r1, u: (k + 0.5) / AISLES });
    }
  });
  const vomMesh = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), m.void, voms.length);
  const matrix = new THREE.Matrix4();
  voms.forEach((vom, index) => {
    const tier = tiers[vom.tier];
    const oa = tier.o0 + vom.r0 * tier.run;
    const ob = tier.o0 + (vom.r1 + 1) * tier.run;
    const loop = loopAt((oa + ob) / 2);
    const p = sampleAtU(loop, vom.u);
    const yMid = tier.y0 + ((vom.r0 + vom.r1 + 1) / 2) * tier.rise;
    const angle = Math.atan2(p.nx, p.nz);
    const tilt = Math.atan2(tier.rise, tier.run);
    const q = new THREE.Quaternion()
      .setFromAxisAngle(new THREE.Vector3(0, 1, 0), angle)
      .multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), -tilt));
    matrix.compose(new THREE.Vector3(p.x, yMid + 0.15, p.z), q, new THREE.Vector3(2.5, 0.5, (ob - oa) / Math.cos(tilt)));
    vomMesh.setMatrixAt(index, matrix);
    vom.loopLength = loop.length;
  });
  scene.add(vomMesh);

  // Seats: one instance each, aisles left clear, vomitories skipped.
  const positions = [];
  const colors = [];
  const color = new THREE.Color();
  const dummy = new THREE.Object3D();
  rows.forEach((row) => {
    const loop = loopAt(row.offset);
    const count = Math.floor(loop.length / 0.5);
    const pitchPerAisle = loop.length / AISLES;
    for (let s = 0; s < count; s += 1) {
      const p = sampleAt(loop, (s + 0.5) * 0.5);
      const a = p.u * AISLES;
      if (Math.abs(a - Math.round(a)) * pitchPerAisle < 0.65) continue;
      const blocked = voms.some((vom) => vom.tier === row.tier && row.row >= vom.r0 - 0.5 && row.row <= vom.r1 + 0.5
        && Math.abs(((p.u - vom.u + 1.5) % 1) - 0.5) * loop.length < 1.5);
      if (blocked) continue;
      dummy.position.set(p.x, row.y, p.z);
      dummy.rotation.set(0, Math.atan2(-p.nx, -p.nz), 0);
      dummy.updateMatrix();
      positions.push(dummy.matrix.clone());
      const mainStand = p.z > 0 && Math.abs(p.x) < 30 && p.nz > 0.9;
      const shade = 1 + (Math.sin(s * 12.9898 + row.row * 78.233) * 0.5) * 0.06;
      if (mainStand && row.tier === 0 && row.row >= 9) color.set(0x23406a);
      else if (mainStand && row.tier === 1) color.set(0xcfdcea);
      else color.set(0xeef1f5);
      colors.push(color.clone().multiplyScalar(shade));
    }
  });
  const seats = new THREE.InstancedMesh(seatGeometry(), m.seat, positions.length);
  positions.forEach((value, index) => {
    seats.setMatrixAt(index, value);
    seats.setColorAt(index, colors[index]);
  });
  seats.receiveShadow = true;
  scene.add(seats);

  return { tiers, top: last.top, seatCount: positions.length, ribbonTexture, glass: m.glass };
}

/** Steel louvre skin: wavy horizontal ribbons, vertical ribs and LED emissive map. */
export function buildFacade(scene, m, height) {
  const loop = loopAt(FACADE_OFFSET);
  const builder = new BandBuilder();
  const bands = 24;
  const start = 7;
  const pitch = (height - start) / bands;
  const u = alongU(loop, 60);
  for (let j = 0; j < bands; j += 1) {
    const y = start + j * pitch;
    const phase = j * 0.5;
    const push = (shift) => (i) => {
      const t = i / loop.pts.length;
      return 0.9 + Math.sin(t * Math.PI * 2 * 11 + phase + shift) * 1.1;
    };
    builder.band(lift(loop, y, push(0)), lift(loop, y + pitch * 0.66, push(1.3)), {
      u, v0: j / bands, v1: (j + 0.66) / bands,
    });
  }
  const led = facadeLedTexture();
  const skin = new THREE.MeshStandardMaterial({
    color: 0xdfe3e8, metalness: 0.95, roughness: 0.22, emissive: 0xffffff, emissiveMap: led, emissiveIntensity: 0,
    side: THREE.DoubleSide,
  });
  const mesh = new THREE.Mesh(builder.build(), skin);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  scene.add(mesh);

  // Vertical ribs.
  const ribs = [];
  for (let d = 0; d < loop.length; d += 7.5) ribs.push(sampleAt(loop, d));
  const ribMesh = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), m.darkSteel, ribs.length);
  const matrix = new THREE.Matrix4();
  ribs.forEach((p, index) => {
    matrix.compose(
      new THREE.Vector3(p.x - p.nx * 0.4, height / 2, p.z - p.nz * 0.4),
      new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.atan2(p.nx, p.nz)),
      new THREE.Vector3(0.35, height, 0.7),
    );
    ribMesh.setMatrixAt(index, matrix);
  });
  ribMesh.castShadow = true;
  scene.add(ribMesh);

  // Corner towers with their spiral ramps.
  const tower = loopAt(FACADE_OFFSET + 7);
  const n = tower.pts.length;
  // Towers stand at the midpoints of the four corner arcs.
  const corners = [71, 129, 207, 265].map((i) => sampleAtU(tower, i / n));
  corners.forEach((p) => {
    const group = new THREE.Group();
    group.position.set(p.x, 0, p.z);
    const core = new THREE.Mesh(new THREE.CylinderGeometry(7.5, 7.8, height - 4, 48), m.concrete);
    core.position.y = (height - 4) / 2;
    core.castShadow = true;
    group.add(core);
    const turns = 5.5;
    const points = [];
    for (let i = 0; i <= 400; i += 1) {
      const t = i / 400;
      const a = t * turns * Math.PI * 2;
      points.push(new THREE.Vector3(Math.cos(a) * 9.4, 1 + t * (height - 8), Math.sin(a) * 9.4));
    }
    const ramp = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(points), 600, 1.1, 8), m.white);
    ramp.castShadow = true;
    group.add(ramp);
    const rail = new THREE.Mesh(
      new THREE.TubeGeometry(new THREE.CatmullRomCurve3(points.map((v) => new THREE.Vector3(v.x, 0, v.z).setLength(10.4).setY(v.y + 1.1))), 600, 0.12, 6),
      m.darkSteel,
    );
    group.add(rail);
    const cap = new THREE.Mesh(new THREE.CylinderGeometry(10.5, 10.5, 1.2, 48), m.steel);
    cap.position.y = height - 3.4;
    group.add(cap);
    scene.add(group);
  });

  return { led, skin };
}

/** Fixed roof, radial trusses, the two longitudinal rail trusses and the ten sliding cushions. */
export function buildRoof(scene, m, top) {
  const inner = roundedLoop(APERTURE.hx, APERTURE.hz, APERTURE.r);
  const outer = loopAt(FACADE_OFFSET + 1.8);
  const yIn = top + 6;
  const yOut = top + 9.5;
  const membrane = new BandBuilder().band(lift(inner, yIn), lift(outer, yOut)).build();
  const roofMaterial = new THREE.MeshStandardMaterial({ color: 0xf6f5f1, roughness: 0.55, side: THREE.DoubleSide });
  const roof = new THREE.Mesh(membrane, roofMaterial);
  roof.castShadow = true;
  roof.receiveShadow = true;
  scene.add(roof);
  const edge = new BandBuilder().band(lift(inner, yIn - 1.6), lift(inner, yIn + 0.4)).build();
  scene.add(new THREE.Mesh(edge, m.steel));

  const beams = [];
  for (let i = 0; i < inner.pts.length; i += 2) {
    const a = inner.pts[i];
    const b = outer.pts[i];
    beams.push([[a[0], yIn - 1.4, a[1]], [b[0], yOut - 2.6, b[1]], 0.5]);
    beams.push([[a[0], yIn + 0.2, a[1]], [b[0], yOut + 0.2, b[1]], 0.3]);
  }

  // Rail trusses either side of the opening, along the length of the stadium.
  const railZ = APERTURE.hz + 1.6;
  const railX = APERTURE.hx + 40;
  const railTop = yIn + 6;
  const railBottom = yIn + 0.6;
  for (const z of [-railZ, railZ]) {
    beams.push([[-railX, railTop, z], [railX, railTop, z], 0.9]);
    beams.push([[-railX, railBottom, z], [railX, railBottom, z], 0.9]);
    for (let x = -railX; x < railX; x += 6) {
      beams.push([[x, railBottom, z], [x, railTop, z], 0.35]);
      beams.push([[x, railBottom, z], [x + 6, railTop, z], 0.3]);
    }
  }
  const beamMesh = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), m.darkSteel, beams.length);
  const matrix = new THREE.Matrix4();
  beams.forEach(([a, b, t], index) => beamMesh.setMatrixAt(index, beamMatrix(a, b, t, matrix)));
  beamMesh.castShadow = true;
  scene.add(beamMesh);

  // Floodlight strip under the roof edge.
  const lights = [];
  for (let d = 0; d < inner.length; d += 2.4) lights.push(sampleAt(inner, d));
  const lampMaterial = new THREE.MeshStandardMaterial({ color: 0xf2f4f7, emissive: 0xffffff, emissiveIntensity: 0.2 });
  const lamps = new THREE.InstancedMesh(new THREE.BoxGeometry(1.4, 0.5, 0.9), lampMaterial, lights.length);
  lights.forEach((p, index) => {
    matrix.compose(
      new THREE.Vector3(p.x + p.nx * 0.6, yIn - 2.1, p.z + p.nz * 0.6),
      new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.atan2(p.nx, p.nz)),
      new THREE.Vector3(1, 1, 1),
    );
    lamps.setMatrixAt(index, matrix);
  });
  scene.add(lamps);

  // 360-degree video ring hanging inside the roof edge.
  const ring = roundedLoop(APERTURE.hx + 1.2, APERTURE.hz + 1.2, APERTURE.r + 1.2);
  const boardGeometry = new BandBuilder().band(lift(ring, yIn - 10), lift(ring, yIn - 3.2), { u: alongU(ring, 104) }).build();

  // Sliding cushions: five per half, inflated ETFE between truss beams.
  const width = (APERTURE.hx * 2) / 10;
  const span = railZ * 2;
  const pillow = (() => {
    const geometry = new THREE.PlaneGeometry(width + 0.6, span, 12, 30);
    geometry.rotateX(-Math.PI / 2);
    const pos = geometry.attributes.position;
    for (let i = 0; i < pos.count; i += 1) {
      const u = pos.getX(i) / (width + 0.6) + 0.5;
      const v = pos.getZ(i) / span + 0.5;
      pos.setY(i, 1.5 * Math.sin(Math.PI * u) * Math.min(1, Math.sin(Math.PI * v) * 6));
    }
    geometry.computeVertexNormals();
    return geometry;
  })();
  const cushionMaterial = new THREE.MeshStandardMaterial({
    color: 0xeef4fa, roughness: 0.18, metalness: 0.15, transparent: true, opacity: 0.82, side: THREE.DoubleSide,
    emissive: 0xdfe9ff, emissiveIntensity: 0,
  });
  const cushions = [];
  for (const side of [-1, 1]) {
    for (let i = 0; i < 5; i += 1) {
      const group = new THREE.Group();
      const skin = new THREE.Mesh(pillow, cushionMaterial);
      skin.castShadow = true;
      group.add(skin);
      for (const edgeX of [-width / 2, width / 2]) {
        const truss = new THREE.Mesh(new THREE.BoxGeometry(0.7, 1.4, span), m.darkSteel);
        truss.position.set(edgeX, -0.2, 0);
        truss.castShadow = true;
        group.add(truss);
      }
      // i = 0 sits at the end of the stadium, i = 4 meets the other half at midfield.
      const closedX = side * (APERTURE.hx - (i + 0.5) * width);
      const openX = side * (APERTURE.hx + width * 0.6);
      const closedY = railBottom + 1.6;
      const openY = railBottom + 1.6 + (4 - i) * 1.05;
      cushions.push({ group, side, index: i, closedX, openX, closedY, openY });
      scene.add(group);
    }
  }
  return { cushions, cushionMaterial, lampMaterial, boardGeometry, yIn, roofMaterial };
}

/** Six turf trays on the pit, the greenhouse pit below, goals, flags and boards. */
export function buildPitch(scene, m) {
  const turf = new THREE.MeshStandardMaterial({ map: pitchTexture(), roughness: 0.92 });
  const trays = [];
  const trayLength = GRASS.length / 6;
  for (let i = 0; i < 6; i += 1) {
    const group = new THREE.Group();
    const top = new THREE.PlaneGeometry(trayLength, GRASS.width);
    top.rotateX(-Math.PI / 2);
    const uv = top.attributes.uv;
    for (let k = 0; k < uv.count; k += 1) uv.setX(k, (i + uv.getX(k)) / 6);
    const surface = new THREE.Mesh(top, turf);
    surface.receiveShadow = true;
    group.add(surface);
    const body = new THREE.Mesh(new THREE.BoxGeometry(trayLength - 0.05, 1.1, GRASS.width - 0.05), m.concrete);
    body.position.y = -0.57;
    group.add(body);
    const homeX = -GRASS.length / 2 + trayLength * (i + 0.5);
    group.position.set(homeX, 0, 0);
    trays.push({ group, index: i, homeX });
    scene.add(group);
  }

  // Goals and corner flags travel with the end trays.
  const post = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.35 });
  const netMaterial = new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.55 });
  const goal = (sign) => {
    const g = new THREE.Group();
    const cyl = (len, x, y, z, rot) => {
      const mesh = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, len, 12), post);
      mesh.position.set(x, y, z);
      if (rot) mesh.rotation[rot] = Math.PI / 2;
      mesh.castShadow = true;
      g.add(mesh);
    };
    cyl(2.44, 0, 1.22, -3.66);
    cyl(2.44, 0, 1.22, 3.66);
    cyl(7.44, 0, 2.44, 0, "x");
    const d = 2.2 * sign;
    const k = d * 0.45;
    const topAt = (x) => (Math.abs(x) <= Math.abs(k) ? 2.44 : 2.44 * (1 - (x - k) / (d - k)));
    const backAt = (y) => k + (d - k) * (1 - y / 2.44);
    const lines = [];
    for (let z = -3.66; z <= 3.661; z += 0.22) lines.push(0, 2.44, z, k, 2.44, z, k, 2.44, z, d, 0, z);
    for (let s = 0; s <= 1.0001; s += 0.09) {
      const x = k + (d - k) * s;
      const y = 2.44 * (1 - s);
      lines.push(x, y, -3.66, x, y, 3.66);
    }
    for (let t = 0; t <= 1.0001; t += 0.1) {
      const x = k * t;
      lines.push(x, 2.44, -3.66, x, 2.44, 3.66);
    }
    for (const z of [-3.66, 3.66]) {
      for (let t = 0.1; t <= 1.0001; t += 0.1) {
        const x = d * t;
        lines.push(x, 0, z, x, topAt(x), z);
      }
      for (let y = 0.22; y < 2.44; y += 0.22) lines.push(0, y, z, backAt(y), y, z);
    }
    const net = new THREE.BufferGeometry();
    net.setAttribute("position", new THREE.Float32BufferAttribute(lines, 3));
    g.add(new THREE.LineSegments(net, netMaterial));
    return g;
  };
  const flags = [];
  const flagMaterial = new THREE.MeshStandardMaterial({ color: 0xf2efe6, side: THREE.DoubleSide, roughness: 0.7 });
  const flag = (x, z, tray) => {
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 1.6, 8), post);
    pole.position.set(x - tray.homeX, 0.8, z);
    tray.group.add(pole);
    const cloth = new THREE.Mesh(new THREE.PlaneGeometry(0.5, 0.36), flagMaterial);
    cloth.geometry.translate(0.25, 0, 0);
    cloth.position.set(x - tray.homeX, 1.42, z);
    tray.group.add(cloth);
    flags.push(cloth);
  };
  const west = goal(-1);
  west.position.set(-PITCH_LENGTH / 2 - trays[0].homeX, 0, 0);
  trays[0].group.add(west);
  const east = goal(1);
  east.position.set(PITCH_LENGTH / 2 - trays[5].homeX, 0, 0);
  trays[5].group.add(east);
  for (const z of [-PITCH_WIDTH / 2, PITCH_WIDTH / 2]) {
    flag(-PITCH_LENGTH / 2, z, trays[0]);
    flag(PITCH_LENGTH / 2, z, trays[5]);
  }

  // The greenhouse pit under the pitch, with grow lights.
  const depth = 14;
  const pit = new THREE.Group();
  const pitMaterial = new THREE.MeshStandardMaterial({ color: 0x2e3238, roughness: 0.95, side: THREE.BackSide });
  const box = new THREE.Mesh(new THREE.BoxGeometry(GRASS.length + 0.4, depth, GRASS.width + 0.4), pitMaterial);
  box.position.y = -depth / 2 - 0.02;
  pit.add(box);
  const grow = new THREE.MeshStandardMaterial({ color: 0x331a33, emissive: 0xd04cff, emissiveIntensity: 0 });
  for (const y of [-3.2, -7.4, -11.6]) {
    for (const z of [-GRASS.width / 2 + 0.3, GRASS.width / 2 - 0.3]) {
      const strip = new THREE.Mesh(new THREE.BoxGeometry(GRASS.length - 2, 0.25, 0.25), grow);
      strip.position.set(0, y, z);
      pit.add(strip);
    }
  }
  // Rows of grow lamps on the greenhouse floor.
  for (let z = -GRASS.width / 2 + 6; z < GRASS.width / 2 - 4; z += 6) {
    const lamp = new THREE.Mesh(new THREE.BoxGeometry(GRASS.length - 8, 0.12, 0.5), grow);
    lamp.position.set(0, -depth + 0.1, z);
    pit.add(lamp);
  }
  for (let x = -GRASS.length / 2 + 10; x < GRASS.length / 2 - 4; x += 10) {
    const column = new THREE.Mesh(new THREE.BoxGeometry(0.8, depth, 0.8), new THREE.MeshStandardMaterial({ color: 0x55595f, roughness: 0.9 }));
    column.position.set(x, -depth / 2, -GRASS.width / 2 + 1.2);
    pit.add(column);
    const twin = column.clone();
    twin.position.z = GRASS.width / 2 - 1.2;
    pit.add(twin);
  }
  const growLight = new THREE.PointLight(0xd06cff, 0, 120, 1.2);
  growLight.position.set(30, -5, 0);
  pit.add(growLight);
  scene.add(pit);

  // Concrete apron between the pit and the stand, the tunnel and the dugouts.
  const apron = new BandBuilder()
    .band(lift(roundedLoop(GRASS.length / 2 + 0.2, GRASS.width / 2 + 0.2, 0.5), 0.01), lift(loopAt(0), 0.01))
    .build();
  const apronMesh = new THREE.Mesh(apron, new THREE.MeshStandardMaterial({ color: 0x5f8f55, roughness: 0.95, side: THREE.DoubleSide }));
  apronMesh.receiveShadow = true;
  scene.add(apronMesh);
  const tunnel = new THREE.Mesh(new THREE.BoxGeometry(7, 3.4, 1.2), m.void);
  tunnel.position.set(0, 1.7, 41.5);
  scene.add(tunnel);
  const canopy = new THREE.MeshStandardMaterial({ color: 0xcfe0ef, transparent: true, opacity: 0.55, roughness: 0.1, side: THREE.DoubleSide });
  for (const x of [-14, 14]) {
    const dug = new THREE.Group();
    const back = new THREE.Mesh(new THREE.BoxGeometry(11, 1.6, 0.4), m.white);
    back.position.set(0, 0.8, 1.45);
    dug.add(back);
    const shell = new THREE.Mesh(new THREE.CylinderGeometry(1.5, 1.5, 11, 24, 1, true, 0, Math.PI / 2), canopy);
    shell.rotation.z = Math.PI / 2;
    shell.position.set(0, 0.35, 1.45);
    dug.add(shell);
    const bench = new THREE.Mesh(new THREE.BoxGeometry(10.4, 0.45, 0.5), new THREE.MeshStandardMaterial({ color: 0x23406a }));
    bench.position.set(0, 0.5, 1.0);
    dug.add(bench);
    dug.position.set(x, 0, 40.2);
    scene.add(dug);
  }

  // LED boards, leaving the dugout and tunnel side of the main stand clear.
  const boards = adBoardTexture();
  const boardMaterial = new THREE.MeshStandardMaterial({
    color: 0x0e1d33, emissive: 0xffffff, emissiveMap: boards, emissiveIntensity: 0.8, roughness: 0.4, side: THREE.DoubleSide,
  });
  const boardLoop = roundedLoop(GRASS.length / 2 + 0.6, GRASS.width / 2 + 0.6, 0.6);
  const u = alongU(boardLoop, 52);
  const board = openBand(boardLoop, 0, 0.95, u, (x, z) => z > 0 && Math.abs(x) < 21);
  const boardMesh = new THREE.Mesh(board, boardMaterial);
  scene.add(boardMesh);

  return { trays, flags, grow, growLight, boards, pitMaterial };
}

/** Plaza, the four streets around the stadium, trees, city blocks and traffic. */
export function buildSurroundings(scene) {
  const outline = new THREE.Shape();
  outline.absarc(0, 0, 2200, 0, Math.PI * 2, false);
  const hole = new THREE.Path();
  hole.moveTo(-GRASS.length / 2 - 0.2, -GRASS.width / 2 - 0.2);
  hole.lineTo(GRASS.length / 2 + 0.2, -GRASS.width / 2 - 0.2);
  hole.lineTo(GRASS.length / 2 + 0.2, GRASS.width / 2 + 0.2);
  hole.lineTo(-GRASS.length / 2 - 0.2, GRASS.width / 2 + 0.2);
  hole.lineTo(-GRASS.length / 2 - 0.2, -GRASS.width / 2 - 0.2);
  outline.holes.push(hole);
  const ground = new THREE.Mesh(
    new THREE.ShapeGeometry(outline, 64),
    new THREE.MeshStandardMaterial({ color: 0xe5dfd2, roughness: 1 }),
  );
  ground.rotation.x = -Math.PI / 2;
  ground.position.y = -0.05;
  ground.receiveShadow = true;
  scene.add(ground);

  const plazaTexture = paving();
  const plazaLoopIn = loopAt(FACADE_OFFSET - 1);
  const plazaLoopOut = loopAt(68);
  const plaza = new BandBuilder().band(lift(plazaLoopIn, 0), lift(plazaLoopOut, 0), { u: alongU(plazaLoopIn, 8) }).build();
  const uv = plaza.attributes.uv;
  for (let i = 0; i < uv.count; i += 1) uv.setY(i, uv.getY(i) * 2.6);
  const plazaMesh = new THREE.Mesh(plaza, new THREE.MeshStandardMaterial({ map: plazaTexture, roughness: 0.95, side: THREE.DoubleSide }));
  plazaMesh.receiveShadow = true;
  scene.add(plazaMesh);

  const road = roadTexture();
  const roadIn = loopAt(70);
  const roadOut = loopAt(86);
  const roadMesh = new THREE.Mesh(
    new BandBuilder().band(lift(roadIn, 0.02), lift(roadOut, 0.02), { u: alongU(roadIn, 12) }).build(),
    new THREE.MeshStandardMaterial({ map: road, roughness: 0.9, side: THREE.DoubleSide }),
  );
  roadMesh.receiveShadow = true;
  scene.add(roadMesh);
  const kerb = new THREE.Mesh(
    new BandBuilder().band(lift(loopAt(86), 0.03), lift(loopAt(93), 0.03)).build(),
    new THREE.MeshStandardMaterial({ color: 0xf1ece2, roughness: 0.95, side: THREE.DoubleSide }),
  );
  kerb.receiveShadow = true;
  scene.add(kerb);

  // Trees along both pavements.
  const spots = [];
  for (const o of [68.8, 89.5]) {
    const loop = loopAt(o);
    for (let d = 0; d < loop.length; d += 10.5) spots.push(sampleAt(loop, d));
  }
  const trunk = new THREE.InstancedMesh(
    new THREE.CylinderGeometry(0.22, 0.3, 3.2, 6).translate(0, 1.6, 0),
    new THREE.MeshStandardMaterial({ color: 0x7a6650, roughness: 1 }),
    spots.length,
  );
  const crown = new THREE.InstancedMesh(
    new THREE.IcosahedronGeometry(2.6, 1),
    new THREE.MeshStandardMaterial({ color: 0x7f9b6b, roughness: 0.9, flatShading: true }),
    spots.length,
  );
  const matrix = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  spots.forEach((p, i) => {
    const s = 0.85 + ((i * 37) % 10) / 30;
    matrix.compose(new THREE.Vector3(p.x, 0, p.z), q, new THREE.Vector3(1, s, 1));
    trunk.setMatrixAt(i, matrix);
    matrix.compose(new THREE.Vector3(p.x, 3.2 * s + 1.8, p.z), q, new THREE.Vector3(s, s * 1.1, s));
    crown.setMatrixAt(i, matrix);
  });
  crown.castShadow = true;
  scene.add(trunk, crown);

  // City blocks, kept low near the stadium and fading into the haze.
  const blocks = [];
  for (let x = -900; x <= 900; x += 34) {
    for (let z = -900; z <= 900; z += 34) {
      const hash = Math.abs(Math.sin(x * 12.9898 + z * 78.233) * 43758.5453) % 1;
      const h2 = (hash * 7.31) % 1;
      const h3 = (hash * 13.7) % 1;
      const bx = x + (h2 - 0.5) * 10;
      const bz = z + (h3 - 0.5) * 10;
      // Keep the plaza and the four streets clear; leave gaps for side streets.
      if (Math.abs(bx) < 215 && Math.abs(bz) < 190) continue;
      if (hash < 0.22 || Math.hypot(bx, bz) > 950 || Math.abs(bz) < 14 || Math.abs(bx) < 14) continue;
      const near = Math.min(1, Math.hypot(bx, bz) / 700);
      blocks.push({
        x: bx, z: bz, w: 15 + h2 * 13, d: 14 + h3 * 13, h: 9 + ((hash * 3.7) % 1) * (12 + near * 22),
        rot: (h2 - 0.5) * 0.12, hash,
      });
    }
  }
  const windows = windowTexture();
  const blockMaterial = new THREE.MeshStandardMaterial({
    color: 0xffffff, roughness: 0.9, emissive: 0xffffff, emissiveMap: windows, emissiveIntensity: 0,
  });
  const blockMesh = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1).translate(0, 0.5, 0), blockMaterial, blocks.length);
  const tint = new THREE.Color();
  blocks.forEach((b, i) => {
    matrix.compose(
      new THREE.Vector3(b.x, 0, b.z),
      new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), b.rot),
      new THREE.Vector3(b.w, b.h, b.d),
    );
    blockMesh.setMatrixAt(i, matrix);
    // Madrid's sandstone, cream render and the odd brick facade.
    const brick = b.hash > 0.86;
    blockMesh.setColorAt(i, brick ? tint.setHSL(0.05, 0.32, 0.62 + b.hash * 0.05) : tint.setHSL(0.1 + b.hash * 0.02, 0.28, 0.76 + b.hash * 0.1));
  });
  blockMesh.castShadow = true;
  blockMesh.receiveShadow = true;
  scene.add(blockMesh);

  // Traffic: two lanes each way.
  const lanes = [72.5, 76.5, 79.5, 83.5].map((o, i) => ({ loop: loopAt(o), dir: i < 2 ? 1 : -1 }));
  const carCount = 84;
  const cars = new THREE.InstancedMesh(
    new THREE.BoxGeometry(4.2, 1.45, 1.85).translate(0, 0.9, 0),
    new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.35, metalness: 0.5 }),
    carCount,
  );
  const palette = [0xf4f4f2, 0xc9ccd1, 0x1d2a3d, 0x2b2b2e, 0x8a929c, 0xe8e2d4, 0x6d1f28];
  const traffic = [];
  for (let i = 0; i < carCount; i += 1) {
    const lane = lanes[i % 4];
    traffic.push({ lane, d: (i / carCount) * lane.loop.length * 1.7 + (i % 3) * 9, speed: 9 + ((i * 7) % 6) });
    cars.setColorAt(i, tint.set(palette[i % palette.length]));
  }
  cars.castShadow = true;
  scene.add(cars);

  const dummy = new THREE.Object3D();
  const moveTraffic = (dt) => {
    traffic.forEach((car, i) => {
      car.d += car.speed * dt * car.lane.dir;
      const p = sampleAt(car.lane.loop, car.d);
      dummy.position.set(p.x, 0, p.z);
      dummy.rotation.set(0, Math.atan2(p.nx, p.nz) + (car.lane.dir > 0 ? 0 : Math.PI), 0);
      dummy.updateMatrix();
      cars.setMatrixAt(i, dummy.matrix);
    });
    cars.instanceMatrix.needsUpdate = true;
  };
  moveTraffic(0);

  return { blockMaterial, moveTraffic, road };
}

/** Gradient sky dome and stars. */
export function buildSky(scene) {
  const uniforms = {
    top: { value: new THREE.Color(0x9cc3e6) },
    horizon: { value: new THREE.Color(0xeef3f7) },
    bottom: { value: new THREE.Color(0xe5dfd2) },
    sunDir: { value: new THREE.Vector3(0, 1, 0) },
    sunColor: { value: new THREE.Color(0xffffff) },
    glow: { value: 0.3 },
  };
  const sky = new THREE.Mesh(
    new THREE.SphereGeometry(2600, 48, 24),
    new THREE.ShaderMaterial({
      uniforms,
      side: THREE.BackSide,
      depthWrite: false,
      fog: false,
      vertexShader: `varying vec3 vDir; void main() { vDir = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `
        uniform vec3 top; uniform vec3 horizon; uniform vec3 bottom; uniform vec3 sunDir; uniform vec3 sunColor; uniform float glow;
        varying vec3 vDir;
        void main() {
          float h = vDir.y;
          vec3 c = h > 0.0 ? mix(horizon, top, pow(clamp(h, 0.0, 1.0), 0.55)) : mix(horizon, bottom, clamp(-h * 6.0, 0.0, 1.0));
          float s = max(dot(normalize(vDir), normalize(sunDir)), 0.0);
          c += sunColor * (pow(s, 24.0) * glow + pow(s, 900.0) * 1.5);
          gl_FragColor = vec4(c, 1.0);
          #include <colorspace_fragment>
        }`,
    }),
  );
  sky.renderOrder = -1;
  scene.add(sky);

  const starPositions = [];
  for (let i = 0; i < 1800; i += 1) {
    const a = Math.random() * Math.PI * 2;
    const y = 0.08 + Math.random() * 0.92;
    const r = Math.sqrt(1 - y * y);
    starPositions.push(Math.cos(a) * r * 2400, y * 2400, Math.sin(a) * r * 2400);
  }
  const starGeometry = new THREE.BufferGeometry();
  starGeometry.setAttribute("position", new THREE.Float32BufferAttribute(starPositions, 3));
  const starMaterial = new THREE.PointsMaterial({ color: 0xffffff, size: 1.6, sizeAttenuation: false, transparent: true, opacity: 0, fog: false, depthWrite: false });
  scene.add(new THREE.Points(starGeometry, starMaterial));
  return { uniforms, starMaterial };
}
