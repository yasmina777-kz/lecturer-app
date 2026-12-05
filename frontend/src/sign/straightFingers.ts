import * as THREE from "three";

/** Finger phalanges only bend (and the knuckle spreads a little); they do not
 * roll about their own length. The video solve sometimes rolls a phalanx by
 * 45–180° for a few frames, which shows as a twisted finger. This removes each
 * phalanx's roll about its long axis (local +Y, relative to the rest pose),
 * fully for fingers 2–5 and above THUMB_ROLL for the thumb, which does rotate
 * a little in opposition. The removed roll is handed to the next phalanx, so
 * the bones down the finger keep their direction; only the spurious roll goes.
 * Works on the given clip in place. */
const FINGERS: [string, number][] = [
  ["Index", 0], ["Middle", 0], ["Ring", 0], ["Pinky", 0],
  ["Thumb", THREE.MathUtils.degToRad(40)],
];
const AXIS = new THREE.Vector3(0, 1, 0);

export function straightenFingers(clip: THREE.AnimationClip, model: THREE.Object3D) {
  const q = new THREE.Quaternion(), d = new THREE.Quaternion(), twist = new THREE.Quaternion();
  for (const side of ["Left", "Right"])
    for (const [finger, limit] of FINGERS) {
      const chain = [1, 2, 3].map((k) => {
        const name = `mixamorig${side}Hand${finger}${k}`;
        const track = clip.tracks.find((t) => t.name === `${name}.quaternion`);
        const bone = model.getObjectByName(name);
        return track instanceof THREE.QuaternionKeyframeTrack && bone ? { track, restInv: bone.quaternion.clone().invert(), rest: bone.quaternion } : null;
      });
      if (chain.some((c) => !c)) continue;
      const [a, b, c] = chain as NonNullable<(typeof chain)[number]>[];
      const n = a.track.times.length;
      const linked = [b, c].every((x) => x.track.times.length === n && x.track.times.every((v, i) => Math.abs(v - a.track.times[i]) < 1e-5));
      for (let i = 0; i < n; i++) {
        // Correction carried down the finger (rotation about the parent's own +Y).
        const carry = new THREE.Quaternion();
        for (const link of [a, b, c]) {
          if (i >= link.track.times.length) break;
          q.fromArray(link.track.values, i * 4).normalize();
          if (linked) q.premultiply(carry.clone().invert()); // keep this bone where it was
          // Roll of this phalanx about its own length, relative to rest.
          d.copy(link.restInv).multiply(q);
          let angle = 2 * Math.atan2(d.y, d.w);
          if (angle > Math.PI) angle -= 2 * Math.PI;
          if (angle < -Math.PI) angle += 2 * Math.PI;
          const extra = Math.sign(angle) * Math.max(0, Math.abs(angle) - limit);
          twist.setFromAxisAngle(AXIS, -extra);
          q.multiply(twist).normalize().toArray(link.track.values, i * 4);
          carry.copy(twist);
          if (!linked) carry.identity();
        }
      }
    }
  return clip;
}
