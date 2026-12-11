import bpy

from .compat import new_mix, new_denoise, denoise_socket


def build_white_model_group(group_name=None, use_constant=False):
    """构建白模3.1终版节点组"""
    name = group_name or "白模3.1终版"

    # 修复：先清理旧组，防止复用过期数据
    existing = bpy.data.node_groups.get(name)
    if existing:
        bpy.data.node_groups.remove(existing, do_unlink=True)

    group = bpy.data.node_groups.new(type='CompositorNodeTree', name=name)
    group.color_tag = 'NONE'
    group.description = ""

    # group interface
    # Socket Image
    image_socket = group.interface.new_socket(name="Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    image_socket.default_value = (0.0, 0.0, 0.0, 0.0)
    image_socket.attribute_domain = 'POINT'

    # Socket DiffDir【漫射直接光】
    diffdir________socket = group.interface.new_socket(name="DiffDir【漫射直接光】", in_out='INPUT', socket_type='NodeSocketColor')
    diffdir________socket.default_value = (1.0, 1.0, 1.0, 1.0)
    diffdir________socket.attribute_domain = 'POINT'

    # Socket DiffInd【漫射间接光】
    diffind________socket = group.interface.new_socket(name="DiffInd【漫射间接光】", in_out='INPUT', socket_type='NodeSocketColor')
    diffind________socket.default_value = (1.0, 1.0, 1.0, 1.0)
    diffind________socket.attribute_domain = 'POINT'

    # Socket DiffCol【漫射颜色】
    diffcol_______socket = group.interface.new_socket(name="DiffCol【漫射颜色】", in_out='INPUT', socket_type='NodeSocketColor')
    diffcol_______socket.default_value = (1.0, 1.0, 1.0, 1.0)
    diffcol_______socket.attribute_domain = 'POINT'

    # Socket GlossDir【光泽直接光】
    glossdir________socket = group.interface.new_socket(name="GlossDir【光泽直接光】", in_out='INPUT', socket_type='NodeSocketColor')
    glossdir________socket.default_value = (1.0, 1.0, 1.0, 1.0)
    glossdir________socket.attribute_domain = 'POINT'

    # Socket GlossInd【光泽间接光】
    glossind________socket = group.interface.new_socket(name="GlossInd【光泽间接光】", in_out='INPUT', socket_type='NodeSocketColor')
    glossind________socket.default_value = (1.0, 1.0, 1.0, 1.0)
    glossind________socket.attribute_domain = 'POINT'

    # Socket GlossCol【光泽颜色】
    glosscol_______socket = group.interface.new_socket(name="GlossCol【光泽颜色】", in_out='INPUT', socket_type='NodeSocketColor')
    glosscol_______socket.default_value = (1.0, 1.0, 1.0, 1.0)
    glosscol_______socket.attribute_domain = 'POINT'

    # Socket TransDir【透射直接光】
    transdir________socket = group.interface.new_socket(name="TransDir【透射直接光】", in_out='INPUT', socket_type='NodeSocketColor')
    transdir________socket.default_value = (0.0, 0.0, 0.0, 1.0)
    transdir________socket.attribute_domain = 'POINT'

    # Socket TransInd【投射间接光】
    transind________socket = group.interface.new_socket(name="TransInd【投射间接光】", in_out='INPUT', socket_type='NodeSocketColor')
    transind________socket.default_value = (0.0, 0.0, 0.0, 1.0)
    transind________socket.attribute_domain = 'POINT'

    # Socket TransCol【漫射颜色】
    transcol_______socket = group.interface.new_socket(name="TransCol【漫射颜色】", in_out='INPUT', socket_type='NodeSocketColor')
    transcol_______socket.default_value = (0.0, 0.0, 0.0, 1.0)
    transcol_______socket.attribute_domain = 'POINT'

    # Socket Emit【自发光】
    emit______socket = group.interface.new_socket(name="Emit【自发光】", in_out='INPUT', socket_type='NodeSocketColor')
    emit______socket.default_value = (1.0, 1.0, 1.0, 1.0)
    emit______socket.attribute_domain = 'POINT'

    # Socket Env【环境】
    env_____socket = group.interface.new_socket(name="Env【环境】", in_out='INPUT', socket_type='NodeSocketColor')
    env_____socket.default_value = (1.0, 1.0, 1.0, 1.0)
    env_____socket.attribute_domain = 'POINT'

    # Socket Denoising Normal【降噪法向】
    denoising_normal_______socket = group.interface.new_socket(name="Denoising Normal【降噪法向】", in_out='INPUT', socket_type='NodeSocketVector')
    denoising_normal_______socket.default_value = (0.0, 0.0, 0.0)
    denoising_normal_______socket.min_value = -1.0
    denoising_normal_______socket.max_value = 1.0
    denoising_normal_______socket.subtype = 'NONE'
    denoising_normal_______socket.attribute_domain = 'POINT'
    denoising_normal_______socket.hide_value = True

    # Socket Denoising Albedo【降噪反照率】
    denoising_albedo________socket = group.interface.new_socket(name="Denoising Albedo【降噪反照率】", in_out='INPUT', socket_type='NodeSocketColor')
    denoising_albedo________socket.default_value = (1.0, 1.0, 1.0, 1.0)
    denoising_albedo________socket.attribute_domain = 'POINT'
    denoising_albedo________socket.hide_value = True

    # Initialize group nodes
    # Node 混合.004
    ___004 = new_mix(group, blend_type='ADD')
    ___004.name = "混合.004"
    ___004.hide = True

    # Node 降噪.001
    ___001 = new_denoise(group, prefilter="Accurate", use_hdr=True)
    ___001.name = "降噪.001"
    ___001.hide = True

    # Node 降噪.004
    ___004_1 = new_denoise(group, prefilter="Accurate", use_hdr=True)
    ___004_1.name = "降噪.004"
    ___004_1.hide = True

    # Node 降噪.005
    ___005 = new_denoise(group, prefilter="Accurate", use_hdr=True)
    ___005.name = "降噪.005"
    ___005.hide = True

    # Node 降噪.006
    ___006 = new_denoise(group, prefilter="Accurate", use_hdr=True)
    ___006.name = "降噪.006"
    ___006.hide = True

    # Node 混合.003
    ___003 = new_mix(group, blend_type='MULTIPLY')
    ___003.name = "混合.003"
    ___003.hide = True

    # Node 混合.001
    ___001_1 = new_mix(group, blend_type='MULTIPLY')
    ___001_1.name = "混合.001"
    ___001_1.hide = True

    # Node 混合.005
    ___005_1 = new_mix(group, blend_type='ADD')
    ___005_1.name = "混合.005"
    ___005_1.hide = True

    # Node 降噪.008
    ___008 = new_denoise(group, prefilter="Accurate", use_hdr=True)
    ___008.name = "降噪.008"
    ___008.hide = True

    # Node 混合.009
    ___009 = new_mix(group, blend_type='MULTIPLY')
    ___009.name = "混合.009"
    ___009.hide = True

    # Node 混合.010
    ___010 = new_mix(group, blend_type='MULTIPLY')
    ___010.name = "混合.010"
    ___010.hide = True

    # Node 混合.011
    ___011 = new_mix(group, blend_type='ADD')
    ___011.name = "混合.011"
    ___011.hide = True

    # Node 降噪.007
    ___007 = new_denoise(group, prefilter="Accurate", use_hdr=True)
    ___007.name = "降噪.007"
    ___007.hide = True

    # Node 混合.012
    ___012 = new_mix(group, blend_type='ADD')
    ___012.name = "混合.012"
    ___012.hide = True

    # Node 混合.006
    ___006_1 = new_mix(group, blend_type='ADD')
    ___006_1.name = "混合.006"
    ___006_1.hide = True

    # Node 组输出
    ___ = group.nodes.new("NodeGroupOutput")
    ___.name = "组输出"
    ___.is_active_output = True

    # Node 组输入
    ____1 = group.nodes.new("NodeGroupInput")
    ____1.name = "组输入"

    # Node 混合.007
    ___007_1 = new_mix(group, blend_type='ADD')
    ___007_1.name = "混合.007"
    ___007_1.hide = True

    # Node 混合.008
    ___008_1 = new_mix(group, blend_type='ADD')
    ___008_1.name = "混合.008"
    ___008_1.hide = True

    # Node Hue/Saturation/Value | 色相/饱和度/明度
    hue_saturation_value____________ = group.nodes.new("CompositorNodeHueSat")
    hue_saturation_value____________.name = "Hue/Saturation/Value | 色相/饱和度/明度"
    hue_saturation_value____________.hide = True
    hue_saturation_value____________.inputs[1].default_value = 0.5
    hue_saturation_value____________.inputs[2].default_value = 0.0
    hue_saturation_value____________.inputs[3].default_value = 1.0
    hue_saturation_value____________.inputs[4].default_value = 1.0

    # Node Hue/Saturation/Value | 色相/饱和度/明度.001
    hue_saturation_value_____________001 = group.nodes.new("CompositorNodeHueSat")
    hue_saturation_value_____________001.name = "Hue/Saturation/Value | 色相/饱和度/明度.001"
    hue_saturation_value_____________001.hide = True
    hue_saturation_value_____________001.inputs[1].default_value = 0.5
    hue_saturation_value_____________001.inputs[2].default_value = 0.0
    hue_saturation_value_____________001.inputs[3].default_value = 1.0
    hue_saturation_value_____________001.inputs[4].default_value = 1.0

    # Node Hue/Saturation/Value | 色相/饱和度/明度.002
    hue_saturation_value_____________002 = group.nodes.new("CompositorNodeHueSat")
    hue_saturation_value_____________002.name = "Hue/Saturation/Value | 色相/饱和度/明度.002"
    hue_saturation_value_____________002.hide = True
    hue_saturation_value_____________002.inputs[1].default_value = 0.5
    hue_saturation_value_____________002.inputs[2].default_value = 0.0
    hue_saturation_value_____________002.inputs[3].default_value = 1.0
    hue_saturation_value_____________002.inputs[4].default_value = 1.0

    # Node Hue/Saturation/Value | 色相/饱和度/明度.003
    hue_saturation_value_____________003 = group.nodes.new("CompositorNodeHueSat")
    hue_saturation_value_____________003.name = "Hue/Saturation/Value | 色相/饱和度/明度.003"
    hue_saturation_value_____________003.hide = True
    hue_saturation_value_____________003.inputs[1].default_value = 0.5
    hue_saturation_value_____________003.inputs[2].default_value = 0.0
    hue_saturation_value_____________003.inputs[3].default_value = 1.0
    hue_saturation_value_____________003.inputs[4].default_value = 1.0

    # Node Hue/Saturation/Value | 色相/饱和度/明度.004
    hue_saturation_value_____________004 = group.nodes.new("CompositorNodeHueSat")
    hue_saturation_value_____________004.name = "Hue/Saturation/Value | 色相/饱和度/明度.004"
    hue_saturation_value_____________004.hide = True
    hue_saturation_value_____________004.inputs[1].default_value = 0.5
    hue_saturation_value_____________004.inputs[2].default_value = 0.0
    hue_saturation_value_____________004.inputs[3].default_value = 1.0
    hue_saturation_value_____________004.inputs[4].default_value = 1.0

    # Node Hue/Saturation/Value | 色相/饱和度/明度.005
    hue_saturation_value_____________005 = group.nodes.new("CompositorNodeHueSat")
    hue_saturation_value_____________005.name = "Hue/Saturation/Value | 色相/饱和度/明度.005"
    hue_saturation_value_____________005.hide = True
    hue_saturation_value_____________005.inputs[1].default_value = 0.5
    hue_saturation_value_____________005.inputs[2].default_value = 0.0
    hue_saturation_value_____________005.inputs[3].default_value = 1.0
    hue_saturation_value_____________005.inputs[4].default_value = 1.0

    # Node Hue/Saturation/Value | 色相/饱和度/明度.006
    hue_saturation_value_____________006 = group.nodes.new("CompositorNodeHueSat")
    hue_saturation_value_____________006.name = "Hue/Saturation/Value | 色相/饱和度/明度.006"
    hue_saturation_value_____________006.hide = True
    hue_saturation_value_____________006.inputs[1].default_value = 0.5
    hue_saturation_value_____________006.inputs[2].default_value = 0.0
    hue_saturation_value_____________006.inputs[3].default_value = 1.0
    hue_saturation_value_____________006.inputs[4].default_value = 1.0

    # Node Hue/Saturation/Value | 色相/饱和度/明度.007
    hue_saturation_value_____________007 = group.nodes.new("CompositorNodeHueSat")
    hue_saturation_value_____________007.name = "Hue/Saturation/Value | 色相/饱和度/明度.007"
    hue_saturation_value_____________007.hide = True
    hue_saturation_value_____________007.inputs[1].default_value = 0.5
    hue_saturation_value_____________007.inputs[2].default_value = 0.0
    hue_saturation_value_____________007.inputs[3].default_value = 1.0
    hue_saturation_value_____________007.inputs[4].default_value = 1.0

    # Node Reroute | 转接点
    reroute______ = group.nodes.new("NodeReroute")
    reroute______.name = "Reroute | 转接点"

    # Node Reroute | 转接点.001
    reroute_______001 = group.nodes.new("NodeReroute")
    reroute_______001.name = "Reroute | 转接点.001"

    # Node Reroute | 转接点.002
    reroute_______002 = group.nodes.new("NodeReroute")
    reroute_______002.name = "Reroute | 转接点.002"

    # Node Reroute | 转接点.003
    reroute_______003 = group.nodes.new("NodeReroute")
    reroute_______003.name = "Reroute | 转接点.003"

    # Node Reroute | 转接点.004
    reroute_______004 = group.nodes.new("NodeReroute")
    reroute_______004.name = "Reroute | 转接点.004"

    # Node Reroute | 转接点.005
    reroute_______005 = group.nodes.new("NodeReroute")
    reroute_______005.name = "Reroute | 转接点.005"

    # Node Reroute | 转接点.006
    reroute_______006 = group.nodes.new("NodeReroute")
    reroute_______006.name = "Reroute | 转接点.006"

    # Node Reroute | 转接点.007
    reroute_______007 = group.nodes.new("NodeReroute")
    reroute_______007.name = "Reroute | 转接点.007"

    # Node Reroute | 转接点.008
    reroute_______008 = group.nodes.new("NodeReroute")
    reroute_______008.name = "Reroute | 转接点.008"

    # Node Reroute | 转接点.009
    reroute_______009 = group.nodes.new("NodeReroute")
    reroute_______009.name = "Reroute | 转接点.009"

    # Node Reroute | 转接点.010
    reroute_______010 = group.nodes.new("NodeReroute")
    reroute_______010.name = "Reroute | 转接点.010"

    # Set locations
    group.nodes["混合.004"].location = (-227.89906311035156, 561.5215454101562)
    group.nodes["降噪.001"].location = (-430.3990478515625, 603.7437744140625)
    group.nodes["降噪.004"].location = (-430.3990478515625, 519.29931640625)
    group.nodes["降噪.005"].location = (-430.3990478515625, 357.8719482421875)
    group.nodes["降噪.006"].location = (-430.3990478515625, 275.6496887207031)
    group.nodes["混合.003"].location = (-227.89906311035156, 235.0358123779297)
    group.nodes["混合.001"].location = (-227.89906311035156, 357.8719482421875)
    group.nodes["混合.005"].location = (-37.8990478515625, 277.2580261230469)
    group.nodes["降噪.008"].location = (-430.3990478515625, -114.9896240234375)
    group.nodes["混合.009"].location = (-227.89906311035156, -72.76739501953125)
    group.nodes["混合.010"].location = (-227.89906311035156, 10.464608192443848)
    group.nodes["混合.011"].location = (-37.8990478515625, -31.757612228393555)
    group.nodes["降噪.007"].location = (-430.3990478515625, 51.47438049316406)
    group.nodes["混合.012"].location = (164.6009521484375, 168.7939910888672)
    group.nodes["混合.006"].location = (367.1009521484375, 248.96145629882812)
    group.nodes["组输出"].location = (974.6010131835938, 72.96153259277344)
    group.nodes["组输入"].location = (-1010.3989868164062, 391.3394470214844)
    group.nodes["混合.007"].location = (582.1009521484375, 77.5201187133789)
    group.nodes["混合.008"].location = (784.6009521484375, 48.51708984375)
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度"].location = (-713.661376953125, -77.22298431396484)
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.001"].location = (-705.638671875, 124.43502044677734)
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.002"].location = (-720.3990478515625, 432.63262939453125)
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.003"].location = (-720.3990478515625, 348.1882019042969)
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.004"].location = (-720.3990478515625, 49.25215148925781)
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.005"].location = (-707.4392700195312, -0.5159111022949219)
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.006"].location = (-720.3990478515625, 601.5215454101562)
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.007"].location = (-720.3990478515625, 517.0770874023438)
    group.nodes["Reroute | 转接点"].location = (-720.3990478515625, -27.970064163208008)
    group.nodes["Reroute | 转接点.001"].location = (-720.3990478515625, 138.70838928222656)
    group.nodes["Reroute | 转接点.002"].location = (-720.3990478515625, 265.8781433105469)
    group.nodes["Reroute | 转接点.003"].location = (-580.3990478515625, 265.8781433105469)
    group.nodes["Reroute | 转接点.004"].location = (-720.3990478515625, 196.70838928222656)
    group.nodes["Reroute | 转接点.005"].location = (-580.3990478515625, 196.70838928222656)
    group.nodes["Reroute | 转接点.006"].location = (304.6009521484375, 551.8190307617188)
    group.nodes["Reroute | 转接点.007"].location = (-720.3990478515625, -194.43406677246094)
    group.nodes["Reroute | 转接点.008"].location = (507.1009521484375, -194.43406677246094)
    group.nodes["Reroute | 转接点.009"].location = (-720.3990478515625, -252.43408203125)
    group.nodes["Reroute | 转接点.010"].location = (722.1009521484375, -252.43408203125)

    # Set dimensions
    group.nodes["混合.004"].width = 140.0
    group.nodes["混合.004"].height = 100.0
    group.nodes["降噪.001"].width = 140.0
    group.nodes["降噪.001"].height = 100.0
    group.nodes["降噪.004"].width = 140.0
    group.nodes["降噪.004"].height = 100.0
    group.nodes["降噪.005"].width = 140.0
    group.nodes["降噪.005"].height = 100.0
    group.nodes["降噪.006"].width = 140.0
    group.nodes["降噪.006"].height = 100.0
    group.nodes["混合.003"].width = 140.0
    group.nodes["混合.003"].height = 100.0
    group.nodes["混合.001"].width = 140.0
    group.nodes["混合.001"].height = 100.0
    group.nodes["混合.005"].width = 140.0
    group.nodes["混合.005"].height = 100.0
    group.nodes["降噪.008"].width = 140.0
    group.nodes["降噪.008"].height = 100.0
    group.nodes["混合.009"].width = 140.0
    group.nodes["混合.009"].height = 100.0
    group.nodes["混合.010"].width = 140.0
    group.nodes["混合.010"].height = 100.0
    group.nodes["混合.011"].width = 140.0
    group.nodes["混合.011"].height = 100.0
    group.nodes["降噪.007"].width = 140.0
    group.nodes["降噪.007"].height = 100.0
    group.nodes["混合.012"].width = 140.0
    group.nodes["混合.012"].height = 100.0
    group.nodes["混合.006"].width = 140.0
    group.nodes["混合.006"].height = 100.0
    group.nodes["组输出"].width = 140.0
    group.nodes["组输出"].height = 100.0
    group.nodes["组输入"].width = 140.0
    group.nodes["组输入"].height = 100.0
    group.nodes["混合.007"].width = 140.0
    group.nodes["混合.007"].height = 100.0
    group.nodes["混合.008"].width = 140.0
    group.nodes["混合.008"].height = 100.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度"].width = 140.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度"].height = 100.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.001"].width = 140.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.001"].height = 100.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.002"].width = 140.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.002"].height = 100.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.003"].width = 140.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.003"].height = 100.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.004"].width = 140.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.004"].height = 100.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.005"].width = 140.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.005"].height = 100.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.006"].width = 140.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.006"].height = 100.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.007"].width = 140.0
    group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.007"].height = 100.0
    group.nodes["Reroute | 转接点"].width = 16.0
    group.nodes["Reroute | 转接点"].height = 100.0
    group.nodes["Reroute | 转接点.001"].width = 16.0
    group.nodes["Reroute | 转接点.001"].height = 100.0
    group.nodes["Reroute | 转接点.002"].width = 16.0
    group.nodes["Reroute | 转接点.002"].height = 100.0
    group.nodes["Reroute | 转接点.003"].width = 16.0
    group.nodes["Reroute | 转接点.003"].height = 100.0
    group.nodes["Reroute | 转接点.004"].width = 16.0
    group.nodes["Reroute | 转接点.004"].height = 100.0
    group.nodes["Reroute | 转接点.005"].width = 16.0
    group.nodes["Reroute | 转接点.005"].height = 100.0
    group.nodes["Reroute | 转接点.006"].width = 16.0
    group.nodes["Reroute | 转接点.006"].height = 100.0
    group.nodes["Reroute | 转接点.007"].width = 16.0
    group.nodes["Reroute | 转接点.007"].height = 100.0
    group.nodes["Reroute | 转接点.008"].width = 16.0
    group.nodes["Reroute | 转接点.008"].height = 100.0
    group.nodes["Reroute | 转接点.009"].width = 16.0
    group.nodes["Reroute | 转接点.009"].height = 100.0
    group.nodes["Reroute | 转接点.010"].width = 16.0
    group.nodes["Reroute | 转接点.010"].height = 100.0

    # Initialize group links
    group.links.new(group.nodes["混合.008"].outputs[0], group.nodes["组输出"].inputs[0])
    group.links.new(group.nodes["降噪.005"].outputs[0], group.nodes["混合.001"].inputs[1])
    group.links.new(group.nodes["降噪.006"].outputs[0], group.nodes["混合.003"].inputs[1])
    group.links.new(group.nodes["混合.001"].outputs[0], group.nodes["混合.005"].inputs[1])
    group.links.new(group.nodes["混合.003"].outputs[0], group.nodes["混合.005"].inputs[2])
    group.links.new(group.nodes["混合.007"].outputs[0], group.nodes["混合.008"].inputs[1])
    group.links.new(group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.006"].outputs[0], group.nodes["降噪.001"].inputs[0])
    group.links.new(group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.007"].outputs[0], group.nodes["降噪.004"].inputs[0])
    group.links.new(group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.002"].outputs[0], group.nodes["降噪.005"].inputs[0])
    group.links.new(group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.003"].outputs[0], group.nodes["降噪.006"].inputs[0])
    group.links.new(group.nodes["降噪.007"].outputs[0], group.nodes["混合.010"].inputs[1])
    group.links.new(group.nodes["降噪.008"].outputs[0], group.nodes["混合.009"].inputs[1])
    group.links.new(group.nodes["混合.010"].outputs[0], group.nodes["混合.011"].inputs[1])
    group.links.new(group.nodes["混合.009"].outputs[0], group.nodes["混合.011"].inputs[2])
    group.links.new(group.nodes["混合.005"].outputs[0], group.nodes["混合.012"].inputs[1])
    group.links.new(group.nodes["混合.006"].outputs[0], group.nodes["混合.007"].inputs[1])
    group.links.new(group.nodes["混合.012"].outputs[0], group.nodes["混合.006"].inputs[2])
    group.links.new(group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.004"].outputs[0], group.nodes["降噪.007"].inputs[0])
    group.links.new(group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.005"].outputs[0], group.nodes["降噪.008"].inputs[0])
    group.links.new(group.nodes["降噪.001"].outputs[0], group.nodes["混合.004"].inputs[1])
    group.links.new(group.nodes["降噪.004"].outputs[0], group.nodes["混合.004"].inputs[2])
    group.links.new(group.nodes["组输入"].outputs[3], group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.002"].inputs[0])
    group.links.new(group.nodes["组输入"].outputs[4], group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.003"].inputs[0])
    group.links.new(group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.001"].outputs[0], group.nodes["混合.001"].inputs[2])
    group.links.new(group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.001"].outputs[0], group.nodes["混合.003"].inputs[2])
    group.links.new(group.nodes["Hue/Saturation/Value | 色相/饱和度/明度"].outputs[0], group.nodes["混合.010"].inputs[2])
    group.links.new(group.nodes["Hue/Saturation/Value | 色相/饱和度/明度"].outputs[0], group.nodes["混合.009"].inputs[2])
    group.links.new(group.nodes["组输入"].outputs[6], group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.004"].inputs[0])
    group.links.new(group.nodes["组输入"].outputs[7], group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.005"].inputs[0])
    group.links.new(group.nodes["组输入"].outputs[0], group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.006"].inputs[0])
    group.links.new(group.nodes["组输入"].outputs[1], group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.007"].inputs[0])
    group.links.new(group.nodes["混合.011"].outputs[0], group.nodes["混合.012"].inputs[2])
    group.links.new(group.nodes["混合.004"].outputs[0], group.nodes["Reroute | 转接点.006"].inputs[0])
    group.links.new(group.nodes["组输入"].outputs[11], group.nodes["Reroute | 转接点.002"].inputs[0])
    group.links.new(group.nodes["组输入"].outputs[12], group.nodes["Reroute | 转接点.004"].inputs[0])
    group.links.new(group.nodes["组输入"].outputs[8], group.nodes["Reroute | 转接点"].inputs[0])
    group.links.new(group.nodes["组输入"].outputs[5], group.nodes["Reroute | 转接点.001"].inputs[0])
    group.links.new(group.nodes["组输入"].outputs[9], group.nodes["Reroute | 转接点.009"].inputs[0])
    group.links.new(group.nodes["组输入"].outputs[10], group.nodes["Reroute | 转接点.007"].inputs[0])
    group.links.new(group.nodes["Reroute | 转接点.002"].outputs[0], group.nodes["Reroute | 转接点.003"].inputs[0])
    group.links.new(group.nodes["Reroute | 转接点.004"].outputs[0], group.nodes["Reroute | 转接点.005"].inputs[0])
    group.links.new(group.nodes["Reroute | 转接点"].outputs[0], group.nodes["Hue/Saturation/Value | 色相/饱和度/明度"].inputs[0])
    group.links.new(group.nodes["Reroute | 转接点.001"].outputs[0], group.nodes["Hue/Saturation/Value | 色相/饱和度/明度.001"].inputs[0])
    group.links.new(group.nodes["Reroute | 转接点.009"].outputs[0], group.nodes["Reroute | 转接点.010"].inputs[0])
    group.links.new(group.nodes["Reroute | 转接点.007"].outputs[0], group.nodes["Reroute | 转接点.008"].inputs[0])
    group.links.new(group.nodes["Reroute | 转接点.003"].outputs[0], denoise_socket(group.nodes["降噪.007"], "normal"))
    group.links.new(group.nodes["Reroute | 转接点.003"].outputs[0], denoise_socket(group.nodes["降噪.001"], "normal"))
    group.links.new(group.nodes["Reroute | 转接点.003"].outputs[0], denoise_socket(group.nodes["降噪.004"], "normal"))
    group.links.new(group.nodes["Reroute | 转接点.003"].outputs[0], denoise_socket(group.nodes["降噪.008"], "normal"))
    group.links.new(group.nodes["Reroute | 转接点.003"].outputs[0], denoise_socket(group.nodes["降噪.005"], "normal"))
    group.links.new(group.nodes["Reroute | 转接点.003"].outputs[0], denoise_socket(group.nodes["降噪.006"], "normal"))
    group.links.new(group.nodes["Reroute | 转接点.005"].outputs[0], denoise_socket(group.nodes["降噪.007"], "albedo"))
    group.links.new(group.nodes["Reroute | 转接点.005"].outputs[0], denoise_socket(group.nodes["降噪.001"], "albedo"))
    group.links.new(group.nodes["Reroute | 转接点.005"].outputs[0], denoise_socket(group.nodes["降噪.004"], "albedo"))
    group.links.new(group.nodes["Reroute | 转接点.005"].outputs[0], denoise_socket(group.nodes["降噪.008"], "albedo"))
    group.links.new(group.nodes["Reroute | 转接点.005"].outputs[0], denoise_socket(group.nodes["降噪.005"], "albedo"))
    group.links.new(group.nodes["Reroute | 转接点.005"].outputs[0], denoise_socket(group.nodes["降噪.006"], "albedo"))
    group.links.new(group.nodes["Reroute | 转接点.006"].outputs[0], group.nodes["混合.006"].inputs[1])
    group.links.new(group.nodes["Reroute | 转接点.008"].outputs[0], group.nodes["混合.007"].inputs[2])
    group.links.new(group.nodes["Reroute | 转接点.010"].outputs[0], group.nodes["混合.008"].inputs[2])

    return group


# ============================================================
# 白模（材质替换模式）—— 3.1.0 起白模通道改用这一套
# ============================================================
def build_clay_group(group_name=None, use_constant=False):
    """白模（材质替换模式）节点组。

    和 build_white_model_group 的根本区别：
      旧版把 13 路光照通道(DiffDir/GlossCol/TransCol/...)在合成器里重新合成。
      但凹凸贴图(Bump)、法线、粗糙度贴图造成的高低起伏属于"表面形貌"，
      在渲染阶段就已经变成了明暗，合成器里无论怎么改都去不掉。

      所以新版不再走合成器合成，而是在渲染白模这一趟之前，
      把非玻璃材质临时换成纯白无凹凸的 clay 材质（见 clay.py）。
      渲染出来的图本身就是干净的灰白模型。

      本节点组只负责一件事：去色（饱和度归零）。
      这样即使环境光是彩色 HDR，白模也是纯灰阶，方便当遮罩或叠色用。

    注意：真正的"去纹理"发生在 clay.py 的材质替换里，不是这里。
    """
    name = group_name or "白模材质替换"

    existing = bpy.data.node_groups.get(name)
    if existing:
        bpy.data.node_groups.remove(existing, do_unlink=True)

    group = bpy.data.node_groups.new(type="CompositorNodeTree", name=name)
    group.color_tag = "NONE"
    group.description = ""

    group.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    group.interface.new_socket(name="Image", in_out="INPUT", socket_type="NodeSocketColor")

    group_input = group.nodes.new("NodeGroupInput")
    group_input.name = "Group Input"
    group_input.location = (-420, 0)

    group_output = group.nodes.new("NodeGroupOutput")
    group_output.name = "Group Output"
    group_output.location = (300, 0)
    try:
        group_output.is_active_output = True
    except AttributeError:
        pass

    huesat = group.nodes.new("CompositorNodeHueSat")
    huesat.name = "去色"
    huesat.label = "去色 (Saturation=0)"
    huesat.location = (-100, 0)

    # 按 identifier 定位接口，避免不同版本的下标差异
    for s in huesat.inputs:
        ident = (s.identifier or "").lower()
        if "saturation" in ident:
            s.default_value = 0.0
        elif ident == "fac":
            s.default_value = 1.0

    group.links.new(group_input.outputs[0], huesat.inputs[0])
    group.links.new(huesat.outputs[0], group_output.inputs[0])
    return group
