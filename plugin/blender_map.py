"""Run inside the background Blender sandbox. Read the merged, active user keymap."""
import gettext
import sys

import bpy

sys.path.insert(0, '/app')
from keys import BLENDER, add, compact, identity


LABELS = {
    'transform.translate':'Переместить', 'transform.rotate':'Повернуть', 'transform.resize':'Масштаб',
    'object.join':'Объединить объекты', 'object.duplicate_move_linked':'Связанная копия',
    'object.hide_view_clear':'Показать скрытое', 'object.mode_set:OBJECT':'Объектный режим',
    'view3d.rotate':'Вращать вид', 'view3d.move':'Панорама', 'view3d.zoom':'Масштаб вида',
    'view3d.view_selected':'Фокус на выделенном', 'view3d.view_camera':'Вид из камеры',
    'view3d.localview':'Локальный вид', 'view3d.camera_to_view':'Камеру по виду',
    'mesh.edge_face_add':'Создать ребро / грань', 'mesh.knife_tool':'Нож', 'mesh.subdivide':'Подразделить',
    'mesh.reveal':'Показать скрытое', 'mesh.duplicate_move':'Дублировать', 'uv.unwrap':'Развернуть UV',
    'wm.call_menu:VIEW3D_MT_edit_mesh_merge':'Объединить вершины',
    'wm.call_menu:VIEW3D_MT_mesh_add':'Добавить в сетку',
    'wm.call_menu_pie:VIEW3D_MT_shading_pie':'Режим отображения',
    'wm.call_menu_pie:VIEW3D_MT_snap_pie':'Привязка',
    'wm.context_toggle:space_data.show_region_ui':'Боковая панель',
    'wm.context_toggle:space_data.show_region_toolbar':'Панель инструментов',
    'wm.context_toggle:tool_settings.use_snap':'Включить привязку',
    'wm.context_toggle:space_data.overlay.show_overlays':'Наложения',
    'wm.save_as_mainfile':'Сохранить как', 'wm.open_mainfile':'Открыть файл',
}
PRIORITY = list(BLENDER)[:9]
GROUPS = ['Object Mode','Object Non-modal','Mesh','3D View','3D View Generic','UV Editor','Window','Screen']


def key_name(item):
    text = item.to_string().replace('Space Bar', 'Space').replace('Numpad ', 'Num ')
    for src, dst in [('Left Mouse','ЛКМ'), ('Right Mouse','ПКМ'), ('Middle Mouse','СКМ'),
                     ('Wheel Up','Колесо ↑'), ('Wheel Down','Колесо ↓'), ('Return','Enter'),
                     ('dbl-', '2×'), ('drag-', 'Тянуть ')]:
        text = text.replace(src, dst)
    mods = []
    while True:
        prefix, _, rest = text.partition(' ')
        if not rest or prefix not in ('Shift', 'Ctrl', 'Alt', 'OS', 'Cmd', 'Hyper'):
            break
        mods.append('Super' if prefix == 'OS' else prefix)
        text = rest
    if 'Ctrl' in mods:
        mods.insert(0, mods.pop(mods.index('Ctrl')))
    return '+'.join(mods+[text]) + (' ↑ отп.' if item.value == 'RELEASE' else '')


def describe(item, group, ru):
    op = item.idname or item.propvalue
    props = item.properties
    variant = {'object.mode_set':'mode', 'mesh.bevel':'affect', 'wm.call_menu':'name',
               'wm.call_menu_pie':'name', 'wm.context_toggle':'data_path'}.get(op)
    if variant:
        op += ':' + str(getattr(props, variant, ''))
    if op == 'wm.save_mainfile' and getattr(props,'incremental',False):
        op += ':incremental'
    pair = (group, op)
    rank = PRIORITY.index(pair)+1 if pair in PRIORITY else 0
    if pair in BLENDER:
        return identity(*pair), BLENDER[pair][0], rank
    values = {k:v.to_dict() if hasattr(v,'to_dict') else v for k,v in props.items()} if props else {}
    # Distinguish variants such as three selection modes, even when they share the operator.
    uid = identity(group, op, repr(sorted(values.items())))
    title = LABELS.get(op) or ru.pgettext('Operator', item.name or op.replace('_', ' ').capitalize())
    if op == 'mesh.select_mode':
        mode = {'VERT':'Вершины', 'EDGE':'Рёбра', 'FACE':'Грани'}.get(props.type, props.type)
        title = mode + (' · добавить' if props.use_extend else '') + (' · расширить' if props.use_expand else '')
    if op == 'render.render':
        title = 'Рендер анимации' if props.animation else 'Рендер кадра'
    return uid, title, rank


def collect():
    version = '%d.%d' % bpy.app.version[:2]
    if not bpy.app.background or version != sys.argv[-1]:
        raise ValueError('Unexpected Blender version or mode')
    ru = gettext.translation('blender', f'/usr/share/blender/{version}/datafiles/locale', languages=['ru'], fallback=True)
    prefs = bpy.context.preferences
    active = prefs.keymap.active_keyconfig
    prefs.view.use_translate_interface = False
    configs = bpy.context.window_manager.keyconfigs
    # Background mode starts with empty shells for most maps; load both default and active presets.
    bpy.utils.keyconfig_init()
    configs.update()
    if configs.active.name != active or not configs.user.keymaps.get('Window'):
        raise ValueError('Active preset unavailable')
    rows = {}
    for km in configs.user.keymaps:
        for item in km.keymap_items:
            if not item.active or item.map_type not in {'KEYBOARD','MOUSE'} or item.type in {'NONE','MOUSEMOVE'}:
                continue
            uid, label, rank = describe(item, km.name, ru)
            hint = item.idname or item.propvalue
            if item.name and item.name != label:
                hint = item.name + ' · ' + hint
            add(rows, uid, label, key_name(item), km.name, rank, hint, item.is_user_modified or item.is_user_defined)
    def order(row):
        group = row['group']
        return (not row.get('custom'), row.get('rank',100), GROUPS.index(group) if group in GROUPS else 99, group, row['title'])
    return {'source': version + ' · ' + active.replace('_', ' '), 'rows': sorted(rows.values(), key=order)}


if __name__ == '__main__':
    print('HOTKEYS:' + compact(collect()), flush=True)
