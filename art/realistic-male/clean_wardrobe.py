"""Repair Alex's closed collar and tie without rebuilding the body or rig.

Blender -b --python art/realistic-male/clean_wardrobe.py -- INPUT.glb OUTPUT.glb
The input is never overwritten. No animation is generated or retargeted.
"""
from pathlib import Path
import sys
import bpy
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree


def repair(input_path, output_path):
    if input_path.resolve() == output_path.resolve():
        raise ValueError("Use a separate output so the original remains available")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(input_path))
    rig = bpy.data.objects["Avatar"]
    body = bpy.data.objects["Avatar.body"]
    shirt = bpy.data.objects["Avatar.male_casualsuit01"]
    old_front = bpy.data.objects["ShirtFront"]
    old_tie = bpy.data.objects["Tie"]
    for obj in (body, shirt):
        for modifier in obj.modifiers:
            modifier.show_viewport = False
    bpy.context.view_layer.update()

    def surface(obj):
        return BVHTree.FromPolygons(
            [obj.matrix_world @ v.co for v in obj.data.vertices],
            [tuple(p.vertices) for p in obj.data.polygons],
        )

    body_surface, shirt_surface = surface(body), surface(shirt)
    panel_surface = surface(old_front)
    surfaces = (body_surface, shirt_surface, panel_surface)

    def front(bvh, x, z):
        hit = bvh.ray_cast(Vector((x, -1, z)), Vector((0, 1, 0)), 2)
        return hit[0].y if hit[0] is not None else None

    def fabric_y(x, z):
        # The open V has no shirt in front: its first ray hit can be the BACK.
        # Fit to the frontmost skin/fabric instead of burying the knot in it.
        hits = [front(bvh, x, z) for bvh in surfaces]
        hits = [y for y in hits if y is not None]
        if not hits:
            # A collar leaf can extend beyond the neckline silhouette.
            hits = [front(bvh, 0, z) for bvh in surfaces]
            hits = [y for y in hits if y is not None]
        if not hits:
            raise ValueError("No chest surface below the collar")
        return min(hits)

    neck_z = (rig.matrix_world @ rig.data.bones["mixamorig:Neck"].head_local).z
    waist_z = (rig.matrix_world @ rig.data.bones["mixamorig:Hips"].head_local).z + .075

    fabric = bpy.data.materials.new("CollarFabric")
    fabric.use_nodes = True
    bsdf = fabric.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (.88, .89, .91, 1)
    bsdf.inputs["Roughness"].default_value = .82
    bsdf.inputs["Specular IOR Level"].default_value = .25
    tie_mat = bpy.data.materials["Tie"]
    bsdf = tie_mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (.012, .016, .023, 1)
        bsdf.inputs["Roughness"].default_value = .68
        bsdf.inputs["Specular IOR Level"].default_value = .28

    # A panel has no UVs: sharing the shirt's texture stretched a random texel
    # across it. Use the same plain fabric as the new collar.
    old_front.data.materials.clear()
    old_front.data.materials.append(fabric)

    stops=[("Spine",(rig.matrix_world @ rig.data.bones["mixamorig:Spine"].head_local).z),
           ("Spine1",(rig.matrix_world @ rig.data.bones["mixamorig:Spine1"].head_local).z),
           ("Spine2",(rig.matrix_world @ rig.data.bones["mixamorig:Spine2"].head_local).z)]

    def torso_weights(obj):
        # Identical height-based weights on all overlapping layers. The knot
        # follows the chest, never the neck/shoulder independently of the blade.
        for group in list(obj.vertex_groups):
            obj.vertex_groups.remove(group)
        groups={n:obj.vertex_groups.new(name="mixamorig:"+n) for n,_ in stops}
        for vertex in obj.data.vertices:
            z=(obj.matrix_world @ vertex.co).z
            weights={stops[-1][0]:1.0}
            if z<=stops[0][1]:
                weights={stops[0][0]:1.0}
            else:
                for (a,za),(b,zb) in zip(stops,stops[1:]):
                    if z<=zb:
                        t=(z-za)/(zb-za);weights={a:1-t,b:t};break
            for name,value in weights.items():
                if value>0: groups[name].add([vertex.index],value,"REPLACE")

    torso_weights(old_front)

    def make(name, vertices, faces, material, thickness=0):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(vertices, [], faces)
        mesh.materials.append(material)
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        for polygon in mesh.polygons:
            polygon.use_smooth = True
        bpy.context.view_layer.objects.active = obj
        torso_weights(obj)
        if thickness:
            solid = obj.modifiers.new("FabricThickness", "SOLIDIFY")
            solid.thickness = thickness
            solid.offset = 0
            bpy.ops.object.modifier_apply(modifier=solid.name)
        obj.parent = rig
        obj.matrix_world = Matrix.Identity(4)
        mod = obj.modifiers.new("Armature", "ARMATURE")
        mod.object = rig
        mod.use_deform_preserve_volume = True
        return obj

    # Two turn-down leaves frame the knot; the old open collar stays underneath.
    for side, label in ((-1, "Right"), (1, "Left")):
        outline = [(.013, neck_z-.022), (.080, neck_z-.010),
                   (.090, neck_z-.060), (.048, neck_z-.108)]
        vertices = [(side*x, fabric_y(side*x,z)-.006, z) for x,z in outline]
        face = (0,1,2,3) if side == 1 else (3,2,1,0)
        make("DressCollar"+label, vertices, [face], fabric, .0012)

    bpy.data.objects.remove(old_tie, do_unlink=True)
    # A separate, compact knot and tapered blade make the attachment readable.
    knot_top, knot_bottom = neck_z-.026, neck_z-.071
    knot_vertices = []
    for z, half in ((knot_top, .019), (knot_bottom, .012)):
        for x in (-half, 0, half):
            knot_vertices.append((x, fabric_y(x,z)-.014-(.003 if x == 0 else 0),z))
    make("TieKnot", knot_vertices, [(0,1,4,3),(1,2,5,4)], tie_mat, .005)
    top, tip = knot_bottom+.004, waist_z+.020
    vertices, faces = [], []
    rows, cols = 28, 5
    for i in range(rows):
        t=i/(rows-1)
        z=top+(tip-top)*t
        half=.011+.013*t
        for j in range(cols):
            x=-half+2*half*j/(cols-1)
            ridge=.0018*(1-abs(x)/half)
            vertices.append((x,fabric_y(x,z)-.009-ridge,z))
    for i in range(rows-1):
        for j in range(cols-1):
            a=i*cols+j
            faces.append((a,a+1,a+cols+1,a+cols))
    end=len(vertices)
    vertices.append((0,vertices[-3][1],tip-.026))
    for j in range(cols-1):
        faces.append(((rows-1)*cols+j,(rows-1)*cols+j+1,end))
    make("Tie",vertices,faces,tie_mat,.002)

    for obj in (body,shirt):
        for modifier in obj.modifiers:
            modifier.show_viewport=True
    # No bind pose, bone lengths, hands, face targets or saved signs are edited.
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path.with_suffix(".blend")))
    bpy.ops.object.select_all(action="DESELECT")
    for obj in bpy.data.objects:
        if obj.type in ("MESH","ARMATURE") and obj.name != "Icosphere":
            obj.select_set(True)
    bpy.context.view_layer.objects.active=rig
    bpy.ops.export_scene.gltf(
        filepath=str(output_path),export_format="GLB",use_selection=True,
        export_animations=False,export_skins=True,export_morph=True,
        export_morph_normal=False,export_yup=True,export_apply=False,
        export_image_format="WEBP",export_image_quality=85,
    )
    print("WARDROBE_READY",str(output_path),flush=True)


if __name__ == "__main__":
    args=sys.argv[sys.argv.index("--")+1:]
    if len(args) != 2:
        raise SystemExit("Expected INPUT.glb OUTPUT.glb")
    repair(Path(args[0]),Path(args[1]))
