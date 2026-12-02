"""Validate complete release payloads, Lua and simulated FOMOD installation."""
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET
import argparse, hashlib, json, zipfile
from build import ROOT, load, tree, digest, fomod

def validate(archives=False):
    pack = load(); errors = []; runtime = {}; scripts = []; count = 0
    manifest = json.loads((ROOT / 'tools/export-manifest.json').read_text(encoding='utf-8'))
    expected = {entry['path']: entry for entry in manifest['files']}
    actual = set()
    for component in pack['packages'] + pack['addons']:
        files = tree(ROOT / component['path'])
        if not any(rel.startswith('gamedata/') for rel in files): errors.append('Missing gamedata: ' + component['id'])
        for rel, path in files.items():
            count += 1
            key = path.relative_to(ROOT).as_posix(); actual.add(key)
            if key not in expected or digest(path) != expected[key]['sha256']: errors.append('Manifest mismatch: ' + key)
            if path.stat().st_size >= 100 * 1024 * 1024: errors.append('GitHub file size limit: ' + key)
            if '/sounds/radio/_playlist_' in key: errors.append('Personal playlist included: ' + key)
            if path.suffix.lower() in {'.pyc', '.log', '.exe', '.pdb', '.scoc', '.scop'}: errors.append('Build artifact: ' + key)
            if rel.startswith('gamedata/'):
                collision = runtime.get(rel.casefold())
                sha = expected.get(key, {}).get('sha256')
                if collision and collision[1] != sha: errors.append('Runtime conflict: ' + rel)
                runtime[rel.casefold()] = (component['id'], sha)
            if path.suffix == '.script': scripts.append(path)
    if actual != set(expected): errors.append('File set differs from export manifest: ' + str(sorted(set(expected) - actual)))
    from lupa.luajit21 import LuaRuntime
    lua = LuaRuntime(encoding=None, unpack_returned_tuples=True)
    check = lua.eval(b'function(s,n) local f,e=loadstring(s,n); return f~=nil,e end')
    for path in scripts:
        ok, error = check(path.read_bytes(), str(path).encode())
        if not ok: errors.append('Lua: ' + str(path) + ': ' + repr(error))
    from test_radio_playlist import run
    radio = run()
    xml = ET.fromstring(fomod(pack))
    installed = {}
    entries = xml.findall('.//file')
    mapped_runtime = set()
    for entry in entries:
        source, destination = entry.get('source'), entry.get('destination')
        if '..' in PurePosixPath(destination).parts or PurePosixPath(destination).is_absolute(): errors.append('Unsafe FOMOD path')
        if not (ROOT / source).is_file(): errors.append('Missing FOMOD source: ' + source); continue
        content = digest(ROOT / source); target = destination.casefold()
        if target in installed and installed[target] != content: errors.append('Conflicting install: ' + target)
        installed[target] = content
        if destination.startswith('gamedata/'): mapped_runtime.add(source)
    expected_runtime = {key for key in actual if '/gamedata/' in key}
    if mapped_runtime != expected_runtime: errors.append('FOMOD drops runtime files')
    # Every file in each package/addon must be mapped, including documentation and tools.
    if not actual.issubset({entry.get('source') for entry in entries}): errors.append('FOMOD drops package files')
    verified = 0
    if archives:
        out = ROOT / 'dist' / pack['version']
        sums = dict(line.split('  ', 1)[::-1] for line in (out / 'SHA256SUMS.txt').read_text().splitlines())
        components = pack['packages'] + pack['addons']
        wanted = {c['archive'] for c in components} | {'BLACK-SIGNAL-' + pack['version'] + '-MO2.zip'}
        if set(sums) != wanted or {f.name for f in out.glob('*.zip')} != wanted: errors.append('Release archive set mismatch')
        for name in sorted(wanted):
            path = out / name
            if not path.is_file(): errors.append('Missing ZIP: ' + name); continue
            if digest(path) != sums.get(name): errors.append('ZIP checksum: ' + name)
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
                if len(names) != len(set(n.casefold() for n in names)): errors.append('Duplicate ZIP paths: ' + name)
                if archive.testzip(): errors.append('ZIP CRC: ' + name)
                if any('..' in PurePosixPath(n).parts or PurePosixPath(n).is_absolute() for n in names): errors.append('Unsafe ZIP path')
                component = next((c for c in components if c['archive'] == name), None)
                if component:
                    sources = tree(ROOT / component['path'])
                    if set(names) != set(sources): errors.append('Standalone file set: ' + name)
                    for rel, source in sources.items():
                        if rel not in names or hashlib.sha256(archive.read(rel)).hexdigest() != digest(source): errors.append('Standalone data: ' + name + '/' + rel)
                else:
                    required = {entry.get('source') for entry in entries}
                    if not required.issubset(set(names)): errors.append('Missing FOMOD files in full ZIP')
                    for rel in actual:
                        if rel not in names or hashlib.sha256(archive.read(rel)).hexdigest() != expected[rel]['sha256']: errors.append('Full ZIP data: ' + rel)
                    if archive.read('fomod/ModuleConfig.xml') != fomod(pack): errors.append('Stale FOMOD')
                    allowed = actual | {'README.md','INSTALL.md','CATALOG.md','CHANGELOG.md','fomod/ModuleConfig.xml','fomod/info.xml'} | {'assets/' + rel for rel in tree(ROOT / 'assets')}
                    if set(names) != allowed: errors.append('Unexpected full ZIP content')
            verified += 1
    report = {'version': pack['version'], 'packages': len(pack['packages']), 'addons': len(pack['addons']), 'files': count,
              'lua_scripts': len(scripts), 'radio_tests': radio, 'fomod_files': len(entries), 'archives_verified': verified, 'errors': errors,
              'game_test': 'Full integrated game test not performed'}
    out = ROOT / 'dist' / pack['version']; out.mkdir(parents=True, exist_ok=True)
    (out / 'validation.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return bool(errors)
if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--archives', action='store_true')
    raise SystemExit(validate(parser.parse_args().archives))
