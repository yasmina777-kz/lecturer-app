# Alex: collar, tie and motion cleanup

Prepared against main commit 7754656ced418fd6065dffb7a08774c66aae6d7f.

## Clothing

The original tie fitting ray could hit the back of an open shirt, leaving its
knot behind the closing panel. The repaired model fits the knot and blade to
the frontmost body, shirt **and panel** surfaces. Separate collar leaves frame
the knot. Overlapping accessories share normalized torso weights; the collar
does not follow the neck independently of the blade.

Only repaired clothing geometry and its materials are appended to alex.glb.
The complete original binary buffer is preserved as a prefix. Original body,
hand, face/morph and hair meshes, image references, bones and inverse bind data
are retained. The model URL revision is bumped from v=3 to v=4.

Before / after:

![Before](alex-cleanup/before.jpg)
![After](alex-cleanup/after.jpg)

## Motion

The runtime filter still works on a clone. It now uses elapsed sample time,
does not filter across capture gaps, preserves held handshapes and the first
and last two keys, and aligns each quaternion window to its center key.
Spike detection uses an immutable snapshot to remove forward-scan bias.
Corrections relative to the original are capped at 2 degrees for fingers,
4 for wrists, 5 for arms/shoulders and 3 for torso/head.

The motion files, catalog, timing and video-default behavior are unchanged.
This is tracker cleanup, not correction or certification of sign language.

## Validation

- Python structural check: original buffer prefix, image references, skin,
  bone rest transforms and original mesh records unchanged; clothing weights
  finite and normalized.
- Regression tests: source and timing unchanged; exact boundary keys and
  held shapes; antipodal quaternion equivalence; gap isolation; STEP tracks;
  bounded rotations; synthetic and two saved-motion checks.
- Alex_prepared-thanks: zig-zag angular jitter 0.47960 -> 0.24063 rad
  (about 50% lower); largest rotation correction 3.0164 degrees.
- Alex_ready-idle: jitter 0.00033179 -> 0.00033394 rad; largest correction
  0.0074 degrees. The filter does not materially change the idle.
- Blender 4.5.17 renders: front and three-quarter, idle frame 40 and
  prepared-thanks frame 70, with preserve-volume skinning. The merged final
  GLB was reimported and rendered with the saved motion.
- Full frontend build and full motion-library review were not run. Local
  dependency installation and browser localhost access were unavailable.
  Targeted JS tests used Three.js r170 and Node 24 type stripping; run the
  test below with the project's installed dependency versions before merging.

## Reproduce

Use a temporary directory outside the tracked avatar folder for intermediates:

    blender -b --python art/realistic-male/clean_wardrobe.py -- ORIGINAL.glb STAGED.glb
    python art/realistic-male/merge_wardrobe.py ORIGINAL.glb STAGED.glb REPAIRED.glb
    python art/realistic-male/check_wardrobe.py ORIGINAL.glb REPAIRED.glb
    npm --prefix frontend run test:polish-sign-motion
    npm --prefix frontend run build

The first command also saves STAGED.blend for visual review. Keep the original
GLB until the appearance and saved signs have been reviewed.
