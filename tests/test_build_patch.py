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
        self.assertIn('ExtraLocales=ru_RU', archive.extractfile('./root/set_locale.sh').read().decode())
        self.assertEqual(archive.extractfile('./etc/udev/rules.d/set_locale.rules').read().decode().strip(),
                         'KERNEL=="loop0", RUN+="/root/set_locale.sh"')

    def test_builder_packages_translation_dictionary_and_all_fonts(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'KoboRoot.tgz'
            subprocess.run([sys.executable, ROOT / 'scripts/build_patch.py',
                            ROOT / 'translated/4.38.23852/trans_ru.qm', output], check=True)
            with tarfile.open(output, 'r:gz') as archive:
                names = archive.getnames()
                self.assertEqual(len(names), 12)
                self.assertIn('./usr/local/Kobo/translations/trans_ru.qm', names)
                self.assertIn('./usr/local/Kobo/hyphenDicts/hyph_ru.dic', names)
                self.assertEqual(sum('/fonts/' in n for n in names), 8)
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
            subprocess.run([ROOT / 'scripts/build_patch.sh',
                            ROOT / 'translated/4.38.23852/trans_ru.qm', output], check=True)
            with tarfile.open(output, 'r:gz') as archive:
                self.assert_locale_payload(archive)


if __name__ == '__main__':
    unittest.main()
