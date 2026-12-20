"""Exercise the local plugin, never the active desktop. Use the private Umbriel test client."""
import json
import os
import secrets
import shutil
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
if len(sys.argv) == 1:
    home = Path.home()
    root = Path(tempfile.mkdtemp(prefix='hk-ui-', dir=os.environ['TMPDIR'])).resolve()
    env = dict(PATH='/usr/bin', LANG='C.UTF-8', USER=os.environ['USER'], XDG_CURRENT_DESKTOP='umbriel',
               XDG_SESSION_TYPE='wayland', WLR_BACKENDS='headless', WLR_HEADLESS_OUTPUTS='1',
               WLR_LIBINPUT_NO_DEVICES='1', DBUS_SYSTEM_BUS_ADDRESS=f'unix:path={root}/no-system-bus',
               LIBGL_ALWAYS_SOFTWARE='1', NO_AT_BRIDGE='1', GIO_USE_VFS='local')
    for key in ['HOME','XDG_RUNTIME_DIR','XDG_CONFIG_HOME','XDG_STATE_HOME','XDG_CACHE_HOME','XDG_DATA_HOME','TMPDIR']:
        env[key] = str(root/key)
        Path(env[key]).mkdir(mode=0o700)
    palette = home/'.local/state/noctalia/community-palettes/Peche.json'
    target = root/'XDG_STATE_HOME/noctalia/community-palettes'
    target.mkdir(parents=True)
    if palette.is_file():
        shutil.copy(palette, target)
    binary = home/'.local/lib/noctalia-home/noctalia'
    shutil.copy2(binary if binary.exists() else '/usr/bin/noctalia', root/'noctalia')
    wm = home/'.local/lib/umbriel-wheel/umbriel'
    pointer = home/'Projects/raw/umbriel-wheel-native/build/tests/pointer-client'
    print(root, flush=True)
    try:
        sys.exit(sp.call(['dbus-run-session', '--', sys.executable, Path(__file__).resolve(),
                          '--private', wm, pointer], env=env, cwd=root))
    finally:
        (root/'noctalia').unlink(missing_ok=True)

root = Path.cwd()
rt = root/'XDG_RUNTIME_DIR'
if os.environ.get('WLR_BACKENDS') != 'headless' or rt != Path(os.environ['XDG_RUNTIME_DIR']) or not root.name.startswith('hk-ui-'):
    sys.exit('Only in a private test session')
if sys.argv[1] == '--window':
    import gi
    gi.require_version('Gtk','3.0')
    from gi.repository import Gtk
    window = Gtk.Window(title='Private shortcut test')
    window.set_default_size(1200, 620)
    style = Gtk.CssProvider()
    style.load_from_data(b'window {background: #303030;}')
    window.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    window.connect('key-press-event', lambda w, e: Path('seen').write_text(e.string or ''))
    window.show_all()
    Gtk.main()
    sys.exit()
if sys.argv[1] != '--private' or 'WAYLAND_DISPLAY' in os.environ or 'UMBRIEL_SOCKET' in os.environ:
    sys.exit('Inherited session')
wm, pointer = sys.argv[2:]
config = root/'XDG_CONFIG_HOME/noctalia'
config.mkdir()
key = root/'key'
key.write_text(secrets.token_hex(32))
key.chmod(0o600)
(config/'config.toml').write_text(f"""[accessibility]
ui_scale=1.2
[shell]
polkit_agent=false
setup_wizard_enabled=false
telemetry_enabled=false
offline_mode=true
[theme]
source='community'
community_palette='Peche'
mode='dark'
pure_black_dark=true
[theme.templates]
enable_builtin_templates=false
enable_community_templates=false
[storage]
key_source='file'
key_file='{key}'
[wallpaper]
enabled=false
[plugins]
auto_update='none'
[bar.default]
thickness=35
position='bottom'
scale=1.1
padding=14
background_opacity=0.0
widget_spacing=6
reserve_space=false
capsule=false
start=[]
center=[]
end=['group:g2']
[[bar.default.capsule_group]]
id='g2'
members=['keyboard_layout','lock_keys_2']
padding=6.0
fill='surface_container'
[widget.keyboard_layout]
type='keyboard_layout'
hide_when_single_layout=false
[widget.lock_keys_2]
type='lock_keys'
hide_when_off=true
show_num_lock=false
""")
(root/'umb.toml').write_text("""[general]
autostart=[]
xwayland=false
show_cheatsheet=false
mod_key='Super'
[animation]
enabled=false
[input.keyboard]
layout='us,ru'
options='grp:alt_shift_toggle'
[keybinds]
'Mod+C'='window-toggle-pinned'
'Mod+Space'='spawn noctalia msg panel-toggle launcher'
'Mod+X'='spawn noctalia msg panel-toggle control-center'
'Mod+V'='spawn noctalia msg panel-toggle clipboard'
'Print'='spawn noctalia msg screenshot-region'
'XF86Tools'='spawn noctalia msg screenshot-region'
'Mod+D'='window-toggle-maximize-to-edges'
'Mod+Alt+WheelUp'='window-opacity-change +0.05'
'Mod+Alt+WheelDown'='window-opacity-change -0.05'
""")
log = open('private.log','w')
children = []

def start(*args):
    children.append(sp.Popen(args, stdout=log, stderr=log))

def wait(fn, timeout=7):
    deadline = time.monotonic()+timeout
    while time.monotonic() < deadline:
        result = fn()
        if result:
            return result
        if any(c.poll() is not None for c in children):
            raise RuntimeError('private child exited')
        time.sleep(.075)
    raise TimeoutError('private session: '+str(fn))

def check():
    for var in ['UMBRIEL_SOCKET','WAYLAND_DISPLAY']:
        sock = (rt/os.environ[var]).resolve()
        if sock.parent != rt or not sock.is_socket():
            sys.exit('Not a private socket')

def msg(*args):
    check()
    return sp.check_output([root/'noctalia','msg',*args],text=True,timeout=4).strip()

def layers():
    check()
    return [l for l in json.loads(sp.check_output([wm,'layers','--json'])) if 'hotkeys' in str(l)]

def send(*args):
    check()
    sp.check_call([pointer,'1280','720',*map(str,args)],timeout=6)
    time.sleep(.25)

def status():
    start = Path('private.log').stat().st_size
    assert 'dispatched 1' in msg('plugin','local/hotkeys:sheet','all','status')
    def last():
        with open('private.log','rb') as f:
            f.seek(start)
            for line in f.read().decode(errors='replace').splitlines():
                if 'Hotkeys sheet:' in line:
                    return line.split('Hotkeys sheet: ')[1]
    result=wait(last,2)
    print(result)
    return result

def mapped(mode='none'):
    found = [l for l in layers() if l['mapped']]
    assert len(found)==1,found
    l = found[0]
    assert l['keyboard_interactivity']==mode and l['layer']=='overlay',l
    assert l['margin']['bottom']>=35 and l['w']>280 and l['h']>140 and l['y']>0,l
    if mode=='none': assert not l['focused']
    return l

def snap(name):
    check()
    sp.check_call(['grim','full.png'],timeout=4)
    im = Image.open('full.png').convert('RGB')
    assert im.size == (1280,720)
    im.crop((740,90,1280,720)).save(name+'.png')
    return im

try:
    start(wm, '-c', root/'umb.toml')
    os.environ['UMBRIEL_SOCKET'] = str(wait(lambda:next(rt.glob('umbriel-wayland-*.sock'), None)))
    os.environ['WAYLAND_DISPLAY'] = wait(lambda:next((f.name for f in rt.glob('wayland-*') if f.is_socket()), None))
    check()
    children.append(sp.Popen([pointer,'1280','720','mod','none','hold'], stdin=sp.PIPE,stdout=log,stderr=log))
    start(root/'noctalia')
    wait(lambda:next(rt.glob('noctalia-wayland-*.sock'),None))
    start(sys.executable, Path(__file__).resolve(), '--window')
    time.sleep(.85)
    plugins = root/'XDG_DATA_HOME/noctalia/plugins'
    plugins.mkdir(parents=True,exist_ok=True)
    (plugins/'hotkeys').symlink_to(HERE/'plugin')
    assert msg('config-reload')=='ok'
    time.sleep(.4)
    assert msg('plugins','enable','local/hotkeys').startswith('ok')
    wait(lambda:'loaded plugin \'local/hotkeys\'' in Path('private.log').read_text(errors='replace'))
    (config/'hotkeys.toml').write_text('[widget.hotkeys]\ntype="local/hotkeys:button"\n')
    assert msg('config-reload')=='ok'
    time.sleep(.45)
    groups = msg('config-get','bar.default.capsule_group')
    old = "[ 'keyboard_layout', 'lock_keys_2' ]"
    new = "[ 'keyboard_layout', 'lock_keys_2', 'hotkeys' ]"
    assert groups.count(old)==1,groups
    assert msg('config-set','bar.default.capsule_group',groups.replace(old,new).replace('\n',' '))=='ok'
    time.sleep(.5)
    assert msg('config-get','bar.default.capsule_group[0].members') == new
    print(msg('config-get','widget.hotkeys'),msg('plugin','local/hotkeys:button','all','status'))
    image = snap('bar')
    orange = [x for x in range(1100,1280) for y in range(685,720)
              if (p:=image.getpixel((x,y)))[0] > 170 and p[0] > p[1]+35 and p[2]<100]
    assert len(orange)>30, 'No Blender button on bar'
    x = (min(orange) + max(orange))//2
    send('move',x,702,'pause',90,'click',272,'move',300,260)
    time.sleep(1.3)
    snap('blender')
    l = mapped()
    print('geometry',l)
    st = status()
    assert st.startswith('blender rows=') and 'visible=9 mode=favorites warning=false' in st
    send('move',230,360,'click',272,'pause',90,'tap',45)
    assert Path('seen').read_text()=='x'
    mapped()
    print('PASS: outside click stays open; keyboard goes to underlying client')
    send('move',x,702,'pause',90,'notch',1,'pause',700)
    snap('hover')
    send('move',280,250)
    time.sleep(.35)
    snap('system')
    assert mapped()['output']==l['output']
    assert 'visible=9 mode=favorites warning=false' in status()
    data = root/'XDG_STATE_HOME/noctalia/plugins/data/local/hotkeys'
    assert (data/'profile').read_text()=='system'
    send('move',x,702,'pause',90,'notch',-1,'pause',100,'move',280,250)
    time.sleep(.25)
    assert (data/'profile').read_text()=='blender'
    assert status().startswith('blender ')
    print('PASS: both wheel directions, no dismissal')
    send('move',1114,l['y']+40,'pause',80,'click',272,'move',280,250)
    time.sleep(.2)
    snap('browse')
    assert 'mode=catalog' in status()
    l = mapped('on_demand')
    send('move',974,l['y']+96,'pause',80,'click',272,'pause',110,'tap',38,'tap',24,'tap',24,'tap',25)
    snap('search')
    result = status()
    assert 'visible=2798 ' not in result and 'visible=0 ' not in result
    assert not any('ERR' in line and 'hotkeys' in line for line in Path('private.log').read_text(errors='replace').splitlines()), 'Runtime error in plugin'
    print('PASS: native input filter with rapid typing')
    send('move',l['x']+40,l['y']+216,'pause',60,'click',272,'move',210,270)
    starfile = data/'blender-favorites.json'
    assert len(json.loads(starfile.read_text())['ids'])==10
    snap('starred')
    send('move',1106,l['y']+40,'pause',60,'click',272,'move',210,270)
    time.sleep(.2)
    assert 'visible=10 mode=favorites warning=false' in status()
    snap('back')
    l = mapped()
    send('move',l['x']+130,l['y']+104,'pause',70,'click',272,'move',210,270)
    snap('details')
    assert mapped()['h']>l['h']
    send('move',x,702,'pause',80,'click',272)
    assert not layers(), 'second click should close the sheet'
    send('move',x,702,'pause',70,'click',272,'move',220,260)
    time.sleep(.25)
    assert 'visible=10 mode=favorites warning=false' in status()
    l = mapped()
    send('move',l['x']+40,l['y']+104,'pause',70,'click',272,'move',210,270)
    assert 'visible=9 mode=favorites warning=false' in status()
    assert len(json.loads(starfile.read_text())['ids'])==9
    print('PASS: save, expand, close, reopen and unstar')
    send('move',x,702,'pause',80,'click',272,'pause',130,'notch',1,'move',220,260)
    assert not layers() and (data/'profile').read_text()=='system'
    send('move',x,702,'pause',60,'click',272,'move',220,260)
    time.sleep(.2)
    first = status()
    assert first.startswith('system ') and 'visible=9 mode=favorites warning=false' in first
    check()
    cfg = root/'umb.toml'
    changed = cfg.read_text().replace('Mod+C','Mod+F8')+"'Mod+F9'='overview-toggle'\n"
    cfg.write_text(changed)
    wait(lambda: 'Mod+F9' in sp.check_output([wm,'config','get','keybinds','--json'],text=True))
    send('move',1181,mapped()['y']+40,'pause',70,'click',272,'move',220,260)
    time.sleep(.3)
    snap('changed')
    second = status()
    assert int(second.split('rows=')[1].split()[0])==int(first.split('rows=')[1].split()[0])+1
    assert 'visible=9 mode=favorites warning=false' in second
    # Create real Blender preferences inside this test home. Do not touch the live profile.
    send('move',x,702,'pause',90,'notch',-1,'move',210,205)
    time.sleep(.35)
    assert status().startswith('blender ')
    cache = data/'blender.json'
    old = json.loads(cache.read_text())
    cfg_dir = root/'prefs'
    cfg_dir.mkdir()
    sp.run(['/usr/bin/blender','--background','--disable-autoexec','--offline-mode','--python-exit-code','3',
            '--python',HERE/'fixture_blender.py'], check=True, timeout=15, stdout=log, stderr=log,
           env={'HOME':str(root), 'BLENDER_USER_CONFIG':str(cfg_dir), 'TMPDIR':str(root), 'PATH':'/usr/bin',
                'LANG':'C.UTF-8', 'ALSOFT_DRIVERS':'null'})
    prefs = Path(old['watch'])
    assert prefs.is_relative_to(root/'XDG_CONFIG_HOME') and not prefs.exists()
    prefs.parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(cfg_dir/'userpref.blend', prefs)
    changed_at = time.monotonic()
    stamp = cache.stat().st_mtime_ns
    wait(lambda:cache.stat().st_mtime_ns != stamp,timeout=22)
    fresh = json.loads(cache.read_text())
    assert fresh['signature']!=old['signature']
    assert any(r.get('rank') and r['keys']==['Ctrl+F8'] for r in fresh['rows'])
    assert any('Alt+F9' in r['keys'] and r.get('custom') for r in fresh['rows'])
    assert not any('mesh.inset' in r.get('hint','') for r in fresh['rows'] if r['group']=='Mesh')
    time.sleep(.35)
    assert 'visible=8 mode=favorites warning=false' in status()
    snap('auto')
    print('PASS: saved custom, disabled and remapped Blender keys refreshed in',round(time.monotonic()-changed_at,1),'s')
    send('move',x,702,'pause',60,'notch',1,'move',210,205)
    time.sleep(.3)
    assert status().startswith('system ')
    send('move',1231,mapped()['y']+40,'pause',70,'click',272,'move',220,260)
    assert not layers(), 'close cross'
    print('PASS: switch with sheet closed and refresh a modified compositor config')
    check()
    sp.check_call([wm,'output-create','SECOND','1280x720'])
    wait(lambda:msg('plugin','local/hotkeys:button','all','status')=='ok: dispatched 2')
    assert {o['name']:o['position']['x'] for o in json.loads(sp.check_output([wm,'outputs','--json']))}=={'HEADLESS-1':0,'SECOND':1280}
    def monitor(offset):
        check()
        sp.check_call([pointer,'2560','720','move',str(offset+x),'702','pause','90','click','272','move',str(offset+300),'240'])
        time.sleep(.45)
        return mapped()['output']
    first_output = monitor(1280)
    assert status().startswith('system ')
    second_output = monitor(0)
    assert (first_output,second_output)==('SECOND','HEADLESS-1') and status().startswith('system ')
    print('PASS: one sheet follows the clicked bar',first_output,'->',second_output)
    assert not any('ERR' in line and 'hotkeys' in line for line in Path('private.log').read_text(errors='replace').splitlines())
finally:
    for c in reversed(children):
        if c.poll() is None:
            c.terminate()
        try:
            c.wait(timeout=4)
        except sp.TimeoutExpired:
            c.kill(); c.wait()
    log.close()
    for line in Path('private.log').read_text(errors='replace').splitlines():
        if ('hotkeys' in line.lower() or 'luau' in line.lower()) and ('WRN' in line or 'ERR' in line):
            print(line[:280])
