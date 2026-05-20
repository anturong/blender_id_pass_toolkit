import bpy
import random


def assign_color_id():
    """为所有MESH物体分配色彩ID (pass_index)"""
    objs = [o for o in bpy.data.objects if o.type == 'MESH']
    if not objs:
        return 0
    ids = [(i + 1) * 10 for i in range(len(objs))]
    random.shuffle(ids)
    for obj, oid in zip(objs, ids):
        obj.pass_index = oid
    return len(objs)
