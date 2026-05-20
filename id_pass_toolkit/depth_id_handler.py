import bpy


def build_depth_group(group_name=None, use_constant=False):
    """构建深度合成节点组"""
    name = group_name or "深度合成节点"

    # 修复：先清理同名旧组，防止自动重命名为 .001 导致引用断裂
    existing = bpy.data.node_groups.get(name)
    if existing:
        bpy.data.node_groups.remove(existing, do_unlink=True)

    group = bpy.data.node_groups.new(type='CompositorNodeTree', name=name)
    group.color_tag = 'NONE'
    group.description = ""

    # Socket 深度
    ___socket = group.interface.new_socket(name="深度", in_out='OUTPUT', socket_type='NodeSocketColor')
    ___socket.default_value = (0.800000011920929, 0.800000011920929, 0.800000011920929, 1.0)
    ___socket.attribute_domain = 'POINT'

    # Socket depth
    depth_socket = group.interface.new_socket(name="depth", in_out='INPUT', socket_type='NodeSocketFloat')
    depth_socket.default_value = 1.0
    depth_socket.min_value = 0.0
    depth_socket.max_value = 1.0
    depth_socket.subtype = 'NONE'
    depth_socket.attribute_domain = 'POINT'

    # Initialize nodes
    # Node Group Input | 组输入
    group_input______ = group.nodes.new("NodeGroupInput")
    group_input______.name = "Group Input | 组输入"

    # Node Group Output | 组输出
    group_output______ = group.nodes.new("NodeGroupOutput")
    group_output______.name = "Group Output | 组输出"
    group_output______.is_active_output = True

    # Node Normalize | 规格化
    normalize______ = group.nodes.new("CompositorNodeNormalize")
    normalize______.name = "Normalize | 规格化"

    # Node Combine Color | 合并颜色
    combine_color_______ = group.nodes.new("CompositorNodeCombineColor")
    combine_color_______.name = "Combine Color | 合并颜色"
    combine_color_______.mode = 'RGB'
    combine_color_______.ycc_mode = 'ITUBT709'
    combine_color_______.inputs[3].default_value = 1.0

    # Node Invert Color | 反色
    invert_color_____ = group.nodes.new("CompositorNodeInvert")
    invert_color_____.name = "Invert Color | 反色"
    invert_color_____.invert_alpha = False
    invert_color_____.invert_rgb = True
    invert_color_____.inputs[0].default_value = 0.8950276374816895

    # Set locations
    group.nodes["Group Input | 组输入"].location = (-800.0, 0.0)
    group.nodes["Group Output | 组输出"].location = (1384.1309814453125, 317.0264587402344)
    group.nodes["Normalize | 规格化"].location = (-397.695068359375, 464.9908142089844)
    group.nodes["Combine Color | 合并颜色"].location = (60.24609375, 598.8161010742188)
    group.nodes["Invert Color | 反色"].location = (979.2377319335938, 488.344970703125)

    # Set dimensions
    group.nodes["Group Input | 组输入"].width = 140.0
    group.nodes["Group Input | 组输入"].height = 100.0
    group.nodes["Group Output | 组输出"].width = 140.0
    group.nodes["Group Output | 组输出"].height = 100.0
    group.nodes["Normalize | 规格化"].width = 140.0
    group.nodes["Normalize | 规格化"].height = 100.0
    group.nodes["Combine Color | 合并颜色"].width = 209.84902954101562
    group.nodes["Combine Color | 合并颜色"].height = 100.0
    group.nodes["Invert Color | 反色"].width = 140.0
    group.nodes["Invert Color | 反色"].height = 100.0

    # Initialize links
    group.links.new(
        group.nodes["Normalize | 规格化"].outputs[0],
        group.nodes["Combine Color | 合并颜色"].inputs[0]
    )
    group.links.new(
        group.nodes["Normalize | 规格化"].outputs[0],
        group.nodes["Combine Color | 合并颜色"].inputs[1]
    )
    group.links.new(
        group.nodes["Normalize | 规格化"].outputs[0],
        group.nodes["Combine Color | 合并颜色"].inputs[2]
    )
    group.links.new(
        group.nodes["Group Input | 组输入"].outputs[0],
        group.nodes["Normalize | 规格化"].inputs[0]
    )
    group.links.new(
        group.nodes["Combine Color | 合并颜色"].outputs[0],
        group.nodes["Invert Color | 反色"].inputs[1]
    )
    group.links.new(
        group.nodes["Invert Color | 反色"].outputs[0],
        group.nodes["Group Output | 组输出"].inputs[0]
    )

    return group
