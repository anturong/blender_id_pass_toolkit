"""
Blender 4.x / 5.x 合成器兼容层
所有节点创建与属性设置差异集中在这里，各 handler 只调用本模块，
避免在业务代码里散落版本判断。

经 Blender 5.2.5 LTS 实测确认的差异：
  - CompositorNodeMixRGB 已移除 -> ShaderNodeMixRGB（socket 结构一致）
  - CompositorNodeValToRGB 已移除 -> ShaderNodeValToRGB
  - CompositorNodeInvert: 属性 invert_rgb/invert_alpha -> inputs[2]/[3]
  - CompositorNodeDenoise: 属性 prefilter/use_hdr -> inputs[4]/[3]
  - CompositorNodeFilter: 属性 filter_type -> inputs[2]（MENU）
  - Denoise 的 Normal/Albedo 输入顺序在 5.x 互换
  - scene.node_tree -> scene.compositing_node_group
  - OutputFile: file_slots -> file_output_items + format.media_type
"""
import bpy

IS_V5 = bpy.app.version >= (5, 0, 0)


# ============================================================
# 节点类型名
# ============================================================
def mix_type():
    return "ShaderNodeMixRGB" if IS_V5 else "CompositorNodeMixRGB"


def ramp_type():
    return "ShaderNodeValToRGB" if IS_V5 else "CompositorNodeValToRGB"


# ============================================================
# 混合节点（MULTIPLY / ADD / MIX）
# ============================================================
def new_mix(tree, blend_type="MIX"):
    """创建混合节点。4.x/5.x 的 socket 结构一致：[0]Fac [1]Color1 [2]Color2，输出[0]=Color"""
    n = tree.nodes.new(mix_type())
    n.blend_type = blend_type
    n.use_alpha = False
    n.use_clamp = False
    n.inputs[0].default_value = 1.0
    return n


# ============================================================
# 反相节点
# ============================================================
def new_invert(tree, factor=None, invert_color=True, invert_alpha=False):
    n = tree.nodes.new("CompositorNodeInvert")
    if IS_V5:
        # [0]Color [1]Factor [2]Invert Color [3]Invert Alpha
        if factor is not None:
            n.inputs[1].default_value = factor
        n.inputs[2].default_value = invert_color
        n.inputs[3].default_value = invert_alpha
    else:
        n.invert_rgb = invert_color
        n.invert_alpha = invert_alpha
        if factor is not None:
            n.inputs[0].default_value = factor
    return n


def invert_color_socket(n):
    """接收颜色的输入 socket（4.x 为 inputs[1]，5.x 为 inputs[0]）"""
    return n.inputs[0] if IS_V5 else n.inputs[1]


def invert_factor_socket(n):
    return n.inputs[1] if IS_V5 else n.inputs[0]


# ============================================================
# 降噪节点
# ============================================================
def new_denoise(tree, prefilter="Accurate", use_hdr=True):
    n = tree.nodes.new("CompositorNodeDenoise")
    if IS_V5:
        # [0]Image [1]Albedo [2]Normal [3]HDR [4]Prefilter [5]Quality
        n.inputs[3].default_value = use_hdr
        n.inputs[4].default_value = prefilter
    else:
        n.use_hdr = use_hdr
        n.prefilter = prefilter.upper()
    return n


def denoise_socket(n, which):
    """返回降噪节点的指定输入 socket。
    which: 'image' | 'normal' | 'albedo'（自动处理 4.x/5.x 的 Normal/Albedo 顺序差异）"""
    if IS_V5:
        return {"image": n.inputs[0], "albedo": n.inputs[1], "normal": n.inputs[2]}[which]
    return {"image": n.inputs[0], "normal": n.inputs[1], "albedo": n.inputs[2]}[which]


# ============================================================
# 滤镜节点
# ============================================================
def new_filter(tree, filter_type="Sobel"):
    n = tree.nodes.new("CompositorNodeFilter")
    if IS_V5:
        # [0]Image [1]Factor [2]Type(MENU)
        n.inputs[2].default_value = filter_type
    else:
        n.filter_type = filter_type.upper()
    return n


def filter_image_socket(n):
    """接收图像的输入 socket（4.x 为 inputs[1]，5.x 为 inputs[0]）"""
    return n.inputs[0] if IS_V5 else n.inputs[1]


def filter_factor_socket(n):
    return n.inputs[1] if IS_V5 else n.inputs[0]


# ============================================================
# 合成器树获取
# ============================================================
def get_compositor_tree(scene):
    """获取当前场景的合成器节点树。5.x 用 compositing_node_group。"""
    if IS_V5:
        tree = getattr(scene, "compositing_node_group", None)
        if tree is None:
            tree = bpy.data.node_groups.new("Compositor Nodes", "CompositorNodeTree")
            scene.compositing_node_group = tree
        return tree
    # 4.x
    try:
        if not scene.use_nodes:
            scene.use_nodes = True
    except Exception:
        return None
    if not scene.node_tree:
        scene.node_tree = scene.render.node_tree
    return scene.node_tree


# ============================================================
# 输出节点
# ============================================================
def new_output_file(tree):
    n = tree.nodes.new("CompositorNodeOutputFile")
    if IS_V5:
        # 关键：默认 media_type 是多层 EXR，会锁死 file_format，必须切到单图模式
        n.format.media_type = "IMAGE"
    return n


def add_output_slot(node, name):
    """为输出节点添加一个输出接口（每接口写一个文件）。
    4.x 用 file_slots.new；5.x 用 file_output_items.new(socket_type, name)。"""
    if IS_V5:
        node.file_output_items.new("RGBA", name)
    else:
        node.file_slots.new(name)


def fill_output_slots(node, slot_names, out_dir, filename_prefix):
    """按顺序建立输出槽并设置目录/命名。返回实际建立的槽数。
    slot_names: 每个通道对应的文件标签（如 '色彩ID'）"""
    if IS_V5:
        node.directory = out_dir
        node.file_name = filename_prefix
        for nm in slot_names:
            node.file_output_items.new("RGBA", nm)
        return len(slot_names)
    # 4.x：节点默认自带 1 个 file_slot，先清空再按名字重建
    node.base_path = out_dir
    try:
        while len(node.file_slots) > 0:
            node.file_slots.remove(node.file_slots[0])
    except Exception:
        pass
    ok = 0
    for i, nm in enumerate(slot_names):
        try:
            if i == 0:
                s = node.file_slots.new(nm + "_####")
            else:
                s = node.file_slots.new(nm + "_####")
            ok += 1
        except Exception:
            pass
    return ok


def set_output_destination(node, out_dir, filename_prefix):
    """设置输出目录与文件名前缀。"""
    if IS_V5:
        node.directory = out_dir
        node.file_name = filename_prefix
    else:
        node.base_path = out_dir
        # 4.x 的 file_slots[i].path 在调用处单独设置


def set_output_format(node, fmt):
    """fmt: 'EXR_DWAA' | 'EXR_MULTILAYER_ZIP' | 'PNG_HD'"""
    n = node
    if IS_V5:
        if fmt == "PNG_HD":
            n.format.media_type = "IMAGE"
            n.format.file_format = "PNG"
            n.format.color_depth = "16"
            n.format.compression = 0
        elif fmt == "EXR_MULTILAYER_ZIP":
            n.format.media_type = "MULTI_LAYER_IMAGE"
            n.format.file_format = "OPEN_EXR_MULTILAYER"
            n.format.color_depth = "32"
            n.format.exr_codec = "NONE"
        else:  # EXR_DWAA = 单层 EXR 32bit
            n.format.media_type = "IMAGE"
            n.format.file_format = "OPEN_EXR"
            n.format.color_depth = "32"
            n.format.exr_codec = "NONE"
        # 让所有输出项跟随节点格式
        for it in getattr(n, "file_output_items", []):
            try:
                it.override_node_format = False
            except Exception:
                pass
    else:
        if fmt == "PNG_HD":
            n.format.file_format = "PNG"
            n.format.compression = 0
            n.format.color_depth = "16"
        elif fmt == "EXR_MULTILAYER_ZIP":
            n.format.file_format = "OPEN_EXR_MULTILAYER"
            n.format.exr_codec = "NONE"
            n.format.color_depth = "32"
        else:
            n.format.file_format = "OPEN_EXR"
            n.format.exr_codec = "NONE"
            n.format.color_depth = "32"
    return True
