"""Read M&M Releases and install only verified player files."""

import hashlib
import json
from pathlib import Path
import re
import shutil
from tempfile import NamedTemporaryFile, TemporaryDirectory
import tomllib
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile


REPOSITORY = 'https://github.com/gyeonliz/mam-distribution'
DOWNLOADS = REPOSITORY + '/releases/download'
RELEASES_API = 'https://api.github.com/repos/gyeonliz/mam-distribution/releases'
MANIFEST = REPOSITORY + '/releases/latest/download/mam-release.json'
VERSION = r'(?:0|[1-9]\d{0,5})(?:\.(?:0|[1-9]\d{0,5})){2}'
MOD = re.compile(r'mam-modpack-(' + VERSION + r')\.jar')
NOTES = 'mam-player-update.json'
MAX_NOTES = 64 * 1024
MAX_MOD = 1024 ** 3


def version(text):
    if not isinstance(text, str) or not re.fullmatch(VERSION, text, flags=re.ASCII):
        raise ValueError('배포 버전 형식이 올바르지 않아요.')
    return tuple(map(int, text.split('.')))


def get(url):
    return urlopen(Request(url, headers={'User-Agent': 'MAM-Launcher', 'Accept': '*/*'}), timeout=30)


def read_json(stream, limit):
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError('배포 파일이 허용 크기를 초과했어요.')
    return json.loads(data)


def asset(record, name, maximum):
    if (not isinstance(record, dict) or record.get('file') != name
            or not isinstance(record.get('sha256'), str)
            or not re.fullmatch(r'[a-f0-9]{64}', record['sha256'])
            or type(record.get('bytes')) is not int or not 0 < record['bytes'] <= maximum):
        raise ValueError('배포 파일 정보가 올바르지 않아요.')
    return record


def read_manifest(source=MANIFEST):
    with get(source) as response:
        manifest = read_json(response, MAX_NOTES)
    if not isinstance(manifest, dict) or manifest.get('schema') != 1:
        raise ValueError('배포 목록 형식이 올바르지 않아요.')
    tag = manifest.get('tag')
    published = manifest.get('version')
    version(published)
    if tag != f'launcher-v{published}':
        raise ValueError('배포 태그가 올바르지 않아요.')
    asset(manifest.get('notes'), NOTES, MAX_NOTES)
    pack = manifest.get('pack')
    if pack is not None:
        if not isinstance(pack, dict):
            raise ValueError('모드팩 정보가 올바르지 않아요.')
        target = pack.get('version')
        version(target)
        asset(pack, f'mam-modpack-{target}.jar', MAX_MOD)
    return manifest


def fetch(tag, record, target):
    expected = record['bytes']
    digest = hashlib.sha256()
    length = 0
    with get(f"{DOWNLOADS}/{tag}/{record['file']}") as source, target.open('wb') as output:
        while chunk := source.read(1024 * 1024):
            length += len(chunk)
            if length > expected:
                raise ValueError('파일 크기가 배포 목록과 달라요.')
            digest.update(chunk)
            output.write(chunk)
    if length != expected or digest.hexdigest() != record['sha256']:
        raise ValueError('파일 검증에 실패했어요. 새로고침 후 다시 시도해 주세요.')


def read_notes(path):
    with path.open('rb') as stream:
        notes = read_json(stream, MAX_NOTES)
    if not isinstance(notes, dict):
        raise ValueError('업데이트 안내 파일 형식이 올바르지 않아요.')
    version(notes.get('version'))
    if not isinstance(notes.get('title'), str) or not isinstance(notes.get('summary'), str):
        raise ValueError('업데이트 안내 제목이나 요약이 빠졌어요.')
    changes = notes.get('changes')
    if (not isinstance(changes, list) or not 1 <= len(changes) <= 12
            or any(not isinstance(entry, list) or len(entry) != 2
                   or any(not isinstance(text, str) or not text for text in entry) for entry in changes)):
        raise ValueError('업데이트 안내 항목 형식이 올바르지 않아요.')
    return notes


def download_notes(tag, record, filename):
    asset(record, filename, MAX_NOTES)
    with TemporaryDirectory(prefix='mam-release-notes-') as tmp:
        file = Path(tmp) / filename
        fetch(tag, record, file)
        return read_notes(file)


def install_notes(data, manifest):
    with NamedTemporaryFile(dir=data, prefix='.notes-', delete=False) as stream:
        stage = Path(stream.name)
    try:
        fetch(manifest['tag'], manifest['notes'], stage)
        if read_notes(stage)['version'] != manifest['version']:
            raise ValueError('다운로드한 안내의 버전이 배포 목록과 달라요.')
        stage.replace(data / NOTES)
    finally:
        stage.unlink(missing_ok=True)


def pack_version(path):
    try:
        with ZipFile(path) as jar, jar.open('META-INF/mods.toml') as entry:
            raw = entry.read(MAX_NOTES + 1)
        if len(raw) <= MAX_NOTES:
            for mod in tomllib.loads(raw.decode('utf-8'))['mods']:
                if mod.get('modId') == 'mam_modpack':
                    value = mod.get('version')
                    version(value)
                    return value
    except (OSError, ValueError, BadZipFile, KeyError, TypeError, AttributeError):
        pass
    return None


def install_pack(pack, tag, current):
    minecraft = current.parent.parent
    with TemporaryDirectory(prefix='.mam-download-', dir=minecraft) as temporary:
        stage = Path(temporary) / pack['file']
        fetch(tag, pack, stage)
        if pack_version(stage) != pack['version']:
            raise ValueError('다운로드한 모드 팩의 버전이 배포 목록과 달라요.')
        # Keep the installed filename so replace() changes the active jar in one operation.
        with NamedTemporaryFile(dir=minecraft, prefix='.mam-backup-', suffix='-' + current.name,
                                delete=False) as stream:
            backup = Path(stream.name)
        try:
            shutil.copyfile(current, backup)
            stage.replace(current)
        except OSError:
            backup.unlink(missing_ok=True)
            raise
