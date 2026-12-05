import * as THREE from "three";

/** Symmetric, time-aware tracker cleanup. Timing, held handshapes, two boundary
 * keys and cached source clips stay exact; every correction is bounded against
 * the ORIGINAL rotation and filtering never bridges a sparse capture gap.
 * One exception to the bound: tracker flips of the wrist/forearm (the hand
 * turns >30° in one 30 fps frame and comes back within a few frames) are
 * replaced by the motion between the poses around them; a real arm cannot
 * twist like that, so those keys are glitches, not signing. */
const GROUPS: [RegExp, { sigma: number; cap: number; spike: number; flip?: boolean }][] = [
  [/Hand(?:Thumb|Index|Middle|Ring|Pinky)\d/, { sigma: 1.2, cap: 2, spike: 5 }],
  [/(?:Left|Right)Hand\.quaternion$/, { sigma: 1.5, cap: 4, spike: 6, flip: true }],
  [/(?:Left|Right)(?:Shoulder|Arm|ForeArm)\.quaternion$/, { sigma: 1.6, cap: 5, spike: 6, flip: true }],
  [/(?:Spine\d?|Neck|Head|Hips)\.quaternion$/, { sigma: 1.2, cap: 3, spike: 4 }],
];
const MAX_STEP = 0.05;
const HOLD = THREE.MathUtils.degToRad(0.1);
const FLIP = THREE.MathUtils.degToRad(30);
const FLIP_FRAMES = 6;

/** Tracker flips of a quaternion track: keys inside a short excursion that
 * jumps >30° in one dense frame and returns near the pose before it within
 * FLIP_FRAMES keys. Returns [mask, repaired values]; boundary keys are kept. */
export function trackerFlips(times: ArrayLike<number>, values: ArrayLike<number>): [Uint8Array, Float64Array] {
  const n = times.length, out = new Float64Array(n * 4), mask = new Uint8Array(n);
  const a = new THREE.Quaternion(), b = new THREE.Quaternion(), c = new THREE.Quaternion();
  for (let i = 0; i < n; i++) a.fromArray(values as number[], i * 4).normalize().toArray(out, i * 4);
  const dense = (l: number, r: number) => times[r] - times[l] <= MAX_STEP;
  for (let i = 2; i < n - 2; i++) {
    if (!dense(i - 1, i)) continue;
    a.fromArray(out, (i - 1) * 4); b.fromArray(out, i * 4);
    if (a.angleTo(b) <= FLIP) continue;
    let back = -1;
    for (let k = i + 1; k < Math.min(n - 2, i + 1 + FLIP_FRAMES); k++) {
      if (!dense(k - 1, k)) break;
      c.fromArray(out, k * 4);
      if (a.angleTo(c) < FLIP) { back = k; break; }
    }
    if (back < 0) continue;
    c.fromArray(out, back * 4);
    for (let k = i; k < back; k++) {
      b.copy(a).slerp(c, (times[k] - times[i - 1]) / (times[back] - times[i - 1]));
      b.toArray(out, k * 4);
      mask[k] = 1;
    }
    i = back - 1;
  }
  return [mask, out];
}

export function polishSignMotion(source: THREE.AnimationClip) {
  const clip = source.clone();
  const a = new THREE.Quaternion(), b = new THREE.Quaternion(), c = new THREE.Quaternion();
  for (const track of clip.tracks) {
    if (!(track instanceof THREE.QuaternionKeyframeTrack)) continue;
    const cfg = GROUPS.find(([re]) => re.test(track.name))?.[1];
    const t = track.times, n = t.length;
    if (!cfg || n < 5 || track.getValueSize() !== 4 ||
        track.getInterpolation() !== THREE.InterpolateLinear) continue;
    if (Array.from(track.values).some(v => !Number.isFinite(v)) ||
        Array.from(t).some((v, i) => !Number.isFinite(v) || (i > 0 && v <= t[i - 1]))) continue;
    const original = new Float64Array(n * 4);
    let valid = true;
    for (let i = 0; i < n; i++) {
      a.fromArray(track.values, i * 4);
      if (a.lengthSq() < 1e-12) { valid = false; break; }
      a.normalize().toArray(original, i * 4);
    }
    if (!valid) continue;
    const get = (arr: Float64Array, i: number, out: THREE.Quaternion) => out.fromArray(arr, i * 4);
    const dense = (left: number, right: number) => t[right] - t[left] <= MAX_STEP;
    // Tracker flips first (wrist/forearm only); then an immutable snapshot, so
    // spike removal has no forward-scan bias.
    const [flipped, base] = cfg.flip ? trackerFlips(t, original) : [new Uint8Array(n), original];
    const cleaned = base.slice();
    const spike = THREE.MathUtils.degToRad(cfg.spike);
    for (let i = 2; i < n - 2; i++) {
      if (flipped[i] || !dense(i - 1, i) || !dense(i, i + 1)) continue;
      get(base, i - 1, a); get(base, i + 1, b);
      const gap = a.angleTo(b);
      c.copy(a).slerp(b, (t[i] - t[i - 1]) / (t[i + 1] - t[i - 1]));
      get(base, i, a);
      const offset = a.angleTo(c);
      if (offset > spike && gap < offset) c.toArray(cleaned, i * 4);
    }
    const sigma = cfg.sigma / 30, window = 2.5 * sigma;
    const cap = THREE.MathUtils.degToRad(cfg.cap);
    for (let i = 2; i < n - 2; i++) {
      if (flipped[i]) {
        // a glitch key: take the repaired pose itself, not a bounded nudge
        get(cleaned, i, a).toArray(track.values, i * 4);
        continue;
      }
      if (!dense(i - 1, i) || !dense(i, i + 1)) continue;
      get(original, i, a);
      get(original, i - 1, b); get(original, i + 1, c);
      if (a.angleTo(b) < HOLD && a.angleTo(c) < HOLD) continue;
      let x = 0, y = 0, z = 0, w = 0;
      const add = (j: number) => {
        get(cleaned, j, b);
        const weight = Math.exp(-0.5 * ((t[j] - t[i]) / sigma) ** 2) * (a.dot(b) < 0 ? -1 : 1);
        x += b.x * weight; y += b.y * weight; z += b.z * weight; w += b.w * weight;
      };
      add(i);
      for (let j = i - 1; j >= 0 && t[i] - t[j] <= window; j--) {
        if (!dense(j, j + 1)) break;
        add(j);
      }
      for (let j = i + 1; j < n && t[j] - t[i] <= window; j++) {
        if (!dense(j - 1, j)) break;
        add(j);
      }
      c.set(x, y, z, w);
      if (c.lengthSq() < 1e-12) continue;
      c.normalize();
      const angle = a.angleTo(c);
      if (angle > 1e-6) a.slerp(c, Math.min(1, cap / angle));
      a.toArray(track.values, i * 4);
    }
  }
  return clip;
}
