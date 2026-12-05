import * as THREE from "three";

/** The rig has no twist bones: when the hand turns about the forearm axis
 * (pronation / supination), the whole turn lands on the few wrist vertices and
 * the skin twists like a candy wrapper. In a real arm the radius rolls along
 * the forearm. So part of the hand's twist (relative to its rest pose) is moved
 * into the forearm's own roll, and the hand gets the inverse:
 *   forearm' = forearm · T,   hand' = T⁻¹ · hand
 * so the hand ends in exactly the same place and orientation — only the skin
 * deformation changes. The twist angle is unwrapped over time (a turn past
 * 180° never flips the forearm), the forearm's share is smoothed over ~0.07 s
 * and limited to ±70°. Works on the given clip in place. */
const ROLL_SIGMA = 0.07; // s
const MAX_ROLL = THREE.MathUtils.degToRad(70);

export function shareForearmTwist(clip: THREE.AnimationClip, model: THREE.Object3D, share = 0.5) {
  const q = new THREE.Quaternion(), f = new THREE.Quaternion(), t = new THREE.Quaternion(), inv = new THREE.Quaternion();
  for (const side of ["Left", "Right"]) {
    const hand = clip.tracks.find((k) => k.name.endsWith(`${side}Hand.quaternion`));
    const fore = clip.tracks.find((k) => k.name.endsWith(`${side}ForeArm.quaternion`));
    if (!(hand instanceof THREE.QuaternionKeyframeTrack) || !(fore instanceof THREE.QuaternionKeyframeTrack)) continue;
    const n = hand.times.length;
    if (n !== fore.times.length || hand.times.some((v, i) => Math.abs(v - fore.times[i]) > 1e-5)) continue;
    const bone = model.getObjectByName(hand.name.slice(0, -".quaternion".length));
    if (!bone || bone.position.lengthSq() < 1e-12) continue;
    // The hand hangs off the forearm along this axis (forearm space): the forearm's roll axis.
    const axis = bone.position.clone().normalize();
    const restInv = bone.quaternion.clone().invert();
    // 1. The hand's twist about that axis, unwrapped over time.
    const angles = new Float64Array(n);
    let prev = 0;
    for (let i = 0; i < n; i++) {
      q.fromArray(hand.values, i * 4).normalize();
      const d = q.clone().multiply(restInv); // rest hand -> this key, forearm space
      let angle = 2 * Math.atan2(d.x * axis.x + d.y * axis.y + d.z * axis.z, d.w);
      while (angle - prev > Math.PI) angle -= 2 * Math.PI;
      while (angle - prev < -Math.PI) angle += 2 * Math.PI;
      angles[i] = prev = angle;
    }
    // 2. The forearm's roll: a share of it, smoothed in time (tracker jitter of
    // the wrist stays on the wrist) and limited to what a forearm can roll.
    // Any roll is exact for the hand, because the hand gets the inverse.
    for (let i = 0; i < n; i++) {
      let sum = 0, weight = 0;
      for (let j = Math.max(0, i - 6); j <= Math.min(n - 1, i + 6); j++) {
        const w = Math.exp(-0.5 * ((hand.times[j] - hand.times[i]) / ROLL_SIGMA) ** 2);
        sum += angles[j] * w; weight += w;
      }
      const roll = THREE.MathUtils.clamp((sum / weight) * share, -MAX_ROLL, MAX_ROLL);
      q.fromArray(hand.values, i * 4).normalize();
      t.setFromAxisAngle(axis, roll);
      f.fromArray(fore.values, i * 4).multiply(t).normalize().toArray(fore.values, i * 4);
      inv.copy(t).invert().multiply(q).normalize().toArray(hand.values, i * 4);
    }
  }
  return clip;
}
