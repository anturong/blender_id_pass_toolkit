"""
白模材质替换（Clay Render）
------------------------------------------------------------
为什么需要这个模块：
  合成器只能处理"渲染结果"，处理不了"表面起伏"。
  墙上的花纹如果来自凹凸贴图(Bump)、法线贴图、粗糙度贴图，
  它在渲染阶段就已经变成明暗变化了，合成节点无论怎么改都去不掉。

  唯一可靠的做法：渲染白模这一趟时，把非玻璃材质临时换成
  纯白、无凹凸、无贴图的 clay 材质，渲完立刻还原。

玻璃的处理（方案 A：保留透明，强制无色）：
  判定为玻璃的材质不替换，但把它所有着色节点（玻璃 BSDF / 折射 /
  半透 / 透明 / Principled 的 Base Color 与自发光色）的颜色一律
  摊成纯白，连结在颜色上的贴图临时断开。

  → 窗、杯、瓶在白模里仍是透光的，但不再带黑/绿/棕的染色，
    白模整体是干净的白 + 透明，深度通道也保持真实厚度。

判定要严，因为宽松判定会漏掉大量假玻璃：
  · 只有 Glass / Refraction BSDF 才算玻璃
  · Transparent 不算（植物叶片镂空、栏杆贴图大量使用）
  · Translucent 不算（半透叶片、窗帘、蜡烛）
  · Principled 的 Transmission 只看数值；接贴图的一律不算
    （大量材质的 Transmission 接了贴图但值为 0，是假玻璃）
"""

import bpy

CLAY_MAT_NAME = "IDP_CLAY_WHITE"
# 标记：只有带这个标记的材质才是插件临时建的，才允许删除/覆盖
CLAY_TAG = "idp_clay_temp"

# 真正代表"折射/透射"的 BSDF（保留，只漂白）
_GLASS_BSDF = {
    "ShaderNodeBsdfGlass",
    "ShaderNodeBsdfRefraction",
}

# 参与漂白的着色节点 → 颜色输入名
_COLOR_SOCKETS = {
    "ShaderNodeBsdfGlass": "Color",
    "ShaderNodeBsdfRefraction": "Color",
    "ShaderNodeBsdfTransparent": "Color",
    "ShaderNodeBsdfTranslucent": "Color",
    "ShaderNodeBsdfDiffuse": "Color",
    "ShaderNodeEmission": "Color",
    "ShaderNodeBsdfPrincipled": "Base Color",
}

# Principled 里除 Base Color 外还需要漂白的颜色（自发光）
_EXTRA_PRINCIPLED = ("Emission Color",)

# 判定为透射的阈值
_TRANSMISSION_THRESHOLD = 0.35

# 上游出现这些节点就认为 Transmission 是"贴图驱动"，不判为玻璃
_IMAGE_NODES = {
    "ShaderNodeTexImage",
    "ShaderNodeTexEnvironment",
}

_WHITE = (1.0, 1.0, 1.0, 1.0)


def _upstream_has_image(sock, max_nodes=80):
    """沿 socket 的链接向上游遍历，是否经过图像贴图节点。"""
    stack = [lk.from_node for lk in sock.links]
    seen = set()
    while stack:
        n = stack.pop()
        key = n.as_pointer()
        if key in seen:
            continue
        seen.add(key)
        if n.bl_idname in _IMAGE_NODES:
            return True
        if len(seen) > max_nodes:
            break
        for s in n.inputs:
            for lk in s.links:
                stack.append(lk.from_node)
    return False


def is_glass_material(mat):
    """材质是否为需要保留的真玻璃。

    规则（任一成立即为玻璃）：
      1. 存在 Glass / Refraction BSDF 节点
      2. Principled 的 Transmission 值 > 阈值
      3. Principled 的 Transmission 由节点驱动且上游没有图像贴图
    """
    if mat is None or not getattr(mat, "use_nodes", False) or not mat.node_tree:
        return False

    for n in mat.node_tree.nodes:
        if n.bl_idname in _GLASS_BSDF:
            return True
        if n.bl_idname == "ShaderNodeBsdfPrincipled":
            sock = n.inputs.get("Transmission Weight")
            if sock is None:
                continue
            if sock.links:
                # 接贴图 → 多半是假玻璃（值为 0 却接了图）
                if not _upstream_has_image(sock):
                    return True
                continue
            try:
                if float(sock.default_value) > _TRANSMISSION_THRESHOLD:
                    return True
            except (TypeError, ValueError):
                pass
    return False


def _widen_socket(nt, sock, snaps):
    """把某个颜色 socket 摊成纯白：有链接就断开并记录，无链接就覆盖默认值。"""
    if sock is None:
        return False
    try:
        if sock.links:
            lk = sock.links[0]
            snaps.append(("link", lk.from_socket, sock))
            nt.links.remove(lk)
        else:
            old = tuple(sock.default_value)
            if all(abs(a - b) < 1e-6 for a, b in zip(old, _WHITE)):
                return False          # 本来就是白的，不用记
            snaps.append(("value", sock, old))
        sock.default_value = _WHITE
        return True
    except (TypeError, ValueError, RuntimeError):
        return False


def _widen_material(mat):
    """漂白单个玻璃材质，返回快照列表。"""
    nt = mat.node_tree
    snaps = []
    for n in nt.nodes:
        name = _COLOR_SOCKETS.get(n.bl_idname)
        if name is None:
            continue
        _widen_socket(nt, n.inputs.get(name), snaps)
        if n.bl_idname == "ShaderNodeBsdfPrincipled":
            for extra in _EXTRA_PRINCIPLED:
                _widen_socket(nt, n.inputs.get(extra), snaps)
    return snaps


def _restore_material(mat, snaps):
    """按快照还原漂白过的颜色与断开的贴图链接。"""
    nt = mat.node_tree
    for item in snaps:
        try:
            if item[0] == "value":
                item[1].default_value = item[2]
            else:
                nt.links.new(item[1], item[2])
        except Exception:
            continue


def get_clay_material():
    """取得（或新建）纯白 clay 材质。无贴图、无凹凸、全漫反射。"""
    mat = bpy.data.materials.get(CLAY_MAT_NAME)
    # 名字被用户自己的材质占用了就不能动它，另建一个
    if mat is not None and not mat.get(CLAY_TAG):
        mat = None
    if mat is None:
        mat = bpy.data.materials.new(CLAY_MAT_NAME)
    mat[CLAY_TAG] = True

    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (300, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (0, 0)

    def setv(name, value):
        s = bsdf.inputs.get(name)
        if s is not None:
            try:
                s.default_value = value
            except (TypeError, ValueError):
                pass

    setv("Base Color", (0.75, 0.75, 0.75, 1.0))
    setv("Roughness", 1.0)
    setv("Metallic", 0.0)
    setv("Specular IOR Level", 0.0)   # 4.0+ 叫法
    setv("Specular", 0.0)             # 4.0 之前叫法
    setv("Transmission Weight", 0.0)  # 4.0+ 叫法
    setv("Transmission", 0.0)         # 4.0 之前叫法
    setv("Sheen Weight", 0.0)
    setv("Coat Weight", 0.0)

    nt.links.new(bsdf.outputs[0], out.inputs[0])
    return mat


def apply_clay():
    """把所有非玻璃材质槽临时替换为 clay 材质；玻璃材质保留但漂白成无色。

    返回快照 dict（供 restore_materials 还原）。失败时抛异常。
    注意：快照里保存的是 object / socket 引用而非名字，
         渲染期间对象不会被删除，引用是安全的。
    """
    clay = get_clay_material()

    snap = []          # [(object, slot_index, original_material)]
    kept_glass = []    # 被保留的玻璃材质名
    widened = []       # [(material, snaps)] 被漂白的玻璃
    skipped = 0        # 空材质槽
    replaced = 0       # 实际替换的槽数

    processed = set()  # 同一材质可能挂在多个对象上，只漂白一次

    for ob in bpy.data.objects:
        if ob.type not in {"MESH", "CURVE", "SURFACE", "FONT", "META"}:
            continue
        slots = getattr(ob, "material_slots", None)
        if not slots:
            continue
        for idx, slot in enumerate(slots):
            mat = slot.material
            if mat is None:
                skipped += 1
                continue
            if is_glass_material(mat):
                if mat.name not in processed:
                    processed.add(mat.name)
                    kept_glass.append(mat.name)
                    snaps = _widen_material(mat)
                    if snaps:
                        widened.append((mat, snaps))
                continue
            snap.append((ob, idx, mat))
            slot.material = clay
            replaced += 1

    return {
        "slots": snap,
        "replaced": replaced,
        "skipped": skipped,
        "kept_glass": sorted(set(kept_glass)),
        "widened": widened,
        "clay_name": clay.name,
    }


def restore_materials(snap):
    """按快照还原材质，并把玻璃材质被漂白的颜色放回去，最后清理临时 clay。"""
    if not snap:
        return 0

    restored = 0
    for ob, idx, mat in snap.get("slots", []):
        try:
            if ob and idx < len(ob.material_slots):
                ob.material_slots[idx].material = mat
                restored += 1
        except (ReferenceError, RuntimeError, IndexError):
            # 对象在渲染期间被删除/改名，跳过该槽
            continue

    for mat, snaps in snap.get("widened", []):
        try:
            _restore_material(mat, snaps)
        except (ReferenceError, RuntimeError):
            continue

    clay = bpy.data.materials.get(snap.get("clay_name", CLAY_MAT_NAME))
    if clay is not None:
        # 强制移除：还原完成后 clay 只可能还挂在渲染残留的 depsgraph 上，
        # 留着会污染工程（users 计数在渲染后不立即归零，不能用 users==0 判断）。
        try:
            bpy.data.materials.remove(clay, do_unlink=True)
        except Exception:
            pass

    return restored
