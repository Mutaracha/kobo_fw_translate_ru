import gzip
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LocalPatchBuildTests(unittest.TestCase):
    def assert_locale_payload(self, archive):
        names = archive.getnames()
        self.assertIn('./root/set_locale.sh', names)
        self.assertIn('./etc/udev/rules.d/set_locale.rules', names)
        script = archive.extractfile('./root/set_locale.sh').read().decode()
        self.assertIn('ExtraLocales=ru_RU', script)
        self.assertIn('/mnt/onboard/ru-font-hook.log', script)
        self.assertNotIn('/usr/local/Kobo/imageformats/librugeorgia.so', script)
        self.assertEqual(archive.extractfile('./etc/udev/rules.d/set_locale.rules').read().decode().strip(),
                         'KERNEL=="loop0", RUN+="/root/set_locale.sh"')

    def test_builder_packages_translation_dictionary_and_all_fonts(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'KoboRoot.tgz'
            hook = Path(tmp) / 'librufont.so'
            hook.write_bytes(b'test-plugin')
            subprocess.run([sys.executable, ROOT / 'scripts/build_patch.py',
                            ROOT / 'translated/4.38.23852/trans_ru.qm', output,
                            '--font-hook', hook], check=True)
            with tarfile.open(output, 'r:gz') as archive:
                names = archive.getnames()
                self.assertEqual(len(names), 15)
                self.assertIn('./usr/local/Kobo/translations/trans_ru.qm', names)
                self.assertIn('./usr/local/Kobo/hyphenDicts/hyph_ru.dic', names)
                self.assertIn('./usr/local/Kobo/imageformats/librufont.so', names)
                self.assertEqual(archive.extractfile('./usr/local/Kobo/imageformats/librufont.so').read(),
                                 b'test-plugin')
                font_entries = [n for n in names if n.startswith('./root/fonts/')]
                self.assertEqual(len(font_entries), 10)
                self.assertEqual(archive.extractfile('./root/fonts/UNINSTALL').read(),
                                 (ROOT / 'patch/fonts/UNINSTALL').read_bytes())
                self.assertEqual(archive.extractfile('./root/fonts/doc').read(),
                                 (ROOT / 'patch/fonts/doc').read_bytes())
                self.assertEqual(archive.extractfile('./root/fonts/Avenir.ttf').read(),
                                 (ROOT / 'patch/fonts/jost_as_avenir/Avenir.ttf').read_bytes())
                self.assertEqual(archive.extractfile('./root/fonts/georgia.ttf').read(),
                                 (ROOT / 'patch/fonts/literata_as_georgia/georgia.ttf').read_bytes())
                self.assertFalse(any('/usr/local/Trolltech/QtEmbedded-4.6.2-arm/lib/fonts/' in n for n in names))
                script = archive.getmember('./root/set_locale.sh')
                rule = archive.getmember('./etc/udev/rules.d/set_locale.rules')
                self.assertEqual(script.mode, 0o755)
                self.assertEqual(rule.mode, 0o755)
                self.assertIn('ExtraLocales=ru_RU', archive.extractfile(script).read().decode())
                self.assertEqual(archive.extractfile(rule).read().decode().strip(),
                                 'KERNEL=="loop0", RUN+="/root/set_locale.sh"')
                self.assertTrue(all(m.uid == 0 and m.gid == 0 for m in archive.getmembers()))

    def test_ci_shell_builder_includes_locale_hook(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'KoboRoot.tgz'
            hook = Path(tmp) / 'librufont.so'
            hook.write_bytes(b'test-plugin')
            env = dict(__import__('os').environ, FONT_HOOK_LIB=str(hook))
            subprocess.run([ROOT / 'scripts/build_patch.sh',
                            ROOT / 'translated/4.38.23852/trans_ru.qm', output],
                           check=True, env=env)
            with tarfile.open(output, 'r:gz') as archive:
                self.assert_locale_payload(archive)
                self.assertEqual(sum(n.startswith('./root/fonts/') for n in archive.getnames()), 10)
                self.assertIn('./root/fonts/UNINSTALL', archive.getnames())
                self.assertIn('./root/fonts/doc', archive.getnames())
                self.assertIn('./usr/local/Kobo/imageformats/librufont.so', archive.getnames())
                self.assertFalse(any('/usr/local/Trolltech/QtEmbedded-4.6.2-arm/lib/fonts/' in n
                                     for n in archive.getnames()))

    def test_locale_installer_copies_fonts_to_onboard_without_touching_system_fonts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            onboard = root / 'onboard'
            config = onboard / '.kobo/Kobo/Kobo eReader.conf'
            rules = root / 'rules/set_locale.rules'
            stage_fonts = root / 'root/fonts'
            installer = root / 'root/set_locale.sh'
            system_font_dir = root / 'system/fonts'
            old_debug_log = onboard / 'ru-font-hook.log'
            old_usb_log = onboard / '.kobo/ru-usb-events.log'
            old_view_log = onboard / '.kobo/ru-font-view.log'
            config.parent.mkdir(parents=True)
            rules.parent.mkdir(parents=True)
            stage_fonts.mkdir(parents=True)
            system_font_dir.mkdir(parents=True)
            old_debug_log.write_text('temporary debug output', encoding='utf-8')
            old_usb_log.write_text('temporary USB diagnostics', encoding='utf-8')
            old_view_log.write_text('old view diagnostics', encoding='utf-8')
            config.write_text('[ApplicationPreferences]\nCurrentLocale=en\nExtraLocales=en\n', encoding='utf-8')
            rules.write_text('rule\n', encoding='utf-8')
            original_system_font = system_font_dir / 'georgia.ttf'
            original_system_font.write_bytes(b'firmware-font')
            names = ('Avenir.ttf', 'Avenir-Bold.ttf', 'Avenir-Italic.ttf', 'Avenir-BoldItalic.ttf',
                     'georgia.ttf', 'georgiab.ttf', 'georgiai.ttf', 'georgiaz.ttf')
            marker = stage_fonts / 'UNINSTALL'
            marker.write_text('marker', encoding='utf-8')
            documentation = stage_fonts / 'doc'
            documentation.write_text('font instructions', encoding='utf-8')
            for name in names:
                (stage_fonts / name).write_bytes(('custom-' + name).encode())
            script = (ROOT / 'reference/legacy-scripts/set_locale.sh').read_text(encoding='utf-8')
            script = script.replace('/mnt/onboard/.kobo/Kobo/Kobo eReader.conf', str(config))
            script = script.replace('/mnt/onboard/.kobo/set_locale.sh', str(onboard / '.kobo/set_locale.sh'))
            script = script.replace('/mnt/onboard', str(onboard))
            script = script.replace('/etc/udev/rules.d/set_locale.rules', str(rules))
            script = script.replace('/root/fonts', str(stage_fonts))
            script = script.replace('/root/set_locale.sh', str(installer))
            installer.write_text(script, encoding='utf-8')
            installer.chmod(0o755)
            # The fixture executes as root in CI; bypass only the root-ID assertion.
            if 'if [ "$uid" != 0 ]; then' in installer.read_text(encoding='utf-8'):
                installer.write_text(installer.read_text(encoding='utf-8').replace(
                    'if [ "$uid" != 0 ]; then', 'if false; then'), encoding='utf-8')
            subprocess.run(['/bin/sh', installer], check=True)
            user_fonts = onboard / '.kobo/fonts'
            self.assertEqual({p.name for p in user_fonts.iterdir()}, set(names) | {'UNINSTALL', 'doc'})
            self.assertEqual((user_fonts / 'UNINSTALL').read_text(encoding='utf-8'), 'marker')
            self.assertEqual((user_fonts / 'doc').read_text(encoding='utf-8'), 'font instructions')
            for name in names:
                self.assertEqual((user_fonts / name).read_bytes(), ('custom-' + name).encode())
            self.assertEqual(original_system_font.read_bytes(), b'firmware-font')
            self.assertFalse(stage_fonts.exists())
            self.assertFalse(old_debug_log.exists())
            self.assertFalse(old_usb_log.exists())
            self.assertFalse(old_view_log.exists())
            self.assertFalse(installer.exists())
            self.assertFalse(rules.exists())
            self.assertFalse(Path(str(config) + '.bak').exists())
            self.assertFalse((onboard / 'set_locale.log').exists())
            contents = config.read_text(encoding='utf-8')
            self.assertIn('CurrentLocale=ru', contents)
            self.assertIn('ExtraLocales=ru_RU', contents)


if __name__ == '__main__':
    unittest.main()
