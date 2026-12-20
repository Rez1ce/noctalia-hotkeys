"""Read shortcut metadata. Never execute commands obtained from key bindings."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tomllib


def clean(text):
    return ' '.join(str(text).split())[:120]


def identity(*parts):
    # Persist action identity, not its current chord or a possibly sensitive command line.
    raw = json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.blake2s(raw, digest_size=12).hexdigest()


def add(rows, uid, title, chord, group, rank=0, hint='', custom=False):
    if not title or not chord:
        return
    row = rows.setdefault(uid, dict(id=uid, title=clean(title), keys=[], group=clean(group)))
    if rank:
        row['rank'] = rank
    if hint:
        row['hint'] = clean(hint)
    if custom:
        row['custom'] = True
    if chord not in row['keys']:
        row['keys'].insert(0 if custom else len(row['keys']), chord)
    # Normalizing thousands of UTF-8 strings inside a Noctalia input callback exceeds its CPU budget.
    fields = [row['title'], row['group'], row.get('hint', '')]
    query = '/'.join(fields) + '|' + '|'.join(row['keys']) + '|'
    row['index'] = re.sub(r'[+\s]', '', query.lower())


# Action labels are not bindings. Defaults only choose which *present* actions to star.
SYSTEM = {
    'panel-toggle launcher': 'Поиск приложений', 'panel-toggle clipboard': 'Буфер обмена',
    'panel-toggle control-center': 'Центр управления', 'panel-toggle session': 'Меню сеанса',
    'settings-toggle': 'Настройки Noctalia', 'window-switcher': 'Переключатель окон',
    'window-switcher hold': 'Следующее окно', 'window-switcher hold reverse': 'Предыдущее окно',
    'window-toggle-pinned': 'Закрепить окно', 'window-close': 'Закрыть окно',
    'window-toggle-fullscreen': 'На весь экран', 'window-toggle-maximize-to-edges': 'Развернуть окно',
    'window-toggle-floating': 'Плавающее окно', 'window-clear-region': 'Снять привязку к краю',
    'overview-toggle': 'Обзор окон', 'overview-open': 'Открыть обзор', 'overview-close': 'Закрыть обзор',
    'workspace-previous': 'Предыдущий стол', 'workspace-next': 'Следующий стол',
    'screenshot-region': 'Снимок области', 'screenshot-fullscreen': 'Снимок экрана',
    'brightness-up': 'Ярче', 'brightness-down': 'Темнее', 'volume-up': 'Громче',
    'volume-down': 'Тише', 'volume-mute': 'Выключить звук', 'mic-mute': 'Выключить микрофон',
    'media next': 'Следующий трек', 'media previous': 'Предыдущий трек', 'media toggle': 'Пуск / пауза',
    'submap reset': 'Выйти из подрежима', 'keyboard-layout-cycle': 'Смена раскладки',
}
FAVORITES = ['panel-toggle launcher', 'panel-toggle control-center', 'panel-toggle clipboard',
             'screenshot-region', 'window-toggle-pinned', 'window-toggle-maximize-to-edges',
             'window-opacity-change +', 'window-opacity-change -']
DIRECTIONS = {'up': 'вверх', 'down': 'вниз', 'left': 'влево', 'right': 'вправо', 'top': 'вверх', 'bottom': 'вниз'}
TOKENS = {'Return': 'Enter', 'KP_Enter': 'Num Enter', 'ISO_Left_Tab': 'Tab', 'space': 'Space',
          'Control': 'Ctrl', 'WheelUp': 'Колесо ↑', 'WheelDown': 'Колесо ↓', 'MouseLeft': 'ЛКМ',
          'MouseRight': 'ПКМ', 'MouseMiddle': 'СКМ', 'BackSpace': 'Backspace'}


def chord_name(chord, mod):
    return '+'.join(mod if s == 'Mod' else TOKENS.get(s, s.upper() if len(s) == 1 else s)
                    for s in clean(chord).split('+'))


def describe(action):
    try:
        args = shlex.split(action)
    except ValueError:
        args = action.split()
    if not args:
        return '', '', ''
    group = 'Umbriel'
    if args[0] == 'spawn':
        args = args[1:]
        env = args and Path(args[0]).name == 'env'
        if env:
            args = args[1:]
        while args and ('=' in args[0] or args[0].startswith('-')):
            if env and args[0] in ('-u', '--unset'):
                del args[:2]
            else:
                args.pop(0)
        if not args:
            return '', '', ''
        app = Path(args[0]).name
        if app != 'noctalia' or args[1:2] != ['msg'] or len(args) < 3:
            label = {'ghostty':'Ghostty', 'kitty':'Kitty', 'dolphin':'Dolphin', 'kate':'Kate',
                     'firefox-developer-edition':'Firefox Developer'}.get(app, app)
            return label, 'Приложения', app
        args = args[2:]
        group = 'Noctalia'
    name = ' '.join(args)
    verb = args[0]
    if name in SYSTEM:
        return SYSTEM[name], group, name
    if verb == 'window-opacity-change' and len(args) > 1:
        up = not args[1].startswith('-')
        return ('Прозрачность −' if up else 'Прозрачность +'), group, verb + (' +' if up else ' -')
    for prefix, title in [('output-focus-', 'Фокус на монитор'), ('window-focus-', 'Фокус'),
                          ('window-move-to-output-', 'Перенести окно'), ('window-set-region ', 'Прижать окно')]:
        if name.startswith(prefix) and name[len(prefix):] in DIRECTIONS:
            return title+' '+DIRECTIONS[name[len(prefix):]], group, name
    if verb in ('workspace-switch', 'window-move-to-workspace') and len(args) > 1:
        target = ' '.join(a for a in args[1:] if not a.startswith('--'))
        return ('Стол ' if verb=='workspace-switch' else 'Окно на стол ')+target, group, verb
    return SYSTEM.get(verb, verb.replace('-', ' ')), group, verb


def system_rows(bindings, mod):
    rows = {}
    for raw, entry in bindings.items():
        if isinstance(entry, str):
            entry = {'action': entry}
        if not isinstance(entry, dict) or not isinstance(raw, str):
            continue
        match = re.fullmatch(r'submap\[([^]]+)\],(.+)', raw)
        submap, chord = match.groups() if match else ('', raw)
        for phase in ('action', 'release'):
            action = entry.get(phase)
            if not isinstance(action, str) or not action.strip():
                continue
            label, group, verb = describe(action)
            if submap:
                group += ' · ' + submap
            if phase == 'release':
                group += ' · при отпускании'
            rank = FAVORITES.index(verb)+1 if verb in FAVORITES and not submap else 0
            add(rows, identity('umb', submap, phase, action.strip()), label, chord_name(chord, mod), group, rank, verb)
    return list(rows.values())


NAV = {'validate': 'Подтвердить', 'cancel': 'Отменить', 'left': 'Влево', 'right': 'Вправо',
       'up': 'Вверх', 'down': 'Вниз', 'copy': 'Копировать', 'save': 'Сохранить', 'delete': 'Удалить',
       'tab_next': 'Следующая область', 'tab_previous': 'Предыдущая область', 'select_all': 'Выбрать всё',
       'category_next': 'Следующая категория', 'category_previous': 'Предыдущая категория'}
LAYOUTS = {'grp:alt_shift_toggle': 'Alt+Shift', 'grp:ctrl_shift_toggle': 'Ctrl+Shift',
           'grp:win_space_toggle': 'Super+Space', 'grp:ctrl_alt_toggle': 'Ctrl+Alt',
           'grp:caps_toggle': 'Caps Lock', 'grp:menu_toggle': 'Menu', 'grp:toggle': 'Right Alt'}


def system_catalog(ipc, shell):
    binds = ipc('keybinds')
    if not isinstance(binds, dict):
        raise ValueError('Missing keymap')
    warning = ''
    try:
        mod = ipc('general.mod_key') or 'Mod'
    except READ_ERRORS:
        mod, warning = 'Mod', 'Не удалось определить Mod'
    rows = system_rows(binds, mod)
    extra = {}
    try:
        keyboard = ipc('input.keyboard')
        if not isinstance(keyboard, dict):
            raise TypeError('Invalid keyboard metadata')
        layout, options = keyboard.get('layout', ''), keyboard.get('options', '')
        if not isinstance(layout, str) or not isinstance(options, str):
            raise TypeError('Invalid keyboard layout/options')
    except READ_ERRORS:
        layout, options = '', ''
        warning = warning or 'Нет данных о раскладке'
    if ',' in layout:
        for option in options.split(','):
            if option in LAYOUTS:
                add(extra, identity('layout'), 'Смена раскладки', LAYOUTS[option], 'Клавиатура', 9)
    for name, binds in shell.items():
        for chord in binds if isinstance(binds, list) else [binds]:
            if isinstance(chord, str) and chord:
                add(extra, identity('shell', name), NAV.get(name, name), chord_name(chord, mod), 'Внутри Noctalia', hint=name)
    data = {'source': 'Umbriel + Noctalia', 'rows': rows + list(extra.values())}
    if warning:
        data['warning'] = warning
    return data


UMBRIEL = '/usr/bin/umbriel'
CONFIG = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')
READ_ERRORS = (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError)


def command(*args):
    return subprocess.check_output(args, timeout=1.5, stderr=subprocess.DEVNULL, text=True)


def active(key):
    return json.loads(command(UMBRIEL, 'config', 'get', key, '--json'))['value']


def read_system(ipc=active, shell=None, config=CONFIG/'umbriel/config.toml'):
    warning = ''
    if shell is None:
        try:
            shell = tomllib.loads(command('/usr/bin/noctalia', 'msg', 'config-get', 'keybinds'))
        except READ_ERRORS:
            shell, warning = {}, 'Нет данных панелей Noctalia'
    try:
        data = system_catalog(ipc, shell)
    except READ_ERRORS:
        # Never backfill missing individual keys. An empty map may be intentional.
        for path, warning in [(config, 'Файл Umbriel · без правок сеанса'),
                              (Path('/usr/share/umbriel/config.toml'), 'Справка · пример Umbriel')]:
            try:
                cfg = tomllib.loads(path.read_text())
                values = {'keybinds': cfg['keybinds'], 'general.mod_key': cfg.get('general', {}).get('mod_key', 'Super'),
                          'input.keyboard': cfg.get('input', {}).get('keyboard', {})}
                data = system_catalog(values.__getitem__, shell)
                break
            except READ_ERRORS:
                continue
        else:
            data = system_catalog(lambda key: 'Mod' if key == 'general.mod_key' else {}, shell)
            warning = 'Нет данных Umbriel'
    if warning:
        data['warning'] = warning
    data['rows'].sort(key=lambda row: (row.get('rank', 100), row['group'], row['title'].casefold()))
    return data


# These chords are reference-only. A successful read uses ONLY enabled keymap items.
# Map + operator (+ the variant for menus and bevel) also identifies a favorite after a rebind.
BLENDER = {
    ('Object Non-modal', 'object.mode_set:EDIT'): ('Режим редактирования', 'Tab'),
    ('Object Mode', 'wm.call_menu:VIEW3D_MT_add'): ('Добавить объект', 'Shift+A'),
    ('Object Mode', 'object.duplicate_move'): ('Дублировать объект', 'Shift+D'),
    ('Object Mode', 'wm.call_menu:VIEW3D_MT_object_apply'): ('Применить трансформации', 'Ctrl+A'),
    ('Mesh', 'view3d.edit_mesh_extrude_move_normal'): ('Выдавить', 'E'),
    ('Mesh', 'mesh.inset'): ('Вставка граней', 'I'),
    ('Mesh', 'mesh.loopcut_slide'): ('Петлевой разрез', 'Ctrl+R'),
    ('Mesh', 'mesh.bevel:EDGES'): ('Фаска на рёбрах', 'Ctrl+B'),
    ('Window', 'wm.search_menu'): ('Поиск команд', 'F3'),
    ('Screen', 'ed.undo'): ('Отменить действие', 'Ctrl+Z'),
    ('Screen', 'ed.redo'): ('Вернуть действие', 'Ctrl+Shift+Z'),
    ('Window', 'wm.save_mainfile'): ('Сохранить', 'Ctrl+S'),
    ('Object Mode', 'transform.translate'): ('Переместить', 'G'),
    ('Object Mode', 'transform.rotate'): ('Повернуть', 'R'),
    ('Object Mode', 'transform.resize'): ('Масштаб', 'S'),
    ('Mesh', 'mesh.bevel:VERTICES'): ('Фаска на вершинах', 'Ctrl+Shift+B'),
    ('Mesh', 'wm.call_menu:VIEW3D_MT_uv_map'): ('UV-развёртка', 'U'),
    ('3D View', 'view3d.toggle_xray'): ('Рентген', 'Alt+Z'),
}


def blender_reference():
    rows = {}
    for i, ((group, op), (title, chord)) in enumerate(BLENDER.items(), 1):
        add(rows, identity(group, op), title, chord, group, i if i <= 9 else 0, op)
    return {'source': 'Blender Manual', 'warning': 'Справка · карта Blender недоступна', 'rows': list(rows.values())}


def blender_paths():
    installed = [p for p in Path('/usr/share/blender').glob('[0-9]*.*') if (p/'scripts/presets/keyconfig/Blender.py').is_file()]
    release = max(installed, key=lambda p: tuple(map(int, p.name.split('.'))))
    root = CONFIG/'blender'/release.name
    prefs = Path(os.environ.get('BLENDER_USER_CONFIG') or root/'config')/'userpref.blend'
    scripts = Path(os.environ.get('BLENDER_USER_SCRIPTS') or root/'scripts')
    return release.name, prefs, scripts, root/'extensions'


def scan_blender(version, prefs, scripts, extensions):
    # Presets and add-ons can run Python: no host home, display, network, GPU, session or writable profile.
    base = '/home/reader/.config/blender/' + version
    argv = ['/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--new-session',
            '--ro-bind', '/usr', '/usr', '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib', '/lib64',
            '--symlink', 'usr/bin', '/bin', '--dev', '/dev', '--proc', '/proc', '--tmpfs', '/tmp',
            '--dir', '/home/reader', '--chdir', '/home/reader']
    for path in ('/etc/ld.so.cache', '/etc/fonts', '/opt/rocm/lib', '/opt/intel/oneapi/compiler/latest/lib', '/opt/cuda/lib64'):
        argv.extend(['--ro-bind-try', path, path])
    for src, dst in [(prefs, base+'/config/userpref.blend'), (scripts, base+'/scripts'),
                     (extensions, base+'/extensions'), (Path(__file__).resolve().parent, '/app')]:
        if src.exists():
            argv.extend(['--ro-bind', str(src), dst])
    argv += ['--', '/usr/bin/blender', '--background', '--disable-autoexec', '--offline-mode',
             '--python-exit-code', '3', '--python', '/app/blender_map.py', '--', version]
    result = subprocess.check_output(argv, timeout=10, text=True, stderr=subprocess.DEVNULL,
                                     env={'PATH':'/usr/bin', 'HOME':'/home/reader', 'LANG':'C.UTF-8',
                                          'USER':'reader', 'ALSOFT_DRIVERS':'null'})
    for line in result.splitlines():
        if line.startswith('HOTKEYS:'):
            data = json.loads(line[8:])
            if isinstance(data, dict) and isinstance(data.get('rows'), list):
                return data
    raise ValueError('No Blender keymap')


def stamp(path):
    try:
        s = path.stat()
        return [str(path), s.st_mtime_ns, s.st_size]
    except FileNotFoundError:
        return [str(path)]


def read_blender(folder, force=False, prefs=None):
    cache = folder/'blender.json'
    old = None
    try:
        prev = json.loads(cache.read_text())
        if isinstance(prev, dict) and isinstance(prev.get('rows'), list):
            old = prev
    except READ_ERRORS:
        pass
    try:
        version, userpref, scripts, extensions = blender_paths()
        if prefs is not None:
            userpref, scripts, extensions = prefs, prefs.parent/'scripts', prefs.parent/'extensions'
        paths = [Path('/usr/bin/blender'), Path(__file__), Path(__file__).with_name('blender_map.py'),
                 userpref, scripts/'addons', extensions, *sorted(scripts.glob('presets/keyconfig/*.py'))]
        signature = identity(version, [stamp(p) for p in paths])
        if not force and old and old.get('signature') == signature:
            return old
        data = scan_blender(version, userpref, scripts, extensions)
    except READ_ERRORS:
        if old:
            return dict(old, warning='Сохранённая копия · сбой обновления')
        return blender_reference()
    data['signature'] = signature
    data['watch'] = str(userpref)
    try:
        import tempfile
        with tempfile.NamedTemporaryFile('w', dir=folder, delete=False) as tmp:
            tmp.write(compact(data))
        os.replace(tmp.name, cache)
    except OSError:
        data['warning'] = 'Не удалось сохранить кэш'
    return data

def compact(data):
    return json.dumps(data, ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    if sys.argv[1:] == ['system']:
        print(compact(read_system()))
    elif len(sys.argv) in (3, 4) and sys.argv[1] == 'blender' and Path(sys.argv[2]).is_absolute():
        print(compact(read_blender(Path(sys.argv[2]), sys.argv[3:] == ['force'])))
    else:
        raise SystemExit(2)
