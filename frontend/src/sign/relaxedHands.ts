import * as THREE from "three";

/** Every solved clip starts and ends in one relaxed pose (arms down), and the
 * idle uses it too. In that pose the hands came out turned with the fingers
 * pointing outward/back instead of the palm facing the thigh. This turns each
 * lowered hand about its own finger axis until the palm faces the body. The
 * turn is full while the arm is in the relaxed pose and fades out as the arm
 * leaves it, so the signing part of a clip is unchanged. Works in place. */
const SIDES = ["Left", "Right"] as const;
const FADE_FROM = THREE.MathUtils.degToRad(10), FADE_TO = THREE.MathUtils.degToRad(40);
const MIN_TURN = THREE.MathUtils.degToRad(12);

export function relaxHands(clip: THREE.AnimationClip, model: THREE.Object3D) {
  const quatTracks = clip.tracks.filter((t): t is THREE.QuaternionKeyframeTrack => t instanceof THREE.QuaternionKeyframeTrack);
  const bone = (name: string) => model.getObjectByName(name);
  const boneOf = (track: THREE.KeyframeTrack) => bone(track.name.slice(0, track.name.lastIndexOf(".")));
  // Pose the rig at the first key (the relaxed pose), measure, then restore.
  const saved = new Map<THREE.Object3D, THREE.Quaternion>();
  for (const t of quatTracks) {
    const b = boneOf(t);
    if (!b) continue;
    saved.set(b, b.quaternion.clone());
    b.quaternion.fromArray(t.values, 0).normalize();
  }
  model.updateMatrixWorld(true);
  const plans: { hand: THREE.QuaternionKeyframeTrack; arm: THREE.QuaternionKeyframeTrack; fore: THREE.QuaternionKeyframeTrack; axis: THREE.Vector3; angle: number }[] = [];
  const pos = (n: string) => bone(n)?.getWorldPosition(new THREE.Vector3());
  for (const side of SIDES) {
    const find = (s: string) => quatTracks.find((t) => t.name.endsWith(`${side}${s}.quaternion`));
    const hand = find("Hand"), arm = find("Arm"), fore = find("ForeArm");
    const p = `mixamorig${side}Hand`;
    const wrist = pos(p), middle = pos(`${p}Middle1`), index = pos(`${p}Index1`), pinky = pos(`${p}Pinky1`), thumb = pos(`${p}Thumb1`);
    const center = pos("mixamorigSpine") ?? pos("mixamorigHips");
    const handBone = bone(p);
    if (!hand || !arm || !fore || !wrist || !middle || !index || !pinky || !thumb || !center || !handBone) continue;
    const finger = middle.clone().sub(wrist).normalize();
    if (finger.y > -0.6) continue; // the arm is not hanging down: not the relaxed pose
    // Palm normal: across the knuckles × along the fingers, on the thumb's (palmar) side.
    const normal = new THREE.Vector3().crossVectors(finger, pinky.clone().sub(index)).normalize();
    if (normal.dot(thumb.clone().sub(wrist)) < 0) normal.negate();
    // Where the palm should face: the body, across the finger axis.
    const toBody = center.clone().sub(wrist).setY(0);
    toBody.sub(finger.clone().multiplyScalar(toBody.dot(finger)));
    if (toBody.lengthSq() < 1e-8) continue;
    toBody.normalize();
    const angle = Math.atan2(new THREE.Vector3().crossVectors(normal, toBody).dot(finger), normal.dot(toBody));
    if (Math.abs(angle) < MIN_TURN) continue;
    // The finger axis in the hand's own frame (constant while the hand turns about it).
    const axis = finger.clone().applyQuaternion(handBone.getWorldQuaternion(new THREE.Quaternion()).invert()).normalize();
    plans.push({ hand, arm, fore, axis, angle });
  }
  for (const [b, q] of saved) b.quaternion.copy(q);
  model.updateMatrixWorld(true);

  const a = new THREE.Quaternion(), b = new THREE.Quaternion(), r = new THREE.Quaternion();
  for (const { hand, arm, fore, axis, angle } of plans) {
    if (arm.times.length !== hand.times.length || fore.times.length !== hand.times.length) continue;
    const arm0 = new THREE.Quaternion().fromArray(arm.values, 0).normalize();
    const fore0 = new THREE.Quaternion().fromArray(fore.values, 0).normalize();
    for (let i = 0; i < hand.times.length; i++) {
      // How far the arm is from the relaxed pose: full turn at rest, none when signing.
      const away = a.fromArray(arm.values, i * 4).normalize().angleTo(arm0) + b.fromArray(fore.values, i * 4).normalize().angleTo(fore0);
      const k = 1 - THREE.MathUtils.smoothstep(away, FADE_FROM, FADE_TO);
      if (k <= 0) continue;
      r.setFromAxisAngle(axis, angle * k);
      a.fromArray(hand.values, i * 4).normalize().multiply(r).normalize().toArray(hand.values, i * 4);
    }
  }
  return clip;
}
