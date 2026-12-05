"""Build showcase.json (+ glb/, anim/) for the leaderboard's case comparison (site/showcase/showcase.js).

usage: python3 scripts/showcase/build.py WORK OUT
WORK holds, per entry E (a directory name under submissions/) and task N:
  rel/E/submission-*/tasks/task-NN/{design,binding,result.json}   the entry's archive, extracted
  evals/E__tN/                                                     `funcadbench eval -o` of that design and binding
  out/glb/E__tN.glb + .json                                        scripts/showcase/step2glb.py of the design
OUT is site/showcase/: it receives showcase.json, glb/ and anim/, which build.py (the page's) copies beside the page.
The failure reasons come only from the evaluator's own output (template-result.json, the initial geometry audit,
the error of a stopped run); blamed bodies follow from it through scene.json and a static reading of binding.py,
or from OVERRIDES (read by hand, each with its basis).
"""
import ast, glob, json, math, os, re, shutil, sys
from pathlib import Path

LB = Path(__file__).resolve().parents[2]
TMP = OUT = None          # set by the command line (or by an importer)
REFERENCE = "202611_gemini-4-neon-high_cursor"
CASES = [  # task, shown by default
    (36, True), (43, True), (34, False),
]
DEFAULT_OTHERS = ["202612_gpt-6.2-astra_codex", "202609_fable-5.1_cursor_paper"]
# ---------------- binding: signal -> bodies ----------------
def binding_signal_bodies(path, joints=None):
    """{signal or port name: [body ids]} from a binding.py, by static reading.
    Follows variables, local functions and lambdas; `reference=`-style keywords are left out."""
    try:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {}
    SKIP = {"reference", "ground", "frame", "base", "relative_to"}
    var_body, var_expr, funcs = {}, {}, {}

    def body_of(node):
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "bodies":
            k = node.slice
            if isinstance(k, ast.Constant) and isinstance(k.value, str):
                return k.value
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" \
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "bodies" and node.args \
                and isinstance(node.args[0], ast.Constant):
            return node.args[0].value
        return None

    joints = joints or {}
    for n in ast.walk(tree):
        # moving, reference, ... = helper(model, "<joint id>"): the joint's body_a and body_b
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Tuple) \
                and isinstance(n.value, ast.Call):
            jid = next((a.value for a in n.value.args if isinstance(a, ast.Constant) and a.value in joints), None)
            names = [e.id if isinstance(e, ast.Name) else None for e in n.targets[0].elts]
            if jid and len(names) >= 2:
                if names[0]: var_body[names[0]] = joints[jid]["body_a"]
                if names[1]: var_body[names[1]] = joints[jid]["body_b"]
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            b = body_of(n.value)
            if b: var_body[n.targets[0].id] = b
            else: var_expr[n.targets[0].id] = n.value
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funcs[n.name] = n

    def collect(node, depth, out):
        if node is None or depth > 6:
            return
        b = body_of(node)
        if b:
            out.append(b); return
        if isinstance(node, ast.Name):
            if node.id in var_body: out.append(var_body[node.id])
            elif node.id in var_expr: collect(var_expr[node.id], depth + 1, out)
            elif node.id in funcs:
                for st in funcs[node.id].body: collect(st, depth + 1, out)
            return
        if isinstance(node, ast.Call):
            collect(node.func, depth, out)
            for a in node.args: collect(a, depth, out)
            for kw in node.keywords:
                if kw.arg not in SKIP: collect(kw.value, depth, out)
            return
        for child in ast.iter_child_nodes(node):
            collect(child, depth, out)

    def bodies_in(expr):
        out = []; collect(expr, 0, out); return list(dict.fromkeys(out))

    sig = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Subscript):
            tgt = n.targets[0]
            if isinstance(tgt.value, ast.Attribute) and tgt.value.attr in ("signals", "actuators") \
                    and isinstance(tgt.slice, ast.Constant):
                sig[tgt.slice.value] = bodies_in(n.value)
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Attribute) \
                and n.targets[0].attr in ("signals", "actuators") and isinstance(n.value, ast.Dict):
            for k, v in zip(n.value.keys, n.value.values):
                if isinstance(k, ast.Constant): sig[k.value] = bodies_in(v)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "update" \
                and isinstance(n.func.value, ast.Attribute) and n.func.value.attr in ("signals", "actuators") \
                and n.args and isinstance(n.args[0], ast.Dict):
            for k, v in zip(n.args[0].keys, n.args[0].values):
                if isinstance(k, ast.Constant): sig[k.value] = bodies_in(v)
    return sig


SIG_RE = re.compile(r"signal\(\s*['\"]([^'\"]+)['\"]")

# ---------------- text ----------------
CHECK_TEXT = {"BM57": {
    # BM57 Geneva indexing table with overload clutch
    "quarter": ("the table does not index a quarter turn", "转台没有分度到 90°"),
    "pin_contact": ("the drive pin never engages the Geneva wheel", "拨销始终没有拨到槽轮"),
    "dwell": ("the table drifts during dwell", "停歇时转台在漂移"),
    "stopped": ("the table does not come to rest during dwell", "停歇时转台停不下来"),
    "payload": ("the table does not carry the specified payload", "承载不到规定负载"),
    "disturbed_station": ("a push knocks the table off its station", "受扰动时转台被推离工位"),
    "blocked": ("the table keeps turning when it should be blocked", "被挡住时转台还在转"),
    "slip": ("the overload clutch does not slip", "过载时离合器不打滑"),
    "torque_limited": ("the clutch passes more than the torque limit", "离合器传递的扭矩超过上限"),
    "resume_motion": ("indexing does not resume after the jam is cleared", "障碍移开后不能恢复分度"),
    "resume_station": ("after the jam it stops off station", "恢复后停不到正确工位"),
    "resume_stop": ("after the jam it does not stop cleanly", "恢复后停不稳"),
    "preparation_no_index": ("the table indexes before it is driven", "还没驱动转台就分度了"),
}, "W09": {
    # W09 baby stroller
    "payload": ("the seat does not carry the specified payload", "座椅承载不到规定负载"),
    "support": ("the frame sags beyond the limit under load", "负载下车架下沉超限"),
    "stability": ("the stroller tilts beyond the limit", "推车倾斜超限"),
    "steering": ("the stroller does not steer", "推车转不了向"),
    "brake_motion": ("with the brake on, the stroller still rolls", "刹车后推车仍在滑行"),
    "brake_engaged": ("the brake does not engage", "刹车挂不上"),
    "brake_released": ("the brake does not release", "刹车松不开"),
    "roll": ("the stroller does not roll far enough", "推车推不动/走不够远"),
    "wheel": ("the wheels do not turn", "车轮不转"),
    "fold_unlock": ("the fold lock does not open", "折叠锁打不开"),
    "fold_closed": ("the frame does not fold closed", "车架折不拢"),
    "fold_open": ("the frame does not unfold", "车架展不开"),
    "fold_relock": ("the fold lock does not re-engage", "展开后折叠锁锁不回去"),
    "open_at_relock": ("it relocks short of fully open", "没完全展开就锁上了"),
}, "BM54": {
    # BM54 dual-pawl ratchet wrench
    "advance": ("the working stroke does not turn the drive head", "工作行程带不动棘轮头"),
    "return": ("the head backs off on the return stroke", "回程时棘轮头跟着倒转"),
    "load": ("the load is not carried through the head", "负载没有传到棘轮头上"),
}}

# Blame read by hand where the binding names bodies only through strings in callbacks, so that the static
# reading of binding.py cannot follow it. Each entry states its basis.
OVERRIDES = {
    ("202612_gpt-6.1-sol_codex", 34): {
        "red": [{"body": "selector"}],
        "basis": "both elements are point_axis_spring stops between 'selector' (body_b) and its end stops on 'handle' "
                 "(source body); the selector overruns them. Leaving the whole handle unmarked keeps the highlight local",
    },
    ("202612_grok-4.7-high_cursor", 43): {
        "red": [{"body": "brake_pedal"}],
        "msg_en": "The brake does not engage: the brake pedal's shoe never presses on the rear axle drum; the stroller also does not roll far enough.",
        "msg_zh": "刹车挂不上：刹车踏板的闸片始终没有压到后轴上；推车也走不够远。",
        "basis": "brake.engaged comes from solver contacts between bodies named 'brake_pedal' and 'rear_axle' (contact "
                 "callback in binding.py); failed checks brake_engaged and roll_*",
    },
    ("202612_gpt-6.2-astra_codex", 43): {
        "red": [{"body": "brake_rocker"}],
        "msg_en": "The brake does not engage: the brake rocker never presses on the rear-wheel drums.",
        "msg_zh": "刹车挂不上：刹车摇臂始终没有压到后轮的刹车鼓上。",
        "basis": "brake.engaged = engaged_fraction(): share of rear drums the body 'brake_rocker' touches "
                 "(contact callback in binding.py); observed 0.0 in the braking window",
    },
}


def check_key(cid, family):
    for k in sorted(CHECK_TEXT[family], key=len, reverse=True):
        if cid == k or cid.startswith(k + "_"):
            return k
    return None


def join(items, zh):
    items = list(dict.fromkeys(items))
    if zh:
        return "、".join(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


# ---------------- per design ----------------
def eval_dir(entry, task):
    return TMP / "evals" / f"{entry}__t{task}"


def find_task_dir(entry, task):
    base = TMP / "rel" / entry
    hits = glob.glob(str(base / "submission-*" / "tasks" / f"task-{task:02d}"))
    return Path(hits[0]) if hits else None


def solid_volumes(entry, task):
    p = TMP / "out" / "glb" / f"{entry}__t{task}.json"
    try:
        return {b["id"]: b.get("volumes_mm3", []) for b in json.load(open(p))}
    except Exception:
        return {}


def classify(entry, task):
    tdir = find_task_dir(entry, task)
    if not tdir or not (tdir / "design" / "scene.json").exists() or not (tdir / "binding" / "binding.py").exists():
        res = {}
        if tdir and (tdir / "result.json").exists():
            res = json.load(open(tdir / "result.json"))
        return {"status": "missing",
                "msg_en": "No runnable design was delivered" + (" (" + res.get("stop_reason", "").replace("_", " ") + ")" if res.get("stop_reason") else "") + ".",
                "msg_zh": "没有交付可运行的设计。"}
    scene = json.load(open(tdir / "design" / "scene.json"))
    fixed = {b["id"] for b in scene["bodies"] if b.get("fixed")}
    body_ids = [b["id"] for b in scene["bodies"]]
    glb = f"glb/{entry}__t{task}.glb"
    g = scene.get("gravity_m_s2") or [0, 0, -9.81]
    gn = math.sqrt(sum(x * x for x in g))
    if gn < 1e-9: g, gn = [0, 0, -9.81], 9.81              # no gravity declared: z up
    geo_info = {"up": [round(-x / gn, 4) for x in g], "fixed": sorted(fixed)}
    ed = eval_dir(entry, task)
    summ = ed / f"task-{task:02d}.json"
    if not summ.exists(): summ = ed / f"task-{task}.json"
    if not summ.exists():
        return {**geo_info, "status": "failed", "glb": glb, "pending": True, "msg_en": "Evaluation still running.", "msg_zh": "评测还在跑。"}
    s = json.load(open(summ))
    out = {**geo_info, "status": "passed" if s["status"] == "passed" else "failed", "glb": glb, "evaluation": s.get("evaluation")}
    runs = glob.glob(str(ed / ".runtime_runs/projects/*/runs/r01/template_runs/a001"))
    a001 = Path(runs[0]) if runs else None
    tr = json.load(open(a001 / "template-result.json")) if a001 and (a001 / "template-result.json").exists() else {}
    tests = tr.get("tests", [])
    poses = None
    for tt in tests:
        if tt.get("native_poses_file") and Path(tt["native_poses_file"]).exists():
            poses = tt["native_poses_file"]
    if out["status"] == "passed":
        n = sum(len(tt.get("assertions") or []) for tt in tests)
        out.update(msg_en=f"All {n} functional checks pass in simulation, and no parts collide while it moves.",
                   msg_zh=f"仿真中 {n} 项功能检查全部通过，运动中零件没有互相穿透。")
        out["anim_src"] = poses
        return out

    red, en, zh, heur, mark = {}, [], [], False, None

    def blame(body, solids=None):
        if body not in body_ids:
            return
        cur = red.setdefault(body, set())
        if solids is None:
            red[body] = None
        elif cur is not None:
            cur.update(solids)

    issues_text = " ".join(i if isinstance(i, str) else json.dumps(i) for i in s.get("issues", []))
    # 1. parts not one rigid piece
    for m in re.finditer(r'"code": "RIGID_BODY_MATERIAL_DISCONNECTED", "message": "([^"]+)"', issues_text.replace('\\"', '"')):
        msg = m.group(1)
        body = msg.split(":")[0]
        groups = [[int(x) for x in re.findall(r"solid_(\d+)", g)] for g in re.findall(r"\[([^\]]+)\]", msg)]
        vols = solid_volumes(entry, task).get(body, [])
        vol = lambda grp: sum(vols[i - 1] for i in grp if 0 < i <= len(vols)) if vols else len(grp)
        groups.sort(key=vol, reverse=True)   # the main piece is the largest by volume; the rest float
        loose = sorted(x for g in groups[1:] for x in g)
        blame(body, loose)
        n = len(loose)
        en.append(f"part “{body}” is not one rigid piece: {n} solid{'s' if n > 1 else ''} (red) {'are' if n > 1 else 'is'} not joined to its main body (gap over 0.1 mm), so the evaluator refuses to simulate it")
        zh.append(f"零件“{body}”不是一个整体：有 {n} 个实体（红色）和主体没有连上（间隙超过 0.1 mm），评测程序拒绝仿真")
    # 2. initial or motion geometry violations
    geo = []
    if a001 and (a001 / "initial-geometry-audit.json").exists():
        ga = json.load(open(a001 / "initial-geometry-audit.json"))
        geo += [(v, "rest") for v in ga.get("violations") or []]
    for tt in tests:
        for v in (tt.get("geometry_audit") or {}).get("violations") or []:
            geo.append((v, "motion"))
    for v, when in geo[:2]:
        a, b = v.get("body_a"), v.get("body_b")
        movers = [x for x in (a, b) if x not in fixed] or [a, b]
        for x in movers: blame(x)
        if when == "motion" and v.get("time_s") is not None:
            mark = v["time_s"] if mark is None else min(mark, v["time_s"])
        en.append(f"“{a}” and “{b}” pass through each other" + (f" at t = {v['time_s']:.2f} s" if when == "motion" and v.get("time_s") is not None else " in the assembled pose"))
        zh.append(f"“{a}”和“{b}”互相穿透" + (f"（t = {v['time_s']:.2f} 秒）" if when == "motion" and v.get("time_s") is not None else "（装配初始位置）"))
    # 3. runtime errors
    sigmap = binding_signal_bodies(tdir / "binding" / "binding.py", {j["id"]: j for j in scene.get("joints", [])})
    eq = {e["id"]: e for e in (scene.get("equivalent_elasticity") or {}).get("elements", [])}
    for tt in tests:
        err = ((tt.get("failure") or {}).get("error") or "")
        m = re.search(r"(EQUIVALENT_[A-Z_]+) \[([^\]]*)\]", err)
        if m:
            ids = re.findall(r"'([^']+)'", m.group(2))
            for i in ids:
                e = eq.get(i, {})
                src = [x for x in e.get("source_body_ids", []) if x in body_ids]
                for b in (src or [e.get("body_a"), e.get("body_b")]):
                    if b and b not in fixed: blame(b)
            what = {"EQUIVALENT_WORKING_RANGE_EXCEEDED": ("is driven past its declared working range", "被拉/压到超出它声明的工作范围")}.get(
                m.group(1), (m.group(1).lower().replace("_", " "), m.group(1)))
            q_en = join([f"“{i}”" for i in ids], False); q_zh = join([f"“{i}”" for i in ids], True)
            are = "are" if len(ids) > 1 else "is"
            phrase = what[0].replace("is ", are + " ", 1).replace(" its ", " their " if len(ids) > 1 else " its ")
            en.append(f"spring{'s' if len(ids) > 1 else ''} {q_en} {phrase}, so the run stops")
            zh.append(f"弹簧{q_zh}{what[1]}，仿真中止")
        elif "did not establish convergence" in err or "converge" in err:
            ports = [k for k in sigmap if "resist" in k or "brake" in k or "load" in k]
            bodies = [b for k in ports for b in sigmap.get(k, []) if b not in fixed]
            for b in bodies: blame(b)
            heur = heur or bool(bodies)
            en.append("the simulation stops converging once the load is applied" + (f" to “{join(bodies, False)}”" if bodies else ""))
            zh.append("加上负载后仿真不再收敛" + (f"（负载加在“{join(bodies, True)}”上）" if bodies else ""))
        elif "Missing native observation binding" in err:
            en.append("the binding cannot observe a signal the task needs")
            zh.append("绑定读不到题目要求的信号")
        elif err and not en:
            en.append("the simulation stops with an error: " + err.split(":")[0])
            zh.append("仿真报错中止：" + err.split(":")[0])
        # 4. failed functional checks
        failed = [a for a in (tt.get("assertions") or []) if not a.get("passed")]
        keys = []
        for a in failed:
            k = check_key(a.get("id", ""), FAMILY[task])
            if k and k not in keys: keys.append(k)
            for sname in SIG_RE.findall(a.get("expression", "")):
                for b in sigmap.get(sname, []):
                    if b not in fixed: blame(b)
        if keys:
            en.append("; ".join(CHECK_TEXT[FAMILY[task]][k][0] for k in keys[:3]) + (f" (+{len(keys) - 3} more)" if len(keys) > 3 else ""))
            zh.append("；".join(CHECK_TEXT[FAMILY[task]][k][1] for k in keys[:3]) + (f"（另有 {len(keys) - 3} 项）" if len(keys) > 3 else ""))
            if failed:
                out["failed_checks"] = [a["id"] for a in failed]
    if not en:
        en.append(f"evaluation result {s.get('evaluation')}")
        zh.append(f"评测结果 {s.get('evaluation')}")
    out["red"] = [{"body": b} if v is None else {"body": b, "solids": sorted(v)} for b, v in red.items()]
    if (entry, task) in OVERRIDES:
        o = OVERRIDES[(entry, task)]
        out["red"] = o["red"]; out["basis"] = o["basis"]
    out["msg_en"] = (en[0][0].upper() + en[0][1:] + ("; " + "; ".join(en[1:]) if len(en) > 1 else "") + ".")
    out["msg_zh"] = "；".join(zh) + "。"
    if (entry, task) in OVERRIDES:
        for k in ("msg_en", "msg_zh"):
            if k in OVERRIDES[(entry, task)]: out[k] = OVERRIDES[(entry, task)][k]
    if heur: out["heuristic"] = True
    out["anim_src"] = poses
    out["mark"] = mark
    return out


def build_anim(src, dst, mark, full):
    lines = [json.loads(l) for l in open(src) if l.strip()]
    if len(lines) < 2:
        return False
    ids = list(lines[0]["bodies"].keys())
    step = max(1, math.ceil(len(lines) / 240))
    keep = lines[::step]
    if keep[-1] is not lines[-1]: keep.append(lines[-1])
    T, F = [], []
    for l in keep:
        T.append(round(l["time_s"], 4)); row = []
        for i in ids:
            p = l["bodies"].get(i) or lines[0]["bodies"][i]
            row += [round(x, 6) for x in p["position_m"]] + [round(x, 5) for x in p["rotation_wxyz"]]
        F.append(row)
    json.dump({"bodies": ids, "t": T, "f": F, "mark": mark,
               "full": full or T[-1]}, open(dst, "w"), separators=(",", ":"))
    return True


FAMILY = {t["id"]: t["family"] for t in json.load(open(LB / "tasks.json"))["tasks"]}


def main():
    tasks = {t["id"]: t for t in json.load(open(LB / "tasks.json"))["tasks"]}
    sys.path.insert(0, str(LB / "scripts"))
    import build as board                       # the page's own reading of the entries (names, providers)
    data, problems = board.collect()
    if problems:
        sys.exit("scripts/build.py --check fails: " + "; ".join(problems))
    entries = []
    for e in data["entries"]:
        res = json.load(open(LB / "submissions" / e["id"] / "results.json"))["results"]
        hue = data["providers"].get(e["provider"], {}).get("hue") or "other"
        entries.append({"key": e["id"], "name": e["name"], "color": f"var(--v-{hue})",
                        "passed": sum(v["status"] == "passed" for v in res.values()), "_res": res})
    entries.sort(key=lambda e: (-e["passed"], e["name"]))
    (OUT / "glb").mkdir(parents=True, exist_ok=True); (OUT / "anim").mkdir(exist_ok=True)
    designs, cases = {}, []
    for task, default in CASES:
        t = tasks[task]
        cases.append({"task": task, "family": t["family"], "name": t["name"], "name_zh": t.get("name_zh", t["name"]),
                      "default": default, "passed": sum(e["_res"].get(str(task), {}).get("status") == "passed" for e in entries)})
        designs[task] = {}
        for e in entries:
            d = classify(e["key"], task)
            official = e["_res"].get(str(task), {}).get("status")
            if d.get("pending"): pass
            elif d["status"] == "passed" and official != "passed" or d["status"] == "failed" and official == "passed":
                d["note"] = f"local re-run disagrees with the official verdict ({official})"
                print("WARN", e["key"], task, d["note"], file=sys.stderr)
            if d.get("glb"):
                srcglb = TMP / "out" / "glb" / f"{e['key']}__t{task}.glb"
                if srcglb.exists(): shutil.copy(srcglb, OUT / d["glb"])
                else: d.pop("glb")
            src = d.pop("anim_src", None)
            if src:
                full = None
                try:
                    rep = json.load(open(Path(src).parent / "report.json")); full = rep.get("duration_s")
                except Exception:
                    pass
                name = f"anim/{e['key']}__t{task}.json"
                if build_anim(src, OUT / name, d.get("mark"), full): d["anim"] = name
            d.pop("mark", None)
            designs[task][e["key"]] = d
            print(task, e["key"], d["status"], d.get("evaluation"), d.get("red"), d["msg_en"][:150], file=sys.stderr)
    for e in entries: e.pop("_res")
    json.dump({"task_count": len(tasks), "reference": REFERENCE, "default_entries": [REFERENCE] + DEFAULT_OTHERS,
               "entries": entries, "cases": cases, "designs": designs}, open(OUT / "showcase.json", "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    TMP, OUT = Path(sys.argv[1]), Path(sys.argv[2])
    main()
