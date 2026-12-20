import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent
FILE = ROOT / 'plugin' / 'keys.py'
if FILE.exists():
    spec = importlib.util.spec_from_file_location('keys', FILE)
    keys = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(keys)


class SystemTest(unittest.TestCase):
    def test_action_follows_reassignment_not_documentation(self):
        self.assertTrue(FILE.is_file(), 'Нет адаптера текущих назначений')
        rows = keys.system_rows({'Mod+C': {'action': 'window-toggle-pinned', 'repeat': False},
                                 'Mod+P': 'spawn custom-run --secret=NEVER_SHOW'}, 'Super')
        pin = next(r for r in rows if 'закреп' in r['title'].lower())
        self.assertEqual(pin['keys'], ['Super+C'])
        self.assertTrue(pin['rank'])
        self.assertIn('закрепитьокно', pin['index'])
        self.assertIn('|superc|', pin['index'])
        self.assertEqual(len(rows), 2)
        self.assertIn('custom-run', str(rows))
        self.assertNotIn('NEVER_SHOW', str(rows))
        remap = keys.system_rows({'Mod+F8': 'window-toggle-pinned'}, 'Alt')
        self.assertEqual([(r['id'], r['keys']) for r in remap], [(pin['id'], ['Alt+F8'])])
        self.assertEqual(keys.system_rows({}, 'Super'), [])

    def test_composite_bindings(self):
        rows = keys.system_rows({
            'Mod+V': 'spawn noctalia msg panel-toggle clipboard',
            'Mod+E': {'action': 'spawn env QT_QPA_PLATFORMTHEME=kde dolphin'},
            'Mod+Alt+WheelUp': 'window-opacity-change +0.05',
            'Mod+F8': {'action': 'overview-open', 'release': 'overview-close'},
            'submap[edit],Mod+MouseLeft': {'release': 'submap reset'},
            'Mod+F9': '', 'Mod+F10': {}, 'Mod+F11': 'spawn', 'Mod+F12': None,
            'Print': 'spawn noctalia msg screenshot-region',
            'XF86Tools': 'spawn noctalia msg screenshot-region'}, 'Super')
        self.assertEqual(len(rows), 7)
        self.assertEqual(next(r['keys'] for r in rows if 'област' in r['title']), ['Print', 'XF86Tools'])
        self.assertIn('Буфер обмена', str(rows))
        self.assertIn('Dolphin', str(rows))
        self.assertIn('Super+Alt+Колесо ↑', str(rows))
        self.assertIn('отпуск', str(rows))
        self.assertIn('edit', str(rows))

    def test_spawn_names_app_after_env_unset(self):
        for option in ('-u', '--unset'):
            with self.subTest(option=option):
                rows = keys.system_rows({'Mod+F8': f'spawn env {option} NAME firefox',
                                         'Mod+F9': f'spawn env {option} NAME'}, 'Super')
                self.assertEqual([r['title'] for r in rows], ['firefox'])

    def test_no_default_leak_from_partial_or_empty_live_map(self):
        self.assertTrue(hasattr(keys, 'system_catalog'))
        def ipc(*args):
            return {'keybinds': {'Mod+D': 'window-toggle-maximize-to-edges'},
                    'general.mod_key': 'Super', 'input.keyboard': {'layout':'us,ru','options':'grp:alt_shift_toggle'}}[args[0]]
        data = keys.system_catalog(ipc, {'copy': ['Ctrl+k'], 'save': []})
        self.assertEqual(len(data['rows']), 3)
        self.assertNotIn('Super+P', str(data))
        self.assertIn('Ctrl+K', str(data))
        self.assertIn('Alt+Shift', str(data))
        self.assertNotIn('Ctrl+S', str(data))
        self.assertEqual(keys.system_catalog(lambda k: {} if k != 'general.mod_key' else 'Super', {})['rows'], [])

    def test_metadata_failure_keeps_live_umbriel_keys(self):
        def ipc(k):
            if k == 'keybinds': return {'Mod+F8':'window-toggle-pinned'}
            if k == 'general.mod_key': return 'Alt'
            raise OSError('fixture: could not read layout')
        data = keys.read_system(ipc=ipc, shell={})
        self.assertEqual([r['keys'] for r in data['rows']], [['Alt+F8']])
        self.assertIn('расклад', data['warning'])
        data = keys.read_system(ipc=lambda k:{'keybinds': {'Mod+F8':'window-toggle-pinned'}}[k], shell={})
        self.assertEqual([r['keys'] for r in data['rows']], [['Mod+F8']])
        self.assertIn('Mod', data['warning'])

    def test_malformed_keyboard_metadata_keeps_live_keys(self):
        values = {'keybinds': {'Mod+F8': 'window-toggle-pinned'}, 'general.mod_key': 'Alt'}
        for keyboard in ('bad', [], {'layout': ['us', 'ru']}, {'layout': 'us,ru', 'options': []}):
            with self.subTest(keyboard=keyboard):
                values['input.keyboard'] = keyboard
                data = keys.system_catalog(values.__getitem__, {})
                self.assertEqual([r['keys'] for r in data['rows']], [['Alt+F8']])
                self.assertIn('расклад', data.get('warning', ''))

    def test_transparency_is_named_for_effect_not_scroll_direction(self):
        rows = keys.system_rows({'Mod+Alt+WheelDown':'window-opacity-change -0.05',
                                 'Mod+Alt+WheelUp':'window-opacity-change +0.05'},'Super')
        self.assertEqual([r['title'] for r in rows],['Прозрачность +','Прозрачность −'])

    def test_file_fallback_does_not_merge_packaged_defaults(self):
        import tempfile
        self.assertTrue(hasattr(keys, 'read_system'))
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'config.toml'
            path.write_text('[keybinds]\n"Mod+F8"="window-toggle-pinned"')
            def offline(k): raise OSError('fixture: no IPC')
            data = keys.read_system(ipc=offline, shell={}, config=path)
            self.assertEqual(len(data['rows']), 1)
            self.assertEqual(data['rows'][0]['keys'], ['Super+F8'])
            self.assertTrue(data['warning'])
            path.unlink()
            ref = keys.read_system(ipc=offline, shell={}, config=path)
            self.assertIn('Super+P', str(ref))
            self.assertIn('Справка', ref['warning'])

    def test_system_command_line_reads_session(self):
        import json, subprocess
        result = subprocess.check_output(['/usr/bin/python3', '-IB', FILE, 'system'], timeout=10)
        self.assertTrue(result.startswith(b'{'), 'Нет вывода помощника')
        data = json.loads(result)
        self.assertEqual(data.get('warning'), None)
        self.assertTrue(any(r['group']=='Внутри Noctalia' for r in data['rows']))
        self.assertTrue(any(r['group']=='Umbriel' for r in data['rows']))
        self.assertLess(len(result), 1024**2)


class BlenderTest(unittest.TestCase):
    def test_blender_reference_never_claims_to_be_local(self):
        self.assertTrue(hasattr(keys, 'blender_reference'))
        ref = keys.blender_reference()
        self.assertIn('Справка', ref['warning'])
        self.assertIn('Ctrl+R', str(ref['rows']))
        self.assertIn('Ctrl+B', str(ref['rows']))
        self.assertEqual(len(ref['rows']), len({r['id'] for r in ref['rows']}))

    def test_empty_blender_extraction_is_cached(self):
        with tempfile.TemporaryDirectory() as root:
            tmp = Path(root)
            paths = ('test', tmp/'userpref.blend', tmp/'scripts', tmp/'extensions')
            with mock.patch.object(keys, 'blender_paths', return_value=paths), \
                 mock.patch.object(keys.subprocess, 'check_output', return_value='HOTKEYS:{"rows":[]}') as extract:
                data = keys.read_blender(tmp)
                self.assertEqual(data['rows'], [])
                self.assertNotIn('warning', data)
                extract.side_effect = OSError('fixture: scan failed')
                self.assertEqual(keys.read_blender(tmp), data)
                extract.assert_called_once()
                stale = keys.read_blender(tmp, force=True)
                self.assertEqual(stale['rows'], [])
                self.assertIn('Сохранённая копия', stale['warning'])

    def test_blender_rejects_missing_or_invalid_rows(self):
        with tempfile.TemporaryDirectory() as root:
            tmp = Path(root)
            paths = ('test', tmp/'userpref.blend', tmp/'scripts', tmp/'extensions')
            with mock.patch.object(keys, 'blender_paths', return_value=paths), \
                 mock.patch.object(keys.subprocess, 'check_output') as extract:
                for raw in ('{}', '{"rows":{}}', '[]'):
                    with self.subTest(raw=raw):
                        (tmp/'blender.json').write_text(raw)
                        extract.return_value = 'HOTKEYS:' + raw
                        self.assertEqual(keys.read_blender(tmp)['source'], 'Blender Manual')

    def test_real_saved_preferences_and_cache(self):
        import os, subprocess, tempfile
        self.assertTrue(hasattr(keys, 'read_blender'))
        with tempfile.TemporaryDirectory() as root:
            tmp = Path(root)
            cfg = tmp/'prefs'
            cfg.mkdir()
            prefs = cfg/'userpref.blend'
            first = keys.read_blender(tmp, prefs=prefs)
            self.assertNotIn('warning', first)
            self.assertGreater(len(first['rows']), 1000)
            self.assertLess(len(keys.compact(first).encode()), 1024**2)
            def loop(data):
                return next(r for r in data['rows'] if r['title']=='Петлевой разрез')
            self.assertEqual(loop(first)['keys'], ['Ctrl+R'])
            loop_select = next(r for r in first['rows'] if r['group']=='Mesh' and 'mesh.loop_select' in r.get('hint',''))
            self.assertEqual(loop_select['title'], 'Выделить петлю')
            self.assertIn('loopselect', loop_select['index'])
            self.assertIn('выделитьпетлю', loop_select['index'])
            self.assertTrue(any(r['title']=='Вставка граней' for r in first['rows']))
            stamp = (tmp/'blender.json').stat().st_mtime_ns
            self.assertEqual(first, keys.read_blender(tmp, prefs=prefs))
            self.assertEqual(stamp, (tmp/'blender.json').stat().st_mtime_ns)
            # This Blender only sees a fresh temporary profile. Never save the owner's settings.
            subprocess.run(['/usr/bin/blender','--background','--disable-autoexec','--offline-mode',
                            '--python-exit-code','3','--python', ROOT/'fixture_blender.py'],
                           check=True, timeout=15, stdout=subprocess.PIPE,
                           env={'HOME':root, 'BLENDER_USER_CONFIG':str(cfg),'TMPDIR':root,'PATH':'/usr/bin',
                                'LANG':'C.UTF-8', 'ALSOFT_DRIVERS':'null'})
            previous = prefs.read_bytes()
            modified = keys.read_blender(tmp, prefs=prefs)
            self.assertNotIn('warning', modified)
            self.assertEqual(loop(first)['id'], loop(modified)['id'])
            self.assertEqual(loop(modified)['keys'], ['Ctrl+F8'])
            self.assertTrue(loop(modified)['custom'])
            self.assertIn('|ctrlf8|', loop(modified)['index'])
            self.assertIn('loopcut', loop(modified)['index'])
            self.assertFalse(any(r['title']=='Вставка граней' for r in modified['rows']))
            self.assertTrue(any('Alt+F9' in r['keys'] and r.get('custom') for r in modified['rows']))
            self.assertEqual(prefs.read_bytes(), previous)


if __name__ == '__main__':
    unittest.main()
