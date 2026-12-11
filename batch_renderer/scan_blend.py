# -*- coding: utf-8 -*-
"""在 Blender 后台里扫描一个 .blend 的 scene / 相机 / 分辨率信息，写成 json。

用法：
    blender -b "x.blend" --python scan_blend.py -- --out "result.json"
"""
import sys
import os
import json
import traceback

import bpy


def parse_args():
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    if "--out" not in args:
        raise SystemExit("缺少 --out 参数")
    return args[args.index("--out") + 1]


def collect():
    data = {
        "ok": True,
        "filepath": bpy.data.filepath,
        "scenes": [],
        "active_scene": None,
        "error": None,
    }
    try:
        data["active_scene"] = bpy.context.scene.name
    except Exception:
        data["active_scene"] = bpy.data.scenes[0].name if bpy.data.scenes else None

    for sc in bpy.data.scenes:
        cams = []
        for ob in sc.objects:
            if ob.type == "CAMERA":
                cams.append(ob.name)
        cams.sort()
        try:
            res = [sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage]
            engine = sc.render.engine
            frame = sc.frame_current
        except Exception:
            res, engine, frame = [0, 0, 100], "?", 0
        try:
            samples = sc.cycles.samples
        except Exception:
            samples = 0
        data["scenes"].append({
            "name": sc.name,
            "cameras": cams,
            "active_camera": sc.camera.name if sc.camera else None,
            "resolution": res,
            "engine": engine,
            "samples": samples,
            "frame": frame,
        })
    return data


def main():
    out_path = parse_args()
    try:
        data = collect()
    except Exception:
        data = {"ok": False, "filepath": bpy.data.filepath, "scenes": [],
                "active_scene": None, "error": traceback.format_exc()}

    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, out_path)
    print("[IDPSCAN] OK %d scene(s)" % len(data.get("scenes") or []), flush=True)


main()
