# -*- coding: utf-8 -*-
"""截图：主界面 + 相机复选框（用于真机核对）"""
import os, sys, importlib.util

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(os.path.dirname(BASE), "_test_out", "shots")
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, BASE)

spec = importlib.util.spec_from_file_location("br", os.path.join(BASE, "batch_renderer.py"))
br = importlib.util.module_from_spec(spec)
sys.modules["br"] = br
spec.loader.exec_module(br)

from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([])

w = br.MainWindow()
w.resize(1180, 780)
w.show()
app.processEvents()

# 造几条假数据，保证四列都有内容（不动用户真实队列）
t1 = br.Task(path=r"F:\AI58_009\AI58_009.blend")
t1.cameras = ["AI58_009_Camera"]; t1.selected = []
t1.scan_state = "已扫描"; t1.res = [1920, 1080, 300]; t1.engine = "CYCLES"; t1.samples = 128
t1.status = "完成"; t1.elapsed = 6.9; t1.message = "6.9s，1 个相机"
t1.out_dir = r"D:\RAID_NAS备份\x\自用ai编写插件\ID白模深度通道\_test_out\v311\AI58_009"
t1.done_cameras = ["AI58_009_Camera"]

t2 = br.Task(path=r"F:\AI58_005\AI58_005.blend")
t2.cameras = ["AI58_05_Cam001", "AI58_05_Cam002"]; t2.selected = []
t2.scan_state = "已扫描"; t2.res = [1500, 1166, 100]; t2.engine = "CYCLES"; t2.samples = 64
t2.status = "待渲染"

t3 = br.Task(path=r"F:\AI58_002\AI58_002.blend")
t3.cameras = ["Cam01", "Cam02", "Cam03", "Cam04"]; t3.selected = ["Cam01", "Cam03"]
t3.scan_state = "已扫描"; t3.res = [1920, 1080, 100]; t3.engine = "CYCLES"
t3.res_edit = [1920, 1080, 50]; t3.samples_edit = 32
t3.status = "失败"; t3.elapsed = 33.1
t3.message = "3/4 相机失败：Cam02 → 找不到输出节点"

w.tasks = [t1, t2, t3]
w._refresh_table()
app.processEvents()

p1 = os.path.join(OUT, "1_主界面_0.2.1.png")
w.grab().save(p1)
print("SHOT:", p1)

dlg = br.CameraDialog(t2, w)
dlg.resize(360, 420)
dlg.show()
app.processEvents()
p2 = os.path.join(OUT, "2_相机复选框_默认全开.png")
dlg.grab().save(p2)
print("SHOT:", p2)
