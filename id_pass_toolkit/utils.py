import bpy
import os
import random
import colorsys
import hashlib

from .compat import ramp_type


def adjust_saturation(rgba, factor=0.5):
    r, g, b, a = rgba
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    s *= factor
    return (*colorsys.hsv_to_rgb(h, s, v), a)


def generate_distinct_hsv_colors(
    count,
    saturation_range=(0.65, 1.0),
    value_range=(0.5, 1.0),
    seed_key="id_pass_default",
):
    """生成尽量分散且不重复的 HSV 颜色。"""
    if count <= 0:
        return []
    seed_bytes = hashlib.sha256(seed_key.encode("utf-8")).digest()[:8]
    rng = random.Random(int.from_bytes(seed_bytes, "big"))
    golden_ratio = 0.618033988749895
    start_hue = rng.random()
    used_keys = set()
    colors = []
    attempts = 0
    max_attempts = max(count * 20, 100)

    while len(colors) < count and attempts < max_attempts:
        idx = len(colors)
        hue = (start_hue + idx * golden_ratio) % 1.0
        sat = rng.uniform(*saturation_range)
        val = rng.uniform(*value_range)

        # 用量化后的 HSV 作为去重键，避免生成过于接近的重复色。
        key = (round(hue, 4), round(sat, 4), round(val, 4))
        if key not in used_keys:
            used_keys.add(key)
            r, g, b = colorsys.hsv_to_rgb(hue, sat, val)
            colors.append((r, g, b, 1.0))
        attempts += 1

    # 极端情况下补齐，仍保持 HSV 的随机饱和度与明度范围。
    while len(colors) < count:
        hue = (start_hue + len(colors) * golden_ratio) % 1.0
        sat_span = saturation_range[1] - saturation_range[0]
        val_span = value_range[1] - value_range[0]
        sat = saturation_range[0] + sat_span * ((len(colors) * 0.37) % 1.0)
        val = value_range[0] + val_span * ((len(colors) * 0.53) % 1.0)
        r, g, b = colorsys.hsv_to_rgb(hue, sat, val)
        colors.append((r, g, b, 1.0))

    return colors


def apply_magic_colors_to_ramp(ramp_node, use_constant, seed_key="id_pass_default"):
    ramp = ramp_node.color_ramp
    ramp.color_mode = 'RGB'
    ramp.interpolation = 'CONSTANT' if use_constant else 'LINEAR'
    elements = ramp.elements
    middle_count = 27

    final_colors = [(1.0, 1.0, 1.0, 1.0)]
    final_colors.extend(
        generate_distinct_hsv_colors(
            middle_count,
            saturation_range=(0.65, 1.0),
            value_range=(0.5, 1.0),
            seed_key=seed_key,
        )
    )
    final_colors.append((0.0, 0.0, 0.0, 1.0))

    while len(elements) > 1:
        elements.remove(elements[-1])

    for i, c in enumerate(final_colors):
        pos = i / (len(final_colors) - 1)
        if i == 0:
            elements[0].position = pos
            elements[0].color = c
        else:
            elements.new(pos).color = c


def smart_create_node(tree, candidates, label="Node"):
    for node_type in candidates:
        try:
            node = tree.nodes.new(type=node_type)
            if node:
                return node
        except Exception:
            continue
    print(f"[ID Pass] 警告: 无法创建 '{label}', 候选: {candidates}")
    return None


def _normalize(text):
    """归一化 socket 名称：小写并去掉空格/下划线/括号内容，便于跨版本匹配。
    例：'Diffuse Direct' / 'DiffDir' / 'Diff Dir' 归一化后都能互相命中。"""
    import re as _re
    t = text.lower()
    t = _re.sub(r'[\(（【\[].*?[\)）】\]]', '', t)  # 去括号内容
    t = _re.sub(r'[\s_\-]', '', t)                   # 去空格/下划线/连字符
    return t


def find_socket(node, keywords, is_output=True):
    """按关键词匹配 socket。兼容 Blender 4.x（如 'DiffDir'）与
    5.x（如 'Diffuse Direct'）两种命名。"""
    sockets = node.outputs if is_output else node.inputs
    if not sockets:
        return None
    # 第一轮：原始包含匹配（快且保真）
    for kw in keywords:
        for s in sockets:
            if kw.lower() in s.name.lower() or kw.lower() in s.identifier.lower():
                return s
    # 第二轮：归一化匹配（去掉空格等差异）
    norm_kws = [_normalize(kw) for kw in keywords]
    for s in sockets:
        sname = _normalize(s.name)
        sid = _normalize(s.identifier)
        for nk in norm_kws:
            if not nk:
                continue
            if nk in sname or nk in sid or sname in nk or sid in nk:
                return s
    return None


def get_or_create_node_group(name):
    """
    获取或创建节点组。
    修复：如果获取到旧组，必须清理其内部节点和接口，
    防止接口（interface sockets）不断累积。
    """
    store = bpy.data.node_groups
    g = store.get(name)
    if g:
        # 清除所有内部节点
        for n in list(g.nodes):
            g.nodes.remove(n)

        # 清除所有接口（关键！否则输入/输出会不断累积）
        if hasattr(g, 'interface'):
            for item in list(g.interface.items_tree):
                try:
                    g.interface.remove(item)
                except Exception:
                    pass

        return g

    # 优先合成器类型（5.x 必须显式指定），再退回通用
    for gtype in ['CompositorNodeTree', 'NodeTree', '']:
        try:
            return store.new(name, type=gtype)
        except Exception:
            continue
    print(f"[ID Pass] 错误: 无法创建节点组 '{name}'")
    return None


def setup_file_output(out_node, out_dir, filename, file_format='PNG'):
    """
    路径设置：自动适配4.x/5.x API
    格式设置：根据选择自动配置PNG/EXR参数
    """
    path_ok = False
    if hasattr(out_node, 'base_path'):
        try:
            out_node.base_path = out_dir
            if hasattr(out_node, 'file_slots') and len(out_node.file_slots) > 0:
                out_node.file_slots[0].path = filename
            path_ok = True
        except Exception:
            pass

    if not path_ok:
        try:
            out_node.directory = out_dir
            out_node.file_name = filename
            path_ok = True
        except Exception:
            pass

    if not path_ok:
        try:
            full = os.path.join(out_dir, filename)
            setattr(out_node, 'filepath', full)
            path_ok = True
        except Exception:
            pass

    if not path_ok:
        print("[ID Pass] 错误: 所有路径设置策略失败")
        return False

    try:
        fmt = out_node.format
        fmt.color_mode = 'RGBA'
        if file_format.upper() == 'EXR':
            if hasattr(fmt, 'quality'):
                fmt.quality = 100
            fmt.color_depth = '32'
            fmt.file_format = 'OPEN_EXR_MULTILAYER'
            fmt.exr_codec = 'NONE'
            fmt.use_exr_interleave = True
            print("[ID Pass] 格式: EXR / 32bit Float / No Compression / RGBA ✓")
        else:
            if hasattr(fmt, 'quality'):
                fmt.quality = 100
            if hasattr(fmt, 'compression'):
                fmt.compression = 0
            fmt.color_depth = '16'
            fmt.file_format = 'PNG'
            print("[ID Pass] 格式: PNG / 16bit / No Compression / RGBA ✓")
    except Exception as e:
        print(f"[ID Pass] 格式设置失败: {e}")
        return False

    return True


def get_blend_name():
    fp = bpy.data.filepath
    if fp:
        name = os.path.splitext(os.path.basename(fp))[0]
        if name:
            return name
    return "untitled"


def build_colorize_group(group_name, use_constant, user_seed=""):
    group = get_or_create_node_group(group_name)
    if not group:
        return None

    # 防御性清理：确保旧组的接口不会累积
    # （get_or_create_node_group 已经清理了节点，这里额外确认接口）
    if hasattr(group, 'interface'):
        for item in list(group.interface.items_tree):
            try:
                group.interface.remove(item)
            except Exception:
                pass

    gn = group.nodes
    gl = group.links

    g_in = smart_create_node(group, ['NodeGroupInput'], f"{group_name}_In")
    g_out = smart_create_node(group, ['NodeGroupOutput'], f"{group_name}_Out")
    if not g_in or not g_out:
        return None

    iface_ok = False
    try:
        iface = group.interface
        iface.new_socket("Value", in_out='INPUT', socket_type='NodeSocketFloat')
        iface.new_socket("Color", in_out='OUTPUT', socket_type='NodeSocketColor')
        iface_ok = True
    except (AttributeError, TypeError):
        pass
    if not iface_ok:
        try:
            g_in.outputs.new('NodeSocketFloat', 'Value')
            g_out.inputs.new('NodeSocketColor', 'Color')
        except Exception:
            pass

    norm = smart_create_node(group, ['CompositorNodeNormalize'], f"{group_name}_Norm")
    ramp = smart_create_node(group, [
        ramp_type(),
        'CompositorNodeValToRGB',
        'FunctionNodeColorRamp',
        'FunctionNodeValToRGB',
        'ShaderNodeValToRGB',
    ], f"{group_name}_Ramp")
    if not ramp:
        return None

    seed_key = f"{user_seed}:{group_name}" if user_seed else group_name
    apply_magic_colors_to_ramp(ramp, use_constant, seed_key=seed_key)

    try:
        gl.new(g_in.outputs[0], norm.inputs[0])
        gl.new(norm.outputs[0], ramp.inputs[0])
        gl.new(ramp.outputs[0], g_out.inputs[0])
    except Exception:
        pass

    g_in.location = (-400, 0)
    if norm:
        norm.location = (-150, 0)
    if ramp:
        ramp.location = (100, 0)
    g_out.location = (400, 0)

    return group
