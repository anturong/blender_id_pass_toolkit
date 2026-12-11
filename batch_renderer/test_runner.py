# -*- coding: utf-8 -*-
"""无界面端到端测试：直接驱动 BatchRunner，验证成功/失败/重试/进度/文件落盘。"""
import os
import sys
import time

sys.path.insert(0, r"D:\RAID_NAS备份\x\自用ai编写插件\ID白模深度通道\batch_renderer")

from PySide6.QtCore import QCoreApplication

import batch_renderer as br

app = QCoreApplication(sys.argv)

OUT = r"C:\Users\41456\WorkBuddy\2026-12-11-08-10-42\批测\out_gui"
CFG = {
    "blender": r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe",
    "channels": {"obj": True, "mat": False, "depth": True, "white": True,
                 "denoise": False, "lineart": False},
    "format": "PNG_HD",
    "res_override": True, "res_x": 256, "res_y": 160, "res_pct": 100,
    "samples_override": True, "samples": 8,
    "output_root": OUT,
    "retries": 1,
    "skip_done": True,
}

t1 = br.Task(path=r"C:\Users\41456\WorkBuddy\2026-12-11-08-10-42\批测\scene2cam.blend",
             cameras=["Cam_01", "Cam_02"], selected=["Cam_01", "Cam_02"])
t2 = br.Task(path=r"C:\Users\41456\WorkBuddy\2026-12-11-08-10-42\批测\不存在.blend")
tasks = [t1, t2]

runner = br.BatchRunner(tasks, CFG, [0, 1])
logs = []
runner.sig_log.connect(lambda m, l: (logs.append((l, m)), print("[%s] %s" % (l, m)))[1])
runner.sig_task.connect(lambda i, s, m: print("TASK %d -> %s (%s)" % (i, s, m)))
runner.sig_progress.connect(lambda d, t: print("PROGRESS %d/%d" % (d, t)))
ok_holder = {}


def done(all_ok, stopped):
    ok_holder["all_ok"] = all_ok
    ok_holder["stopped"] = stopped


runner.sig_finished.connect(done)
runner.start()
while runner.isRunning() or "all_ok" not in ok_holder:
    app.processEvents()
    time.sleep(0.05)

print("\n=== 结果 ===")
for i, t in enumerate(tasks):
    print("task%d status=%s elapsed=%.1fs done_cams=%s msg=%s" % (
        i, t.status, t.elapsed, t.done_cameras, (t.message or "")[:120]))
print("all_ok=%s stopped=%s" % (ok_holder.get("all_ok"), ok_holder.get("stopped")))

files = []
for root, _, fs in os.walk(OUT):
    for f in fs:
        files.append(os.path.join(root, f))
print("落盘文件 %d 个：" % len(files))
for f in sorted(files):
    print("  ", os.path.relpath(f, OUT), os.path.getsize(f))
