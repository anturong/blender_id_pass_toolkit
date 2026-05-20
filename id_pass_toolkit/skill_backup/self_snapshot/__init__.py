bl_info = {
    "name": "ID通道一键生成",
    "author": "AI & Parametr Studio",
    "version": (3, 0, 13),
    "blender": (4, 2, 0),
    "location": "3D视图 > 侧边栏(N) > ID通道工具",
    "description": "物体ID/材质ID/深度/白模/降噪/线稿 一键生成",
    "category": "Compositing",
}

import bpy
import os
import json
import time
from datetime import datetime
from .obj_id_handler import assign_color_id
from .mat_id_handler import assign_material_id
from .depth_id_handler import build_depth_group
from .white_model_handler import build_white_model_group
from .denoise_handler import build_denoise_group
from .line_art_handler import build_line_art_group
from .utils import (
    smart_create_node, find_socket, get_blend_name, build_colorize_group,
)


# ============================================================
# 插件缓存目录
# ============================================================
ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_FILE = os.path.join(ADDON_DIR, ".id_pass_cache.json")
LOG_DIR = os.path.join(ADDON_DIR, "logs")
LAST_LOG_FILE = os.path.join(LOG_DIR, "last_run.log")
HISTORY_LOG_FILE = os.path.join(LOG_DIR, "history.log")

IDPASS_STATUS_KEY = "idpass_last_status"
IDPASS_MESSAGE_KEY = "idpass_last_message"
IDPASS_TIME_KEY = "idpass_last_run_time"
IDPASS_RESULT_KEY = "idpass_last_result"


def log_backend(message):
    tagged = f"[ID Pass] {message}"
    print(tagged)
    append_log_line(tagged)


def ensure_runtime_dirs():
    os.makedirs(LOG_DIR, exist_ok=True)


def append_log_line(message):
    ensure_runtime_dirs()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{timestamp} {message}\n"
    with open(LAST_LOG_FILE, "a", encoding="utf-8", errors="ignore") as f:
        f.write(line)
    with open(HISTORY_LOG_FILE, "a", encoding="utf-8", errors="ignore") as f:
        f.write(line)


def reset_last_log(title):
    ensure_runtime_dirs()
    header = f"{'=' * 24} {title} {'=' * 24}\n"
    with open(LAST_LOG_FILE, "w", encoding="utf-8", errors="ignore") as f:
        f.write(header)


def set_idpass_status(scene, status, message="", result=None):
    scene[IDPASS_STATUS_KEY] = status
    scene[IDPASS_MESSAGE_KEY] = message
    scene[IDPASS_TIME_KEY] = time.time()
    if result is None:
        if IDPASS_RESULT_KEY in scene:
            del scene[IDPASS_RESULT_KEY]
    else:
        scene[IDPASS_RESULT_KEY] = json.dumps(result, ensure_ascii=False)
    log_backend(f"状态更新: status={status} message={message}")


def build_idpass_status_snapshot(scene):
    result_raw = scene.get(IDPASS_RESULT_KEY, "")
    result = {}
    if result_raw:
        try:
            result = json.loads(result_raw)
        except Exception:
            result = {}
    return {
        "status": scene.get(IDPASS_STATUS_KEY, "idle"),
        "message": scene.get(IDPASS_MESSAGE_KEY, ""),
        "time": scene.get(IDPASS_TIME_KEY, 0.0),
        "result": result,
    }


# ============================================================
# ID调度
# ============================================================
ID_DISPATCH = {
    "color_id": assign_color_id,
    "material_id": assign_material_id,
}


# ============================================================
# 公共 Lightgroup 通道配置 (白模与降噪共用)
# ============================================================
LIGHTGROUP_CONNECTIONS = [
    {"rl_kw": ["DiffDir", "DiffuseDir", "Diff Dir", "diffdir"], "in_kw": ["DiffDir", "diffdir"]},
    {"rl_kw": ["DiffInd", "DiffuseInd", "Diff Ind", "diffind"], "in_kw": ["DiffInd", "diffind"]},
    {"rl_kw": ["DiffCol", "DiffuseCol", "Diff Col", "diffcol"], "in_kw": ["DiffCol", "diffcol"]},
    {"rl_kw": ["GlossDir", "GlossyDir", "Gloss Dir", "glossdir"], "in_kw": ["GlossDir", "glossdir"]},
    {"rl_kw": ["GlossInd", "GlossyInd", "Gloss Ind", "glossind"], "in_kw": ["GlossInd", "glossind"]},
    {"rl_kw": ["GlossCol", "GlossyCol", "Gloss Col", "glosscol"], "in_kw": ["GlossCol", "glosscol"]},
    {"rl_kw": ["TransDir", "TransmissionDir", "Trans Dir", "transdir"], "in_kw": ["TransDir", "transdir"]},
    {"rl_kw": ["TransInd", "TransmissionInd", "Trans Ind", "transind"], "in_kw": ["TransInd", "transind"]},
    {"rl_kw": ["TransCol", "TransmissionCol", "Trans Col", "transcol"], "in_kw": ["TransCol", "transcol"]},
    {"rl_kw": ["Emit", "Emission", "emission", "emissive"], "in_kw": ["Emit", "emit"]},
    {"rl_kw": ["Env", "Environment", "environment", "env"], "in_kw": ["Env", "env"]},
]

DENOISING_DATA_CONNECTIONS = [
    {"rl_kw": ["Denoising Normal", "DenoisingNormal", "denoising normal"], "in_kw": ["Denoising Normal", "降噪法向"]},
    {"rl_kw": ["Denoising Albedo", "DenoisingAlbedo", "denoising albedo"], "in_kw": ["Denoising Albedo", "降噪反照率"]},
    {"rl_kw": ["Denoising Depth", "DenoisingDepth", "denoising depth"], "in_kw": ["Denoising Depth", "降噪深度"]},
]


# ============================================================
# 通道注册表
# ============================================================
CHANNEL_REGISTRY = [
    {
        "group_name": "ID_ObjColor",
        "label": "物体ID色彩",
        "id_type": "color_id",
        "rl_keywords": ["indexob", "object index", "object_index", "objectid"],
        "in_keywords": ["value", "float"],
        "file_label": "色彩ID",
        "y_offset": 150,
        "required_passes": ["use_pass_object_index"],
    },
    {
        "group_name": "ID_MatColor",
        "label": "材质ID色彩",
        "id_type": "material_id",
        "rl_keywords": ["indexma", "material index", "material_index", "materialid"],
        "in_keywords": ["value", "float"],
        "file_label": "材质ID",
        "y_offset": -150,
        "required_passes": ["use_pass_material_index"],
    },
    {
        "group_name": "深度合成节点",
        "label": "深度通道",
        "id_type": None,
        "build_fn": build_depth_group,
        "rl_keywords": ["depth"],
        "in_keywords": ["depth"],
        "file_label": "深度",
        "y_offset": -450,
        "required_passes": ["use_pass_z"],
    },
    {
        "group_name": "白模3.1终版",
        "label": "白模通道",
        "id_type": None,
        "build_fn": build_white_model_group,
        "file_label": "白模",
        "y_offset": -750,
        "connections": LIGHTGROUP_CONNECTIONS + DENOISING_DATA_CONNECTIONS,
        "pass_flags": ["use_pass_diffuse_direct", "use_pass_diffuse_indirect", "use_pass_diffuse_color",
                       "use_pass_glossy_direct", "use_pass_glossy_indirect", "use_pass_glossy_color",
                       "use_pass_transmission_direct", "use_pass_transmission_indirect",
                       "use_pass_transmission_color", "use_pass_emit", "use_pass_environment"],
        "cycles_flags": ["denoising_store_passes"],
    },
    {
        "group_name": "多通道降噪",
        "label": "多通道降噪",
        "id_type": None,
        "build_fn": build_denoise_group,
        "file_label": "降噪",
        "y_offset": -1050,
        "connections": LIGHTGROUP_CONNECTIONS + DENOISING_DATA_CONNECTIONS,
        "pass_flags": ["use_pass_diffuse_direct", "use_pass_diffuse_indirect", "use_pass_diffuse_color",
                       "use_pass_glossy_direct", "use_pass_glossy_indirect", "use_pass_glossy_color",
                       "use_pass_transmission_direct", "use_pass_transmission_indirect",
                       "use_pass_transmission_color", "use_pass_emit", "use_pass_environment"],
        "cycles_flags": ["denoising_store_passes"],
    },
    {
        "group_name": "线稿",
        "label": "线稿通道",
        "id_type": None,
        "build_fn": build_line_art_group,
        "rl_keywords": ["Normal", "normal", "法向"],
        "in_keywords": ["Normal", "normal", "法向"],
        "file_label": "线稿",
        "y_offset": -1350,
        "required_passes": ["use_pass_normal"],
    },
]


# ============================================================
# 合成器
# ============================================================
def get_compositor_tree(context):
    scene = context.scene
    try:
        if not scene.use_nodes:
            scene.use_nodes = True
    except Exception as e:
        print(f"启用合成器节点失败: {e}")
        return None
    if not scene.node_tree:
        scene.node_tree = scene.render.node_tree
    return scene.node_tree


# ============================================================
# 输出格式切换函数
# ============================================================
def _get_output_node():
    """获取 IDP_统一输出 节点"""
    scene = bpy.context.scene
    nt = scene.node_tree
    if nt and "IDP_统一输出" in nt.nodes:
        return nt.nodes["IDP_统一输出"]
    return None


def switch_format_to_exr_dwaa():
    """单层 EXR | 无压缩 | 32bit Float"""
    n = _get_output_node()
    if n is None:
        print("❌ 未找到 IDP_统一输出 节点")
        return False
    n.format.file_format = "OPEN_EXR"
    n.format.exr_codec = "NONE"
    n.format.color_depth = "32"
    if hasattr(n.format, "quality"):
        n.format.quality = 100
    print("✅ 已切换：单层EXR | 无压缩 | 32bit Float")
    return True


def switch_format_to_exr_multilayer_zip():
    """多层 EXR | 无压缩 | 32bit Float"""
    n = _get_output_node()
    if n is None:
        print("❌ 未找到 IDP_统一输出 节点")
        return False
    n.format.file_format = "OPEN_EXR_MULTILAYER"
    n.format.exr_codec = "NONE"
    n.format.color_depth = "32"
    if hasattr(n.format, "quality"):
        n.format.quality = 100
    print("✅ 已切换：多层EXR | 无压缩 | 32bit Float")
    return True


def switch_format_to_png():
    """PNG | 无压缩 | 16bit"""
    n = _get_output_node()
    if n is None:
        print("❌ 未找到 IDP_统一输出 节点")
        return False
    n.format.file_format = "PNG"
    n.format.compression = 0
    n.format.color_depth = "16"
    if hasattr(n.format, "quality"):
        n.format.quality = 100
    print("✅ 已切换：PNG | 无压缩 | 16bit")
    return True


FORMAT_SWITCH_FUNCTIONS = {
    "EXR_DWAA": switch_format_to_exr_dwaa,
    "EXR_MULTILAYER_ZIP": switch_format_to_exr_multilayer_zip,
    "PNG_HD": switch_format_to_png,
}

FORMAT_LABELS = {
    "EXR_DWAA": "单层EXR | 无压缩 | 32bit Float",
    "EXR_MULTILAYER_ZIP": "多层EXR | 无压缩 | 32bit Float",
    "PNG_HD": "PNG | 无压缩 | 16bit",
}


# ============================================================
# 缓存读写（插件目录 .id_pass_cache.json）
# ============================================================
def load_cache():
    """从插件目录读取上次保存的格式配置，无缓存则返回默认值"""
    defaults = {
        "auto_switch_format": False,
        "output_format": "EXR_DWAA",
        "color_seed": "id_pass_toolkit_seed",
    }
    if os.path.isfile(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for k in defaults:
                if k in data:
                    defaults[k] = data[k]
        except Exception as e:
            print(f"[ID通道] 读取缓存失败，使用默认值: {e}")
    return defaults


def save_cache(auto_switch_format, output_format, color_seed):
    """将当前格式与颜色种子配置写入插件目录缓存"""
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump({
                "auto_switch_format": auto_switch_format,
                "output_format": output_format,
                "color_seed": color_seed,
            }, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[ID通道] 写入缓存失败: {e}")


# ============================================================
# 属性变更回调 —— 任何修改都立刻落盘
# ============================================================
def _on_format_prop_changed(self, context):
    save_cache(self.auto_switch_format, self.output_format, self.color_seed)


# ============================================================
# 属性
# ============================================================
class IDPassProperties(bpy.types.PropertyGroup):
    enable_obj_pass: bpy.props.BoolProperty(name="物体ID色彩", default=True)
    enable_mat_pass: bpy.props.BoolProperty(name="材质ID色彩", default=True)
    enable_depth_pass: bpy.props.BoolProperty(name="深度通道", default=True)
    enable_white_model_pass: bpy.props.BoolProperty(name="白模通道", default=True)
    enable_denoise_pass: bpy.props.BoolProperty(name="多通道降噪", default=True)
    enable_line_art_pass: bpy.props.BoolProperty(name="线稿通道", default=True)
    use_constant_edge: bpy.props.BoolProperty(name="硬化边缘 (防杂色)", default=True)
    auto_output_file: bpy.props.BoolProperty(name="自动输出到文件", default=True)
    color_seed: bpy.props.StringProperty(
        name="固定种子",
        description="控制 ID 颜色分配结果的固定种子，修改后会生成一套新的稳定配色",
        default="id_pass_toolkit_seed",
        update=_on_format_prop_changed,
    )

    # --- 格式自动切换（默认关，状态持久化到插件缓存） ---
    auto_switch_format: bpy.props.BoolProperty(
        name="生成后自动切换格式",
        description="构建完成后自动将输出节点切换为所选格式，设置保存在插件目录中",
        default=False,
        update=_on_format_prop_changed,
    )
    output_format: bpy.props.EnumProperty(
        name="输出格式",
        description="选择输出节点的图像格式",
        items=[
            ("EXR_DWAA",           "单层EXR | 无压缩 | 32bit Float",  "单层 EXR，32 位全浮点，无压缩"),
            ("EXR_MULTILAYER_ZIP", "多层EXR | 无压缩 | 32bit Float",  "多层 EXR，32 位全浮点，无压缩，适合分层合成"),
            ("PNG_HD",             "PNG | 无压缩 | 16bit",             "PNG 无压缩输出，16 位色深"),
        ],
        default="EXR_DWAA",
        update=_on_format_prop_changed,
    )


# ============================================================
# 操作符
# ============================================================
class IDPASS_OT_BuildAll(bpy.types.Operator):
    bl_idname = "idpass.build_all"
    bl_label = "一键生成 ID 通道"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        props = scene.id_pass_props
        vl = context.view_layer
        active = []
        reset_last_log("ID Pass Build")
        set_idpass_status(scene, "running", "开始构建 ID Pass")

        if props.enable_obj_pass: active.append(CHANNEL_REGISTRY[0])
        if props.enable_mat_pass: active.append(CHANNEL_REGISTRY[1])
        if props.enable_depth_pass: active.append(CHANNEL_REGISTRY[2])
        if props.enable_white_model_pass: active.append(CHANNEL_REGISTRY[3])
        if props.enable_denoise_pass: active.append(CHANNEL_REGISTRY[4])
        if props.enable_line_art_pass: active.append(CHANNEL_REGISTRY[5])

        if not active:
            self.report({"WARNING"}, "请至少勾选一个选项！")
            set_idpass_status(scene, "cancelled", "未勾选任何通道")
            return {"CANCELLED"}

        # 1. 静默分配ID
        obj_count = mat_count = 0
        for ch in active:
            id_type = ch.get("id_type")
            if not id_type:
                continue
            assigner = ID_DISPATCH.get(id_type)
            if assigner:
                count = assigner()
                if id_type == "color_id":
                    obj_count = count
                elif id_type == "material_id":
                    mat_count = count

        # 2. 自动开启所需的渲染层通道
        for ch in active:
            if ch.get("required_passes"):
                for pass_flag in ch["required_passes"]:
                    try:
                        setattr(vl, pass_flag, True)
                    except Exception as e:
                        self.report({"WARNING"}, "无法开启通道 {}: {}".format(pass_flag, e))
            if "pass_flags" in ch:
                for flag in ch["pass_flags"]:
                    try:
                        setattr(vl, flag, True)
                    except Exception as e:
                        self.report({"WARNING"}, "无法开启通道 {}: {}".format(flag, e))
            if "cycles_flags" in ch:
                for flag in ch["cycles_flags"]:
                    try:
                        setattr(vl.cycles, flag, True)
                    except Exception as e:
                        self.report({"WARNING"}, "无法开启 cycles 通道 {}: {}".format(flag, e))

        # 3. 输出目录
        blend_name = get_blend_name()
        if blend_name == "untitled":
            blend_name = "ID_Channel_Output"
            relative_dir = "//ID_Channel_Output"
        else:
            relative_dir = "//" + blend_name
        out_dir = bpy.path.abspath(relative_dir)

        if props.auto_output_file:
            if not out_dir:
                self.report({"ERROR"}, "请先保存 .blend 文件！")
                set_idpass_status(scene, "failed", "未能解析输出目录")
                return {"CANCELLED"}
            if not os.path.exists(out_dir):
                try:
                    os.makedirs(out_dir, exist_ok=True)
                except Exception as e:
                    user_dir = os.path.expanduser("~/ID_Channel_Output")
                    try:
                        os.makedirs(user_dir, exist_ok=True)
                        out_dir = user_dir
                        self.report({"WARNING"}, "无法在原始位置创建目录，已使用用户目录: {}".format(user_dir))
                    except Exception as e2:
                        self.report({"ERROR"}, "创建目录失败: {}，请检查权限".format(e2))
                        set_idpass_status(scene, "failed", f"创建输出目录失败: {e2}")
                        return {"CANCELLED"}

        # 4. 主合成器树
        tree = get_compositor_tree(context)
        if not tree:
            self.report({"ERROR"}, "无法获取合成器树！请先到合成器启用 Use Nodes。")
            set_idpass_status(scene, "failed", "无法获取合成器树")
            return {"CANCELLED"}

        nodes = tree.nodes
        links = tree.links

        rl = next((n for n in nodes if n.type == "R_LAYERS"), None)
        if not rl:
            rl = smart_create_node(tree, ["CompositorNodeRLayers"], "渲染层")
        if not rl:
            self.report({"ERROR"}, "无法创建渲染层节点！")
            set_idpass_status(scene, "failed", "无法创建渲染层节点")
            return {"CANCELLED"}

        for n in list(nodes):
            if n.name.startswith("IDP_"):
                nodes.remove(n)

        # 5. 逐通道构建
        channel_nodes = []
        for ch in active:
            build_fn = ch.get("build_fn", build_colorize_group)
            if ch.get("id_type"):
                group = build_fn(ch["group_name"], props.use_constant_edge, props.color_seed)
            else:
                group = build_fn(ch["group_name"], props.use_constant_edge)
            if not group:
                lbl = ch.get("label", "")
                self.report({"ERROR"}, "节点组构建失败: " + lbl)
                set_idpass_status(scene, "failed", f"节点组构建失败: {lbl}")
                return {"CANCELLED"}

            lbl = ch["label"]
            g_node = smart_create_node(tree, ["CompositorNodeGroup", "NodeGroup"], lbl)
            if not g_node:
                self.report({"ERROR"}, "无法创建组节点: " + lbl)
                set_idpass_status(scene, "failed", f"无法创建组节点: {lbl}")
                return {"CANCELLED"}

            for attr in ["node_tree", "group"]:
                try:
                    setattr(g_node, attr, group)
                    break
                except (AttributeError, TypeError):
                    pass

            g_node.name = "IDP_" + ch["group_name"]
            g_node.label = ch["label"]
            g_node.location = (rl.location.x + 400, rl.location.y + ch["y_offset"])
            g_node.width = 260

            # 连线
            if "connections" in ch:
                for conn in ch["connections"]:
                    rl_out = find_socket(rl, conn["rl_kw"], is_output=True)
                    g_in = find_socket(g_node, conn["in_kw"], is_output=False)
                    if rl_out and g_in:
                        try:
                            links.new(rl_out, g_in)
                        except Exception as e:
                            kw = str(conn.get("rl_kw", ""))
                            self.report({"WARNING"}, "连线 {} 失败: {}".format(kw, e))
            else:
                rl_out = find_socket(rl, ch["rl_keywords"], is_output=True)
                g_in = find_socket(g_node, ch["in_keywords"], is_output=False)
                if rl_out and g_in:
                    try:
                        links.new(rl_out, g_in)
                    except Exception as e:
                        self.report({"WARNING"}, "连线失败: {}".format(e))

            channel_nodes.append(g_node)

        # 6. 创建统一输出节点
        output_node = None
        if props.auto_output_file and out_dir:
            output_node = tree.nodes.new("CompositorNodeOutputFile")
            output_node.name = "IDP_统一输出"
            output_node.label = "IDP_统一输出"
            output_node.location = (rl.location.x + 800, rl.location.y)
            output_node.base_path = out_dir

            for i, ch in enumerate(active):
                slot_name = blend_name + "_" + ch["file_label"] + "_####"
                if i > 0:
                    output_node.file_slots.new(slot_name)
                output_node.file_slots[i].path = slot_name

                try:
                    links.new(channel_nodes[i].outputs[0], output_node.inputs[i])
                except Exception as e:
                    lbl = ch.get("label", "")
                    self.report({"WARNING"}, "连线失败 {}: {}".format(lbl, e))

        # 7. 生成后自动切换格式（从缓存恢复的状态）
        if props.auto_switch_format and output_node is not None:
            switch_fn = FORMAT_SWITCH_FUNCTIONS.get(props.output_format)
            if switch_fn:
                success = switch_fn()
                if success:
                    fmt_label = FORMAT_LABELS.get(props.output_format, "")
                    self.report({"INFO"}, "已自动切换输出格式: " + fmt_label)
                else:
                    self.report({"WARNING"}, "格式切换失败，请手动调整输出节点格式")

        result_payload = {
            "object_count": obj_count,
            "material_count": mat_count,
            "relative_dir": relative_dir,
            "output_dir": out_dir if props.auto_output_file else "",
            "has_output_node": bool(output_node),
            "active_channels": [ch["group_name"] for ch in active],
        }
        set_idpass_status(scene, "finished", "ID Pass 构建完成", result=result_payload)
        self.report({"INFO"}, "完成！物体:{} 材质:{} → {}/".format(obj_count, mat_count, relative_dir))
        vl.update()
        return {"FINISHED"}


# ============================================================
# UI面板
# ============================================================
class IDPASS_PT_MainPanel(bpy.types.Panel):
    bl_label = "ID 通道一键工具"
    bl_idname = "IDPASS_PT_MainPanel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "ID通道工具"

    def draw(self, context):
        layout = self.layout
        props = context.scene.id_pass_props

        box = layout.box()
        box.label(text="通道选择", icon="COLOR")
        col = box.column(align=True)
        col.prop(props, "enable_obj_pass")
        col.prop(props, "enable_mat_pass")
        col.prop(props, "enable_depth_pass")
        col.prop(props, "enable_white_model_pass")
        col.prop(props, "enable_denoise_pass")
        col.prop(props, "enable_line_art_pass")

        col.separator()
        col.prop(props, "use_constant_edge")
        col.prop(props, "color_seed")
        col.prop(props, "auto_output_file")

        # --- 生成后自动切换格式 ---
        col.separator()
        col.prop(props, "auto_switch_format")
        if props.auto_switch_format:
            sub = col.column(align=True)
            sub.prop(props, "output_format", text="格式选择")

        if not bpy.data.filepath:
            col.separator()
            col.label(text="⚠ 请先保存 .blend 文件", icon="ERROR")

        layout.separator()
        box = layout.box()
        box.scale_y = 2.0
        box.operator("idpass.build_all", icon="PLAY")

        if bpy.data.filepath:
            bn = get_blend_name()
            layout.label(text="输出: " + bn + "/", icon="FOLDER_REDIRECT")
            layout.label(text="双击节点组可展开内部", icon="INFO")


# ============================================================
# 场景加载回调 —— 从缓存恢复格式设置
# ============================================================
@bpy.app.handlers.persistent
def _on_blend_load(dummy):
    """每次打开 .blend 文件后，从插件目录缓存恢复用户的格式偏好"""
    cache = load_cache()
    scene = bpy.context.scene
    if hasattr(scene, "id_pass_props"):
        scene.id_pass_props.auto_switch_format = cache["auto_switch_format"]
        scene.id_pass_props.output_format = cache["output_format"]
        scene.id_pass_props.color_seed = cache["color_seed"]


# ============================================================
# 注册 / 反注册
# ============================================================
classes = (
    IDPassProperties,
    IDPASS_OT_BuildAll,
    IDPASS_PT_MainPanel,
)


def register():
    ensure_runtime_dirs()
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.id_pass_props = bpy.props.PointerProperty(type=IDPassProperties)
    # 注册时立即从缓存恢复
    cache = load_cache()
    try:
        bpy.context.scene.id_pass_props.auto_switch_format = cache["auto_switch_format"]
        bpy.context.scene.id_pass_props.output_format = cache["output_format"]
        bpy.context.scene.id_pass_props.color_seed = cache["color_seed"]
    except Exception:
        pass
    # 持久化 handler：每次加载新 .blend 时也恢复缓存
    if _on_blend_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_blend_load)


def unregister():
    if _on_blend_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_blend_load)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.id_pass_props


if __name__ == "__main__":
    register()
