"""Check a wardrobe-only GLB against its exact original; Python stdlib only."""
import math
import struct
import sys
from merge_wardrobe import read_glb


def check(original,updated):
    before,old_binary=read_glb(original)
    after,new_binary=read_glb(updated)
    assert new_binary[:len(old_binary)]==old_binary, "Original vertex/image/bind buffers changed"
    assert after["skins"]==before["skins"], "Skeleton or inverse bind accessors changed"
    for skin in before["skins"]:
        for index in skin["joints"]:
            assert after["nodes"][index]==before["nodes"][index], "Bone rest transform changed"
    exceptions={"Avatar","Tie","ShirtFront"}
    for i,node in enumerate(before["nodes"]):
        if node.get("name") not in exceptions:
            assert node==after["nodes"][i], "Unrelated model node changed"
    assert before["images"]==after["images"], "Image references changed"
    for i,mesh in enumerate(before["meshes"]):
        assert mesh==after["meshes"][i], "Original mesh record changed"
    for name in ("Tie","ShirtFront","TieKnot","DressCollarLeft","DressCollarRight"):
        node=next(n for n in after["nodes"] if n.get("name")==name)
        assert node["skin"]==0
        mesh=after["meshes"][node["mesh"]]
        for primitive in mesh["primitives"]:
            attributes=primitive["attributes"]
            assert all(k in attributes for k in ("POSITION","NORMAL","JOINTS_0","WEIGHTS_0"))
            acc=after["accessors"][attributes["WEIGHTS_0"]]
            view=after["bufferViews"][acc["bufferView"]]
            assert acc["componentType"]==5126
            offset=view.get("byteOffset",0)+acc.get("byteOffset",0)
            for i in range(acc["count"]):
                weights=struct.unpack_from("<4f",new_binary,offset+i*view.get("byteStride",16))
                assert all(math.isfinite(w) and 0<=w<=1 for w in weights)
                assert abs(sum(weights)-1)<1e-5, "Unnormalized clothing weights"
    print("PASS: original binary prefix, body/face meshes, textures, rest bones and skin preserved; clothing weights normalized.")


if __name__=="__main__":
    if len(sys.argv)!=3: raise SystemExit("Expected ORIGINAL.glb UPDATED.glb")
    check(*sys.argv[1:])
