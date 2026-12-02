"""Regression: save-dialog script nodes must exist in every shipped aspect ratio."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1] / 'gamedata'

class LoadDialogXMLTests(unittest.TestCase):
    def test_script_nodes_exist_in_all_layouts(self):
        script = (ROOT / 'scripts/ui_load_dialog.script').read_text()
        script = re.sub(r'--\[\[.*?\]\]', '', script, flags=re.S)
        script = re.sub(r'--[^\n]*', '', script)
        paths = set(re.findall(r'xml:Init\w+\s*\(\s*"([^"]+)"', script))
        self.assertIn('form:btn_delete_all', paths)
        for suffix in ('', '_16', '_21'):
            with self.subTest(aspect=suffix):
                xml = ET.fromstring((ROOT / f'configs/ui/ui_mm_load_dlg{suffix}.xml').read_bytes())
                for path in paths:
                    self.assertIsNotNone(xml.find(path.replace(':', '/')), path)
                form = xml.find('form')
                buttons = [form.find(n) for n in ('btn_load', 'btn_delete', 'btn_cancel', 'btn_delete_all')]
                for button in buttons:
                    for pos, size in [('x', 'width'), ('y', 'height')]:
                        self.assertGreaterEqual(float(button.get(pos)), 0)
                        self.assertLessEqual(float(button.get(pos)) + float(button.get(size)), float(form.get(size)))
                delete_all = buttons[-1]
                self.assertGreaterEqual(float(delete_all.get('y')), max(float(b.get('y')) + float(b.get('height')) for b in buttons[:-1]))

if __name__ == '__main__':
    unittest.main()
