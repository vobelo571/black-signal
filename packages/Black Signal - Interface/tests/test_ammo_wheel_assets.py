from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / 'gamedata'

class AmmoWheelAssetsTests(unittest.TestCase):
    def test_background_resolves_to_transparent_dds_for_every_layout(self):
        descriptor = ET.parse(ROOT / 'configs/ui/textures_descr/z_ui_wheel_ammo.xml')
        file = descriptor.find('file')
        texture = file.find('texture')
        dds = ROOT / 'textures' / (file.get('name').replace('\\', '/') + '.dds')
        with Image.open(dds) as image:
            x, y, w, h = (int(texture.get(k)) for k in ('x','y','width','height'))
            self.assertLessEqual(x+w, image.width)
            self.assertLessEqual(y+h, image.height)
            alpha = image.crop((x,y,x+w,y+h)).getchannel('A')
            low, high = alpha.getextrema()
            self.assertEqual(low, 0)
            self.assertGreater(high, 0)
            self.assertEqual(alpha.getpixel((0,0)), 0)
        for suffix in ('', '_16', '_21'):
            xml = ET.parse(ROOT / f'configs/ui/ui_wheel_ammo{suffix}.xml')
            self.assertEqual(xml.findtext('wheel/background/texture'), texture.get('id'))
