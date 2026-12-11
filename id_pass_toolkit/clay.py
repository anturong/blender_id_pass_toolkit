"""
白模材质替换（Clay Render）
------------------------------------------------------------
为什么需要这个模块：
  合成器只能处理"渲染结果"，处理不了"表面起伏"。
  墙上的花纹如果来自凹凸贴图(Bump)、法线贴图、粗糙度贴图，
  它在渲染阶段就已经变成明暗变化了，合成节点无论怎么改都去不掉。

  唯一可靠的做法：渲染白模这一趟时，把非玻璃材质临时换成
  纯白、无凹凸、无贴图的 clay 材质，渲完立刻还原。

玻璃材质保留原样，这样窗户/水杯在白模里仍然透光。
"""

import bpy

CLAY_MAT_NAME = "IDP_CLAY_WHITE"
# 标记：只有带这个标记的材质才是插件临时建的，才允许删除/覆盖
CLAY_TAG = "idp_clay_temp"

# 判定为"透明/玻璃"的节点类型（保留，不替换）
_TRANSPARENT_NODES = {
    "ShaderNodeBsdfGlass",
    "ShaderNodeBsdfTransparent",
    "ShaderNodeBsdfRefraction",
    "ShaderNodeBsdfTranslucent",
}

# 判定为透射的阈值
_TRANSMISSION_THRESHOLD = 0.35


def is_glass_material(mat):
    """材质是否为玻璃/透明类。
    判定规则（任一成立即为玻璃）：
      1. 存在 Glass/Transparent/Refraction/Translucent BSDF 节点
      2. Principled BSDF 的 Transmission Weight 接了线（贴图驱动）
      3. Principled BSDF 的 Transmission Weight 默认值 > 阈值
    """
    if mat is None or not getattr(mat, "use_nodes", False) or not mat.node_tree:
        return False

    for n in mat.node_tree.nodes:
        if n.bl_idname in _TRANSPARENT_NODES:
            return True
        if n.bl_idname == "ShaderNodeBsdfPrincipled":
            sock = n.inputs.get("Transmission Weight")
            if sock is None:
                continue
            if sock.links:          # 由贴图/节点驱动
                return True
            try:
                if float(sock.default_value) > _TRANSMISSION_THRESHOLD:
                    return True
            except (TypeError, ValueError):
                pass
    return False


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
    """把所有非玻璃材质槽临时替换为 clay 材质。

    返回快照 dict（供 restore_materials 还原）。失败时抛异常。
    注意：快照里保存的是 object 引用而非 object 名字，
         渲染期间对象不会被删除，引用是安全的。
    """
    clay = get_clay_material()

    snap = []          # [(object, slot_index, original_material)]
    kept_glass = []    # 被保留的玻璃材质名（去重后）
    skipped = 0        # 空材质槽
    replaced = 0       # 实际替换的槽数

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
                kept_glass.append(mat.name)
                continue
            snap.append((ob, idx, mat))
            slot.material = clay
            replaced += 1

    return {
        "slots": snap,
        "replaced": replaced,
        "skipped": skipped,
        "kept_glass": sorted(set(kept_glass)),
        "clay_name": clay.name,
    }


def restore_materials(snap):
    """按快照还原材质，并清理临时 clay 材质。"""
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

    clay = bpy.data.materials.get(snap.get("clay_name", CLAY_MAT_NAME))
    if clay is not None:
        # 强制移除：还原完成后 clay 只可能还挂在渲染残留的 depsgraph 上，
        # 留着会污染工程（users 计数在渲染后不立即归零，不能用 users==0 判断）。
        try:
            bpy.data.materials.remove(clay, do_unlink=True)
        except Exception:
            pass

    return restored
