"""Match a Prism client's release to the Minecraft server's advertised version."""

import json
import re
import shutil
import socket
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

import release


SERVER_MARKER = re.compile(r'^\[MAM CLIENT: (' + release.VERSION + r')\]$', re.ASCII | re.MULTILINE)
MANIFEST_NAME = 'mam-client.json'
CLIENT_NOTES = 'mam-client-notes.json'
FILE_NAME = re.compile(r'mam-(modpack|shop-repair-addon|client-tools)-(' + release.VERSION + r')\.jar', re.ASCII)
TILED_FILE = re.compile(r'TiledCauldron-1\.20-([1-9]\d{0,5}\.(?:0|[1-9]\d{0,5}))\.jar', re.ASCII)
MOD_IDS = {'modpack': 'mam_modpack', 'shop-repair-addon': 'mam_shop_repair',
           'client-tools': 'mam_client_tools', 'tiled-cauldron': 'tiled_cauldron'}
MAX_PACKET = 128 * 1024


def address(text):
    if not isinstance(text, str) or len(text) > 255:
        raise ValueError('서버 주소를 확인해 주세요.')
    text = text.strip()
    pattern = r'(\[[0-9A-Fa-f:]+\]|[A-Za-z0-9._-]+)(?::([0-9]{1,5}))?'
    match = re.fullmatch(pattern, text, flags=re.ASCII)
    if not match:
        raise ValueError('서버 주소를 호스트 또는 호스트:포트 형태로 입력해 주세요.')
    host, port = match.groups()
    port = int(port or 25565)
    if not 1 <= port <= 65535:
        raise ValueError('서버 포트는 1~65535 사이여야 해요.')
    return host.strip('[]'), port


def put_int(value):
    payload = bytearray()
    while value >= 128:
        payload.append((value & 127) | 128)
        value >>= 7
    payload.append(value)
    return bytes(payload)


def read_exact(source, length):
    data = source.read(length)
    if len(data) != length:
        raise ValueError('서버 상태 응답이 중간에 끊겼어요.')
    return data


def read_int(source):
    result = 0
    for shift in range(0, 35, 7):
        byte = read_exact(source, 1)[0]
        result |= (byte & 127) << shift
        if byte < 128:
            return result
    raise ValueError('서버 상태 응답 형식이 올바르지 않아요.')


def plain(component):
    if isinstance(component, str):
        return component
    if isinstance(component, list):
        return ''.join(map(plain, component))
    if isinstance(component, dict):
        return plain(component.get('text')) + plain(component.get('extra'))
    return ''


def server_version(endpoint):
    from io import BytesIO
    host, port = address(endpoint)
    hostname = host.encode('ascii')
    handshake = b'\0' + put_int(763) + put_int(len(hostname)) + hostname + struct.pack('>H', port) + b'\x01'
    with socket.create_connection((host, port), timeout=4) as connection, connection.makefile('rb') as source:
        connection.sendall(put_int(len(handshake)) + handshake + b'\x01\x00')
        size = read_int(source)
        if not 1 <= size <= MAX_PACKET:
            raise ValueError('서버 상태 응답 크기가 올바르지 않아요.')
        packet = BytesIO(read_exact(source, size))
    packet_id, length = read_int(packet), read_int(packet)
    if packet_id != 0 or not 1 <= length <= MAX_PACKET:
        raise ValueError('서버 상태 응답 형식이 올바르지 않아요.')
    status = json.loads(read_exact(packet, length))
    if packet.read(1) or not isinstance(status, dict):
        raise ValueError('서버 상태 응답에 잘못된 데이터가 있어요.')
    versions = SERVER_MARKER.findall(plain(status.get('description')))
    if len(versions) != 1:
        raise ValueError('이 서버가 M&M 클라이언트 배포 버전을 제공하지 않아요.')
    return versions[0]


def mod_file(filename):
    if not isinstance(filename, str):
        return None
    match = FILE_NAME.fullmatch(filename)
    if match:
        return match.groups()
    match = TILED_FILE.fullmatch(filename)
    if match:
        return 'tiled-cauldron', match[1]
    return None


def read_manifest(target):
    release.version(target)
    tag = f'client-v{target}'
    with release.get(f'{release.DOWNLOADS}/{tag}/{MANIFEST_NAME}') as response:
        manifest = release.read_json(response, release.MAX_NOTES)
    if (not isinstance(manifest, dict) or manifest.get('schema') != 1
            or manifest.get('tag') != tag or manifest.get('version') != target):
        raise ValueError('배포 파일과 접속 서버가 요구하는 버전이 달라요.')
    release.version(manifest.get('basePack'))
    entries = manifest.get('files')
    if not isinstance(entries, list) or not 1 <= len(entries) <= len(MOD_IDS):
        raise ValueError('클라이언트 배포 파일 목록 형식이 올바르지 않아요.')
    families = set()
    for item in entries:
        filename = item.get('file') if isinstance(item, dict) else None
        match = mod_file(filename)
        if not match or match[0] in families:
            raise ValueError('클라이언트 배포 목록의 모드 파일 이름이 올바르지 않아요.')
        release.asset(item, filename, release.MAX_MOD)
        families.add(match[0])
        if match[0] == 'modpack' and match[1] != manifest['basePack']:
            raise ValueError('통합 팩과 배포 목록의 버전이 달라요.')
    return manifest


def read_client_notes(manifest):
    item = manifest.get('notes')
    if item is None:
        return None
    notes = release.download_notes(manifest['tag'], item, CLIENT_NOTES)
    if notes['version'] != manifest['version']:
        raise ValueError('패치 노트와 배포 버전이 달라요.')
    return notes


def patch_history(current=None):
    history = {current['version']: current} if current else {}
    page = 1
    while True:
        with release.get(f'{release.RELEASES_API}?per_page=100&page={page}') as response:
            entries = release.read_json(response, 4 * 1024 * 1024)
        if not isinstance(entries, list):
            raise ValueError('GitHub 릴리스 목록 형식이 올바르지 않아요.')
        for entry in entries:
            if not isinstance(entry, dict) or entry.get('draft'):
                continue
            tag = entry.get('tag_name', '')
            if not isinstance(tag, str):
                continue
            match = re.fullmatch(r'client-v(' + release.VERSION + r')', tag, flags=re.ASCII)
            try:
                if match and match[1] not in history:
                    notes = read_client_notes(read_manifest(match[1]))
                    if notes:
                        history[match[1]] = notes
                elif tag == 'launcher-v1.0.0' and '0.9.4' not in history:
                    legacy = release.read_manifest(f'{release.DOWNLOADS}/{tag}/mam-release.json')
                    notes = release.download_notes(tag, legacy['notes'], release.NOTES)
                    if notes['version'] == legacy['version'] and notes['title'] == '오픈 베타 0.9.4':
                        history['0.9.4'] = {**notes, 'version': '0.9.4'}
            except (OSError, ValueError):
                continue
        if len(entries) < 100:
            return sorted(history.values(), key=lambda note: release.version(note['version']), reverse=True)
        page += 1


def matching(path, item):
    import hashlib
    if not path.is_file() or path.stat().st_size != item['bytes']:
        return False
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest() == item['sha256']


def changes(mods, manifest):
    needs = []
    installed = {}
    for path in mods.iterdir():
        mod = mod_file(path.name)
        if path.is_file() and mod:
            installed.setdefault(mod[0], set()).add(path.name)
    for item in manifest['files']:
        name = item['file']
        family, _ = mod_file(name)
        obsolete = installed.pop(family, set()) - {name}
        if obsolete or not matching(mods / name, item):
            needs.append((item, obsolete))
    # Older servers didn't require this Forge mod on the client.
    if 'tiled-cauldron' in installed:
        needs.append((None, installed['tiled-cauldron']))
    return needs


def recover(instance):
    minecraft = instance / '.minecraft'
    previous = minecraft / '.mam-mods-previous'
    if not (minecraft / 'mods').exists() and previous.is_dir():
        previous.rename(minecraft / 'mods')


def install(mods, manifest):
    from datetime import datetime
    from zipfile import ZipFile
    import tomllib

    minecraft = mods.parent
    previous = minecraft / '.mam-mods-previous'
    changeset = changes(mods, manifest)
    if not changeset:
        return
    if previous.exists():
        previous.rename(minecraft / ('.mam-mods-backup-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f')))
    with TemporaryDirectory(prefix='.mam-client-download-', dir=minecraft) as tmp:
        stage = Path(tmp) / 'mods'
        shutil.copytree(mods, stage)
        for item, obsolete in changeset:
            for remove in obsolete:
                (stage / remove).unlink()
            if item is None:
                continue
            target = stage / item['file']
            release.fetch(manifest['tag'], item, target)
            family, version = mod_file(target.name)
            expected_id = MOD_IDS[family]
            with ZipFile(target) as jar:
                with jar.open('META-INF/mods.toml') as member:
                    toml = member.read(release.MAX_NOTES + 1)
                jar_version = None
                if family == 'tiled-cauldron':
                    with jar.open('META-INF/MANIFEST.MF') as member:
                        header = member.read(release.MAX_NOTES + 1)
                    if len(header) <= release.MAX_NOTES:
                        from email.parser import BytesHeaderParser
                        jar_version = BytesHeaderParser().parsebytes(header).get('Implementation-Version')
            if len(toml) > release.MAX_NOTES or not any(
                    mod.get('modId') == expected_id and
                    (mod.get('version') == version or
                     (mod.get('version') == '${file.jarVersion}' and jar_version == version))
                    for mod in tomllib.loads(toml.decode('utf-8')).get('mods', [])):
                raise ValueError('다운로드한 모드 ID 또는 버전이 배포 목록과 달라요.')
        mods.rename(previous)
        try:
            stage.rename(mods)
        except OSError:
            previous.rename(mods)
            raise
