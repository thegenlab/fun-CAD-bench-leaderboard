"""Convert one submission task design (scene.json + body-*.step) into a GLB with one named node per body.
usage: python step2glb.py DESIGN_DIR OUT.glb [tol_mm]"""
import json, sys, pathlib
import numpy as np, trimesh
from OCP.STEPControl import STEPControl_Reader
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
from OCP.BRep import BRep_Tool
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.GProp import GProp_GProps
from OCP.BRepGProp import BRepGProp

def load_shape(path):
    r = STEPControl_Reader(); st = r.ReadFile(str(path))
    if int(st) != 1: raise RuntimeError(f"read {path}: {st}")
    r.TransferRoots(); return r.OneShape()

def mesh_shape(shape, tol):
    BRepMesh_IncrementalMesh(shape, tol, False, 0.35, True)
    verts, faces, off = [], [], 0
    ex = TopExp_Explorer(shape, TopAbs_FACE)
    while ex.More():
        f = TopoDS.Face_s(ex.Current()); loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(f, loc)
        if tri is not None:
            tr = loc.Transformation()
            n = tri.NbNodes()
            for i in range(1, n + 1):
                p = tri.Node(i).Transformed(tr); verts.append((p.X(), p.Y(), p.Z()))
            rev = f.Orientation() == TopAbs_REVERSED
            for i in range(1, tri.NbTriangles() + 1):
                a, b, c = tri.Triangle(i).Get()
                faces.append((off + a - 1, off + c - 1, off + b - 1) if rev else (off + a - 1, off + b - 1, off + c - 1))
            off += n
        ex.Next()
    return np.array(verts, float), np.array(faces, np.int64)

def main():
    d = pathlib.Path(sys.argv[1]); out = sys.argv[2]; tol = float(sys.argv[3]) if len(sys.argv) > 3 else 0.15
    scene = json.load(open(d / "scene.json"))
    sc = trimesh.Scene(); info = []
    for b in scene["bodies"]:
        shape = load_shape(d / b["source"])
        solids = []; ex = TopExp_Explorer(shape, TopAbs_SOLID)
        while ex.More(): solids.append(ex.Current()); ex.Next()
        if not solids: solids = [shape]
        col = (np.array(b.get("color", [0.7, 0.7, 0.7, 1]))[:4] * 255).astype(np.uint8)
        sc.graph.update(frame_to=b["id"], frame_from=sc.graph.base_frame)
        tris = 0; vols = []
        for k, so in enumerate(solids, 1):
            g = GProp_GProps(); BRepGProp.VolumeProperties_s(so, g); vols.append(round(abs(g.Mass()), 3))
            v, f = mesh_shape(so, tol)
            if len(f) == 0: continue
            m = trimesh.Trimesh(v, f, process=False)
            m.visual = trimesh.visual.ColorVisuals(m, face_colors=np.tile(col, (len(m.faces), 1)))
            sc.add_geometry(m, node_name=f"{b['id']}#{k}", geom_name=f"{b['id']}#{k}", parent_node_name=b["id"])
            tris += len(m.faces)
        info.append({"id": b["id"], "fixed": b.get("fixed", False), "solids": len(solids), "volumes_mm3": vols, "tris": int(tris)})
    sc.export(out, include_normals=True)
    print(json.dumps(info))
main()
