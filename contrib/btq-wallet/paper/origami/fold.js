// Flat-fold simulator for simple origami models (straight folds of whole
// stacks or of selected layers). Works in Node and in the browser.
'use strict';
(function (root) {
  const EPS = 1e-9;
  const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);

  // affine [a,b,c,d,e,f]: x' = a x + b y + e ; y' = c x + d y + f
  const apply = (M, p) => [M[0] * p[0] + M[1] * p[1] + M[4], M[2] * p[0] + M[3] * p[1] + M[5]];
  const mul = (A, B) => [
    A[0] * B[0] + A[1] * B[2], A[0] * B[1] + A[1] * B[3],
    A[2] * B[0] + A[3] * B[2], A[2] * B[1] + A[3] * B[3],
    A[0] * B[4] + A[1] * B[5] + A[4], A[2] * B[4] + A[3] * B[5] + A[5]];
  const inv = (M) => {
    const det = M[0] * M[3] - M[1] * M[2];
    const a = M[3] / det, b = -M[1] / det, c = -M[2] / det, d = M[0] / det;
    return [a, b, c, d, -(a * M[4] + b * M[5]), -(c * M[4] + d * M[5])];
  };
  const det = (M) => M[0] * M[3] - M[1] * M[2];
  function reflection(p, q) {
    const dx = q[0] - p[0], dy = q[1] - p[1], L = dx * dx + dy * dy;
    const a = (dx * dx - dy * dy) / L, b = 2 * dx * dy / L;
    // reflect about line through origin then translate
    const R = [a, b, b, -a, 0, 0];
    const rp = apply(R, p);
    return [a, b, b, -a, p[0] - rp[0], p[1] - rp[1]];
  }
  function rotation(c, deg) {
    const t = deg * Math.PI / 180, cs = Math.cos(t), sn = Math.sin(t);
    return [cs, -sn, sn, cs, c[0] - cs * c[0] + sn * c[1], c[1] - sn * c[0] - cs * c[1]];
  }

  // clip convex polygon to half-plane side(x) >= 0 where side = cross(p,q,x)*sgn
  function clip(poly, p, q, sgn) {
    const out = [];
    for (let i = 0; i < poly.length; i++) {
      const A = poly[i], B = poly[(i + 1) % poly.length];
      const sa = sgn * cross(p, q, A), sb = sgn * cross(p, q, B);
      if (sa >= -EPS) out.push(A);
      if ((sa > EPS && sb < -EPS) || (sa < -EPS && sb > EPS)) {
        const t = sa / (sa - sb);
        out.push([A[0] + t * (B[0] - A[0]), A[1] + t * (B[1] - A[1])]);
      }
    }
    // drop duplicates
    const res = [];
    for (const v of out) { const l = res[res.length - 1]; if (!l || Math.hypot(l[0] - v[0], l[1] - v[1]) > 1e-9) res.push(v); }
    if (res.length > 1 && Math.hypot(res[0][0] - res[res.length - 1][0], res[0][1] - res[res.length - 1][1]) < 1e-9) res.pop();
    return res;
  }
  const area = (poly) => { let s = 0; for (let i = 0; i < poly.length; i++) { const A = poly[i], B = poly[(i + 1) % poly.length]; s += A[0] * B[1] - B[0] * A[1]; } return s / 2; };
  function inside(poly, x) {
    // convex polygon, either orientation
    let sgn = 0;
    for (let i = 0; i < poly.length; i++) {
      const c = cross(poly[i], poly[(i + 1) % poly.length], x);
      if (Math.abs(c) < 1e-12) continue;
      const s = c > 0 ? 1 : -1;
      if (!sgn) sgn = s; else if (s !== sgn) return false;
    }
    return true;
  }

  class Model {
    constructor(size) {
      const s = size || 1;
      this.facets = [{ poly: [[0, 0], [s, 0], [s, s], [0, s]], M: [1, 0, 0, 1, 0, 0], z: 0 }];
      this.creases = []; // {a,b (original coords), kind:'valley'|'mountain' as seen on side A, step}
      this.steps = [];   // snapshots
      this.step = 0;
    }
    clone() { return JSON.parse(JSON.stringify(this.facets)); }
    snapshot(label, line, dir) { this.steps.push({ label, line, dir, facets: this.clone() }); }
    transformAll(T, flipZ) {
      for (const f of this.facets) {
        f.poly = f.poly.map((v) => apply(T, v));
        if (det(T) < 0) f.poly.reverse();
        f.M = mul(T, f.M);
        if (flipZ) f.z = -f.z;
      }
    }
    rotate(deg, label) {
      const b = this.bounds(); const c = [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2];
      this.transformAll(rotation(c, deg), false);
      if (label) this.snapshot(label);
    }
    turnOver(label) {
      const b = this.bounds(); const cx = (b[0] + b[2]) / 2;
      this.transformAll([-1, 0, 0, 1, 2 * cx, 0], true);
      this.snapshot(label || 'Переверните');
    }
    bounds() {
      let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
      for (const f of this.facets) for (const v of f.poly) { x0 = Math.min(x0, v[0]); y0 = Math.min(y0, v[1]); x1 = Math.max(x1, v[0]); y1 = Math.max(y1, v[1]); }
      return [x0, y0, x1, y1];
    }
    // Fold the part to the RIGHT of the directed line p->q.
    // opts.dir: 'valley' (towards viewer, lands on top) | 'mountain' (behind)
    // opts.layers: 'all' | 'top' (only the topmost layer group at moving side) | function(f)->bool
    fold(p, q, opts) {
      opts = opts || {};
      const dir = opts.dir || 'valley';
      const R = reflection(p, q);
      const zs = this.facets.map((f) => f.z);
      const zmax = Math.max(...zs), zmin = Math.min(...zs);
      let sel = () => true;
      if (opts.layers === 'top' || typeof opts.layers === 'number') {
        // the k topmost facets that have area on the moving side (by z)
        const movingZ = [];
        for (const f of this.facets) { const r = clip(f.poly, p, q, -1); if (r.length >= 3 && Math.abs(area(r)) > 1e-9) movingZ.push(f.z); }
        const uniq = [...new Set(movingZ)].sort((a, b) => b - a);
        const k = opts.layers === 'top' ? 1 : opts.layers;
        const keep = new Set(uniq.slice(0, k));
        sel = (f) => keep.has(f.z);
      } else if (opts.layers === 'bottom' || (typeof opts.layers === 'string' && opts.layers.startsWith('bottom'))) {
        const movingZ = [];
        for (const f of this.facets) { const r = clip(f.poly, p, q, -1); if (r.length >= 3 && Math.abs(area(r)) > 1e-9) movingZ.push(f.z); }
        const uniq = [...new Set(movingZ)].sort((a, b) => a - b);
        const keep = new Set(uniq.slice(0, 1));
        sel = (f) => keep.has(f.z);
      } else if (typeof opts.layers === 'function') sel = opts.layers;

      const next = [];
      const moved = [];
      for (const f of this.facets) {
        if (!sel(f)) { next.push(f); continue; }
        const keepPart = clip(f.poly, p, q, 1);
        const movePart = clip(f.poly, p, q, -1);
        const ka = keepPart.length >= 3 ? Math.abs(area(keepPart)) : 0;
        const ma = movePart.length >= 3 ? Math.abs(area(movePart)) : 0;
        if (ma < 1e-10) { next.push(f); continue; }
        if (ka > 1e-10) next.push({ poly: keepPart, M: f.M.slice(), z: f.z });
        moved.push({ poly: movePart, M: f.M.slice(), z: f.z });
        // crease along the fold line inside this facet (only where facet is split or touches line)
        if (ka > 1e-10 || opts.hinge) {
          const seg = this.segmentOnLine(movePart, p, q);
          if (seg) {
            const Mi = inv(f.M);
            const aUp = det(f.M) > 0;
            // valley as seen by viewer; on side A that is valley iff side A faces viewer
            const kind = (dir === 'valley') === aUp ? 'valley' : 'mountain';
            this.creases.push({ a: apply(Mi, seg[0]), b: apply(Mi, seg[1]), kind, step: this.steps.length + 1 });
          }
        }
      }
      const mz = moved.map((f) => f.z);
      const mmax = Math.max(...mz), mmin = Math.min(...mz);
      for (const f of moved) {
        f.poly = f.poly.map((v) => apply(R, v)).reverse();
        f.M = mul(R, f.M);
        if (dir === 'valley') f.z = zmax + 1 + (mmax - f.z);
        else f.z = zmin - 1 - (f.z - mmin);
        next.push(f);
      }
      this.facets = next;
      this.snapshot(opts.label || '', [p, q], dir);
    }
    segmentOnLine(poly, p, q) {
      const pts = poly.filter((v) => Math.abs(cross(p, q, v)) < 1e-7);
      if (pts.length < 2) return null;
      const d = [q[0] - p[0], q[1] - p[1]];
      pts.sort((A, B) => (A[0] * d[0] + A[1] * d[1]) - (B[0] * d[0] + B[1] * d[1]));
      return [pts[0], pts[pts.length - 1]];
    }
    // For an original-sheet point u: where it ends and how it is covered.
    locate(u) {
      for (const f of this.facets) {
        const x = apply(f.M, u);
        if (inside(f.poly, x)) return { f, x };
      }
      return null;
    }
    // classify side A at original point u
    classify(u) {
      const r = this.locate(u); if (!r) return null;
      const { f, x } = r;
      let above = 0, below = 0;
      for (const g of this.facets) { if (g === f) continue; if (inside(g.poly, x)) { if (g.z > f.z) above++; else if (g.z < f.z) below++; } }
      const aUp = det(f.M) > 0;
      // sheets between the ink (side A) and the outside, front and back
      const front = aUp ? above : above + 1;
      const back = aUp ? below + 1 : below;
      const toward = aUp ? 'front' : 'back';
      const visible = (aUp && above === 0) ? 'front' : (!aUp && below === 0) ? 'back' : null;
      return { visible, front, back, toward, x, f };
    }
  }
  const api = { Model, apply, inv, mul, det, inside, area, clip, reflection, rotation };
  if (typeof module !== 'undefined') module.exports = api; else root.BTQFold = api;
})(this);
