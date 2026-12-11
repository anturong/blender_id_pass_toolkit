# -*- coding: utf-8 -*-
"""ID 通道批量渲染 —— Blender 侧 job 脚本（由 batch_renderer.py 调用，不手动运行）

调用方式：
    blender -b "工程.blend" --python idpass_job.py -- --config "job_xxx.json"

职责（只做这一件事，永远不保存工程）：
    1. 启用 id_pass_toolkit
    2. 按配置勾选通道 → 一键生成（节点组 + 输出节点）
    3. 覆盖分辨率 / 采样 / 打开合成器
    4. 逐相机：切相机 → 把输出节点目录指到 <根>/<工程名>/<相机>/ → 渲染全部通道
    5. 收集实际落盘文件，写 result json 供 GUI 判定成败

配置 json 字段：
    output_root  str   输出根目录
    cameras      list  要渲的相机名；空列表 = 用当前相机
    channels     dict  obj/mat/depth/white/denoise/lineart -> bool
    format       str   EXR_DWAA | EXR_MULTILAYER_ZIP | PNG_HD
    resolution   list|null  [x, y, percent]
    samples      int|null   Cycles 采样数
    result       str   result json 的写出路径
"""
import sys
import os
import json
import time
import glob
import traceback

import bpy

MARK = "[IDPJOB]"
ADDON = "id_pass_toolkit"
BAD_CHARS = '\\/:*?"<>|'


def log(msg, tag="INFO"):
    print("%s %-5s %s" % (MARK, tag, msg), flush=True)


def parse_args():
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    if "--config" not in args:
        raise SystemExit("缺少 --config")
    cfg_path = args[args.index("--config") + 1]
    with open(cfg_path, "r", encoding="utf-8") as f:
        return json.load(f)


def safe_name(name):
    out = "".join("_" if c in BAD_CHARS else c for c in name).strip()
    return out or "camera"


def ensure_addon():
    if ADDON not in bpy.context.preferences.addons:
        r = bpy.ops.preferences.addon_enable(module=ADDON)
        log("addon_enable=%s" % (r,), "WARN")
    mod = sys.modules.get(ADDON)
    if mod is None:
        import importlib
        mod = importlib.import_module(ADDON)
    log("addon_version=%s" % (list(mod.bl_info.get("version", ())),))
    return mod


def set_channels(scene, ch, fmt):
    p = scene.id_pass_props
    p.enable_obj_pass = bool(ch.get("obj", False))
    p.enable_mat_pass = bool(ch.get("mat", False))
    p.enable_depth_pass = bool(ch.get("depth", False))
    p.enable_white_model_pass = bool(ch.get("white", False))
    p.enable_denoise_pass = bool(ch.get("denoise", False))
    p.enable_line_art_pass = bool(ch.get("lineart", False))
    p.auto_output_file = True
    p.auto_switch_format = True
    p.output_format = fmt
    log("channels=%s format=%s" % (
        {k: v for k, v in ch.items() if v}, fmt))


def apply_render_overrides(scene, cfg):
    scene.render.use_compositing = True
    if hasattr(scene.render, "use_sequencer"):
        scene.render.use_sequencer = False
    res = cfg.get("resolution")
    if res:
        scene.render.resolution_x = int(res[0])
        scene.render.resolution_y = int(res[1])
        scene.render.resolution_percentage = int(res[2] if len(res) > 2 else 100)
        log("resolution=%dx%d@%d%%" % (int(res[0]), int(res[1]),
                                       int(res[2]) if len(res) > 2 else 100))
    scale = cfg.get("resolution_scale")
    if scale:
        scene.render.resolution_percentage = int(scale)
        log("resolution_percentage=%d%%" % int(scale))
    samples = cfg.get("samples")
    if samples:
        try:
            scene.cycles.samples = int(samples)
            log("samples=%d" % int(samples))
        except Exception as e:
            log("设置采样失败: %s" % e, "WARN")


def get_tree(mod, scene):
    """取合成器节点树：优先用插件 compat 的封装，取不到再按 5.x/4.x 兜底。"""
    compat = getattr(mod, "compat", None)
    for attr in ("get_compositor_tree", "compat_get_compositor_tree"):
        fn = getattr(compat, attr, None) if compat else None
        if callable(fn):
            try:
                return fn(scene)
            except Exception:
                pass
    tree = getattr(scene, "compositing_node_group", None)
    if tree is None:
        tree = getattr(scene, "node_tree", None)
    return tree


def redirect_output(mod, scene, out_dir, prefix):
    """把 IDP_ 输出节点的目录指向 out_dir（5.x 用 directory，4.x 用 base_path）。"""
    tree = get_tree(mod, scene)
    if tree is None:
        raise RuntimeError("找不到合成器树")
    os.makedirs(out_dir, exist_ok=True)
    nodes = [n for n in tree.nodes
             if n.type == "OUTPUT_FILE" and n.name.startswith("IDP_")]
    if not nodes:
        raise RuntimeError("没有 IDP_ 输出节点（一键生成失败？）")
    for n in nodes:
        if mod.compat.IS_V5:
            n.directory = out_dir
            n.file_name = prefix
        else:
            n.base_path = out_dir
    return [n.name for n in nodes]


def snapshot_dir(d):
    try:
        return {f: os.path.getmtime(f) for f in glob.glob(os.path.join(d, "*"))}
    except Exception:
        return {}


def new_files(d, before):
    out = []
    for f in glob.glob(os.path.join(d, "*")):
        try:
            if f not in before or os.path.getmtime(f) > before[f]:
                if os.path.isfile(f) and os.path.getsize(f) > 0:
                    out.append(f)
        except Exception:
            continue
    return sorted(out)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    cfg = parse_args()
    result_path = cfg["result"]
    result = {"ok": False, "filepath": bpy.data.filepath, "scene": None,
              "cameras": [], "error": None, "started": time.time()}

    def write_result():
        result["seconds"] = round(time.time() - result["started"], 1)
        tmp = result_path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=1)
            os.replace(tmp, result_path)
        except Exception as e:
            log("写 result 失败: %s" % e, "ERROR")

    try:
        log("file=%s" % bpy.data.filepath)
        mod = ensure_addon()
        scene = bpy.context.scene
        result["scene"] = scene.name
        if not bpy.data.filepath:
            raise RuntimeError("工程未保存，无法确定输出位置")

        blend_stem = os.path.splitext(os.path.basename(bpy.data.filepath))[0]
        prefix = blend_stem + "_"

        set_channels(scene, cfg.get("channels") or {}, cfg.get("format") or "PNG_HD")

        log("build_all 开始")
        t0 = time.time()
        r = bpy.ops.idpass.build_all()
        log("build_all=%s 用时 %.1fs" % (r, time.time() - t0))
        if "FINISHED" not in r:
            raise RuntimeError("一键生成失败（%s）" % (r,))

        apply_render_overrides(scene, cfg)

        cams = [c for c in (cfg.get("cameras") or []) if c]
        if not cams:
            if scene.camera is None:
                raise RuntimeError("场景没有相机")
            cams = [scene.camera.name]
        log("待渲相机 %d 个: %s" % (len(cams), ", ".join(cams)))

        for cam_name in cams:
            entry = {"name": cam_name, "ok": False, "files": [], "seconds": 0, "error": None}
            result["cameras"].append(entry)
            t = time.time()
            try:
                ob = scene.objects.get(cam_name)
                if ob is None or ob.type != "CAMERA":
                    avail = [o.name for o in scene.objects if o.type == "CAMERA"]
                    raise RuntimeError("相机不在当前 scene「%s」里: %s（可用: %s）"
                                       % (scene.name, cam_name,
                                          ", ".join(avail) if avail else "无"))
                scene.camera = ob
                out_dir = os.path.join(cfg["output_root"], blend_stem, safe_name(cam_name))
                nodes = redirect_output(mod, scene, out_dir, prefix)
                log("%s -> %s (节点: %s)" % (cam_name, out_dir, ",".join(nodes)), "CAM_START")
                before = snapshot_dir(out_dir)

                r = bpy.ops.idpass.render_all()
                entry["seconds"] = round(time.time() - t, 1)
                if "FINISHED" not in r:
                    raise RuntimeError("渲染返回 %s" % (r,))
                entry["files"] = new_files(out_dir, before)
                if not entry["files"]:
                    raise RuntimeError("渲染完成但目录没有新文件: %s" % out_dir)
                entry["ok"] = True
                log("%s %.1fs %d 个文件" % (cam_name, entry["seconds"], len(entry["files"])), "CAM_DONE")
            except Exception as e:
                entry["seconds"] = round(time.time() - t, 1)
                entry["error"] = "%s: %s" % (type(e).__name__, e)
                log("%s -> %s" % (cam_name, entry["error"]), "CAM_FAIL")
                traceback.print_exc()

        result["ok"] = all(c["ok"] for c in result["cameras"]) and bool(result["cameras"])
        log("ok=%s" % result["ok"], "DONE")
    except Exception as e:
        result["error"] = "%s: %s\n%s" % (type(e).__name__, e, traceback.format_exc())
        log(result["error"].splitlines()[0], "FAIL")
        traceback.print_exc()
    finally:
        write_result()


main()
