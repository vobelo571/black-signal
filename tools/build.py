"""Build Black Signal packages and optional Balance/addons."""
from pathlib import Path
from xml.etree import ElementTree as ET
import argparse, hashlib, json, zipfile
ROOT = Path(__file__).resolve().parents[1]
STAMP = (2026, 12, 4, 0, 0, 0)
def load():
    return json.loads((ROOT / 'tools/release.json').read_text(encoding='utf-8'))
def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()
def tree(folder):
    return {f.relative_to(folder).as_posix(): f for f in folder.rglob('*')
            if f.is_file() and '__pycache__' not in f.parts and f.suffix != '.pyc'}
def fomod(pack):
    root = ET.Element('config')
    ET.SubElement(root, 'moduleName').text = 'BLACK SIGNAL ' + pack['version']
    required = ET.SubElement(root, 'requiredInstallFiles')
    for component in pack['packages']:
        ET.SubElement(required, 'folder', source=component['path'], destination='', priority='10')
    # Install each package's runtime and documentation separately to avoid root collisions.
    for child in list(required): required.remove(child)
    for component in pack['packages']:
        if component.get('optional'): continue
        for rel in tree(ROOT / component['path']):
            destination = rel if rel.startswith('gamedata/') or rel == 'FLX Radio Importer.py' else 'BLACK-SIGNAL/' + component['id'] + '/' + rel
            ET.SubElement(required, 'file', source=component['path'] + '/' + rel, destination=destination, priority='10')
    for rel in ['README.md', 'INSTALL.md', 'CATALOG.md', 'CHANGELOG.md']:
        ET.SubElement(required, 'file', source=rel, destination='BLACK-SIGNAL/' + rel, priority='0')
    ET.SubElement(required, 'folder', source='assets', destination='BLACK-SIGNAL/assets', priority='0')
    steps = ET.SubElement(root, 'installSteps', order='Explicit')
    step = ET.SubElement(steps, 'installStep', name='Дополнения')
    groups = ET.SubElement(step, 'optionalFileGroups', order='Explicit')
    group = ET.SubElement(groups, 'group', name='По желанию', type='SelectAny')
    plugins = ET.SubElement(group, 'plugins', order='Explicit')
    for component in [c for c in pack['packages'] if c.get('optional')] + pack['addons']:
        plugin = ET.SubElement(plugins, 'plugin', name=component['name'])
        ET.SubElement(plugin, 'description').text = component['description'] + '\n\n' + component['notes']
        files = ET.SubElement(plugin, 'files')
        for rel in tree(ROOT / component['path']):
            destination = rel if rel.startswith('gamedata/') else 'BLACK-SIGNAL/addons/' + component['id'] + '/' + rel
            ET.SubElement(files, 'file', source=component['path'] + '/' + rel, destination=destination, priority='20')
        ET.SubElement(ET.SubElement(plugin, 'typeDescriptor'), 'type', name='Optional')
    ET.indent(root, space='  ')
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)
def write_zip(path, entries):
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for rel, source in sorted(entries.items()):
            info = zipfile.ZipInfo(rel, STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, source.read_bytes() if isinstance(source, Path) else source)
    print(path.name, path.stat().st_size, flush=True)
def build(out):
    pack = load(); out.mkdir(parents=True, exist_ok=True)
    entries = {}; names = []
    for component in pack['packages'] + pack['addons']:
        files = tree(ROOT / component['path'])
        write_zip(out / component['archive'], files)
        names.append(component['archive'])
        entries.update({component['path'] + '/' + rel: source for rel, source in files.items()})
    for rel in ['README.md', 'INSTALL.md', 'CATALOG.md', 'CHANGELOG.md']:
        entries[rel] = ROOT / rel
    entries.update({'assets/' + rel: source for rel, source in tree(ROOT / 'assets').items()})
    entries['fomod/ModuleConfig.xml'] = fomod(pack)
    info = ET.Element('fomod')
    for key, value in [('Name', 'BLACK SIGNAL'), ('Author', '@Flixmo'), ('Version', pack['version'])]:
        ET.SubElement(info, key).text = value
    entries['fomod/info.xml'] = ET.tostring(info, encoding='utf-8', xml_declaration=True)
    name = 'BLACK-SIGNAL-' + pack['version'] + '-MO2.zip'
    write_zip(out / name, entries); names.append(name)
    (out / 'SHA256SUMS.txt').write_text(''.join(digest(out / name) + '  ' + name + '\n' for name in sorted(names)), encoding='ascii')
if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=ROOT / 'dist' / load()['version'])
    build(parser.parse_args().out)
