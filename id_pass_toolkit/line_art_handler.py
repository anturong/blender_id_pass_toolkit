import bpy
import typing
import re  # ← 新增

def build_line_art_group(group_name: str, use_constant_edge: bool):
    """构建线稿节点组"""
    # 先清理同名旧组及所有 Blender 自动编号变体（如 线稿.001, 线稿.002）
    pattern = re.escape(group_name) + r'(\.\d+)?$'
    for ng in list(bpy.data.node_groups):
        if re.match(pattern, ng.name):
            bpy.data.node_groups.remove(ng, do_unlink=True)

    ng = bpy.data.node_groups.new(type='CompositorNodeTree', name=group_name)
    # ... 后续代码完全不变 ...


    # Socket 线稿 (输出) —— 修复：改为 NodeSocketColor，与其他通道一致
    out_socket = ng.interface.new_socket(name="线稿", in_out='OUTPUT', socket_type='NodeSocketColor')
    out_socket.default_value = (0.0, 0.0, 0.0, 1.0)
    out_socket.attribute_domain = 'POINT'
    out_socket.structure_type = 'AUTO'

    # Socket Normal (输入)
    normal_socket = ng.interface.new_socket(name="Normal", in_out='INPUT', socket_type='NodeSocketColor')
    normal_socket.default_value = (1.0, 1.0, 1.0, 1.0)
    normal_socket.attribute_domain = 'POINT'
    normal_socket.hide_value = True
    normal_socket.default_input = 'VALUE'
    normal_socket.structure_type = 'AUTO'

    # Socket From Min (输入)
    from_min_socket = ng.interface.new_socket(name="From Min", in_out='INPUT', socket_type='NodeSocketFloat')
    from_min_socket.default_value = 0.3700000047683716
    from_min_socket.min_value = -10000.0
    from_min_socket.max_value = 10000.0
    from_min_socket.subtype = 'NONE'
    from_min_socket.attribute_domain = 'POINT'
    from_min_socket.default_input = 'VALUE'
    from_min_socket.structure_type = 'AUTO'

    # Socket From Max (输入)
    from_max_socket = ng.interface.new_socket(name="From Max", in_out='INPUT', socket_type='NodeSocketFloat')
    from_max_socket.default_value = 1.7200000286102295
    from_max_socket.min_value = -10000.0
    from_max_socket.max_value = 10000.0
    from_max_socket.subtype = 'NONE'
    from_max_socket.attribute_domain = 'POINT'
    from_max_socket.default_input = 'VALUE'
    from_max_socket.structure_type = 'AUTO'

    # Initialize nodes
    group_output = ng.nodes.new("NodeGroupOutput")
    group_output.name = "Group Output"
    group_output.is_active_output = True

    group_input = ng.nodes.new("NodeGroupInput")
    group_input.name = "Group Input"

    filter_node = ng.nodes.new("CompositorNodeFilter")
    filter_node.name = "Filter"
    filter_node.filter_type = 'SOBEL'
    filter_node.inputs[0].default_value = 1.0

    map_range = ng.nodes.new("ShaderNodeMapRange")
    map_range.name = "Map Range"
    map_range.clamp = True
    map_range.data_type = 'FLOAT'
    map_range.interpolation_type = 'LINEAR'
    map_range.inputs[3].default_value = 0.0
    map_range.inputs[4].default_value = 1.0

    invert_color = ng.nodes.new("CompositorNodeInvert")
    invert_color.name = "Invert Color"
    invert_color.inputs[0].default_value = 1.0
    invert_color.inputs[2].default_value = True
    invert_color.inputs[3].default_value = False

    color_ramp = ng.nodes.new("ShaderNodeValToRGB")
    color_ramp.name = "Color Ramp"
    color_ramp.color_ramp.color_mode = 'RGB'
    color_ramp.color_ramp.hue_interpolation = 'NEAR'
    color_ramp.color_ramp.interpolation = 'LINEAR'
    color_ramp.color_ramp.elements.remove(color_ramp.color_ramp.elements[0])
    color_ramp_cre_0 = color_ramp.color_ramp.elements[0]
    color_ramp_cre_0.position = 0.12990884482860565
    color_ramp_cre_0.alpha = 1.0
    color_ramp_cre_0.color = (0.0, 0.0, 0.0, 1.0)
    color_ramp_cre_1 = color_ramp.color_ramp.elements.new(0.1873106062412262)
    color_ramp_cre_1.alpha = 1.0
    color_ramp_cre_1.color = (0.9110829830169678, 0.9110829830169678, 0.9110829830169678, 1.0)
    color_ramp_cre_2 = color_ramp.color_ramp.elements.new(0.9063442945480347)
    color_ramp_cre_2.alpha = 1.0
    color_ramp_cre_2.color = (1.0, 1.0, 1.0, 1.0)

    # Set locations
    ng.nodes["Group Output"].location = (451.8643798828125, 0.0)
    ng.nodes["Group Input"].location = (-457.7265319824219, 113.09552764892578)
    ng.nodes["Filter"].location = (-178.1435089111328, 300.5948181152344)
    ng.nodes["Map Range"].location = (-24.253921508789062, 86.08594512939453)
    ng.nodes["Invert Color"].location = (272.0000305175781, 54.16483688354492)
    ng.nodes["Color Ramp"].location = (96.4525146484375, 400.7223205566406)

    # Set dimensions
    for node_name in ["Group Output", "Group Input", "Filter", "Map Range", "Invert Color"]:
        ng.nodes[node_name].width = 140.0
        ng.nodes[node_name].height = 100.0
    ng.nodes["Color Ramp"].width = 240.0
    ng.nodes["Color Ramp"].height = 100.0

    # Initialize links
    ng.links.new(ng.nodes["Filter"].outputs[0], ng.nodes["Map Range"].inputs[0])
    ng.links.new(ng.nodes["Group Input"].outputs[0], ng.nodes["Filter"].inputs[1])
    ng.links.new(ng.nodes["Invert Color"].outputs[0], ng.nodes["Group Output"].inputs[0])
    ng.links.new(ng.nodes["Group Input"].outputs[1], ng.nodes["Map Range"].inputs[1])
    ng.links.new(ng.nodes["Color Ramp"].outputs[0], ng.nodes["Invert Color"].inputs[1])
    ng.links.new(ng.nodes["Map Range"].outputs[0], ng.nodes["Color Ramp"].inputs[0])
    ng.links.new(ng.nodes["Group Input"].outputs[2], ng.nodes["Map Range"].inputs[2])

    return ng
