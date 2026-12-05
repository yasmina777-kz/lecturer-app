"""Append only repaired clothing to a GLB; preserve the original rig/body bytes."""
from copy import deepcopy
import json
from pathlib import Path
import struct
import sys


def read_glb(path):
    data=Path(path).read_bytes()
    magic,version,length=struct.unpack_from("<III",data)
    if (magic,version,length)!=(0x46546c67,2,len(data)):
        raise ValueError("Invalid GLB")
    json_length,json_type=struct.unpack_from("<II",data,12)
    if json_type!=0x4e4f534a:
        raise ValueError("Missing JSON chunk")
    document=json.loads(data[20:20+json_length])
    start=20+json_length
    bin_length,bin_type=struct.unpack_from("<II",data,start)
    if bin_type!=0x004e4942:
        raise ValueError("Missing binary chunk")
    return document,bytearray(data[start+8:start+8+bin_length])


def write_glb(path,document,binary):
    document["buffers"]=[{"byteLength":len(binary)}]
    body=json.dumps(document,separators=(",",":"),ensure_ascii=False).encode()
    body+=b" "*(-len(body)%4)
    binary+=b"\0"*(-len(binary)%4)
    total=12+8+len(body)+8+len(binary)
    Path(path).write_bytes(struct.pack("<III",0x46546c67,2,total)+
                          struct.pack("<II",len(body),0x4e4f534a)+body+
                          struct.pack("<II",len(binary),0x004e4942)+binary)


def merge(original,staged,output):
    dst,binary=read_glb(original)
    src,source_binary=read_glb(staged)
    target_joints={dst["nodes"][n]["name"]:i for i,n in enumerate(dst["skins"][0]["joints"])}
    remap={i:target_joints[src["nodes"][n]["name"]] for i,n in enumerate(src["skins"][0]["joints"])}
    views,accessors={},{}

    def copy_view(index):
        if index not in views:
            view=deepcopy(src["bufferViews"][index])
            start=view.get("byteOffset",0)
            binary.extend(b"\0"*(-len(binary)%4))
            view["buffer"],view["byteOffset"]=0,len(binary)
            binary.extend(source_binary[start:start+view["byteLength"]])
            views[index]=len(dst["bufferViews"])
            dst["bufferViews"].append(view)
        return views[index]

    def copy_accessor(index,joints=False):
        key=(index,joints)
        if key not in accessors:
            acc=deepcopy(src["accessors"][index])
            if "sparse" in acc:
                raise ValueError("Unexpected sparse clothing accessor")
            old_view=src["bufferViews"][acc["bufferView"]]
            acc["bufferView"]=copy_view(acc["bufferView"])
            if joints:
                code,width={5121:("B",1),5123:("H",2)}[acc["componentType"]]
                stride=old_view.get("byteStride",width*4)
                start=dst["bufferViews"][acc["bufferView"]]["byteOffset"]+acc.get("byteOffset",0)
                for i in range(acc["count"]):
                    for j in range(4):
                        offset=start+i*stride+j*width
                        value=struct.unpack_from("<"+code,binary,offset)[0]
                        struct.pack_into("<"+code,binary,offset,remap[value])
                acc.pop("min",None);acc.pop("max",None)
            accessors[key]=len(dst["accessors"])
            dst["accessors"].append(acc)
        return accessors[key]

    names={"Tie","TieKnot","DressCollarLeft","DressCollarRight","ShirtFront"}
    source_nodes={n["name"]:n for n in src["nodes"] if n.get("name") in names}
    if set(source_nodes)!=names:
        raise ValueError("Missing repaired clothing")
    material_map={}
    for i,m in enumerate(src["materials"]):
        if m.get("name") not in ("Tie","CollarFabric"):
            continue
        material=deepcopy(m)
        material.pop("extensions",None)
        material["doubleSided"]=True
        existing=next((j for j,d in enumerate(dst["materials"]) if d.get("name")==m["name"]),None)
        if existing is None:
            existing=len(dst["materials"]);dst["materials"].append(material)
        else:
            dst["materials"][existing]=material
        material_map[i]=existing
    parent=next(n for n in dst["nodes"] if n.get("name")=="Avatar")
    for name,node in source_nodes.items():
        if any(k in node for k in ("matrix","translation","rotation","scale")):
            raise ValueError("Clothing must use the original model coordinate frame")
        mesh=deepcopy(src["meshes"][node["mesh"]])
        mesh["name"]=name
        for primitive in mesh["primitives"]:
            primitive["attributes"]={k:copy_accessor(v,k.startswith("JOINTS_")) for k,v in primitive["attributes"].items()}
            if "indices" in primitive: primitive["indices"]=copy_accessor(primitive["indices"])
            primitive["material"]=material_map[primitive["material"]]
        mesh_index=len(dst["meshes"]);dst["meshes"].append(mesh)
        existing=next((n for n in dst["nodes"] if n.get("name")==name),None)
        if existing is not None:
            existing["mesh"]=mesh_index
        else:
            parent.setdefault("children",[]).append(len(dst["nodes"]))
            dst["nodes"].append({"name":name,"mesh":mesh_index,"skin":0})
    front=next(n for n in dst["nodes"] if n.get("name")=="ShirtFront")
    fabric=next(i for i,m in enumerate(dst["materials"]) if m.get("name")=="CollarFabric")
    for primitive in dst["meshes"][front["mesh"]]["primitives"]:
        primitive["material"]=fabric
    write_glb(output,dst,binary)


if __name__=="__main__":
    if len(sys.argv)!=4:
        raise SystemExit("Expected ORIGINAL.glb STAGED.glb OUTPUT.glb")
    merge(*map(Path,sys.argv[1:]))
