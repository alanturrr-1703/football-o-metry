import * as THREE from "three";

// Plan of the bowl. x runs along the pitch (north -> south), z across it, y up; metres.
export const BASE = { hx: 61, hz: 42, r: 9 };
export const APERTURE = { hx: 58, hz: 41, r: 6 };
export const FACADE_OFFSET = 46;
const SEGMENTS = { nx: 64, nz: 44, na: 14 };

/**
 * A closed rounded rectangle sampled with a fixed number of points per side and
 * corner, so loops of different sizes correspond index by index (rows line up radially).
 */
export function roundedLoop(hx, hz, r, segments = SEGMENTS) {
  const { nx, nz, na } = segments;
  const radius = Math.min(r, hx - 0.01, hz - 0.01);
  const sx = hx - radius;
  const sz = hz - radius;
  const pts = [];
  const nrm = [];
  const edge = (x0, z0, x1, z1, n, nx0, nz0) => {
    for (let i = 0; i < n; i += 1) {
      const t = i / n;
      pts.push([x0 + (x1 - x0) * t, z0 + (z1 - z0) * t]);
      nrm.push([nx0, nz0]);
    }
  };
  const arc = (cx, cz, a0, n) => {
    for (let i = 0; i < n; i += 1) {
      const a = a0 + (i / n) * (Math.PI / 2);
      pts.push([cx + Math.cos(a) * radius, cz + Math.sin(a) * radius]);
      nrm.push([Math.cos(a), Math.sin(a)]);
    }
  };
  edge(-sx, -hz, sx, -hz, nx, 0, -1);
  arc(sx, -sz, -Math.PI / 2, na);
  edge(hx, -sz, hx, sz, nz, 1, 0);
  arc(sx, sz, 0, na);
  edge(sx, hz, -sx, hz, nx, 0, 1);
  arc(-sx, sz, Math.PI / 2, na);
  edge(-hx, sz, -hx, -sz, nz, -1, 0);
  arc(-sx, -sz, Math.PI, na);

  const cum = [0];
  for (let i = 0; i < pts.length; i += 1) {
    const a = pts[i];
    const b = pts[(i + 1) % pts.length];
    cum.push(cum[i] + Math.hypot(b[0] - a[0], b[1] - a[1]));
  }
  return { pts, nrm, cum, length: cum[pts.length] };
}

/** The bowl outline `offset` metres behind the front of the lower tier. */
export function loopAt(offset) {
  return roundedLoop(BASE.hx + offset, BASE.hz + offset, BASE.r + offset * 0.7);
}

/** Point, outward normal and loop parameter at a distance along the loop. */
export function sampleAt(loop, distance) {
  const { pts, nrm, cum, length } = loop;
  const d = ((distance % length) + length) % length;
  let lo = 0;
  let hi = pts.length;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (cum[mid] <= d) lo = mid;
    else hi = mid;
  }
  const i = lo;
  const j = (i + 1) % pts.length;
  const f = (d - cum[i]) / Math.max(1e-6, cum[i + 1] - cum[i]);
  const a = pts[i];
  const b = pts[j];
  const n0 = nrm[i];
  const n1 = nrm[j];
  const nx = n0[0] + (n1[0] - n0[0]) * f;
  const nz = n0[1] + (n1[1] - n0[1]) * f;
  const nl = Math.hypot(nx, nz) || 1;
  return {
    x: a[0] + (b[0] - a[0]) * f,
    z: a[1] + (b[1] - a[1]) * f,
    nx: nx / nl,
    nz: nz / nl,
    u: (i + f) / pts.length,
  };
}

/** Point at loop parameter u (0..1), which is aligned across loops of any size. */
export function sampleAtU(loop, u) {
  const n = loop.pts.length;
  const t = (((u % 1) + 1) % 1) * n;
  const i = Math.floor(t);
  return sampleAt(loop, loop.cum[i] + (loop.cum[i + 1] - loop.cum[i]) * (t - i));
}

/** Lifts a loop to 3D at height y, pushed outwards by `push` (number or per-index function). */
export function lift(loop, y, push = 0) {
  return loop.pts.map(([x, z], i) => {
    const d = typeof push === "function" ? push(i, loop) : push;
    return [x + loop.nrm[i][0] * d, typeof y === "function" ? y(i, loop) : y, z + loop.nrm[i][1] * d];
  });
}

/** Texture coordinate along a loop, one unit per `metresPerUnit`. */
export function alongU(loop, metresPerUnit) {
  return loop.cum.map((value) => value / metresPerUnit);
}

/** Accumulates closed quad bands into one indexed geometry. */
export class BandBuilder {
  constructor() {
    this.position = [];
    this.uv = [];
    this.index = [];
  }

  band(P, Q, { u = null, v0 = 0, v1 = 1 } = {}) {
    const n = P.length;
    const base = this.position.length / 3;
    for (let i = 0; i <= n; i += 1) {
      const p = P[i % n];
      const q = Q[i % n];
      this.position.push(p[0], p[1], p[2], q[0], q[1], q[2]);
      const uu = u ? u[i] : i / n;
      this.uv.push(uu, v0, uu, v1);
    }
    for (let i = 0; i < n; i += 1) {
      const a = base + i * 2;
      this.index.push(a, a + 1, a + 2, a + 1, a + 3, a + 2);
    }
    return this;
  }

  build() {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(this.position, 3));
    geometry.setAttribute("uv", new THREE.Float32BufferAttribute(this.uv, 2));
    geometry.setIndex(this.index);
    geometry.computeVertexNormals();
    return geometry;
  }
}

/** Places a unit box between two points as an instanced beam. */
export function beamMatrix(a, b, thickness, matrix = new THREE.Matrix4()) {
  const start = new THREE.Vector3(...a);
  const end = new THREE.Vector3(...b);
  const length = start.distanceTo(end);
  const mid = start.clone().add(end).multiplyScalar(0.5);
  const dir = end.clone().sub(start).normalize();
  const quaternion = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 0, 1), dir);
  return matrix.compose(mid, quaternion, new THREE.Vector3(thickness, thickness, length));
}

export const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
export const clamp01 = (t) => Math.min(1, Math.max(0, t));
