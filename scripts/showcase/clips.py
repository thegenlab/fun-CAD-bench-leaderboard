"""Short looping clips for the Tasks view: one passing design per task, moving as in its evaluated trial.

usage: CAD_PYTHON=... CHROME=... PLAYWRIGHT_CORE=.../playwright-core/index.mjs \
       <cad python> scripts/showcase/clips.py WORK OUT [TASK ...]
WORK/chosen.txt lists "task entry" (the design that passed the local re-evaluation); for each:
  design:  WORK/rel/<entry>/submission-*/tasks/task-NN/design (or WORK/ce_bundle/inputs/<entry>/...)
  eval:    WORK/evals/<entry>__tN/ (funcadbench eval -o)        mesh: WORK/out/glb/<entry>__tN.glb (made if missing)
WORK is served at http://127.0.0.1:$PORT/ during the run (render.html loads the files from there).
OUT (site/showcase/) receives clips/tNN.webp (640x480), clips/tNN-s.webp (160x120, every other frame) and clips.json.
"""
import glob, json, math, os, shutil, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build as sc  # build_anim

WORK, OUT = Path(sys.argv[1]), Path(sys.argv[2])
ONLY = {int(x) for x in sys.argv[3:]}
PORT = os.environ.get("PORT", "18763")


def design_dir(entry, n):
    for base in (WORK / "rel" / entry, WORK / "ce_bundle" / "inputs" / entry):
        hit = glob.glob(str(base / "submission-*" / "tasks" / f"task-{n:02d}" / "design"))
        if hit:
            return Path(hit[0])
    return None


def main():
    (OUT / "clips").mkdir(parents=True, exist_ok=True)
    stage = WORK / "clipstage"; stage.mkdir(exist_ok=True)
    shutil.copy(HERE / "render.html", stage / "render.html")
    index_path = OUT / "clips.json"
    index = json.load(open(index_path)) if index_path.exists() else {}
    chosen = {}
    for line in open(WORK / "chosen.txt"):
        p = line.split()
        if len(p) == 2 and p[1] != "NONE":
            chosen[int(p[0])] = p[1]
    for n, entry in sorted(chosen.items()):
        if ONLY and n not in ONLY:
            continue
        ddir = design_dir(entry, n)
        ev = WORK / "evals" / f"{entry}__t{n}"
        summ = json.load(open(next(p for p in (ev / f"task-{n:02d}.json", ev / f"task-{n}.json") if p.exists())))
        if summ["status"] != "passed":
            print(n, entry, "not passed locally; skipped"); continue
        poses = sorted(glob.glob(str(ev / ".runtime_runs/projects/*/runs/r01/template_runs/a001/tests/*/*/body_poses.jsonl")))
        if not poses:
            print(n, entry, "no poses"); continue
        glb = WORK / "out" / "glb" / f"{entry}__t{n}.glb"
        if not glb.exists():
            glb.parent.mkdir(parents=True, exist_ok=True)
            info = subprocess.run([os.environ["CAD_PYTHON"], str(HERE / "step2glb.py"), str(ddir), str(glb)],
                                  capture_output=True, text=True, check=True).stdout
            (glb.with_suffix(".json")).write_text(info)
        rep = json.load(open(Path(poses[0]).parent / "report.json"))
        anim = stage / f"t{n}.anim.json"
        sc.build_anim(poses[0], anim, None, rep.get("duration_s"))
        scene = json.load(open(ddir / "scene.json"))
        g = scene.get("gravity_m_s2") or [0, 0, -9.81]; gn = math.sqrt(sum(x * x for x in g))
        if gn < 1e-9: g, gn = [0, 0, -9.81], 9.81          # no gravity declared: z up
        meta = {"glb": "/" + str(glb.relative_to(WORK)), "anim": "/" + str(anim.relative_to(WORK)),
                "up": [-x / gn for x in g], "fixed": [b["id"] for b in scene["bodies"] if b.get("fixed")]}
        (stage / f"t{n}.meta.json").write_text(json.dumps(meta))
        dur = json.load(open(anim))["t"][-1]
        frames = max(24, min(64, round(dur * 8)))
        fdir = Path(tempfile.mkdtemp(dir=stage))
        r = subprocess.run(["node", str(HERE / "render.mjs"), f"http://127.0.0.1:{PORT}/clipstage",
                            f"/clipstage/t{n}.meta.json", str(fdir), "640", "480", str(frames)], capture_output=True, text=True)
        if r.returncode != 0:
            print(n, entry, "render failed", r.stderr[-400:]); continue
        imgs = [Image.open(f).convert("RGBA") for f in sorted(fdir.glob("f*.png"))]
        loop_s = max(3.0, min(6.0, dur))
        per = int(1000 * loop_s / len(imgs))
        durs = [per] * len(imgs); durs[0] += 400; durs[-1] += 900
        big, small = OUT / "clips" / f"t{n:02d}.webp", OUT / "clips" / f"t{n:02d}-s.webp"
        imgs[0].save(big, save_all=True, append_images=imgs[1:], duration=durs, loop=0, quality=72, method=5)
        keep = list(range(0, len(imgs), 2))
        if keep[-1] != len(imgs) - 1: keep.append(len(imgs) - 1)
        sm = [imgs[i].resize((160, 120), Image.LANCZOS) for i in keep]
        sd = [per * 2] * len(sm); sd[0] += 400; sd[-1] += 900
        sm[0].save(small, save_all=True, append_images=sm[1:], duration=sd, loop=0, quality=55, method=6)
        shutil.rmtree(fdir)
        index[str(n)] = {"entry": entry, "trial_s": round(dur, 2), "frames": len(imgs),
                         "big": f"clips/t{n:02d}.webp", "small": f"clips/t{n:02d}-s.webp"}
        print(n, entry, f"{dur:.1f}s {len(imgs)} frames", big.stat().st_size // 1024, "KB /", small.stat().st_size // 1024, "KB")
        json.dump(index, open(index_path, "w"), indent=1, sort_keys=True)


main()
