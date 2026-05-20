"""
ID通道工具 - 日志模块
在插件目录/logs/ 下生成详细的操作日志，方便排查问题
每次"一键生成"操作都会生成一个独立日志文件
"""
import os
import traceback
from datetime import datetime

ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(ADDON_DIR, "logs")

# 最多保留的日志文件数量
MAX_LOG_FILES = 80

# ─── 全局状态 ───
_current_log_file = None
_current_log_path = None
_session_start = None


# ═══════════════════════════════════════
#  内部工具函数
# ═══════════════════════════════════════

def _ensure_log_dir():
    """确保日志目录存在"""
    try:
        if not os.path.isdir(LOG_DIR):
            os.makedirs(LOG_DIR, exist_ok=True)
    except Exception:
        pass


def _now_time():
    """当前时间 HH:MM:SS.mmm"""
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def _now_datetime():
    """当前日期+时间"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _write_line(text="", flush=True, sync=False):
    """
    写入一行日志
    flush=True  → 立即写入操作系统缓冲区（防闪建丢数据）
    sync=True   → 进一步强制写入磁盘（关键节点使用）
    """
    global _current_log_file
    if _current_log_file is None:
        return
    try:
        ts = _now_time()
        _current_log_file.write(f"[{ts}] {text}\n")
        if flush:
            _current_log_file.flush()
        if sync:
            try:
                os.fsync(_current_log_file.fileno())
            except OSError:
                pass
    except Exception:
        pass


def _separator(title="", char="═", width=62):
    """写入粗分隔线"""
    if title:
        _write_line(char * width, flush=False)
        _write_line(f"  {title}", flush=False)
        _write_line(char * width, sync=True)
    else:
        _write_line(char * width)


def _thin_sep(title="", width=50):
    """写入细分隔线"""
    if title:
        _write_line(f"── {title} " + "─" * max(0, width - len(title) - 4), flush=False)
    else:
        _write_line("─" * width)


# ═══════════════════════════════════════
#  公共 API
# ═══════════════════════════════════════

def start_session():
    """
    开始一次新的日志会话。
    在 logs/ 目录下创建以时间命名的 .log 文件。
    返回日志文件路径（失败返回 None）。
    """
    global _current_log_file, _current_log_path, _session_start
    _ensure_log_dir()
    _session_start = datetime.now()
    filename = _session_start.strftime("%Y-%m-%d_%H%M%S") + ".log"
    _current_log_path = os.path.join(LOG_DIR, filename)
    try:
        _current_log_file = open(_current_log_path, "w", encoding="utf-8")
    except Exception as e:
        print(f"[ID通道日志] 无法创建日志文件: {e}")
        _current_log_file = None
        return None
    _separator("ID通道工具 - 操作日志")
    _write_line(f"日志文件 : {_current_log_path}")
    _write_line(f"记录开始 : {_now_datetime()}")
    _write_line(f"说明     : 本日志记录了\"一键生成\"的每一步操作")
    _write_line(f"          如果渲染结果不对，可以把本文件发给开发者排查")
    _write_line()
    return _current_log_path


def end_session(summary=""):
    """
    结束当前日志会话，关闭文件句柄。
    summary: 可选的最终汇总文字。
    返回日志文件路径。
    """
    global _current_log_file, _current_log_path, _session_start
    if _current_log_file is None:
        return _current_log_path
    _write_line()
    if summary:
        _thin_sep("最终结果")
        for line in summary.split("\n"):
            _write_line(line)
        _write_line()
    _write_line(f"记录结束 : {_now_datetime()}")
    elapsed = datetime.now() - _session_start if _session_start else None
    if elapsed is not None:
        _write_line(f"总耗时   : {elapsed.total_seconds():.3f} 秒")
    _separator("操作结束")
    try:
        _current_log_file.close()
    except Exception:
        pass
    path = _current_log_path
    _current_log_file = None
    _current_log_path = None
    _session_start = None
    _cleanup_old_logs()
    return path


def info(msg):
    """普通信息"""
    _write_line(f"[信息] {msg}")


def success(msg):
    """成功"""
    _write_line(f"[✓ 成功] {msg}")


def warn(msg):
    """警告（不影响运行但需注意）"""
    _write_line(f"[⚠ 警告] {msg}")


def error(msg):
    """错误（可能影响结果）"""
    _write_line(f"[✗ 错误] {msg}")


def step(n, total, title, explanation=""):
    """
    记录一个大步骤。
    n:         当前步骤号
    total:     总步骤数
    title:     步骤标题（简短）
    explanation: 非专业可读的通俗解释（可选，多行用\\n分隔）
    """
    _write_line()
    _separator(f"步骤 {n}/{total}   {title}")
    if explanation:
        for line in explanation.split("\n"):
            _write_line(f"  💡 {line}")
        _write_line()


def detail(msg):
    """步骤内的详细信息（缩进显示）"""
    _write_line(f"  └─ {msg}")


def cleanup_log(target, action="删除"):
    """记录清理操作"""
    _write_line(f"  [清理] {action}: {target}")


def build_log(target, status="创建"):
    """记录构建操作"""
    _write_line(f"  [构建] {status}: {target}")


def link_log(from_node, from_socket, to_node, to_socket, ok=True):
    """记录连线操作"""
    mark = "✓" if ok else "✗"
    _write_line(
        f"  [连线{mark}] {from_node} › {from_socket}  →  "
        f"{to_node} › {to_socket}"
    )


def skip(reason):
    """记录跳过"""
    _write_line(f"  [跳过] {reason}")


def exception_log(msg="发生异常"):
    """记录当前异常的完整堆栈信息"""
    _write_line(f"[✗ 异常] {msg}")
    tb = traceback.format_exc()
    for line in tb.strip().split("\n"):
        _write_line(f"  │ {line}")


def section(title):
    """写入一个小节标题"""
    _write_line()
    _thin_sep(title)


def get_log_path():
    """获取当前日志文件路径（用于界面显示）"""
    return _current_log_path


def get_log_dir():
    """获取日志目录路径"""
    return LOG_DIR


# ═══════════════════════════════════════
#  旧日志清理
# ═══════════════════════════════════════

def _cleanup_old_logs():
    """保留最近的 MAX_LOG_FILES 个日志文件，更早的删除"""
    _ensure_log_dir()
    try:
        logs = sorted(
            [f for f in os.listdir(LOG_DIR) if f.endswith(".log")],
            reverse=True,
        )
        removed = 0
        for old_log in logs[MAX_LOG_FILES:]:
            old_path = os.path.join(LOG_DIR, old_log)
            try:
                os.remove(old_path)
                removed += 1
            except Exception:
                pass
        if removed:
            print(f"[ID通道日志] 已清理 {removed} 个旧日志文件")
    except Exception:
        pass
