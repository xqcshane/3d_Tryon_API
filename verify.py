"""Run with python verify.py avatar.glb garment.glb output.glb"""
import sys
from pathlib import Path
import numpy as np
from fastapi.testclient import TestClient
from main import app
from rig import GLB

avatar, garment, output = map(Path, sys.argv[1:])
with TestClient(app) as client:
    assert client.get("/health").status_code == 200
    assert client.post("/rig", files={"avatar": b"x", "garment": b"x"}).status_code == 422
    response = client.post("/rig", files={"avatar": avatar.read_bytes(), "garment": garment.read_bytes()})
    response.raise_for_status()
    g = GLB(response.content)
    original = GLB(garment.read_bytes())
    count = 0
    for i, n in enumerate(g.nodes):
        if "mesh" not in n:
            continue
        skin = g.d["skins"][n["skin"]]
        bind = g.read(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
        matrices = np.array([g.world[j] for j in skin["joints"]]) @ bind
        assert np.max(abs(matrices-original.world[i])) < 1e-5
        for p in g.d["meshes"][n["mesh"]]["primitives"]:
            t = p["attributes"]
            w, j = g.read(t["WEIGHTS_0"]), g.read(t["JOINTS_0"])
            assert len(w) == len(j) == len(g.read(t["POSITION"]))
            assert j.max() < len(bind) and w.min() >= 0 and np.allclose(w.sum(1), 1)
            count += len(w)
    assert count and g.d["materials"] == original.d["materials"]
    print(count, "vertices,", len(bind), "joints,", len(g.d["skins"]), "skins")
    output.write_bytes(response.content)
