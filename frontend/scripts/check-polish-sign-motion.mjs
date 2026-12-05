// Regression checks for the Alex runtime filter; run after npm ci.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import ts from "typescript";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

let code=ts.transpileModule(await readFile(new URL("../src/sign/polishSignMotion.ts",import.meta.url),"utf8"),
  {compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2020}}).outputText;
code=code.replace('"three"',JSON.stringify(new URL("../node_modules/three/build/three.module.js",import.meta.url).href));
const {polishSignMotion,trackerFlips}=await import("data:text/javascript;base64,"+Buffer.from(code).toString("base64"));
const axis=new THREE.Vector3(0,0,1);
let flipKeys=0;
const make=(name,angles,times=angles.map((_,i)=>i/30))=>new THREE.QuaternionKeyframeTrack(
  name,times,angles.flatMap(v=>new THREE.Quaternion().setFromAxisAngle(axis,THREE.MathUtils.degToRad(v)).toArray()));
const rotation=(track,i)=>new THREE.Quaternion().fromArray(track.values,i*4).normalize();
function check(clip) {
  const snapshots=clip.tracks.map(t=>({times:t.times.slice(),values:t.values.slice()}));
  const result=polishSignMotion(clip);
  assert.notEqual(result,clip);
  assert.equal(result.duration,clip.duration);
  let before=0,after=0,max=0;
  for(let k=0;k<clip.tracks.length;k++) {
    const a=clip.tracks[k],b=result.tracks[k];
    assert.deepEqual(a.times,snapshots[k].times,"source timing changed");
    assert.deepEqual(a.values,snapshots[k].values,"source mutated");
    assert.deepEqual(a.times,b.times,"timing changed");
    assert.equal(a.name,b.name);
    assert.equal(a.getInterpolation(),b.getInterpolation());
    if(!(a instanceof THREE.QuaternionKeyframeTrack)) {assert.deepEqual(a.values,b.values);continue;}
    const cap=/Hand(?:Thumb|Index|Middle|Ring|Pinky)\d/.test(a.name)?2:
      /(?:Left|Right)Hand\.quaternion$/.test(a.name)?4:
      /(?:Shoulder|Arm|ForeArm)\.quaternion$/.test(a.name)?5:
      /(?:Spine\d?|Neck|Head|Hips)\.quaternion$/.test(a.name)?3:0;
    // tracker flips of the wrist/forearm are replaced outright (not bounded)
    const flips=/(?:Left|Right)(?:Hand|Shoulder|Arm|ForeArm)\.quaternion$/.test(a.name)?trackerFlips(a.times,a.values)[0]:new Uint8Array(a.times.length);
    for(let i=0;i<a.times.length;i++) {
      const delta=THREE.MathUtils.radToDeg(rotation(a,i).angleTo(rotation(b,i)));
      if(flips[i]) {flipKeys++;continue;}
      max=Math.max(max,delta);
      assert.ok(delta<=cap+0.001,a.name+" exceeds its correction limit: "+delta);
      assert.ok(Math.abs(rotation(b,i).length()-1)<1e-6,"non-unit rotation");
      if(i<2||i>=a.times.length-2)
        assert.deepEqual(b.values.slice(i*4,i*4+4),a.values.slice(i*4,i*4+4),"boundary pose changed");
      if(i>0&&i<a.times.length-1) {
        const jitter=t=>Math.max(0,rotation(t,i-1).angleTo(rotation(t,i))+rotation(t,i).angleTo(rotation(t,i+1))-rotation(t,i-1).angleTo(rotation(t,i+1)));
        before+=jitter(a);after+=jitter(b);
      }
    }
  }
  return {result,before,after,max};
}
const angles=Array.from({length:61},(_,i)=>i*.5+(i%2?3:-3));
const source=new THREE.AnimationClip("noise",2,[make("mixamorig:RightForeArm.quaternion",angles),
 make("mixamorig:RightHandIndex1.quaternion",angles),
 new THREE.VectorKeyframeTrack("Hips.position",[0,1,2],[0,0,0,0,0,0,0,0,0])]);
const noisy=check(source);
assert.ok(noisy.after<noisy.before*.7,"jitter was not reduced");
const flipped=source.clone();
for(const t of flipped.tracks) if(t instanceof THREE.QuaternionKeyframeTrack)
 for(let i=1;i<t.times.length;i+=2) for(let j=0;j<4;j++) t.values[i*4+j]*=-1;
const alt=check(flipped).result;
for(let k=0;k<2;k++)for(let i=0;i<61;i++)
 assert.ok(rotation(alt.tracks[k],i).angleTo(rotation(noisy.result.tracks[k],i))<1e-5,"quaternion signs changed the result");
const held=make("mixamorig:RightHandIndex1.quaternion",[0,0,20,45,45,45,45,60,65,65]);
const holdResult=check(new THREE.AnimationClip("held",-1,[held])).result.tracks[0];
assert.deepEqual(holdResult.values.slice(16,24),held.values.slice(16,24),"held finger shape changed");
const gap=make("mixamorig:RightHand.quaternion",[0,0,0,0,0,90,90,90,90,90],[0,.033,.066,.099,.132,.25,.283,.316,.349,.382]);
assert.deepEqual(check(new THREE.AnimationClip("gap",-1,[gap])).result.tracks[0].values,gap.values,"filter crossed a missing interval");
const step=make("mixamorig:RightHand.quaternion",angles);step.setInterpolation(THREE.InterpolateDiscrete);
assert.deepEqual(check(new THREE.AnimationClip("step",2,[step])).result.tracks[0].values,step.values,"STEP keys changed");
const flipTrack=make("mixamorig:RightForeArm.quaternion",[0,2,4,6,8,170,172,10,12,14,16,18]);
const flipFixed=check(new THREE.AnimationClip("flip",-1,[flipTrack])).result.tracks[0];
for(let i=1;i<12;i++) assert.ok(THREE.MathUtils.radToDeg(rotation(flipFixed,i-1).angleTo(rotation(flipFixed,i)))<10,"tracker flip left in place at key "+i);
// Forearm twist sharing: the hand ends exactly where it was, the forearm takes
// part of the roll, and a turn past 180° does not flip the forearm.
let twistCode=ts.transpileModule(await readFile(new URL("../src/sign/forearmTwist.ts",import.meta.url),"utf8"),
  {compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2020}}).outputText;
twistCode=twistCode.replace('"three"',JSON.stringify(new URL("../node_modules/three/build/three.module.js",import.meta.url).href));
const {shareForearmTwist}=await import("data:text/javascript;base64,"+Buffer.from(twistCode).toString("base64"));
{
  const rig=new THREE.Object3D(),handBone=new THREE.Object3D();handBone.name="mixamorigRightHand";handBone.position.set(0,.27,0);
  handBone.quaternion.setFromEuler(new THREE.Euler(.03,.15,.07));rig.add(handBone);
  const times=Array.from({length:40},(_,i)=>i/30),Yx=new THREE.Vector3(0,1,0),X=new THREE.Vector3(1,0,0);
  const fq=times.map((_,i)=>new THREE.Quaternion().setFromEuler(new THREE.Euler(.3+i*.01,.06,.29)));
  const hq=times.map((_,i)=>new THREE.Quaternion().setFromAxisAngle(Yx,THREE.MathUtils.degToRad(-170+i*9)).multiply(new THREE.Quaternion().setFromAxisAngle(X,.2)).multiply(handBone.quaternion));
  const clip=new THREE.AnimationClip("twist",-1,[new THREE.QuaternionKeyframeTrack("mixamorigRightForeArm.quaternion",times,fq.flatMap(q=>q.toArray())),
    new THREE.QuaternionKeyframeTrack("mixamorigRightHand.quaternion",times,hq.flatMap(q=>q.toArray()))]);
  shareForearmTwist(clip,rig);
  const [F,H]=clip.tracks;
  for(let i=0;i<times.length;i++) {
    const before=fq[i].clone().multiply(hq[i]),after=rotation(F,i).multiply(rotation(H,i));
    assert.ok(before.angleTo(after)<1e-5,"hand moved at key "+i);
    if(i) assert.ok(THREE.MathUtils.radToDeg(rotation(F,i-1).angleTo(rotation(F,i)))<10,"forearm flipped at key "+i);
  }
  assert.ok(THREE.MathUtils.radToDeg(fq[39].angleTo(rotation(F,39)))>30,"forearm took no part of the twist");
}
let actualBefore=0,actualAfter=0;
const files=process.argv.slice(2);
if(!files.length) files.push(new URL("../public/avatars/alex/ready-idle.glb",import.meta.url),new URL("../public/avatars/alex/prepared-thanks.glb",import.meta.url));
for(const file of files) {
 const bytes=await readFile(file);
 const gltf=await new GLTFLoader().parseAsync(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),"");
 assert.ok(gltf.animations.length,"No saved motion in "+file);
 for(const clip of gltf.animations) {
  const stats=check(clip);
  actualBefore+=stats.before;actualAfter+=stats.after;
  console.log(JSON.stringify({clip:clip.name,jitterBefore:stats.before,jitterAfter:stats.after,maxCorrectionDegrees:stats.max}));
 }
}
assert.ok(actualAfter<actualBefore,"saved-motion jitter was not reduced");
console.log("repaired tracker-flip keys:",flipKeys);
console.log("PASS: source, timing, endpoints, held shapes, antipodal quaternions, gaps, STEP tracks, tracker flips, forearm twist sharing and saved motions.");
