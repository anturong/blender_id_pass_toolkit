import bpy


def build_denoise_group(group_name=None, use_constant=False):
    """构建多通道降噪节点组"""
    name = group_name or "多通道降噪"

    # 修复：先清理旧组，防止复用过期数据
    existing = bpy.data.node_groups.get(name)
    if existing:
        bpy.data.node_groups.remove(existing, do_unlink=True)

    group = bpy.data.node_groups.new(type='CompositorNodeTree', name=name)
    group.color_tag = 'NONE'
    group.description = ""

    # ================= 接口定义 =================
    sockets_def = [
        ("DiffDir【漫射直接光】", 'NodeSocketColor', (1.0, 1.0, 1.0, 1.0)),
        ("DiffInd【漫射间接光】", 'NodeSocketColor', (1.0, 1.0, 1.0, 1.0)),
        ("DiffCol【漫射颜色】", 'NodeSocketColor', (1.0, 1.0, 1.0, 1.0)),
        ("GlossDir【光泽直接光】", 'NodeSocketColor', (1.0, 1.0, 1.0, 1.0)),
        ("GlossInd【光泽间接光】", 'NodeSocketColor', (1.0, 1.0, 1.0, 1.0)),
        ("GlossCol【光泽颜色】", 'NodeSocketColor', (1.0, 1.0, 1.0, 1.0)),
        ("TransDir【透射直接光】", 'NodeSocketColor', (0.0, 0.0, 0.0, 1.0)),
        ("TransInd【投射间接光】", 'NodeSocketColor', (0.0, 0.0, 0.0, 1.0)),
        ("TransCol【漫射颜色】", 'NodeSocketColor', (0.0, 0.0, 0.0, 1.0)),
        ("Emit【自发光】", 'NodeSocketColor', (1.0, 1.0, 1.0, 1.0)),
        ("Env【环境】", 'NodeSocketColor', (1.0, 1.0, 1.0, 1.0)),
    ]
    for s_name, s_type, s_val in sockets_def:
        s = group.interface.new_socket(name=s_name, in_out='INPUT', socket_type=s_type)
        s.default_value = s_val
        s.attribute_domain = 'POINT'

    normal_s = group.interface.new_socket(name="Denoising Normal【降噪法向】", in_out='INPUT', socket_type='NodeSocketVector')
    normal_s.default_value = (0.0, 0.0, 0.0)
    normal_s.hide_value = True

    albedo_s = group.interface.new_socket(name="Denoising Albedo【降噪反照率】", in_out='INPUT', socket_type='NodeSocketColor')
    albedo_s.default_value = (1.0, 1.0, 1.0, 1.0)
    albedo_s.hide_value = True

    out_s = group.interface.new_socket(name="Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    out_s.default_value = (0.0, 0.0, 0.0, 0.0)

    # ================= 节点创建 =================
    g_in = group.nodes.new("NodeGroupInput")
    g_out = group.nodes.new("NodeGroupOutput")
    g_out.is_active_output = True

    # 降噪节点
    def create_denoise(name):
        n = group.nodes.new("CompositorNodeDenoise")
        n.name = name
        n.hide = True
        n.prefilter = 'ACCURATE'
        n.use_hdr = True
        return n

    denoise_diff_dir = create_denoise("降噪 DiffDir")
    denoise_diff_ind = create_denoise("降噪 DiffInd")
    denoise_gloss_dir = create_denoise("降噪 GlossDir")
    denoise_gloss_ind = create_denoise("降噪 GlossInd")
    denoise_trans_dir = create_denoise("降噪 TransDir")
    denoise_trans_ind = create_denoise("降噪 TransInd")

    # 混合节点 (乘法: 光照 * 颜色)
    def create_mix_mul(name):
        n = group.nodes.new("CompositorNodeMixRGB")
        n.name = name
        n.hide = True
        n.blend_type = 'MULTIPLY'
        n.use_alpha = False
        n.use_clamp = False
        n.inputs[0].default_value = 1.0
        return n

    mix_diff_dir = create_mix_mul("混合 DiffDir")
    mix_diff_ind = create_mix_mul("混合 DiffInd")
    mix_gloss_dir = create_mix_mul("混合 GlossDir")
    mix_gloss_ind = create_mix_mul("混合 GlossInd")
    mix_trans_dir = create_mix_mul("混合 TransDir")
    mix_trans_ind = create_mix_mul("混合 TransInd")

    # 混合节点 (加法: 合并同类项)
    def create_mix_add(name):
        n = group.nodes.new("CompositorNodeMixRGB")
        n.name = name
        n.hide = True
        n.blend_type = 'ADD'
        n.use_alpha = False
        n.use_clamp = False
        n.inputs[0].default_value = 1.0
        return n

    add_diff = create_mix_add("合并 漫射")
    add_gloss = create_mix_add("合并 光泽")
    add_trans = create_mix_add("合并 透射")
    add_gloss_trans = create_mix_add("合并 光泽+透射")
    add_diff_gloss_trans = create_mix_add("合并 全部光照")
    add_env = create_mix_add("加 环境")
    add_emit = create_mix_add("加 自发光")

    # ================= 位置布局 =================
    g_in.location = (-720.0, 100.0)
    g_out.location = (820.0, -40.0)

    # 漫射
    denoise_diff_dir.location, denoise_diff_ind.location = (-420, 80), (-420, 40)
    mix_diff_dir.location, mix_diff_ind.location = (-264, 75), (-264, 35)
    add_diff.location = (-84, 55)

    # 光泽
    denoise_gloss_dir.location, denoise_gloss_ind.location = (-420, -40), (-420, -80)
    mix_gloss_dir.location, mix_gloss_ind.location = (-264, -45), (-264, -85)
    add_gloss.location = (-84, -65)

    # 透射
    denoise_trans_dir.location, denoise_trans_ind.location = (-420, -160), (-420, -200)
    mix_trans_dir.location, mix_trans_ind.location = (-260, -160), (-260, -200)
    add_trans.location = (-80, -180)

    # 后期汇总
    add_gloss_trans.location = (80, -120)
    add_diff_gloss_trans.location = (240, 0)
    add_env.location = (420, -40)
    add_emit.location = (620, -60)

    # ================= 连线逻辑 =================
    links = group.links

    # 1. 统一连接降噪辅助通道
    denoise_nodes = [denoise_diff_dir, denoise_diff_ind, denoise_gloss_dir, denoise_gloss_ind, denoise_trans_dir, denoise_trans_ind]
    for dn in denoise_nodes:
        links.new(g_in.outputs[11], dn.inputs[1])  # Normal
        links.new(g_in.outputs[12], dn.inputs[2])  # Albedo

    # 2. 连接原始光照进入降噪节点
    links.new(g_in.outputs[0], denoise_diff_dir.inputs[0])
    links.new(g_in.outputs[1], denoise_diff_ind.inputs[0])
    links.new(g_in.outputs[3], denoise_gloss_dir.inputs[0])
    links.new(g_in.outputs[4], denoise_gloss_ind.inputs[0])
    links.new(g_in.outputs[6], denoise_trans_dir.inputs[0])
    links.new(g_in.outputs[7], denoise_trans_ind.inputs[0])

    # 3. 降噪结果乘以颜色
    links.new(denoise_diff_dir.outputs[0], mix_diff_dir.inputs[1])
    links.new(denoise_diff_ind.outputs[0], mix_diff_ind.inputs[1])
    links.new(g_in.outputs[2], mix_diff_dir.inputs[2])  # DiffCol
    links.new(g_in.outputs[2], mix_diff_ind.inputs[2])

    links.new(denoise_gloss_dir.outputs[0], mix_gloss_dir.inputs[1])
    links.new(denoise_gloss_ind.outputs[0], mix_gloss_ind.inputs[1])
    links.new(g_in.outputs[5], mix_gloss_dir.inputs[2])  # GlossCol
    links.new(g_in.outputs[5], mix_gloss_ind.inputs[2])

    links.new(denoise_trans_dir.outputs[0], mix_trans_dir.inputs[1])
    links.new(denoise_trans_ind.outputs[0], mix_trans_ind.inputs[1])
    links.new(g_in.outputs[8], mix_trans_dir.inputs[2])  # TransCol
    links.new(g_in.outputs[8], mix_trans_ind.inputs[2])

    # 4. 合并同类项 (加法)
    links.new(mix_diff_dir.outputs[0], add_diff.inputs[1])
    links.new(mix_diff_ind.outputs[0], add_diff.inputs[2])
    links.new(mix_gloss_dir.outputs[0], add_gloss.inputs[1])
    links.new(mix_gloss_ind.outputs[0], add_gloss.inputs[2])
    links.new(mix_trans_dir.outputs[0], add_trans.inputs[1])
    links.new(mix_trans_ind.outputs[0], add_trans.inputs[2])

    # 5. 最终汇总输出
    links.new(add_diff.outputs[0], add_diff_gloss_trans.inputs[1])
    links.new(add_gloss_trans.outputs[0], add_diff_gloss_trans.inputs[2])
    links.new(add_gloss.outputs[0], add_gloss_trans.inputs[1])
    links.new(add_trans.outputs[0], add_gloss_trans.inputs[2])
    links.new(add_diff_gloss_trans.outputs[0], add_env.inputs[1])
    links.new(g_in.outputs[10], add_env.inputs[2])  # Env
    links.new(add_env.outputs[0], add_emit.inputs[1])
    links.new(g_in.outputs[9], add_emit.inputs[2])  # Emit
    links.new(add_emit.outputs[0], g_out.inputs[0])

    return group
