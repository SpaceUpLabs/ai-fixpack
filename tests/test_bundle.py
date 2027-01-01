import base64
import io
import json
from pathlib import Path
import re
import unittest
import zipfile

from tools.build import ROOT, bundle


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = bundle()
        cls.zipname = next(name for name in cls.files if name.endswith('.zip'))

    def test_portable_package(self):
        with zipfile.ZipFile(io.BytesIO(self.files[self.zipname])) as package:
            self.assertIsNone(package.testzip())
            manifest = json.loads(package.read('plugin.json'))
            self.assertEqual(self.zipname, 'AI-FixPack-' + manifest['version'] + '.zip')
            self.assertEqual(manifest['name'], 'ai-fixpack')
            market = json.loads((ROOT / '.agents/plugins/marketplace.json').read_text(encoding='utf-8'))
            entry = market['plugins'][0]
            self.assertEqual(entry['name'], manifest['name'])
            root = ROOT / entry['source']['path']
            skills = sorted(root.glob('skills/*/SKILL.md'))
            self.assertEqual(len(skills), 10)
            allowed = {'LICENSE', 'plugin.json', 'scripts/fixpack.py', 'scripts/imagelock.mjs'}
            for skill in skills:
                path = skill.relative_to(root).as_posix()
                allowed.add(path)
                text = package.read(path).decode()
                self.assertEqual(text, skill.read_text(encoding='utf-8'))
                metadata, body = text.split('---\n')[1:3]
                self.assertEqual(metadata.splitlines()[0], 'name: ' + skill.parent.name)
                desc = json.loads(metadata.split('description: ', 1)[1])
                self.assertRegex(desc, '[А-Яа-я]')
                self.assertRegex(desc, '[A-Za-z]')
                self.assertLessEqual(len(desc), 1024)
                self.assertLess(body.index('## English'), body.index('## Русский'))
                for script in re.findall(r'<plugin>/(scripts/[a-z.]+)', body):
                    self.assertIn(script, allowed)
            self.assertEqual(set(package.namelist()), allowed)

    def test_lite(self):
        for lang in ('en', 'ru'):
            text = self.files['AI-FixPack-' + lang + '.txt'].decode()
            self.assertEqual(len(set(text.splitlines())), 10)
            documentation = 'README.ru.md' if lang == 'ru' else 'README.md'
            self.assertIn(text, (ROOT / documentation).read_text(encoding="utf-8"))
            self.assertLessEqual(len(text), 1500)
            self.assertEqual(lang == 'ru', bool(re.search('[а-я]', text)))

    def test_offline_file(self):
        html = self.files['AI-FixPack.html'].decode()
        self.assertNotIn('imagelock.html', html)
        self.assertNotRegex(html, r'(?i)\b(?:src|href)="https?://')
        data = html.split('data:application/zip;base64,')[1].split('"')[0]
        self.assertEqual(base64.b64decode(data), self.files[self.zipname])
        embedded = html.split('const editorSource = ', 1)[1].split(';\nconst modal=', 1)[0]
        self.assertEqual(json.loads(embedded), (ROOT / 'docs/imagelock.html').read_text(encoding='utf-8'))

    def test_internal_links(self):
        for p in [*ROOT.glob('*.md'), *(ROOT / 'docs').glob('*.md')]:
            for link in re.findall(r'\]\(([^)#]+)', p.read_text(encoding='utf-8')):
                if not link.startswith('https://'):
                    self.assertTrue((p.parent / link).exists(), (p,link))

    def test_rebuild(self):
        self.assertEqual(bundle(), self.files)
