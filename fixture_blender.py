"""Create temporary keymap differences for the integration test only."""
import bpy
from pathlib import Path
import os

cfg = Path(bpy.utils.user_resource('CONFIG'))
assert cfg == Path(os.environ['TMPDIR'])/'prefs' == Path.home()/'prefs'
assert not (cfg/'userpref.blend').exists() and bpy.app.background
ks = bpy.context.window_manager.keyconfigs
bpy.utils.keyconfig_init()
ks.update()
mesh = ks.user.keymaps['Mesh'].keymap_items
next(i for i in mesh if i.idname == 'mesh.loopcut_slide').type = 'F8'
next(i for i in mesh if i.idname == 'mesh.inset').active = False
mesh.new('mesh.subdivide', 'F9', 'PRESS', alt=True)
ks.update()
assert bpy.ops.wm.save_userpref() == {'FINISHED'}
