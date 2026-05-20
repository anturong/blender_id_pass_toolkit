import bpy
import os
import traceback
import fnmatch
import json
from datetime import datetime

bl_info = {
    "name": "Batch Run Scripting",
    "author": "Gemini",
    "version": (3, 5, 1),
    "blender": (4, 2, 0),
    "location": "View3D > N-Panel > Batch Run Scripting",
    "description": "Batch automation for assets",
    "category": "Automation",
}

ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
EXTERNAL_SCRIPT_DIR = os.path.join(ADDON_DIR, "external script")
LOG_DIR = os.path.join(ADDON_DIR, "logs")
LAST_LOG_FILE = os.path.join(LOG_DIR, "last_run.log")
HISTORY_LOG_FILE = os.path.join(LOG_DIR, "history.log")


def ensure_runtime_dirs():
    os.makedirs(EXTERNAL_SCRIPT_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)


def append_log_line(message):
    ensure_runtime_dirs()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{timestamp} {message}\n"
    with open(LAST_LOG_FILE, "a", encoding="utf-8", errors="ignore") as f:
        f.write(line)
    with open(HISTORY_LOG_FILE, "a", encoding="utf-8", errors="ignore") as f:
        f.write(line)


def reset_last_log(title):
    ensure_runtime_dirs()
    header = f"{'=' * 24} {title} {'=' * 24}\n"
    with open(LAST_LOG_FILE, "w", encoding="utf-8", errors="ignore") as f:
        f.write(header)


def list_external_scripts(self, context):
    ensure_runtime_dirs()
    items = []
    for name in sorted(os.listdir(EXTERNAL_SCRIPT_DIR)):
        path = os.path.join(EXTERNAL_SCRIPT_DIR, name)
        if os.path.isfile(path) and name.lower().endswith(".py"):
            items.append((name, name, path))
    if not items:
        items.append(("NONE", "No Scripts Found", EXTERNAL_SCRIPT_DIR))
    return items


def get_selected_script_path(script_name):
    if not script_name or script_name == "NONE":
        return ""
    return os.path.join(EXTERNAL_SCRIPT_DIR, script_name)


def log_backend(message):
    tagged = f"[Batch Run] {message}"
    print(tagged)
    append_log_line(tagged)


def read_idpass_status(scene):
    result_raw = scene.get("idpass_last_result", "")
    result = {}
    if result_raw:
        try:
            result = json.loads(result_raw)
        except Exception:
            result = {}
    return {
        "status": scene.get("idpass_last_status", "idle"),
        "message": scene.get("idpass_last_message", ""),
        "time": scene.get("idpass_last_run_time", 0.0),
        "result": result,
    }

# --- 属性定义 ---
class BatchFileItem(bpy.types.PropertyGroup):
    name: bpy.props.StringProperty()
    real_path: bpy.props.StringProperty()
    selected: bpy.props.BoolProperty(default=True)

class BatchToolSettings(bpy.types.PropertyGroup):
    source_path: bpy.props.StringProperty(name="Source Dir", subtype='DIR_PATH')
    extension: bpy.props.StringProperty(
        name="Pattern",
        description="Supports * and ? wildcards, e.g., *.blend or *.fbx",
        default="*.blend"
    )
    include_sub: bpy.props.BoolProperty(name="Recursive", default=True)
    
    use_import_cmd: bpy.props.BoolProperty(name="Use API Cmd", default=True)
    import_cmd: bpy.props.StringProperty(name="API Command", default="bpy.ops.wm.open_mainfile")
    
    use_external_script: bpy.props.BoolProperty(name="Use Ext Script", default=True)
    external_script_name: bpy.props.EnumProperty(name="Script", items=list_external_scripts)
    
    use_output_dir: bpy.props.BoolProperty(name="Output Dir", default=True)
    output_path: bpy.props.StringProperty(name="Directory", subtype='DIR_PATH')
    use_pack: bpy.props.BoolProperty(name="Pack Textures", default=True)
    use_purge_before_save: bpy.props.BoolProperty(name="Purge Data", default=True)
    
    file_list: bpy.props.CollectionProperty(type=BatchFileItem)
    active_index: bpy.props.IntProperty()

# UI列表
class BATCH_UL_FileList(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        col = layout.column(align=True)
        row = col.row(align=True)
        row.prop(item, "selected", text="")
        row.label(text=item.name, icon='FILE')
        
        display_path = item.real_path
        if len(display_path) > 50:
            display_path = "..." + display_path[-47:]
        col.label(text=display_path, icon='DOT')

# --- 核心逻辑 ---
def safe_append_blend(file_path):
    try:
        with bpy.data.libraries.load(file_path) as (data_from, data_to):
            data_to.objects = data_from.objects
        for obj in data_to.objects:
            if obj is not None:
                if obj.name not in bpy.context.scene.collection.objects:
                    if obj.instance_type == 'COLLECTION' and obj.instance_collection:
                        bpy.context.scene.collection.objects.link(obj)
                    else:
                        bpy.context.scene.collection.objects.link(obj)
        return True
    except Exception as e:
        log_backend(f"Blend safe append error: {e}")
        return False

def smart_import(operator_path, file_path):
    try:
        parts = operator_path.split('.')
        if len(parts) < 4:
            return False
        op_group = getattr(bpy.ops, parts[2])
        op_func = getattr(op_group, parts[3])
        all_params = op_func.get_rna_type().properties.keys()
        path_key = next(
            (k for k in ['filepath', 'file_path', 'path', 'filename'] if k in all_params),
            None
        )
        if not path_key:
            log_backend(f"Path param not found: {operator_path}")
            return False
        op_func('EXEC_DEFAULT', **{path_key: file_path})
        return True
    except Exception as e:
        log_backend(f"Import error: {e}")
        return False

def deep_clean_scene():
    if bpy.ops.object.mode_set.poll():
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()

def remove_colls(colls):
    for c in colls:
        remove_colls(c.children)
        try:
            bpy.data.collections.remove(c)
        except Exception:
            pass

# --- 扫描 ---
class BATCH_OT_SearchFiles(bpy.types.Operator):
    bl_idname = "batch.search_files"
    bl_label = "Scan Files"

    def execute(self, context):
        props = context.scene.batch_tool_props
        props.file_list.clear()
        
        s_path = bpy.path.abspath(props.source_path).strip().replace('"', '')
        reset_last_log("Batch Run Scan")
        log_backend(f"开始扫描: source='{s_path}' pattern='{props.extension}' recursive={props.include_sub}")
        if not os.path.exists(s_path):
            self.report({'ERROR'}, "Directory does not exist!")
            log_backend("扫描失败：源目录不存在")
            return {'CANCELLED'}
            
        pattern = props.extension.lower()
        MAX_FILES = 5000
        
        for root, _, files in os.walk(s_path):
            for f in files:
                if fnmatch.fnmatch(f.lower(), pattern):
                    full_path = os.path.join(root, f)
                    item = props.file_list.add()
                    item.real_path = full_path
                    safe_name = os.path.basename(full_path)
                    try:
                        safe_name = safe_name.encode('utf-8', 'surrogateescape').decode('utf-8', 'replace')
                        item.name = "".join(c for c in safe_name if not (0xD800 <= ord(c) <= 0xDFFF))
                    except Exception:
                        item.name = "Unknown_File"
                        
                    if len(props.file_list) >= MAX_FILES:
                        self.report({'WARNING'}, f"Reached max limit of {MAX_FILES} files!")
                        log_backend(f"扫描达到上限: {MAX_FILES}")
                        return {'FINISHED'}
            if not props.include_sub:
                break
                
        self.report({'INFO'}, f"Scan complete. Found {len(props.file_list)} files.")
        log_backend(f"扫描完成: found={len(props.file_list)}")
        return {'FINISHED'}

# --- 批处理 ---
class BATCH_OT_RunAutomation(bpy.types.Operator):
    bl_idname = "batch.run_automation"
    bl_label = "Run Batch Scripting"

    def execute(self, context):
        props = context.scene.batch_tool_props
        files_to_process = [f for f in props.file_list if f.selected]
        is_saved = bool(bpy.data.filepath)
        reset_last_log("Batch Run Execute")
        
        if not files_to_process:
            self.report({'WARNING'}, "No files selected!")
            log_backend("批处理取消：未选择任何文件")
            return {'CANCELLED'}

        out_dir = ""
        if props.use_output_dir:
            out_dir = bpy.path.abspath(props.output_path).strip() if props.output_path else ""
            if not out_dir:
                self.report({'ERROR'}, "Output directory not set!")
                log_backend("批处理取消：已启用 Output Dir 但未设置目录")
                return {'CANCELLED'}
            if not os.path.exists(out_dir):
                os.makedirs(out_dir, exist_ok=True)
                log_backend(f"已创建输出目录: {out_dir}")
        else:
            log_backend("已关闭 Output Dir：输出将保存到源文件同目录")
            
        script_body = ""
        script_path = get_selected_script_path(props.external_script_name)
        if props.use_external_script and not script_path:
            self.report({'ERROR'}, "No external script selected!")
            log_backend("批处理取消：未选择 Ext Script")
            return {'CANCELLED'}
        if script_path and os.path.exists(script_path):
            with open(script_path, 'r', encoding='utf-8', errors='ignore') as f:
                script_body = f.read()
            log_backend(f"已加载外部脚本: {script_path}")
                
        success_count = 0
        error_count = 0
        log_backend(
            "开始批处理: files={} use_output_dir={} output='{}' pack_textures={} saved={}".format(
                len(files_to_process),
                props.use_output_dir,
                out_dir,
                props.use_pack,
                is_saved,
            )
        )
        
        for item in files_to_process:
            f_path = item.real_path
            fn = os.path.basename(f_path)
            is_blend = fn.lower().endswith('.blend')
            log_backend(f"处理文件: {f_path}")
            
            try:
                deep_clean_scene()
                remove_colls(bpy.context.scene.collection.children)
                for _ in range(3):
                    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
                    
                old_objs = set(bpy.data.objects.keys())
                
                if is_blend:
                    if not safe_append_blend(f_path):
                        log_backend(f"Skip (append failed): {fn}")
                        error_count += 1
                        continue
                else:
                    if props.use_import_cmd:
                        if not smart_import(props.import_cmd, f_path):
                            log_backend(f"Skip (import failed): {fn}")
                            error_count += 1
                            continue
                            
                new_objs = [obj for name, obj in bpy.data.objects.items() if name not in old_objs]
                
                if props.use_external_script and script_body:
                    log_backend(f"执行外部脚本: {fn}")
                    idpass_status = read_idpass_status(context.scene)
                    exec(script_body, {
                        "__builtins__": __builtins__,
                        "__name__": "__main__",
                        "bpy": bpy,
                        "context": context,
                        "物体": [o for o in new_objs if o.type == 'MESH'],
                        "文件路径": f_path,
                        "idpass_status": idpass_status,
                        "batch_log": log_backend,
                        "addon_external_script_dir": EXTERNAL_SCRIPT_DIR,
                        "addon_log_file": LAST_LOG_FILE,
                    })
                    
                if props.use_pack:
                    if not is_saved:
                        log_backend(f"跳过 Pack Textures：当前 Blender 会话未保存，文件 {fn}")
                    else:
                        try:
                            bpy.ops.file.pack_all()
                            log_backend(f"Pack Textures 完成: {fn}")
                        except Exception as e:
                            log_backend(f"Pack Textures 失败: {fn} | {e}")
                        
                if props.use_purge_before_save:
                    for _ in range(3):
                        try:
                            bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
                        except Exception:
                            pass
                            
                save_name = fn.rsplit('.', 1)[0] + "_processed.blend"
                save_dir = out_dir if props.use_output_dir else os.path.dirname(f_path)
                save_path = os.path.join(save_dir, save_name)
                bpy.ops.wm.save_as_mainfile(
                    filepath=save_path,
                    check_existing=False,
                    copy=False
                )
                log_backend(f"DONE: {save_path}")
                success_count += 1
                
            except Exception as e:
                log_backend(f"ERROR: {fn} | {traceback.format_exc()}")
                error_count += 1
                
        self.report({'INFO'}, f"Task complete: Success {success_count}, Failed {error_count}")
        log_backend(f"任务完成: success={success_count} failed={error_count}")
        return {'FINISHED'}

# --- UI ---
class BATCH_PT_MainPanel(bpy.types.Panel):
    bl_label = "Batch Run Scripting"
    bl_idname = "BATCH_PT_MainPanel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Batch Run Scripting'

    def draw(self, context):
        layout = self.layout
        props = context.scene.batch_tool_props

        # --- File Source Section ---
        box = layout.box()
        box.label(text="File Source", icon='FILEBROWSER')
        
        row = box.row(align=True)
        row.label(text="Dir:", icon='FILE_FOLDER')
        row.prop(props, "source_path", text="")
        
        row = box.row(align=True)
        row.label(text="Pattern:")
        row.prop(props, "extension", text="")
        
        row = box.row(align=True)
        row.label(text="Recursive:")
        row.prop(props, "include_sub", text="")
        
        box.separator()
        box.operator("batch.search_files", icon='FILE_REFRESH', text="Scan Files")

        # --- Execution Settings Section ---
        box = layout.box()
        box.label(text="Execution Settings", icon='SETTINGS')
        
        # 复选框与输入框同行，并去掉输入框的文字UI
        row = box.row(align=True)
        row.prop(props, "use_import_cmd", text="Use API")
        sub = row.row(align=True)
        sub.active = props.use_import_cmd
        sub.prop(props, "import_cmd", text="")
        
        row = box.row(align=True)
        row.prop(props, "use_external_script", text="Ext Script")
        sub = row.row(align=True)
        sub.active = props.use_external_script
        sub.prop(props, "external_script_name", text="")
        box.label(text=f"Script Dir: {EXTERNAL_SCRIPT_DIR}", icon='LOCKED')
            
        row = box.row(align=True)
        row.prop(props, "use_output_dir", text="Output Dir")
        sub = row.row(align=True)
        sub.active = props.use_output_dir
        sub.prop(props, "output_path", text="")
        
        row = box.row(align=True)
        row.prop(props, "use_pack")
        row.prop(props, "use_purge_before_save")

        if not bpy.data.filepath:
            box.label(text="未保存时会跳过 Pack Textures", icon='ERROR')

        # --- Action Button ---
        layout.separator()
        layout.operator("batch.run_automation", icon='PLAY', text="Batch Run Scripting")

        # --- File List Section ---
        if props.file_list:
            layout.separator()
            box = layout.box()
            box.label(text=f"Scan Results: {len(props.file_list)} files", icon='INFO')
            box.template_list(
                "BATCH_UL_FileList", "",
                props, "file_list",
                props, "active_index",
                rows=8
            )

# --- 注册 ---
classes = (
    BatchFileItem,
    BatchToolSettings,
    BATCH_UL_FileList,
    BATCH_OT_SearchFiles,
    BATCH_OT_RunAutomation,
    BATCH_PT_MainPanel,
)

def register():
    ensure_runtime_dirs()
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.batch_tool_props = bpy.props.PointerProperty(type=BatchToolSettings)

def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.batch_tool_props

if __name__ == "__main__":
    register()
