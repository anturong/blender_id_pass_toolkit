bl_info = {
    "name": "ID通道一键生成",
    "author": "AI & Parametr Studio",
    "version": (3, 0, 14),
    "blender": (4, 2, 0),
    "location": "3D视图 > 侧边栏(N) > ID通道工具",
    "description": "物体ID/材质ID/深度/白模/降噪/线稿 一键生成（含操作日志）",
    "category": "Compositing",
}

import bpy
import os
import json

from .obj_id_handler import assign_color_id
from .mat_id_handler import assign_material_id
from .depth_id_handler import build_depth_group
from .white_model_handler import build_white_model_group
from .denoise_handler import build_denoise_group
from .line_art_handler import build_line_art_group
from .utils import (
    smart_create_node,
    find_socket,
    get_blend_name,
    build_colorize_group,
)
from . import logger

# ============================================================
# 插件缓存目录
# ============================================================
ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_FILE = os.path.join(ADDON_DIR, ".id_pass_cache.json")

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
        "pass_flags": [
            "use_pass_diffuse_direct", "use_pass_diffuse_indirect", "use_pass_diffuse_color",
            "use_pass_glossy_direct", "use_pass_glossy_indirect", "use_pass_glossy_color",
            "use_pass_transmission_direct", "use_pass_transmission_indirect", "use_pass_transmission_color",
            "use_pass_emit", "use_pass_environment",
        ],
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
        "pass_flags": [
            "use_pass_diffuse_direct", "use_pass_diffuse_indirect", "use_pass_diffuse_color",
            "use_pass_glossy_direct", "use_pass_glossy_indirect", "use_pass_glossy_color",
            "use_pass_transmission_direct", "use_pass_transmission_indirect", "use_pass_transmission_color",
            "use_pass_emit", "use_pass_environment",
        ],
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
        logger.exception_log("启用合成器节点失败")
        return None
    if not scene.node_tree:
        scene.node_tree = scene.render.node_tree
    return scene.node_tree


# ============================================================
# 统一清理函数（修复：同时清理 node_groups 残留）
# ============================================================
def cleanup_idpass_nodes(tree):
    """清理合成器树中的 IDP_ 前缀节点及引用注册节点组的节点，
    以及 bpy.data.node_groups 中对应的节点组残留（含 .001 等变体）"""
    import re

    if not tree:
        logger.warn("合成器树为空，跳过清理")
        return

    logger.section("清理旧节点与残留数据")
    removed_node_count = 0
    removed_group_names = set()

    # 1. 收集 CHANNEL_REGISTRY 中所有注册的节点组名（含 .NNN 变体）
    registered_base_names = {ch["group_name"] for ch in CHANNEL_REGISTRY}
    for ng in bpy.data.node_groups:
        for base in registered_base_names:
            if ng.name == base or re.match(re.escape(base) + r'\.\d+$', ng.name):
                removed_group_names.add(ng.name)
                break

    # 2. 移除合成器树中的 IDP_ 节点 及 引用注册节点组的非IDP_节点
    for n in list(tree.nodes):
        should_remove = False
        if n.name.startswith("IDP_"):
            should_remove = True
        elif n.type == 'GROUP':
            ng = getattr(n, 'node_tree', None) or getattr(n, 'group', None)
            if ng and ng.name in removed_group_names:
                should_remove = True

        if should_remove:
            for attr in ("node_tree", "group"):
                ng = getattr(n, attr, None)
                if ng and isinstance(ng, bpy.types.NodeTree):
                    removed_group_names.add(ng.name)
            logger.cleanup_log(f"合成器节点 '{n.name}' (标签: {n.label})", "移除")
            tree.nodes.remove(n)
            removed_node_count += 1

    # 3. 逐个移除节点组
    removed_group_count = 0
    for gname in removed_group_names:
        ng = bpy.data.node_groups.get(gname)
        if ng:
            user_count = ng.users
            try:
                bpy.data.node_groups.remove(ng, do_unlink=True)
                logger.cleanup_log(
                    f"节点组 '{gname}' (原有 {user_count} 个引用)", "删除",
                )
                removed_group_count += 1
            except Exception as e:
                logger.error(f"删除节点组 '{gname}' 失败: {e}")

    logger.info(
        f"清理完成: 移除 {removed_node_count} 个合成器节点, "
        f"删除 {removed_group_count} 个节点组"
    )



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
        logger.error("未找到 IDP_统一输出 节点，无法切换格式")
        return False
    n.format.file_format = "OPEN_EXR"
    n.format.exr_codec = "NONE"
    n.format.color_depth = "32"
    if hasattr(n.format, "quality"):
        n.format.quality = 100
    logger.success("输出格式已切换: 单层EXR | 无压缩 | 32bit Float")
    return True


def switch_format_to_exr_multilayer_zip():
    """多层 EXR | 无压缩 | 32bit Float"""
    n = _get_output_node()
    if n is None:
        logger.error("未找到 IDP_统一输出 节点，无法切换格式")
        return False
    n.format.file_format = "OPEN_EXR_MULTILAYER"
    n.format.exr_codec = "NONE"
    n.format.color_depth = "32"
    if hasattr(n.format, "quality"):
        n.format.quality = 100
    logger.success("输出格式已切换: 多层EXR | 无压缩 | 32bit Float")
    return True


def switch_format_to_png():
    """PNG | 无压缩 | 16bit"""
    n = _get_output_node()
    if n is None:
        logger.error("未找到 IDP_统一输出 节点，无法切换格式")
        return False
    n.format.file_format = "PNG"
    n.format.compression = 0
    n.format.color_depth = "16"
    if hasattr(n.format, "quality"):
        n.format.quality = 100
    logger.success("输出格式已切换: PNG | 无压缩 | 16bit")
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
            logger.warn(f"读取缓存失败，使用默认值: {e}")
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
        logger.warn(f"写入缓存失败: {e}")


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
    auto_switch_format: bpy.props.BoolProperty(
        name="生成后自动切换格式",
        description="构建完成后自动将输出节点切换为所选格式",
        default=False,
        update=_on_format_prop_changed,
    )
    output_format: bpy.props.EnumProperty(
        name="输出格式",
        description="选择输出节点的图像格式",
        items=[
            ("EXR_DWAA", "单层EXR | 无压缩 | 32bit Float", "单层 EXR，32 位全浮点，无压缩"),
            ("EXR_MULTILAYER_ZIP", "多层EXR | 无压缩 | 32bit Float", "多层 EXR，32 位全浮点，无压缩，适合分层合成"),
            ("PNG_HD", "PNG | 无压缩 | 16bit", "PNG 无压缩输出，16 位色深"),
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
        # ─── 开始日志会话 ───
        log_path = logger.start_session()
        if log_path:
            logger.info(f"日志文件已创建: {log_path}")
        else:
            logger.warn("日志文件创建失败，后续操作不会被记录")

        scene = context.scene
        props = scene.id_pass_props
        vl = context.view_layer

        # ─── 环境信息 ───
        logger.section("环境信息")
        logger.info(f"Blender 版本: {bpy.app.version_string}")
        logger.info(f"工程文件: {bpy.data.filepath or '(未保存)'}")
        logger.info(f"渲染引擎: {scene.render.engine}")
        logger.info(f"合成器已启用: {scene.use_nodes}")

        # ─── 用户选择 ───
        logger.section("用户选择")
        active = []
        flag_map = {
            0: props.enable_obj_pass,
            1: props.enable_mat_pass,
            2: props.enable_depth_pass,
            3: props.enable_white_model_pass,
            4: props.enable_denoise_pass,
            5: props.enable_line_art_pass,
        }
        for i, ch in enumerate(CHANNEL_REGISTRY):
            enabled = flag_map.get(i, False)
            mark = "✓ 已启用" if enabled else "✗ 未启用"
            logger.info(f"{ch['label']}: {mark}")
            if enabled:
                active.append(ch)

        logger.info(f"硬化边缘: {'✓' if props.use_constant_edge else '✗'}")
        logger.info(f"颜色种子: \"{props.color_seed}\"")
        logger.info(f"自动输出文件: {'✓' if props.auto_output_file else '✗'}")
        logger.info(f"自动切换格式: {'✓' if props.auto_switch_format else '✗'}")
        if props.auto_switch_format:
            logger.info(f"目标格式: {FORMAT_LABELS.get(props.output_format, '')}")

        if not active:
            logger.error("未勾选任何通道，操作取消")
            logger.end_session("❌ 操作取消：请至少勾选一个通道")
            self.report({"WARNING"}, "请至少勾选一个选项！")
            return {"CANCELLED"}

        # ─── 步骤 1：分配 ID ───
        logger.step(1, 8, "分配编号",
            "给每个物体/材质分配一个独一无二的编号。\n"
            "渲染时，这些编号会被转成不同颜色，方便在后期软件中分区选色。")
        obj_count = mat_count = 0
        for ch in active:
            id_type = ch.get("id_type")
            if not id_type:
                continue
            assigner = ID_DISPATCH.get(id_type)
            if assigner:
                try:
                    count = assigner()
                    if id_type == "color_id":
                        obj_count = count
                        logger.success(f"已为 {count} 个网格物体分配色彩ID (pass_index)")
                    elif id_type == "material_id":
                        mat_count = count
                        logger.success(f"已为 {count} 种材质分配材质ID (pass_index)")
                except Exception:
                    logger.exception_log(f"分配 {id_type} 时出错")

        if obj_count == 0 and mat_count == 0:
            need_id = [ch["label"] for ch in active if ch.get("id_type")]
            if need_id:
                logger.warn(f"以下通道需要分配ID但未找到目标: {', '.join(need_id)}")

        # ─── 步骤 2：开启渲染层通道 ───
        logger.step(2, 8, "开启渲染层通道",
            "告诉 Blender 在渲染时额外输出这些\"层\"的数据，\n"
            "比如物体编号、深度、法线方向等，不开启的话后面拿不到数据。")
        for ch in active:
            if ch.get("required_passes"):
                for pass_flag in ch["required_passes"]:
                    try:
                        old_val = getattr(vl, pass_flag, None)
                        setattr(vl, pass_flag, True)
                        logger.detail(f"{pass_flag}: {old_val} → True")
                    except Exception as e:
                        logger.warn(f"无法开启通道 {pass_flag}: {e}")
            if "pass_flags" in ch:
                for flag in ch["pass_flags"]:
                    try:
                        old_val = getattr(vl, flag, None)
                        setattr(vl, flag, True)
                        logger.detail(f"{flag}: {old_val} → True")
                    except Exception as e:
                        logger.warn(f"无法开启通道 {flag}: {e}")
            if "cycles_flags" in ch:
                for flag in ch["cycles_flags"]:
                    try:
                        old_val = getattr(vl.cycles, flag, None)
                        setattr(vl.cycles, flag, True)
                        logger.detail(f"cycles.{flag}: {old_val} → True")
                    except Exception as e:
                        logger.warn(f"无法开启 cycles 通道 {flag}: {e}")
        logger.success("渲染层通道已开启")

        # ─── 步骤 3：输出目录 ───
        logger.step(3, 8, "准备输出目录",
            "渲染结果会保存到这个文件夹里。\n"
            "如果工程没保存过，会使用默认位置。")
        blend_name = get_blend_name()
        if blend_name == "untitled":
            blend_name = "ID_Channel_Output"
            relative_dir = "//ID_Channel_Output"
            logger.warn("工程未保存，输出目录使用默认名称: ID_Channel_Output")
        else:
            relative_dir = "//" + blend_name

        out_dir = bpy.path.abspath(relative_dir)
        out_dir_ok = True
        if props.auto_output_file:
            if not out_dir:
                logger.error("无法解析输出路径，请先保存 .blend 文件！")
                out_dir_ok = False
            else:
                logger.info(f"目标输出目录: {out_dir}")
                if not os.path.exists(out_dir):
                    try:
                        os.makedirs(out_dir, exist_ok=True)
                        logger.success(f"已创建输出目录: {out_dir}")
                    except Exception as e:
                        logger.warn(f"无法在原始位置创建目录: {e}")
                        user_dir = os.path.expanduser("~/ID_Channel_Output")
                        try:
                            os.makedirs(user_dir, exist_ok=True)
                            out_dir = user_dir
                            logger.warn(f"已改用用户目录: {user_dir}")
                        except Exception as e2:
                            logger.error(f"创建目录失败: {e2}")
                            out_dir_ok = False
        else:
            logger.info("未启用自动输出文件，跳过目录创建")
            out_dir_ok = False

        if not out_dir_ok and props.auto_output_file:
            logger.end_session("❌ 操作失败：无法创建输出目录")
            self.report({"ERROR"}, "创建输出目录失败，请检查权限或先保存文件！")
            return {"CANCELLED"}

        # ─── 步骤 4：获取合成器树 ───
        logger.step(4, 8, "初始化合成器",
            "合成器是 Blender 用来后期处理渲染结果的节点编辑器。\n"
            "插件会在里面自动搭建节点网络。")
        tree = get_compositor_tree(context)
        if not tree:
            logger.error("无法获取合成器树！")
            logger.end_session("❌ 操作失败：无法获取合成器树")
            self.report({"ERROR"}, "无法获取合成器树！请先到合成器启用 Use Nodes。")
            return {"CANCELLED"}
        logger.success(f"合成器树已就绪，现有 {len(tree.nodes)} 个节点")

        # ─── 步骤 5：清理旧节点 ───
        logger.step(5, 8, "清理旧节点与残留数据",
            "如果之前已经生成过，需要先把旧的节点和节点组删干净，\n"
            "否则会造成冲突或引用错误。")
        cleanup_idpass_nodes(tree)

        nodes = tree.nodes
        links = tree.links

        # ─── 查找/创建渲染层节点 ───
        logger.section("查找渲染层节点")
        rl = next((n for n in nodes if n.type == "R_LAYERS"), None)
        if not rl:
            logger.info("未找到渲染层节点，正在创建...")
            rl = smart_create_node(tree, ["CompositorNodeRLayers"], "渲染层")
            if not rl:
                logger.error("无法创建渲染层节点！")
                logger.end_session("❌ 操作失败：无法创建渲染层节点")
                self.report({"ERROR"}, "无法创建渲染层节点！")
                return {"CANCELLED"}
            logger.success(f"已创建渲染层节点: {rl.name}")
        else:
            logger.info(f"使用现有渲染层节点: {rl.name} (层: {rl.layer})")

        # 打印渲染层可用输出
        logger.detail("渲染层可用输出通道:")
        for out in rl.outputs:
            if out.enabled:
                logger.detail(f"  ✓ {out.name} ({out.type})")

        # ─── 步骤 6：逐通道构建 ───
        logger.step(6, 8, "构建通道节点组",
            "为每个勾选的通道创建一个节点组，\n"
            "节点组内部的节点会把原始数据转成可视的颜色。")
        channel_nodes = []
        build_errors = []

        for ch in active:
            ch_label = ch["label"]
            ch_group_name = ch["group_name"]
            logger.section(f"通道: {ch_label} (组名: {ch_group_name})")

            # 构建节点组
            build_fn = ch.get("build_fn", build_colorize_group)
            try:
                if ch.get("id_type"):
                    group = build_fn(ch_group_name, props.use_constant_edge, props.color_seed)
                else:
                    group = build_fn(ch_group_name, props.use_constant_edge)
            except Exception:
                logger.exception_log(f"构建节点组 '{ch_group_name}' 时出错")
                build_errors.append(ch_label)
                continue

            if not group:
                logger.error(f"节点组构建返回 None: {ch_label}")
                build_errors.append(ch_label)
                continue

            logger.success(f"节点组 '{ch_group_name}' 构建完成 "
                          f"(内部 {len(group.nodes)} 个节点, "
                          f"{len(group.links)} 条连线)")

            # 创建合成器中的组节点
            g_node = smart_create_node(tree, ["CompositorNodeGroup", "NodeGroup"], ch_label)
            if not g_node:
                logger.error(f"无法创建合成器组节点: {ch_label}")
                build_errors.append(ch_label)
                continue

            for attr in ["node_tree", "group"]:
                try:
                    setattr(g_node, attr, group)
                    break
                except (AttributeError, TypeError):
                    pass

            g_node.name = "IDP_" + ch_group_name
            g_node.label = ch_label
            g_node.location = (rl.location.x + 400, rl.location.y + ch["y_offset"])
            g_node.width = 260
            logger.detail(f"组节点已放置: 位置=({g_node.location.x}, {g_node.location.y})")

            # 连线
            link_count = 0
            link_fail = 0

            if "connections" in ch:
                # 白模/降噪等复杂连线
                logger.detail(f"使用复杂连线模式 ({len(ch['connections'])} 条连线)")
                for ci, conn in enumerate(ch["connections"]):
                    rl_out = find_socket(rl, conn["rl_kw"], is_output=True)
                    g_in = find_socket(g_node, conn["in_kw"], is_output=False)

                    rl_name = rl_out.name if rl_out else f"未找到(关键词={conn['rl_kw']})"
                    g_name = g_in.name if g_in else f"未找到(关键词={conn['in_kw']})"

                    if rl_out and g_in:
                        try:
                            links.new(rl_out, g_in)
                            logger.link_log(rl.name, rl_name, g_node.name, g_name, ok=True)
                            link_count += 1
                        except Exception as e:
                            logger.link_log(rl.name, rl_name, g_node.name, g_name, ok=False)
                            logger.detail(f"         原因: {e}")
                            link_fail += 1
                    else:
                        missing = []
                        if not rl_out:
                            missing.append(f"渲染层输出(关键词={conn['rl_kw']})")
                        if not g_in:
                            missing.append(f"组输入(关键词={conn['in_kw']})")
                        logger.warn(f"连线 #{ci+1} 跳过: 未找到 {', '.join(missing)}")
                        link_fail += 1
            else:
                # 简单连线 (ID/深度/线稿)
                rl_out = find_socket(rl, ch["rl_keywords"], is_output=True)
                g_in = find_socket(g_node, ch["in_keywords"], is_output=False)

                rl_name = rl_out.name if rl_out else f"未找到(关键词={ch['rl_keywords']})"
                g_name = g_in.name if g_in else f"未找到(关键词={ch['in_keywords']})"

                if rl_out and g_in:
                    try:
                        links.new(rl_out, g_in)
                        logger.link_log(rl.name, rl_name, g_node.name, g_name, ok=True)
                        link_count += 1
                    except Exception as e:
                        logger.link_log(rl.name, rl_name, g_node.name, g_name, ok=False)
                        logger.detail(f"         原因: {e}")
                        link_fail += 1
                else:
                    missing = []
                    if not rl_out:
                        missing.append(f"渲染层输出(关键词={ch['rl_keywords']})")
                    if not g_in:
                        missing.append(f"组输入(关键词={ch['in_keywords']})")
                    logger.warn(f"连线跳过: 未找到 {', '.join(missing)}")
                    link_fail += 1

            logger.info(f"连线结果: 成功 {link_count}, 失败/跳过 {link_fail}")
            channel_nodes.append(g_node)

        if build_errors:
            logger.warn(f"以下通道构建失败: {', '.join(build_errors)}")

        if not channel_nodes:
            logger.error("所有通道构建均失败，无法继续")
            logger.end_session("❌ 操作失败：所有通道构建均失败")
            self.report({"ERROR"}, "所有通道构建失败！")
            return {"CANCELLED"}

        # ─── 步骤 7：创建统一输出节点 ───
        logger.step(7, 8, "创建文件输出节点",
            "这个节点负责把各通道的渲染结果保存为图片文件。\n"
            "每个通道会单独存成一张图，互不干扰。")
        output_node = None
        if props.auto_output_file and out_dir_ok:
            output_node = tree.nodes.new("CompositorNodeOutputFile")
            output_node.name = "IDP_统一输出"
            output_node.label = "IDP_统一输出"
            output_node.location = (rl.location.x + 800, rl.location.y)
            output_node.base_path = out_dir
            logger.build_log(f"文件输出节点 (路径: {out_dir})")
            logger.detail(f"节点位置: ({output_node.location.x}, {output_node.location.y})")

            for i, ch in enumerate(active):
                if ch["label"] in build_errors:
                    continue
                slot_name = blend_name + "_" + ch["file_label"] + "_####"
                if i > 0:
                    try:
                        output_node.file_slots.new(slot_name)
                    except Exception as e:
                        logger.warn(f"创建输出槽 '{slot_name}' 失败: {e}")
                        continue
                try:
                    output_node.file_slots[i].path = slot_name
                except Exception as e:
                    logger.warn(f"设置输出槽路径 '{slot_name}' 失败: {e}")
                logger.detail(f"输出槽 [{i}]: {slot_name}")

            # 连接通道到输出节点
            out_link_ok = 0
            out_link_fail = 0
            slot_idx = 0
            for i, ch in enumerate(active):
                if ch["label"] in build_errors:
                    continue
                if slot_idx < len(channel_nodes):
                    try:
                        links.new(channel_nodes[slot_idx].outputs[0], output_node.inputs[slot_idx])
                        logger.link_log(
                            channel_nodes[slot_idx].name, "输出[0]",
                            output_node.name, f"输入[{slot_idx}]",
                            ok=True,
                        )
                        out_link_ok += 1
                    except Exception as e:
                        logger.link_log(
                            channel_nodes[slot_idx].name, "输出[0]",
                            output_node.name, f"输入[{slot_idx}]",
                            ok=False,
                        )
                        logger.detail(f"         原因: {e}")
                        out_link_fail += 1
                slot_idx += 1
            logger.info(f"输出连线: 成功 {out_link_ok}, 失败 {out_link_fail}")
        else:
            logger.info("未启用自动输出或目录无效，跳过文件输出节点创建")

        # ─── 步骤 8：格式切换 ───
        logger.step(8, 8, "输出格式设置",
            "根据用户选择，把输出图片格式设为 EXR 或 PNG。\n"
            "EXR 适合后期合成（保留更多亮度信息），PNG 适合直接查看。")
        if props.auto_switch_format and output_node is not None:
            switch_fn = FORMAT_SWITCH_FUNCTIONS.get(props.output_format)
            if switch_fn:
                try:
                    success = switch_fn()
                    if success:
                        fmt_label = FORMAT_LABELS.get(props.output_format, "")
                        logger.success(f"格式自动切换完成: {fmt_label}")
                    else:
                        logger.warn("格式切换函数返回失败")
                except Exception:
                    logger.exception_log("格式切换时出错")
            else:
                logger.warn(f"未知的格式选项: {props.output_format}")
        elif not props.auto_switch_format:
            logger.info("未启用自动切换格式，保持默认")

        # ─── 最终汇总 ───
        logger.section("最终统计")
        logger.info(f"物体数: {obj_count}")
        logger.info(f"材质数: {mat_count}")
        logger.info(f"成功构建通道: {len(channel_nodes)}")
        if build_errors:
            logger.warn(f"失败通道: {', '.join(build_errors)}")
        logger.info(f"输出目录: {relative_dir}")

        summary = (
            f"✅ 完成！物体:{obj_count} 材质:{mat_count} → {relative_dir}/\n"
            f"成功通道: {len(channel_nodes)}, 失败: {len(build_errors)}"
        )
        logger.end_session(summary)

        self.report({"INFO"}, f"完成！物体:{obj_count} 材质:{mat_count} → {relative_dir}/")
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

        # --- 日志路径提示 ---
        log_dir = logger.get_log_dir()
        if log_dir and os.path.isdir(log_dir):
            col.separator()
            col.label(text=f"📋 日志目录: {log_dir}", icon="TEXT")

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
