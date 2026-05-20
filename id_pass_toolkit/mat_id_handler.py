import bpy
import random


def assign_material_id():
    """为所有材质分配材质ID (pass_index)"""
    mats = list(bpy.data.materials)
    if not mats:
        return 0
    ids = [(i + 1) * 10 for i in range(len(mats))]
    random.shuffle(ids)
    for mat, mid in zip(mats, ids):
        mat.pass_index = mid
    return len(mats)
