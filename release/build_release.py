"""Prepare the exact files attached to a Windows launcher release."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'launcher'))
import release


PYTHON_URL = 'https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip'
PYTHON_SHA = '90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159'


def file_record(path):
    with path.open('rb') as stream:
        return {'file': path.name, 'bytes': path.stat().st_size,
                'sha256': hashlib.file_digest(stream, 'sha256').hexdigest()}


def package(path):
    runtime_path = path.parent / 'python-embed-amd64.zip'
    if not runtime_path.is_file():
        with release.get(PYTHON_URL) as response, runtime_path.open('wb') as stream:
            shutil.copyfileobj(response, stream)
    if file_record(runtime_path)['sha256'] != PYTHON_SHA:
        raise ValueError(f'Python 실행 환경 SHA-256 검증 실패: {runtime_path}')
    files = ['Start-MAM.cmd', 'README.md', 'launcher/window.py', 'launcher/release.py',
             'launcher/server_update.py', 'launcher/index.html', 'launcher/launcher.js', 'launcher/launcher.css', 'launcher/panel.png']
    with ZipFile(runtime_path) as runtime, ZipFile(path, 'w', ZIP_DEFLATED) as archive:
        for name in files:
            archive.write(ROOT / name, name)
        for name in runtime.namelist():
            content = runtime.read(name)
            if name == 'python314._pth':
                content += b'\n..\\launcher\n'
            archive.writestr('runtime/' + name, content)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--pack', type=Path)
    options = parser.parse_args()
    output = ROOT / 'dist'
    output.mkdir(exist_ok=True)
    notes = output / release.NOTES
    shutil.copyfile(ROOT / 'release' / release.NOTES, notes)
    ver = release.read_notes(notes)['version']
    manifest = {'schema': 1, 'tag': f'launcher-v{ver}', 'version': ver,
                'notes': file_record(notes)}
    if options.pack:
        pack_ver = release.pack_version(options.pack)
        if not pack_ver:
            raise ValueError('M&M 통합 모드 JAR을 지정해 주세요.')
        pack = file_record(options.pack)
        release.asset(pack, f'mam-modpack-{pack_ver}.jar', release.MAX_MOD)
        manifest['pack'] = {**pack, 'version': pack_ver}
    (output / 'mam-release.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    package(output / 'MAM-Launcher-Windows-x64.zip')
    print(manifest['tag'])


if __name__ == '__main__':
    main()
