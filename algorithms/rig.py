import json
import struct
from functools import lru_cache

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation


def check(ok, message="Invalid GLB structure"):
    if not ok:
        raise ValueError(message)


class GLB:
    def __init__(self, raw):
        magic, version, size, length, tag = struct.unpack_from("<4s4I", raw)
        check((magic, version, size, tag) == (b"glTF", 2, len(raw), 0x4E4F534A))
        d = self.d = json.loads(raw[20:20+length])
        size, tag = struct.unpack_from("<II", raw, 20+length)
        self.bin = bytearray(raw[28+length:])
        check(tag == 0x004E4942 and len(self.bin) == size)
        check(len(d["buffers"]) == 1 and "uri" not in d["buffers"][0]
              and all("uri" not in im for im in d.get("images", [])), "Embed all resources")
        check(not {"KHR_draco_mesh_compression", "EXT_meshopt_compression", "KHR_meshopt_compression"}
              .intersection(d.get("extensionsUsed", [])), "Decompress the GLB first")
        self.nodes = d["nodes"]
        self.parent = {c: i for i, n in enumerate(self.nodes) for c in n.get("children", [])}

        @lru_cache(None)
        def world(i):
            n = self.nodes[i]
            if "matrix" in n:
                m = np.array(n["matrix"], float).reshape(4, 4).T
            else:
                m = np.eye(4)
                m[:3, :3] = Rotation.from_quat(n.get("rotation", [0, 0, 0, 1])).as_matrix() * n.get("scale", [1]*3)
                m[:3, 3] = n.get("translation", [0]*3)
            return world(self.parent[i]) @ m if i in self.parent else m

        self.world = [world(i) for i in range(len(self.nodes))]

    def read(self, index):
        a = self.d["accessors"][index]
        check("sparse" not in a, "Sparse attributes unsupported")
        v = self.d["bufferViews"][a["bufferView"]]
        dtype = np.dtype({5121: "u1", 5123: "<u2", 5126: "<f4"}[a["componentType"]])
        width = {"VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]]
        stride = v.get("byteStride", width*dtype.itemsize)
        check(stride >= width*dtype.itemsize and 0 < a["count"] <= 2000000)
        arr = np.ndarray((a["count"], width), dtype, self.bin,
                         v.get("byteOffset", 0)+a.get("byteOffset", 0), (stride, dtype.itemsize))
        return arr / np.iinfo(dtype).max if a.get("normalized") else arr

    def add(self, data, kind="VEC4", component=5126):
        views, attrs = self.d["bufferViews"], self.d["accessors"]
        raw = data.astype("<f4" if component == 5126 else "<u2").tobytes()
        views.append(dict(buffer=0, byteOffset=len(self.bin), byteLength=len(raw)))
        self.bin.extend(raw)
        attrs.append(dict(bufferView=len(views)-1, componentType=component, count=len(data), type=kind))
        return len(attrs)-1

    def save(self):
        self.d["buffers"][0]["byteLength"] = len(self.bin)
        meta = json.dumps(self.d, separators=(",", ":"), allow_nan=False).encode()
        meta += b" " * (-len(meta) % 4)
        return (struct.pack("<4s4I", b"glTF", 2, 28+len(meta)+len(self.bin), len(meta), 0x4E4F534A)
                + meta + struct.pack("<II", len(self.bin), 0x004E4942) + self.bin)


def source(a):
    def rank(n):
        mesh = a.d["meshes"][n["mesh"]]
        return (any(s.lower() == "body" for s in (n.get("name", ""), mesh.get("name", ""))),
                sum(a.d["accessors"][p["attributes"]["POSITION"]]["count"] for p in mesh["primitives"]))

    candidates = [n for n in a.nodes if "skin" in n and "mesh" in n]
    check(candidates, "Avatar needs a skinned body")
    node = max(candidates, key=rank)
    skin = a.d["skins"][node["skin"]]
    bones = np.array([a.world[i] for i in skin["joints"]])
    check(0 < len(bones) <= 512)
    pose = bones
    if "inverseBindMatrices" in skin:
        pose = bones @ a.read(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
    points, weights, seen = [], [], set()
    for p in a.d["meshes"][node["mesh"]]["primitives"]:
        t = p["attributes"]
        if t["POSITION"] in seen:
            continue
        seen.add(t["POSITION"])
        xyz = a.read(t["POSITION"])
        check(len(xyz)*len(bones) <= 40000000)
        w = np.zeros((len(xyz), len(bones)), np.float32)
        k = 0
        while f"JOINTS_{k}" in t:
            np.add.at(w, (np.arange(len(w))[:, None], a.read(t[f"JOINTS_{k}"])), a.read(t[f"WEIGHTS_{k}"]))
            k += 1
        check((w >= 0).all() and (w.sum(1) > 0).all(), "Invalid avatar weights")
        w /= w.sum(1, keepdims=True)
        matrices = (w @ pose.reshape(len(bones), 16)).reshape(-1, 4, 4)
        points.append(np.einsum("nij,nj->ni", matrices[:, :3], np.c_[xyz, np.ones(len(w))]))
        weights.append(w)
    return skin, bones, cKDTree(np.vstack(points)), np.vstack(weights)


def transfer(avatar, garment):
    a, g = GLB(avatar), GLB(garment)
    skin, bones, tree, weights = source(a)
    check(not g.d.get("skins") and not g.d.get("animations"), "Use a static garment")
    meshes = [(i, n) for i, n in enumerate(g.nodes) if "mesh" in n]
    check(meshes and len({n["mesh"] for _, n in meshes}) == len(meshes), "Use unique garment meshes")
    roots = g.d["scenes"][g.d.get("scene", 0)]["nodes"]
    mapping = {}

    def copy_joint(i):
        if i not in mapping:
            parent = copy_joint(a.parent[i]) if i in a.parent else None
            mapping[i] = len(g.nodes)
            g.nodes.append({k: v for k, v in a.nodes[i].items()
                            if k in ("name", "matrix", "translation", "rotation", "scale")})
            (roots if parent is None else g.nodes[parent].setdefault("children", [])).append(mapping[i])
        return mapping[i]

    joints = [copy_joint(i) for i in skin["joints"]]
    bindings = {}
    g.d["skins"] = []
    for i, node in meshes:
        m = g.world[i]
        key = m.tobytes()
        if key not in bindings:
            bindings[key] = len(g.d["skins"])
            ibm = (np.linalg.inv(bones) @ m).transpose(0, 2, 1)
            binding = dict(joints=joints, inverseBindMatrices=g.add(ibm, "MAT4"))
            if "skeleton" in skin:
                binding["skeleton"] = copy_joint(skin["skeleton"])
            g.d["skins"].append(binding)
        node["skin"] = bindings[key]
        for p in g.d["meshes"][node["mesh"]]["primitives"]:
            t = p["attributes"]
            check("JOINTS_0" not in t)
            xyz = g.read(t["POSITION"]) @ m[:3, :3].T + m[:3, 3]
            ids, values = [], []
            for start in range(0, len(xyz), 4096):
                dist, idx = tree.query(xyz[start:start+4096], k=min(8, tree.n))
                dist, idx = dist.reshape(len(dist), -1), idx.reshape(len(idx), -1)
                factors = 1 / np.maximum(dist, 1e-8)**2
                blend = np.einsum("nk,nkj->nj", factors, weights[idx])
                top = np.argsort(-blend, axis=1)[:, :4]
                w = np.take_along_axis(blend, top, axis=1)
                pad = ((0, 0), (0, 4-top.shape[1]))
                ids.append(np.pad(top, pad))
                values.append(np.pad(w / w.sum(1, keepdims=True), pad))
            t["JOINTS_0"] = g.add(np.vstack(ids), component=5123)
            t["WEIGHTS_0"] = g.add(np.vstack(values))
    return g.save()
