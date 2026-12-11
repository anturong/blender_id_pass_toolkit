# -*- coding: utf-8 -*-
"""开发自测：①双击说明/结果列进存盘目录 ②双击相机列直接开复选框且默认全开"""
import os, sys, tempfile, importlib.util

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

TMP = tempfile.mkdtemp(prefix="idp_test_")
spec = importlib.util.spec_from_file_location("br", os.path.join(BASE, "batch_renderer.py"))
br = importlib.util.module_from_spec(spec)
sys.modules["br"] = br          # dataclass 需要模块在 sys.modules 里
spec.loader.exec_module(br)

br.CONFIG_PATH = os.path.join(TMP, "cfg.json")
br.QUEUE_PATH = os.path.join(TMP, "queue.json")
br.LOG_DIR = TMP
br.WORK_DIR = TMP

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
app = QApplication.instance() or QApplication([])

w = br.MainWindow()
w.log = lambda *a, **k: None

print("=== ① 说明/结果列 → 存盘目录 ===")
proj = os.path.join(TMP, "out", "AI58_009")
os.makedirs(os.path.join(proj, "Cam_A"))
os.makedirs(os.path.join(proj, "Cam_B"))
opened = []
br.os.startfile = lambda p: opened.append(p)

t = br.Task(path=r"F:\AI58_009\AI58_009.blend")
t.out_dir = proj
w.tasks = [t]
w._refresh_table()
print("TOOLTIP4:", repr(w.table.item(0, 4).toolTip()))
w.on_row_dblclick(0, 4)
print("MULTI-CAM:", opened[-1], "| expect:", proj)
assert opened and os.path.normpath(opened[-1]) == os.path.normpath(proj)

solo = os.path.join(TMP, "out2", "Solo")
os.makedirs(os.path.join(solo, "OnlyCam"))
t2 = br.Task(path=r"F:\AI58_005\AI58_005.blend")
t2.out_dir = solo
w.tasks = [t2]
w._refresh_table()
w.on_row_dblclick(0, 4)
print("SINGLE-CAM:", opened[-1])
assert os.path.normpath(opened[-1]) == os.path.normpath(os.path.join(solo, "OnlyCam"))

w.cfg["output_root"] = os.path.join(TMP, "nowhere")
t3 = br.Task(path=r"F:\AI58_001\AI58_001.blend")
w.tasks = [t3]
w._refresh_table()
flag = {"box": 0}
br.QMessageBox.information = staticmethod(lambda *a, **k: flag.__setitem__("box", 1))
w.on_row_dblclick(0, 4)
print("NO-DIR box:", flag["box"])
assert flag["box"] == 1

n = len(opened)
br.ResDialog.exec = lambda self: 0
w.on_row_dblclick(0, 3)
print("COL3 opened:", len(opened) - n, "(expect 0)")
assert len(opened) == n

print()
print("=== ② 相机列 → 复选框，默认全开 ===")
t4 = br.Task(path=r"F:\AI58_009\AI58_009.blend")
t4.cameras = ["Cam_A", "Cam_B", "Cam_C"]
t4.selected = []
w.tasks = [t4]
w._refresh_table()

# 拦掉模态框，只看它构造出的勾选状态
seen = {}
orig_exec = br.CameraDialog.exec


def fake_exec(self):
    seen["items"] = [(self.list.item(i).text(), self.list.item(i).checkState())
                     for i in range(self.list.count())]
    seen["count"] = self.lab_count.text()
    seen["selected"] = self.selected()
    return 0            # 取消，不改 task


br.CameraDialog.exec = fake_exec
w.on_row_dblclick(0, 1)
print("items:", [(n_, s == Qt.Checked) for n_, s in seen["items"]])
print("count label:", seen["count"])
print("selected():", seen["selected"])
assert all(s == Qt.Checked for _, s in seen["items"]), "默认应当全开"
assert seen["selected"] == ["Cam_A", "Cam_B", "Cam_C"]

# 关掉一个再来 → 应保留用户的选择
t4.selected = ["Cam_A", "Cam_C"]
w._refresh_table()
w.on_row_dblclick(0, 1)
print("after manual pick:", seen["selected"])
assert seen["selected"] == ["Cam_A", "Cam_C"]

# 双击某行 = 切换勾选
dlg = br.CameraDialog(t4)
it = dlg.list.item(1)
before = it.checkState()
dlg._toggle_item(it)
print("double-click toggle:", before == Qt.Checked, "->", it.checkState() == Qt.Checked)
assert it.checkState() != before
print("count after toggle:", dlg.lab_count.text())

# 没扫到相机 → 提示，不开空框
t5 = br.Task(path=r"F:\AI58_001\AI58_001.blend")
t5.cameras = []
w.tasks = [t5]
w._refresh_table()
flag2 = {"box": 0}
br.QMessageBox.information = staticmethod(lambda *a, **k: flag2.__setitem__("box", 1))
w.on_row_dblclick(0, 1)
print("NO-CAM box:", flag2["box"])
assert flag2["box"] == 1

print()
print("=== ③ 工程列 → 用 Blender 打开 ===")
calls = []
br.subprocess.Popen = lambda args, **k: calls.append(args)
bl = os.path.join(TMP, "blender.exe")
open(bl, "wb").close()
w.cfg["blender"] = bl
blend = os.path.join(TMP, "AI58_009.blend")
open(blend, "wb").close()
t6 = br.Task(path=blend)
t6.cameras = ["Cam01"]; t6.scan_state = "已扫描"
w.tasks = [t6]; w._refresh_table()
print("TOOLTIP0:", repr(w.table.item(0,0).toolTip()))
w.on_row_dblclick(0, 0)
print("POPEN:", calls[-1] if calls else None)
assert calls and calls[-1][0] == bl and calls[-1][1] == blend

# 文件不存在 → 提示，不启动
flag3 = {"box": 0}
br.QMessageBox.warning = staticmethod(lambda *a, **k: flag3.__setitem__("box", 1))
t7 = br.Task(path=os.path.join(TMP, "missing.blend"))
w.tasks = [t7]; w._refresh_table()
n0 = len(calls)
w.on_row_dblclick(0, 0)
print("MISSING box:", flag3["box"], "| popen delta:", len(calls) - n0)
assert flag3["box"] == 1 and len(calls) == n0

# Blender 路径无效 → 提示，不启动
w.cfg["blender"] = os.path.join(TMP, "nope.exe")
flag4 = {"box": 0}
br.QMessageBox.warning = staticmethod(lambda *a, **k: flag4.__setitem__("box", 1))
w.tasks = [t6]; w._refresh_table()
w.on_row_dblclick(0, 0)
print("BAD-BLENDER box:", flag4["box"])
assert flag4["box"] == 1

print()
print("ALL PASS")
