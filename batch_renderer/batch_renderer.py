# -*- coding: utf-8 -*-
"""ID 通道批量渲染器（独立 GUI，不进 Blender）

- 队列式：拖 .blend / 文件夹进来，一行一个工程
- 每个工程一个独立 blender -b 进程（崩溃不影响其余）
- 同一工程内只 build 一次，逐相机切目录渲染
- 相机勾选、通道勾选、分辨率/采样覆盖、重试、续跑、日志、定时开始、跑完关机

运行：python batch_renderer.py
"""
from __future__ import annotations

import os
import re
import sys
import json
import time
import glob
import shutil
import subprocess
import traceback
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from typing import List, Optional

from PySide6.QtCore import Qt, QThread, Signal, QTimer, QSize
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPalette
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QLineEdit, QCheckBox, QSpinBox, QComboBox, QGroupBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QPlainTextEdit, QProgressBar,
    QFileDialog, QMessageBox, QDialog, QDialogButtonBox, QListWidget,
    QListWidgetItem, QSplitter, QAbstractItemView, QStyle, QTimeEdit, QFrame,
    QSizePolicy, QToolButton, QScrollArea,
)
from PySide6.QtCore import QTime

APP_DIR = os.path.dirname(os.path.abspath(__file__))
JOB_SCRIPT = os.path.join(APP_DIR, "idpass_job.py")
SCAN_SCRIPT = os.path.join(APP_DIR, "scan_blend.py")
CONFIG_PATH = os.path.join(APP_DIR, "batch_config.json")
QUEUE_PATH = os.path.join(APP_DIR, "batch_queue.json")
WORK_DIR = os.path.join(APP_DIR, "work")
LOG_DIR = os.path.join(APP_DIR, "logs")

CHANNELS = [
    ("obj", "色彩ID"),
    ("mat", "材质ID"),
    ("depth", "深度"),
    ("white", "白模"),
    ("denoise", "降噪"),
    ("lineart", "线稿"),
]
FORMATS = [
    ("PNG_HD", "PNG | 16bit 无损"),
    ("EXR_DWAA", "单层 EXR | 32bit 无压缩"),
    ("EXR_MULTILAYER_ZIP", "多层 EXR | 32bit 分层"),
]
MARK_RE = re.compile(r"^\[IDPJOB\]\s+(\w+)\s+(.*)$")

DEFAULT_CONFIG = {
    "blender": "",
    "channels": {"obj": True, "mat": True, "depth": True, "white": True,
                 "denoise": False, "lineart": False},
    "format": "PNG_HD",
    "output_root": "",
    "retries": 2,
    "skip_done": True,
    "shutdown_after": False,
    "schedule_enabled": False, "schedule_time": "23:30",
    "last_dir": "",
}

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


# ─────────────────────────── 数据 ───────────────────────────
@dataclass
class Task:
    path: str
    cameras: List[str] = field(default_factory=list)
    selected: List[str] = field(default_factory=list)
    scene_count: int = 1
    scene_name: str = ""
    res: List[int] = field(default_factory=list)      # 工程自身 [x, y, pct]
    res_edit: List[int] = field(default_factory=list)  # 本次覆盖 [x, y, pct]，空=不覆盖
    engine: str = ""      # 光栅引擎名
    samples: int = 0      # 工程自身采样
    samples_edit: int = 0  # 本次覆盖采样，0=不覆盖
    scan_state: str = "未扫描"      # 未扫描 / 扫描中 / 已扫描 / 扫描失败
    scan_error: str = ""
    status: str = "待渲染"          # 待渲染 / 渲染中 / 完成 / 失败 / 中断 / 跳过
    elapsed: float = 0.0
    message: str = ""
    done_cameras: List[str] = field(default_factory=list)
    log_path: str = ""
    out_dir: str = ""        # 实际输出目录（render 时记下，双击「说明/结果」进这里）

    @property
    def stem(self) -> str:
        return os.path.splitext(os.path.basename(self.path))[0]

    def active_cameras(self) -> List[str]:
        if self.selected:
            return list(self.selected)
        return list(self.cameras)

    def to_json(self) -> dict:
        d = asdict(self)
        return d

    @staticmethod
    def from_json(d: dict) -> "Task":
        t = Task(path=d.get("path", ""))
        for k, v in d.items():
            if hasattr(t, k):
                setattr(t, k, v)
        return t


def find_blender() -> str:
    cands = []
    for pat in (r"C:\Program Files\Blender Foundation\Blender*\blender.exe",
                r"C:\Program Files\Steam\steamapps\common\Blender\blender.exe",
                r"D:\Program Files\Blender Foundation\Blender*\blender.exe"):
        cands.extend(glob.glob(pat))
    if not cands:
        return "blender"
    def ver(p):
        m = re.search(r"Blender[ _]?(\d+)\.(\d+)", p)
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    return sorted(cands, key=ver)[-1]


def load_json(path: str, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path: str, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


# ─────────────────────────── 扫描线程 ───────────────────────────
class ScanWorker(QThread):
    sig_one = Signal(str, dict)

    def __init__(self, paths: List[str], blender: str, parent=None):
        super().__init__(parent)
        self.paths = paths
        self.blender = blender
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        os.makedirs(WORK_DIR, exist_ok=True)
        for p in self.paths:
            if self._stop:
                break
            out = os.path.join(WORK_DIR, "_scan_%d.json" % (abs(hash(p)) % 100000))
            data = {"ok": False, "error": "未开始", "scenes": []}
            try:
                if os.path.exists(out):
                    os.remove(out)
                cmd = [self.blender, "-b", p, "--python", SCAN_SCRIPT, "--", "--out", out]
                proc = subprocess.run(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    timeout=180, creationflags=CREATE_NO_WINDOW,
                )
                if os.path.exists(out):
                    data = load_json(out, data)
                    os.remove(out)
                else:
                    tail = (proc.stdout or b"")[-400:].decode("utf-8", "replace")
                    data = {"ok": False, "error": "扫描无输出: " + tail, "scenes": []}
            except Exception as e:
                data = {"ok": False, "error": "%s: %s" % (type(e).__name__, e), "scenes": []}
            self.sig_one.emit(p, data)


# ─────────────────────────── 渲染线程 ───────────────────────────
class BatchRunner(QThread):
    sig_log = Signal(str, str)            # 文本, 级别
    sig_task = Signal(int, str, str)      # 行号, 状态, 说明
    sig_task_cams = Signal(int, list, list)  # 行号, done_cameras, active
    sig_progress = Signal(int, int)       # 已完成, 总数
    sig_finished = Signal(bool, bool)     # 全部成功, 是否被用户停止

    def __init__(self, tasks: List[Task], cfg: dict, indices: List[int],
                 trial: bool = False, parent=None):
        super().__init__(parent)
        self.tasks = tasks
        self.cfg = dict(cfg)
        self.indices = indices
        self.trial = trial
        self._stop = False
        self._pause = False
        self._proc: Optional[subprocess.Popen] = None

    # 外部控制
    def request_stop(self):
        self._stop = True
        p = self._proc
        if p and p.poll() is None:
            try:
                p.kill()
            except Exception:
                pass

    def request_pause(self, flag: bool):
        self._pause = flag

    # 内部工具
    def log(self, msg, level="INFO"):
        self.sig_log.emit(msg, level)

    def _job_config(self, task: Task, cameras: List[str], out_root: str) -> str:
        os.makedirs(WORK_DIR, exist_ok=True)
        stamp = datetime.now().strftime("%H%M%S")
        cfg_path = os.path.join(WORK_DIR, "job_%s_%s.json" % (task.stem[:20], stamp))
        data = {
            "output_root": out_root,
            "cameras": cameras,
            "channels": self.cfg["channels"],
            "format": self.cfg["format"],
            "resolution": ([int(v) for v in task.res_edit]
                           if (task.res_edit and len(task.res_edit) >= 3) else None),
            "samples": (int(task.samples_edit) if task.samples_edit else None),
            "result": cfg_path.replace("job_", "res_"),
        }
        if self.trial:
            # 试跑：采样压到 16、分辨率百分比压到 25%，几十秒就能看出画面
            data["samples"] = min(int(self.cfg.get("samples") or 16), 16)
            data["resolution_scale"] = 25
        save_json(cfg_path, data)
        return cfg_path

    def _run_one(self, idx: int, task: Task, cameras: List[str]) -> tuple:
        """跑一个工程的全部（或剩余）相机，返回 (ok, msg, result)"""
        root = self.cfg["output_root"]
        if self.trial:
            root = os.path.join(root, "_试跑")
        task.out_dir = os.path.join(root, task.stem)
        cfg_path = self._job_config(task, cameras, root)
        res_path = cfg_path.replace("job_", "res_")
        if os.path.exists(res_path):
            os.remove(res_path)

        cmd = [self.cfg["blender"], "-b", task.path,
               "--python", JOB_SCRIPT, "--", "--config", cfg_path]
        self.log("$ " + " ".join('"%s"' % c if " " in c else c for c in cmd), "CMD")

        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"

        os.makedirs(LOG_DIR, exist_ok=True)
        log_path = os.path.join(
            LOG_DIR, "%s_%s.log" % (task.stem, datetime.now().strftime("%Y%m%d_%H%M%S")))
        task.log_path = log_path
        logf = open(log_path, "w", encoding="utf-8", errors="replace")

        cam_total = len(cameras)
        started = time.time()
        try:
            self._proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                bufsize=1, text=True, encoding="utf-8", errors="replace",
                env=env, creationflags=CREATE_NO_WINDOW,
            )
            assert self._proc.stdout is not None
            for line in self._proc.stdout:
                line = line.rstrip("\r\n")
                logf.write(line + "\n")
                logf.flush()
                if not line:
                    continue
                m = MARK_RE.match(line)
                if m:
                    tag, rest = m.group(1), m.group(2)
                    # 兼容旧格式：[IDPJOB] INFO CAM_DONE xxx
                    if tag in ("INFO", "OK") and rest.split(" ", 1)[0] in (
                            "CAM_START", "CAM_DONE", "CAM_FAIL", "DONE", "FAIL"):
                        tag, rest = rest.split(" ", 1) if " " in rest else (rest, "")
                    if tag in ("CAM_START",):
                        self.log("相机开始：" + rest, "JOB")
                    elif tag in ("CAM_DONE", "CAM_FAIL"):
                        cam = rest.split(" ", 1)[0]
                        if tag == "CAM_DONE" and cam not in task.done_cameras:
                            task.done_cameras.append(cam)
                        self.sig_task_cams.emit(idx, list(task.done_cameras), list(cameras))
                        self.log(("✔ " if tag == "CAM_DONE" else "✘ ") + rest,
                                 "OK" if tag == "CAM_DONE" else "ERROR")
                    elif tag in ("ERROR", "WARN", "FAIL"):
                        self.log(rest, tag if tag != "FAIL" else "ERROR")
                    elif tag == "DONE":
                        self.log("job 完成 " + rest, "OK")
                    else:
                        self.log(rest, "INFO")
                else:
                    self.log(line, "RAW")
                if self._stop:
                    break
            code = self._proc.wait()
        finally:
            logf.close()
            self._proc = None

        task.elapsed = round(time.time() - started, 1)

        if self._stop:
            return False, "用户中断", None

        result = load_json(res_path, None)
        if not isinstance(result, dict):
            return False, "没有 result json（进程退出码 %s）" % code, None

        failed = [c for c in result.get("cameras", []) if not c.get("ok")]
        if result.get("ok"):
            return True, "%.1fs，%d 个相机" % (task.elapsed, len(result.get("cameras", []))), result
        if failed:
            first = failed[0]
            return False, "%d/%d 相机失败：%s → %s" % (
                len(failed), cam_total, first.get("name"), first.get("error")), result
        return False, result.get("error") or "未知失败", result

    def run(self):
        os.makedirs(WORK_DIR, exist_ok=True)
        total = len(self.indices)
        finished = 0
        all_ok = True

        for pos, idx in enumerate(self.indices):
            if self._stop:
                break
            while self._pause and not self._stop:
                time.sleep(0.2)
            if self._stop:
                break

            task = self.tasks[idx]
            cameras = task.active_cameras()
            if not cameras:
                task.status = "失败"
                task.message = "没有可用相机（扫描失败或工程无相机）"
                self.sig_task.emit(idx, "失败", task.message)
                all_ok = False
                finished += 1
                self.sig_progress.emit(finished, total)
                continue

            self.sig_task.emit(idx, "渲染中", "build + %d 个相机" % len(cameras))
            self.log("─" * 60, "SEP")
            self.log("[%d/%d] %s（%d 个相机）" % (pos + 1, total, task.path, len(cameras)), "JOB")

            attempts = 0
            ok = False
            msg = "用户中断"
            result = None
            remain = [c for c in cameras if c not in task.done_cameras] or cameras
            if task.done_cameras and len(task.done_cameras) < len(cameras):
                self.log("续跑：已完成 %d 个相机，剩余 %s" % (
                    len(task.done_cameras), ", ".join(remain)), "INFO")

            while attempts <= int(self.cfg.get("retries") or 0):
                if self._stop:
                    break
                if attempts:
                    self.log("第 %d 次重试：%s" % (attempts, task.stem), "WARN")
                ok, msg, result = self._run_one(idx, task, remain)
                if ok or self._stop:
                    break
                attempts += 1
                done = list(task.done_cameras)
                remain = [c for c in cameras if c not in done]

            if self._stop:
                task.status = "中断"
                task.message = msg or "用户中断"
                self.sig_task.emit(idx, "中断", task.message)
                all_ok = False
                break

            task.status = "完成" if ok else "失败"
            task.message = msg
            if self.trial:
                task.status = "待渲染"
                task.elapsed = 0
            self.sig_task.emit(idx, task.status, msg)
            self.log("%s %s：%s" % ("✔" if ok else "✘", task.stem, msg),
                     "OK" if ok else "ERROR")
            all_ok = all_ok and ok
            finished += 1
            self.sig_progress.emit(finished, total)

        self.sig_finished.emit(all_ok, self._stop)


# ─────────────────────────── 相机选择对话框 ───────────────────────────
class CameraDialog(QDialog):
    def __init__(self, task: Task, parent=None):
        super().__init__(parent)
        self.setWindowTitle("选择相机 — %s" % task.stem)
        self.resize(360, 420)
        lay = QVBoxLayout(self)

        if task.scan_error:
            warn = QLabel("扫描异常：%s\n（下面为空时表示没扫到相机，渲染会用工程当前相机）"
                          % task.scan_error)
            warn.setWordWrap(True)
            warn.setStyleSheet("color:#b45309;")
            lay.addWidget(warn)

        if task.scene_count > 1:
            lay.addWidget(QLabel("该工程有 %d 个 scene，只处理活动 scene「%s」"
                                 % (task.scene_count, task.scene_name)))

        self.list = QListWidget()
        current = task.active_cameras()
        for cam in task.cameras:
            it = QListWidgetItem(cam)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if cam in current else Qt.Unchecked)
            self.list.addItem(it)
        self.list.itemDoubleClicked.connect(self._toggle_item)
        self.list.itemChanged.connect(lambda *_: self._update_count())
        lay.addWidget(self.list)

        self.lab_count = QLabel()
        lay.addWidget(self.lab_count)
        self._update_count()

        row = QHBoxLayout()
        for text, fn in (("全选", lambda: self._set_all(True)),
                         ("全不选", lambda: self._set_all(False)),
                         ("反选", self._invert)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        bb.button(QDialogButtonBox.Ok).setText("确定")
        bb.button(QDialogButtonBox.Cancel).setText("取消")
        lay.addWidget(bb)

    def _toggle_item(self, it: QListWidgetItem):
        """双击某一行 = 勾上/取消（点小方框也行，两条路都通）"""
        it.setCheckState(Qt.Unchecked if it.checkState() == Qt.Checked else Qt.Checked)

    def _update_count(self):
        if not hasattr(self, "lab_count"):
            return
        n = sum(1 for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.Checked)
        self.lab_count.setText("已勾选 %d / %d 个相机" % (n, self.list.count()))

    def _set_all(self, on: bool):
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def _invert(self):
        for i in range(self.list.count()):
            it = self.list.item(i)
            it.setCheckState(Qt.Unchecked if it.checkState() == Qt.Checked else Qt.Checked)

    def selected(self) -> List[str]:
        out = []
        for i in range(self.list.count()):
            it = self.list.item(i)
            if it.checkState() == Qt.Checked:
                out.append(it.text())
        return out


# ─────────────────────── 输出尺寸 / 采样（按工程单独改） ───────────────────────
class ResDialog(QDialog):
    """单个工程的分辨率与采样。只作用于本次渲染，绝不回写 .blend。"""

    def __init__(self, task: Task, parent=None):
        super().__init__(parent)
        self.setWindowTitle("输出尺寸与采样 — %s" % task.stem)
        self.task = task
        self.resize(400, 0)
        lay = QVBoxLayout(self)

        base = [int(v) for v in task.res] if (task.res and len(task.res) >= 3) else [1920, 1080, 100]
        cur = [int(v) for v in task.res_edit] if (task.res_edit and len(task.res_edit) >= 3) else list(base)
        self._base = base

        if task.res and len(task.res) >= 3:
            lab0 = QLabel("工程文件里是 %d × %d @ %d%%（引擎 %s）"
                          % (base[0], base[1], base[2], task.engine or "?"))
            lab0.setWordWrap(True)
            lab0.setStyleSheet("color:#6b7280; font-size:11px;")
            lay.addWidget(lab0)
        else:
            lab0 = QLabel("这个工程还没扫到分辨率，下面的值会直接生效。")
            lab0.setWordWrap(True)
            lab0.setStyleSheet("color:#b45309; font-size:11px;")
            lay.addWidget(lab0)

        g = QGridLayout()
        g.setHorizontalSpacing(8)
        g.addWidget(QLabel("宽"), 0, 0)
        self.sp_w = QSpinBox()
        self.sp_w.setRange(16, 20000)
        self.sp_w.setValue(cur[0])
        g.addWidget(self.sp_w, 0, 1)
        g.addWidget(QLabel("高"), 0, 2)
        self.sp_h = QSpinBox()
        self.sp_h.setRange(16, 20000)
        self.sp_h.setValue(cur[1])
        g.addWidget(self.sp_h, 0, 3)

        g.addWidget(QLabel("百分比"), 1, 0)
        self.sp_pct = QSpinBox()
        self.sp_pct.setRange(1, 1000)
        self.sp_pct.setSuffix(" %")
        self.sp_pct.setValue(cur[2])
        g.addWidget(self.sp_pct, 1, 1)
        b100 = QPushButton("归 100%")
        b100.clicked.connect(lambda: self.sp_pct.setValue(100))
        g.addWidget(b100, 1, 2, 1, 2)

        g.addWidget(QLabel("采样"), 2, 0)
        self.sp_smp = QSpinBox()
        self.sp_smp.setRange(0, 100000)
        self.sp_smp.setSpecialValueText("跟随工程")
        self.sp_smp.setValue(int(task.samples_edit or 0))
        g.addWidget(self.sp_smp, 2, 1)
        self.lab_smp = QLabel("工程里是 %s" % (task.samples or "?"))
        self.lab_smp.setStyleSheet("color:#6b7280; font-size:11px;")
        g.addWidget(self.lab_smp, 2, 2, 1, 2)
        lay.addLayout(g)

        self.lab_eff = QLabel("")
        self.lab_eff.setWordWrap(True)
        lay.addWidget(self.lab_eff)

        row = QHBoxLayout()
        b_reset = QPushButton("恢复工程原值")
        b_reset.clicked.connect(self._reset)
        row.addWidget(b_reset)
        row.addStretch(1)
        lay.addLayout(row)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        bb.button(QDialogButtonBox.Ok).setText("确定")
        bb.button(QDialogButtonBox.Cancel).setText("取消")
        lay.addWidget(bb)

        for w in (self.sp_w, self.sp_h, self.sp_pct, self.sp_smp):
            w.valueChanged.connect(self._update)
        self._update()

    def _reset(self, *a):
        self.sp_w.setValue(self._base[0])
        self.sp_h.setValue(self._base[1])
        self.sp_pct.setValue(self._base[2])
        self.sp_smp.setValue(0)

    def _update(self, *a):
        w, h, pc = self.sp_w.value(), self.sp_h.value(), self.sp_pct.value()
        ew, eh = int(w * pc / 100), int(h * pc / 100)
        s = self.sp_smp.value()
        smp = ("采样 %d" % s) if s else ("采样跟随工程 %s" % (self.task.samples or "?"))
        big = ew * eh >= 3840 * 2160
        warn = "　⚠ 超 4K" if big else ""
        self.lab_eff.setText("实际输出 <b>%d × %d</b>（%s）%s" % (ew, eh, smp, warn))
        self.lab_eff.setStyleSheet(
            "color:#b45309; font-size:12px;" if big else "color:#111827; font-size:12px;")
        self.lab_smp.setText("工程里是 %s" % (self.task.samples or "?"))

    def values(self):
        """返回 ([x, y, pct], samples)；samples=0 表示跟随工程。"""
        return ([self.sp_w.value(), self.sp_h.value(), self.sp_pct.value()],
                self.sp_smp.value())


# ─────────────────────────── 关机倒计时 ───────────────────────────
class ShutdownDialog(QDialog):
    def __init__(self, seconds: int = 60, parent=None):
        super().__init__(parent)
        self.setWindowTitle("渲染完成 — 即将关机")
        self.setModal(True)
        self.left = seconds
        lay = QVBoxLayout(self)
        self.lab = QLabel()
        self.lab.setStyleSheet("font-size:15px;")
        lay.addWidget(self.lab)
        tip = QLabel("日志与结果已全部写盘。点「取消关机」可继续留在电脑前。")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        row = QHBoxLayout()
        b_cancel = QPushButton("取消关机")
        b_now = QPushButton("立即关机")
        b_cancel.clicked.connect(self._cancel)
        b_now.clicked.connect(self._now)
        row.addStretch(1)
        row.addWidget(b_cancel)
        row.addWidget(b_now)
        lay.addLayout(row)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1000)
        self._update()
        self.cancelled = False

    def _update(self):
        self.lab.setText("系统将在 %d 秒后关机" % self.left)

    def _tick(self):
        self.left -= 1
        if self.left <= 0:
            self.timer.stop()
            self.accept()
            return
        self._update()

    def _cancel(self):
        self.cancelled = True
        self.timer.stop()
        subprocess.run(["shutdown", "/a"], creationflags=CREATE_NO_WINDOW,
                       capture_output=True)
        self.reject()

    def _now(self):
        self.timer.stop()
        subprocess.run(["shutdown", "/s", "/t", "0"], creationflags=CREATE_NO_WINDOW)
        self.accept()


# ─────────────────────────── 主窗口 ───────────────────────────
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ID 通道批量渲染器")
        self.resize(1180, 760)
        self.setAcceptDrops(True)

        self.cfg = dict(DEFAULT_CONFIG)
        self.cfg.update(load_json(CONFIG_PATH, {}))
        if not self.cfg.get("blender"):
            self.cfg["blender"] = find_blender()
        self.tasks: List[Task] = [Task.from_json(d) for d in load_json(QUEUE_PATH, [])]
        for t in self.tasks:
            if t.status == "渲染中":
                t.status = "待渲染"

        self.runner: Optional[BatchRunner] = None
        self.scanner: Optional[ScanWorker] = None
        self._scan_queue: List[str] = []
        self._running = False
        self._stop_requested = False
        self._loading = False
        self._sched_fired = False
        self.sched_timer = QTimer(self)
        self.sched_timer.timeout.connect(self._check_schedule)
        self.sched_timer.start(5000)

        self._build_ui()
        self._load_cfg_to_ui()
        self._refresh_table()
        self._update_preview()
        self.log("就绪。Blender: %s" % self.cfg["blender"], "INFO")
        for _ms in (0, 200, 600, 1000):
            QTimer.singleShot(_ms, self._reset_right_scroll)
        if self.tasks:
            self.log("已恢复队列 %d 个工程" % len(self.tasks), "INFO")
        stale = [t.path for t in self.tasks if t.scan_state in ("未扫描", "扫描中")
                 or not t.res or (not t.cameras and not t.scan_error)]
        if stale:
            self.log("补扫 %d 个工程的相机清单…" % len(stale), "INFO")
            for t in self.tasks:
                if t.path in stale:
                    t.scan_state = "扫描中"
            self._refresh_table()
            self._scan_queue.extend(stale)
            QTimer.singleShot(300, self._kick_scan)

    # ---------- UI ----------
    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(8)

        # 顶部工具条
        bar = QHBoxLayout()
        self.bt_add = QPushButton("添加文件…")
        self.bt_adddir = QPushButton("添加文件夹…")
        self.bt_del = QPushButton("移除")
        self.bt_up = QPushButton("↑")
        self.bt_down = QPushButton("↓")
        self.bt_scan = QPushButton("重新扫描相机")
        for b in (self.bt_add, self.bt_adddir, self.bt_del):
            bar.addWidget(b)
        bar.addSpacing(8)
        for b in (self.bt_up, self.bt_down):
            b.setFixedWidth(34)
            bar.addWidget(b)
        bar.addSpacing(8)
        bar.addWidget(self.bt_scan)
        bar.addStretch(1)
        self.lab_queue = QLabel("队列 0 个")
        bar.addWidget(self.lab_queue)
        root.addLayout(bar)

        self.bt_add.clicked.connect(self.add_files_dialog)
        self.bt_adddir.clicked.connect(self.add_folder_dialog)
        self.bt_del.clicked.connect(self.remove_selected)
        self.bt_up.clicked.connect(lambda: self.move_selected(-1))
        self.bt_down.clicked.connect(lambda: self.move_selected(1))
        self.bt_scan.clicked.connect(self.rescan_selected)

        split = QSplitter(Qt.Horizontal)
        root.addWidget(split, 2)

        # 左：队列表
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["工程", "相机", "状态", "尺寸", "说明 / 结果"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Interactive)
        hh.setSectionResizeMode(1, QHeaderView.Fixed)
        hh.setSectionResizeMode(2, QHeaderView.Fixed)
        hh.setSectionResizeMode(3, QHeaderView.Fixed)
        hh.setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 200)
        self.table.setColumnWidth(1, 54)
        self.table.setColumnWidth(2, 58)
        self.table.setColumnWidth(3, 84)
        hh.setMinimumSectionSize(54)
        self.table.setMinimumWidth(400)
        self.table.cellDoubleClicked.connect(self.on_row_dblclick)
        lv.addWidget(self.table)

        self.lab_res_note = QLabel("")
        self.lab_res_note.setWordWrap(True)
        self.lab_res_note.setStyleSheet("color:#b45309; font-size:11px;")
        lv.addWidget(self.lab_res_note)

        hint = QLabel("双击「工程」→ 用 Blender 打开　·　双击「相机」→ 勾选相机"
                      "　·　双击「尺寸」→ 改分辨率与采样\n"
                      "双击「说明 / 结果」→ 进存盘目录"
                      "　·　也可直接把 .blend 或文件夹拖进窗口")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#6b7280;")
        lv.addWidget(hint)
        split.addWidget(left)

        # 右：设置
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(6, 0, 0, 0)
        rv.setSpacing(8)

        gb_ch = QGroupBox("通道")
        g1 = QGridLayout(gb_ch)
        self.chk = {}
        for i, (key, label) in enumerate(CHANNELS):
            c = QCheckBox(label)
            self.chk[key] = c
            c.stateChanged.connect(self.on_channels_changed)
            g1.addWidget(c, i // 2, i % 2)
        self.lab_pass = QLabel("")
        self.lab_pass.setStyleSheet("color:#2563eb;")
        g1.addWidget(self.lab_pass, 3, 0, 1, 2)
        rv.addWidget(gb_ch)

        gb_out = QGroupBox("输出")
        g2 = QGridLayout(gb_out)
        g2.addWidget(QLabel("格式"), 0, 0)
        self.cmb_fmt = QComboBox()
        for k, v in FORMATS:
            self.cmb_fmt.addItem(v, k)
        g2.addWidget(self.cmb_fmt, 0, 1)
        g2.addWidget(QLabel("输出根目录"), 1, 0)
        self.ed_root = QLineEdit()
        self.bt_root = QPushButton("…")
        self.bt_root.setFixedWidth(30)
        g2.addWidget(self.ed_root, 1, 1)
        g2.addWidget(self.bt_root, 1, 2)
        g2.addWidget(QLabel("预览"), 2, 0)
        self.lab_preview = QLabel("—")
        self.lab_preview.setWordWrap(True)
        self.lab_preview.setStyleSheet("color:#6b7280; font-size:11px;")
        g2.addWidget(self.lab_preview, 2, 1, 1, 2)
        rv.addWidget(gb_out)
        self.bt_root.clicked.connect(self.pick_output_root)
        self.ed_root.editingFinished.connect(self.on_root_changed)

        gb_run = QGroupBox("执行")
        g4 = QGridLayout(gb_run)
        g4.addWidget(QLabel("失败重试"), 0, 0)
        self.sp_retry = QSpinBox(); self.sp_retry.setRange(0, 9)
        g4.addWidget(self.sp_retry, 0, 1)
        self.ck_skip = QCheckBox("跳过已完成")
        g4.addWidget(self.ck_skip, 1, 0, 1, 2)
        self.ck_off = QCheckBox("全部跑完关机（含失败）")
        g4.addWidget(self.ck_off, 2, 0, 1, 2)
        self.ck_sched = QCheckBox("定时开始")
        self.te_sched = QTimeEdit(QTime(23, 30))
        self.te_sched.setDisplayFormat("HH:mm")
        g4.addWidget(self.ck_sched, 3, 0)
        g4.addWidget(self.te_sched, 3, 1)
        self.lab_sched = QLabel("")
        self.lab_sched.setStyleSheet("color:#2563eb; font-size:11px;")
        g4.addWidget(self.lab_sched, 4, 0, 1, 2)
        rv.addWidget(gb_run)

        gb_bl = QGroupBox("Blender")
        g5 = QHBoxLayout(gb_bl)
        self.ed_blender = QLineEdit()
        self.ed_blender.setMinimumWidth(250)
        b_pick = QPushButton("…")
        b_pick.setFixedWidth(30)
        g5.addWidget(self.ed_blender)
        g5.addWidget(b_pick)
        rv.addWidget(gb_bl)
        b_pick.clicked.connect(self.pick_blender)

        rv.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(right)
        scroll.setMinimumWidth(360)
        scroll.setMaximumWidth(400)
        split.addWidget(scroll)
        split.setSizes([700, 470])
        self.split = split
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 0)

        # 日志
        self.txt = QPlainTextEdit()
        self.txt.setReadOnly(True)
        self.txt.setMaximumBlockCount(6000)
        f = QFont("Consolas")
        f.setPointSize(9)
        self.txt.setFont(f)
        self.txt.setMinimumHeight(120)
        root.addWidget(self.txt, 1)

        # 底部控制
        bottom = QHBoxLayout()
        self.bt_start = QPushButton("开始批量")
        self.bt_start.setMinimumHeight(34)
        self.bt_trial = QPushButton("试跑第一个")
        self.bt_pause = QPushButton("暂停")
        self.bt_stop = QPushButton("停止")
        self.bt_failed = QPushButton("只重跑失败")
        self.bt_clear = QPushButton("清空队列")
        self.prog = QProgressBar()
        self.prog.setTextVisible(True)
        self.prog.setFormat("%v / %m")
        bottom.addWidget(self.bt_start, 2)
        bottom.addWidget(self.bt_trial)
        bottom.addWidget(self.bt_pause)
        bottom.addWidget(self.bt_stop)
        bottom.addWidget(self.bt_failed)
        bottom.addWidget(self.bt_clear)
        bottom.addWidget(self.prog, 3)
        root.addLayout(bottom)

        self.bt_start.clicked.connect(self.start_batch)
        self.bt_trial.clicked.connect(lambda: self.start_batch(trial=True))
        self.bt_pause.clicked.connect(self.toggle_pause)
        self.bt_stop.clicked.connect(self.stop_batch)
        self.bt_failed.clicked.connect(self.retry_failed)
        self.bt_clear.clicked.connect(self.clear_queue)

        for w in (self.ed_root,):
            w.textChanged.connect(lambda *_: self._update_preview())
        self.cmb_fmt.currentIndexChanged.connect(self.on_channels_changed)
        self.ck_sched.stateChanged.connect(self._save_cfg)
        self.te_sched.timeChanged.connect(self._save_cfg)

    def _reset_right_scroll(self):
        """右侧设置区回到顶部：避免启动时焦点落在输入框上把面板滚到中间。"""
        try:
            self.table.setFocus()
            self.split.widget(1).verticalScrollBar().setValue(0)
        except Exception:
            pass

    # ---------- 配置 ----------
    def _load_cfg_to_ui(self):
        c = self.cfg
        self._loading = True
        for key, box in self.chk.items():
            box.setChecked(bool(c["channels"].get(key, False)))
        idx = self.cmb_fmt.findData(c.get("format", "PNG_HD"))
        self.cmb_fmt.setCurrentIndex(max(0, idx))
        self.ed_root.setText(c.get("output_root", ""))
        self.sp_retry.setValue(int(c.get("retries", 2)))
        self.ck_skip.setChecked(bool(c.get("skip_done", True)))
        self.ck_off.setChecked(bool(c.get("shutdown_after")))
        self.ck_sched.setChecked(bool(c.get("schedule_enabled")))
        t = c.get("schedule_time", "23:30")
        try:
            h, m = [int(x) for x in t.split(":")[:2]]
            self.te_sched.setTime(QTime(h, m))
        except Exception:
            pass
        self.ed_blender.setText(c.get("blender", ""))
        self._loading = False
        self.on_channels_changed()
        sb = self.split.widget(1).verticalScrollBar()
        sb.setValue(0)

    def _save_cfg(self, *args):
        if getattr(self, "_loading", False):
            return
        self.cfg["channels"] = {k: b.isChecked() for k, b in self.chk.items()}
        self.cfg["format"] = self.cmb_fmt.currentData() or "PNG_HD"
        self.cfg["output_root"] = self.ed_root.text().strip()
        self.cfg["retries"] = self.sp_retry.value()
        self.cfg["skip_done"] = self.ck_skip.isChecked()
        self.cfg["shutdown_after"] = self.ck_off.isChecked()
        self.cfg["schedule_enabled"] = self.ck_sched.isChecked()
        self.cfg["schedule_time"] = self.te_sched.time().toString("HH:mm")
        self.cfg["blender"] = self.ed_blender.text().strip() or find_blender()
        try:
            save_json(CONFIG_PATH, self.cfg)
        except Exception:
            pass
        self._update_preview()

    def _save_queue(self):
        try:
            save_json(QUEUE_PATH, [t.to_json() for t in self.tasks])
        except Exception as e:
            self.log("保存队列失败: %s" % e, "ERROR")

    def on_channels_changed(self, *args):
        passes = []
        ch = {k: b.isChecked() for k, b in self.chk.items()}
        white = ch.get("white")
        others = any(ch.get(k) for k in ("obj", "mat", "depth", "denoise", "lineart"))
        n_others = sum(1 for k in ("obj", "mat", "depth", "denoise", "lineart") if ch.get(k))
        if not white and not others:
            self.lab_pass.setText("未勾选任何通道")
        elif white and others:
            self.lab_pass.setText("每相机 2 趟渲染（常规 %d 通道 + 白模）" % n_others)
        else:
            self.lab_pass.setText("每相机 1 趟渲染")
        self._save_cfg()
        try:
            self._refresh_table()
        except Exception:
            pass

    def _update_preview(self):
        root = self.ed_root.text().strip()
        task = self.tasks[0] if self.tasks else None
        stem = task.stem if task else "工程名"
        cam = (task.active_cameras() or ["相机名"])[0] if task else "相机名"
        ch = {k: b.isChecked() for k, b in self.chk.items()}
        label = next((lab for k, lab in CHANNELS if k in ch and ch[k]), "通道")
        fmt = self.cmb_fmt.currentData() or "PNG_HD"
        ext = ".exr" if fmt.startswith("EXR") else ".png"
        root_show = root or "(未设置，将用第一个工程旁边的 _IDP_输出)"
        self.lab_preview.setText("%s\\%s\\%s\\%s_%s%s" % (root_show, stem, cam, stem, label, ext))

    # ---------- 队列操作 ----------
    def add_paths(self, paths: List[str]):
        added = []
        for p in paths:
            p = os.path.abspath(p)
            if os.path.isdir(p):
                for root_dir, _, files in os.walk(p):
                    for fn in sorted(files):
                        if fn.lower().endswith(".blend"):
                            added.append(os.path.join(root_dir, fn))
            elif p.lower().endswith(".blend") and os.path.isfile(p):
                added.append(p)
        exist = {os.path.normcase(t.path) for t in self.tasks}
        new_tasks = []
        for p in added:
            if os.path.normcase(p) in exist:
                continue
            t = Task(path=p, scan_state="扫描中")
            self.tasks.append(t)
            new_tasks.append(p)
        if new_tasks:
            self.log("已加入 %d 个工程" % len(new_tasks), "OK")
            self._scan_queue.extend(new_tasks)
            self._kick_scan()
        elif not added:
            self.log("没有找到 .blend 文件", "WARN")
        self._refresh_table()
        self._save_queue()
        self._ensure_root()

    def _ensure_root(self):
        if self.ed_root.text().strip():
            return
        if not self.tasks:
            return
        d = os.path.dirname(self.tasks[0].path)
        self.ed_root.setText(os.path.join(d, "_IDP_批量输出"))
        self._save_cfg()

    def add_files_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择 .blend 文件", self.cfg.get("last_dir") or "", "Blender 工程 (*.blend)")
        if files:
            self.cfg["last_dir"] = os.path.dirname(files[0])
            self._save_cfg()
            self.add_paths(files)

    def add_folder_dialog(self):
        d = QFileDialog.getExistingDirectory(self, "选择文件夹（含 .blend）",
                                             self.cfg.get("last_dir") or "")
        if d:
            self.cfg["last_dir"] = d
            self._save_cfg()
            self.add_paths([d])

    def remove_selected(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            if 0 <= r < len(self.tasks):
                self.log("移除 %s" % self.tasks[r].stem, "INFO")
                del self.tasks[r]
        self._refresh_table()
        self._save_queue()

    def move_selected(self, delta: int):
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        if not rows:
            return
        if delta < 0 and rows[0] == 0:
            return
        if delta > 0 and rows[-1] == len(self.tasks) - 1:
            return
        order = rows if delta < 0 else list(reversed(rows))
        for r in order:
            t = self.tasks.pop(r)
            self.tasks.insert(r + delta, t)
        self._refresh_table()
        self._save_queue()
        self.table.selectRow(rows[0] + delta)

    def clear_queue(self):
        if not self.tasks:
            return
        if QMessageBox.question(self, "清空队列", "清空队列（不删任何文件）？") != QMessageBox.Yes:
            return
        self.tasks.clear()
        self._refresh_table()
        self._save_queue()

    def rescan_selected(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        paths = [self.tasks[r].path for r in rows] if rows else [t.path for t in self.tasks]
        if not paths:
            return
        for p in paths:
            for t in self.tasks:
                if t.path == p:
                    t.scan_state = "扫描中"
        self._refresh_table()
        self._scan_queue.extend(paths)
        self._kick_scan()

    def _kick_scan(self):
        if self.scanner and self.scanner.isRunning():
            return
        if not self._scan_queue:
            return
        paths, self._scan_queue = self._scan_queue, []
        self.scanner = ScanWorker(paths, self.cfg["blender"], self)
        self.scanner.sig_one.connect(self.on_scan_one)
        self.scanner.start()

    def on_scan_one(self, path: str, data: dict):
        task = next((t for t in self.tasks if t.path == path), None)
        if task is None:
            return
        if data.get("ok"):
            scenes = data.get("scenes") or []
            active_name = data.get("active_scene")
            active = next((s for s in scenes if s["name"] == active_name), scenes[0] if scenes else None)
            task.res = list((active or {}).get("resolution") or [])
            task.engine = (active or {}).get("engine", "")
            task.samples = int((active or {}).get("samples") or 0)
            task.cameras = (active or {}).get("cameras", [])
            task.selected = list(task.cameras)
            task.scene_count = len(scenes)
            task.scene_name = (active or {}).get("name", "")
            task.scan_state = "已扫描"
            task.scan_error = ""
            self.log("扫描 %s：%d 个相机%s" % (
                task.stem, len(task.cameras),
                "（另有 %d 个 scene 未处理）" % (task.scene_count - 1) if task.scene_count > 1 else ""),
                "OK")
        else:
            task.scan_state = "扫描失败"
            task.scan_error = (data.get("error") or "")[:300]
            self.log("扫描失败 %s：%s" % (task.stem, task.scan_error.splitlines()[0] if task.scan_error else ""), "ERROR")
        self._refresh_table()
        self._save_queue()
        if self._scan_queue:
            QTimer.singleShot(0, self._kick_scan)

    def on_row_dblclick(self, row: int, col: int):
        if not (0 <= row < len(self.tasks)):
            return
        if col == 3:                      # 尺寸格 → 只改这一行
            self.edit_size(row)
            return
        if col == 4:                      # 说明/结果格 → 进存盘目录
            self.open_out_dir(row)
            return
        if col == 1:                      # 相机格 → 直接开复选框（不绕日志）
            self.pick_cameras(row)
            return
        if col == 0:                      # 工程格 → 用 Blender 打开这个 .blend
            self.open_in_blender(row)
            return
        task = self.tasks[row]
        if task.log_path and os.path.exists(task.log_path) and task.status in ("完成", "失败", "中断"):
            r = QMessageBox.question(self, task.stem,
                                     "查看这个工程的日志？\n（否 = 选择相机）")
            if r == QMessageBox.Yes:
                os.startfile(task.log_path)  # noqa: 只在 Windows 用
                return
        dlg = CameraDialog(task, self)
        if dlg.exec() == QDialog.Accepted:
            picked = dlg.selected()
            task.selected = picked
            self.log("%s：选中 %d/%d 个相机" % (task.stem, len(picked), len(task.cameras)), "INFO")
            self._refresh_table()
            self._save_queue()

    def open_in_blender(self, row: int):
        """双击工程格：用配置里的 Blender 打开这个 .blend。"""
        task = self.tasks[row]
        if not task.path or not os.path.isfile(task.path):
            QMessageBox.warning(self, task.stem or "打开失败",
                                "找不到工程文件：\n%s" % (task.path or "（空）"))
            return
        blender = (self.cfg.get("blender") or "").strip()
        if not blender or not os.path.isfile(blender):
            QMessageBox.warning(self, "找不到 Blender",
                                "配置里的 Blender 路径不可用：\n%s\n\n请先在右侧设置里指定 blender.exe"
                                % (blender or "（未设置）"))
            return
        try:
            subprocess.Popen([blender, task.path])
            self.log("%s：用 Blender 打开（%s）" % (task.stem, os.path.basename(blender)), "INFO")
        except OSError as e:
            QMessageBox.warning(self, task.stem, "启动 Blender 失败：%s" % e)

    def pick_cameras(self, row: int):
        """弹相机复选框。默认全开（没手工改过就是全选）。"""
        task = self.tasks[row]
        if not task.cameras:
            QMessageBox.information(self, task.stem,
                                    "还没扫到相机。\n先扫描这个工程，或直接渲染（用工程当前相机）。")
            return
        dlg = CameraDialog(task, self)
        if dlg.exec() == QDialog.Accepted:
            picked = dlg.selected()
            task.selected = picked
            self.log("%s：选中 %d/%d 个相机" % (task.stem, len(picked), len(task.cameras)), "INFO")
            self._refresh_table()
            self._save_queue()

    def resolve_out_dir(self, task: Task) -> str:
        """这个工程的实际输出目录：优先用渲完时记下的，其次按当前配置推算。"""
        if task.out_dir and os.path.isdir(task.out_dir):
            return task.out_dir
        root = (self.cfg.get("output_root") or "").strip()
        if not root:
            return ""
        return os.path.join(root, task.stem)

    def open_out_dir(self, row: int):
        """双击「说明/结果」：进这个工程的存盘目录（单相机直接进相机子目录）。"""
        task = self.tasks[row]
        d = self.resolve_out_dir(task)
        if not d or not os.path.isdir(d):
            hint = d or "（还没设置输出根目录）"
            QMessageBox.information(self, task.stem,
                                    "这个工程还没有输出目录。\n\n预期位置：\n%s" % hint)
            return
        subs = [p for p in glob.glob(os.path.join(d, "*")) if os.path.isdir(p)]
        target = subs[0] if len(subs) == 1 else d
        try:
            os.startfile(target)  # noqa: 只在 Windows 用
            self.log("%s：打开输出目录 %s" % (task.stem, target), "INFO")
        except OSError as e:
            QMessageBox.warning(self, task.stem, "打不开目录：%s" % e)

    def edit_size(self, row: int):
        task = self.tasks[row]
        dlg = ResDialog(task, self)
        if dlg.exec() != QDialog.Accepted:
            return
        res, smp = dlg.values()
        base = [int(v) for v in task.res] if (task.res and len(task.res) >= 3) else None
        if base and res == base:
            task.res_edit = []
        else:
            task.res_edit = res
        task.samples_edit = int(smp)
        eff = ("%d×%d" % (int(res[0] * res[2] / 100), int(res[1] * res[2] / 100))
               if task.res_edit else
               ("%d×%d" % (int(base[0] * base[2] / 100), int(base[1] * base[2] / 100))
                if base else "—"))
        self.log("%s：输出尺寸 %s，采样 %s"
                 % (task.stem, eff, task.samples_edit or "跟随工程"), "INFO")
        self._refresh_table()
        self._save_queue()

    # ---------- 表格 ----------
    def _refresh_table(self):
        self.table.setRowCount(len(self.tasks))
        colors = {
            "完成": "#15803d", "失败": "#b91c1c", "渲染中": "#1d4ed8",
            "中断": "#b45309", "跳过": "#6b7280", "待渲染": "#111827",
        }
        for i, t in enumerate(self.tasks):
            it0 = QTableWidgetItem(os.path.basename(t.path))
            it0.setToolTip(t.path + "\n\n双击用 Blender 打开")
            self.table.setItem(i, 0, it0)

            cams = t.active_cameras()
            cam_txt = "—"
            if t.scan_state == "扫描中":
                cam_txt = "扫描中…"
            elif cams:
                if t.status == "渲染中":
                    cam_txt = "%d/%d" % (len(t.done_cameras), len(cams))
                else:
                    cam_txt = "%d/%d" % (len(cams), len(t.cameras) or len(cams))
            it1 = QTableWidgetItem(cam_txt)
            tip1 = ", ".join(cams) if cams else t.scan_error
            it1.setToolTip((tip1 or "") + ("\n\n双击此格打开相机复选框（默认全选）" if cams else ""))
            it1.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(i, 1, it1)

            it2 = QTableWidgetItem(t.status)
            it2.setForeground(QColor(colors.get(t.status, "#111827")))
            it2.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(i, 2, it2)

            src = t.res_edit if (t.res_edit and len(t.res_edit) >= 3) else t.res
            if src and len(src) >= 3:
                eff = "%d×%d" % (int(src[0] * src[2] / 100), int(src[1] * src[2] / 100))
            else:
                eff = "—"
            it_res = QTableWidgetItem(eff)
            it_res.setTextAlignment(Qt.AlignCenter)
            if t.res_edit and len(t.res_edit) >= 3:
                it_res.setForeground(QColor("#1d4ed8"))      # 蓝 = 本次改过
            elif t.res and len(t.res) >= 3 and t.res[2] != 100:
                it_res.setForeground(QColor("#b45309"))      # 橙 = 工程自身非 100%
            tip = []
            tip.append("工程设置: %d×%d @%d%%" % (t.res[0], t.res[1], t.res[2])
                       if (t.res and len(t.res) >= 3) else "工程设置: 未扫描")
            if t.res_edit and len(t.res_edit) >= 3:
                tip.append("本次改为: %d×%d @%d%%（不写回 .blend）"
                           % (t.res_edit[0], t.res_edit[1], t.res_edit[2]))
            tip.append("引擎: %s" % (t.engine or "?"))
            tip.append("采样: %s" % (("%d（本次改为 %d）" % (t.samples, t.samples_edit))
                                    if t.samples_edit else (str(t.samples) if t.samples else "?")))
            tip.append("双击此格可修改")
            it_res.setToolTip("\n".join(tip))
            self.table.setItem(i, 3, it_res)

            msg = (t.message or t.scan_error or "").splitlines()[0] if (t.message or t.scan_error) else ""
            if t.elapsed and msg and not msg[0].isdigit():
                txt = "%.1fs · %s" % (t.elapsed, msg)
            else:
                txt = msg
            it4 = QTableWidgetItem(txt[:160])
            tip4 = t.message or t.scan_error or ""
            outd = self.resolve_out_dir(t)
            if outd:
                tip4 = (tip4 + "\n\n" if tip4 else "") + "输出目录: %s\n双击此格打开目录" % outd
            else:
                tip4 = (tip4 + "\n\n" if tip4 else "") + "双击此格打开输出目录（还没设输出根目录）"
            it4.setToolTip(tip4)
            self.table.setItem(i, 4, it4)

        # 尺寸提示：改过哪些行 / 队列里是否不一致
        edited = [t for t in self.tasks if t.res_edit and len(t.res_edit) >= 3]
        if edited:
            names = "、".join(
                "%s %d×%d" % (t.stem[:12],
                              int(t.res_edit[0] * t.res_edit[2] / 100),
                              int(t.res_edit[1] * t.res_edit[2] / 100))
                for t in edited[:3])
            more = "…" if len(edited) > 3 else ""
            self.lab_res_note.setText("%d 行已单独改过尺寸（蓝色）：%s%s"
                                      % (len(edited), names, more))
        else:
            combos = {}
            for t in self.tasks:
                if t.res and len(t.res) >= 3:
                    combos[(t.res[0], t.res[1], t.res[2])] = True
            if not combos:
                self.lab_res_note.setText("")
            elif len(combos) == 1:
                x, y, pc = next(iter(combos))
                self.lab_res_note.setText("队列实际输出 %d×%d（工程值 %d×%d @%d%%）"
                                          % (x * pc // 100, y * pc // 100, x, y, pc))
            else:
                odd = [k for k in combos if k[2] != 100]
                self.lab_res_note.setText(
                    "队列 %d 种分辨率，其中 %d 个不是 100%%（橙色）；"
                    "双击「尺寸」格逐行改" % (len(combos), len(odd)))

        total = len(self.tasks)
        done = sum(1 for t in self.tasks if t.status == "完成")
        self.lab_queue.setText("队列 %d 个 · 完成 %d" % (total, done))
        if not self._running:
            self.prog.setMaximum(max(1, total))
            self.prog.setValue(done)

    # ---------- 日志 ----------
    def log(self, msg: str, level: str = "INFO"):
        color = {
            "ERROR": "#dc2626", "WARN": "#b45309", "OK": "#15803d",
            "JOB": "#1d4ed8", "CMD": "#6b7280", "RAW": "#4b5563", "SEP": "#9ca3af",
        }.get(level, "#111827")
        stamp = datetime.now().strftime("%H:%M:%S")
        text = "%s  %s" % (stamp, msg)
        import html
        self.txt.appendHtml('<span style="color:%s">%s</span>'
                            % (color, html.escape(text)))
        self.txt.verticalScrollBar().setValue(self.txt.verticalScrollBar().maximum())

    # ---------- 运行 ----------
    def _collect_cfg(self) -> dict:
        self._save_cfg()
        if not self.cfg.get("output_root"):
            self._ensure_root()
            self._save_cfg()
        return dict(self.cfg)

    def start_batch(self, trial: bool = False):
        if self._running:
            return
        cfg = self._collect_cfg()
        if not os.path.isfile(cfg["blender"]):
            QMessageBox.warning(self, "找不到 Blender", "请指定 blender.exe 路径：\n%s"
                                % cfg["blender"])
            return
        if not self.tasks:
            QMessageBox.information(self, "空队列", "先添加 .blend 文件。")
            return
        if any(t.scan_state == "扫描中" for t in self.tasks):
            QMessageBox.information(self, "还在扫描", "相机清单还在扫描中，稍等几秒。")
            return

        if trial:
            task = next((t for t in self.tasks if t.status != "完成"), None)
            if task is None:
                QMessageBox.information(self, "没有可试跑的", "队列都已完成，先加新文件。")
                return
            cams = task.active_cameras()
            if not cams:
                QMessageBox.warning(self, "没有相机", "%s 没有可用的相机。" % task.stem)
                return
            task.selected = cams[:1]
            indices = [self.tasks.index(task)]
            self.log("试跑：%s / %s（采样强制降到 16）" % (task.stem, cams[0]), "JOB")
        else:
            indices = []
            for i, t in enumerate(self.tasks):
                if cfg.get("skip_done") and t.status == "完成":
                    continue
                indices.append(i)
            if not indices:
                QMessageBox.information(self, "没有待渲染项", "全部已完成。取消「跳过已完成」可重跑。")
                return

        ch = cfg["channels"]
        if not any(ch.values()):
            QMessageBox.warning(self, "未选通道", "至少勾一个通道。")
            return

        self._running = True
        self._stop_requested = False
        self.bt_start.setEnabled(False)
        self.bt_trial.setEnabled(False)
        self.bt_start.setText("渲染中…")
        self.bt_pause.setText("暂停")
        self.prog.setMaximum(len(indices))
        self.prog.setValue(0)
        self.log("=" * 60, "SEP")
        self.log("开始批量：%d 个工程，输出根 %s" % (len(indices), cfg["output_root"]), "JOB")

        self.runner = BatchRunner(self.tasks, cfg, indices, trial=trial, parent=self)
        self.runner.sig_log.connect(self.log)
        self.runner.sig_task.connect(self.on_task_state)
        self.runner.sig_task_cams.connect(self.on_task_cams)
        self.runner.sig_progress.connect(self.on_progress)
        self.runner.sig_finished.connect(lambda ok, stopped: self.on_finished(ok, stopped, trial))
        self.runner.start()

    def on_task_state(self, idx: int, status: str, msg: str):
        if 0 <= idx < len(self.tasks):
            t = self.tasks[idx]
            t.status = status
            t.message = msg
        self._refresh_table()

    def on_task_cams(self, idx: int, done: list, active: list):
        if 0 <= idx < len(self.tasks):
            self.tasks[idx].done_cameras = list(done)
        self.table.setItem(idx, 1, QTableWidgetItem("%d/%d" % (len(done), len(active))))

    def on_progress(self, done: int, total: int):
        self.prog.setMaximum(max(1, total))
        self.prog.setValue(done)

    def toggle_pause(self):
        if not (self.runner and self.runner.isRunning()):
            return
        paused = self.bt_pause.text() == "暂停"
        self.runner.request_pause(paused)
        self.bt_pause.setText("继续" if paused else "暂停")
        self.log("已暂停：当前工程渲完后停住" if paused else "继续", "WARN" if paused else "INFO")

    def stop_batch(self):
        if not (self.runner and self.runner.isRunning()):
            return
        if QMessageBox.question(self, "停止", "中断当前渲染？\n（当前工程的进程会被结束，已完成的结果保留）"
                                ) != QMessageBox.Yes:
            return
        self._stop_requested = True
        self.log("请求停止：结束当前进程…", "WARN")
        self.runner.request_stop()

    def on_finished(self, all_ok: bool, stopped: bool, trial: bool):
        self._running = False
        self.bt_start.setEnabled(True)
        self.bt_trial.setEnabled(True)
        self.bt_start.setText("开始批量")
        self.bt_pause.setText("暂停")
        self._refresh_table()
        self._save_queue()
        failed = [t for t in self.tasks if t.status == "失败"]
        ok_n = sum(1 for t in self.tasks if t.status == "完成")
        self.log("结束：完成 %d，失败 %d%s" % (ok_n, len(failed), "（已中断）" if stopped else ""),
                 "OK" if all_ok and not stopped else "WARN")
        if stopped:
            return
        if trial:
            self.log("试跑结束，确认画面无误后再点「开始批量」", "OK")
            return
        if self.cfg.get("shutdown_after"):
            self._do_shutdown()

    def _do_shutdown(self):
        self.log("全部跑完，60 秒后关机（可在弹窗里取消）", "WARN")
        subprocess.run(["shutdown", "/s", "/t", "60", "/c", "ID 通道批量渲染已完成"],
                       creationflags=CREATE_NO_WINDOW, capture_output=True)
        dlg = ShutdownDialog(60, self)
        dlg.exec()
        if dlg.cancelled:
            self.log("已取消关机", "INFO")

    def retry_failed(self):
        rows = [i for i, t in enumerate(self.tasks) if t.status in ("失败", "中断")]
        if not rows:
            QMessageBox.information(self, "没有失败项", "当前没有失败/中断的工程。")
            return
        for i in rows:
            self.tasks[i].status = "待渲染"
        self._refresh_table()
        self._save_queue()
        self.log("把 %d 个失败项改回待渲染，点开始即可重跑" % len(rows), "INFO")

    def _check_schedule(self):
        if not self.ck_sched.isChecked() or self._running:
            self.lab_sched.setText("")
            return
        now = datetime.now()
        target = now.replace(hour=self.te_sched.time().hour(),
                             minute=self.te_sched.time().minute(),
                             second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        left = target - now
        self.lab_sched.setText("将于 %s 开始（剩 %d 分钟）"
                               % (target.strftime("%m-%d %H:%M"), max(1, int(left.total_seconds() // 60))))
        if left.total_seconds() <= 60 and not getattr(self, "_sched_fired", False):
            self._sched_fired = True
            self.log("定时到点，自动开始", "JOB")
            self.start_batch()

    def pick_output_root(self):
        d = QFileDialog.getExistingDirectory(self, "选择输出根目录", self.ed_root.text() or "")
        if d:
            self.ed_root.setText(d)
            self._save_cfg()

    def on_root_changed(self):
        self._save_cfg()

    def pick_blender(self):
        f, _ = QFileDialog.getOpenFileName(self, "选择 blender.exe", "", "可执行文件 (*.exe)")
        if f:
            self.ed_blender.setText(f)
            self._save_cfg()
            self.log("Blender 路径改为 %s" % f, "INFO")

    # ---------- 拖放 ----------
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = []
        for url in e.mimeData().urls():
            p = url.toLocalFile()
            if p:
                paths.append(p)
        if paths:
            self.add_paths(paths)
            e.acceptProposedAction()

    def closeEvent(self, e):
        if self.runner and self.runner.isRunning():
            if QMessageBox.question(self, "还在渲染", "渲染还在进行，退出将中断当前工程。确定退出？"
                                    ) != QMessageBox.Yes:
                e.ignore()
                return
            self.runner.request_stop()
            self.runner.wait(5000)
        self._save_cfg()
        self._save_queue()
        e.accept()


def main():
    os.makedirs(WORK_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)
    auto = "--autostart" in sys.argv
    argv = [a for a in sys.argv if a != "--autostart"]
    app = QApplication(argv)
    app.setStyle("Fusion")
    app.setApplicationName("ID 通道批量渲染器")
    w = MainWindow()
    w.show()
    if auto:
        # 自检用：起窗后自动开始，全部跑完自动退出
        w._auto = True
        state = {"started": False}

        def poll():
            if w._running:
                state["started"] = True
            elif state["started"]:
                QTimer.singleShot(800, app.quit)

        timer = QTimer(w)
        timer.timeout.connect(poll)
        timer.start(500)
        QTimer.singleShot(1500, w.start_batch)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
