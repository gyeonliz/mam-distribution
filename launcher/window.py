"""Windows launcher for M&M's Prism client and GitHub release channel."""

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import msvcrt
import os
from pathlib import Path
import secrets
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Lock, Thread

import release


HERE = Path(__file__).resolve().parent
SUPPORTED = {'net.minecraft': '1.20.1', 'net.minecraftforge': '47.4.29'}
FAIR_PLAY = 'Xaeros_Minimap_FP24.2.0_Forge_1.20.jar'


def find_pack(prism):
    instances = prism / 'instances'
    matches = []
    if instances.is_dir():
        for instance in instances.iterdir():
            mods = instance / '.minecraft/mods'
            if not mods.is_dir() or not (mods / FAIR_PLAY).is_file():
                continue
            packs = [file for file in mods.iterdir() if release.MOD.fullmatch(file.name) and file.is_file()]
            if len(packs) != 1:
                continue
            try:
                data = json.loads((instance / 'mmc-pack.json').read_text(encoding='utf-8'))
                components = {part['uid']: part.get('version') for part in data['components']}
            except (OSError, KeyError, TypeError, ValueError):
                continue
            if all(components.get(key) == value for key, value in SUPPORTED.items()):
                pack_version = release.pack_version(packs[0])
                if pack_version:
                    matches.append((packs[0], pack_version))
    if len(matches) == 1:
        return matches[0]
    return next((pack for pack in matches if pack[0].parents[2].name == 'MAM-Launcher-Pilot'), None)


class LauncherWindow(BaseHTTPRequestHandler):
    resources = {
        '': ('index.html', 'text/html; charset=utf-8'),
        'launcher.css': ('launcher.css', 'text/css; charset=utf-8'),
        'launcher.js': ('launcher.js', 'text/javascript; charset=utf-8'),
        'panel.png': ('panel.png', 'image/png'),
    }

    def send_content(self, status, content_type, body):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status, **data):
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_content(status, 'application/json; charset=utf-8', body)

    def route(self):
        if self.headers.get('Host') != self.server.host or not self.path.startswith(self.server.prefix):
            return None
        return self.path[len(self.server.prefix):]

    def do_GET(self):
        route = self.route()
        if route == 'api/status':
            return self.send_json(HTTPStatus.OK, **self.server.state())
        if route in self.resources:
            name, content_type = self.resources[route]
            return self.send_content(HTTPStatus.OK, content_type, (HERE / name).read_bytes())
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        route = self.route()
        if route not in {'api/refresh', 'api/update', 'api/launch'}:
            return self.send_error(HTTPStatus.NOT_FOUND)
        if self.headers.get('Origin') != f'http://{self.server.host}':
            return self.send_json(HTTPStatus.FORBIDDEN, message='런처 창에서 다시 실행해 주세요.')
        try:
            with self.server.operation:
                message = {
                    'api/refresh': self.server.refresh,
                    'api/update': self.server.update,
                    'api/launch': self.server.launch,
                }[route]()
                state = self.server.state()
            return self.send_json(HTTPStatus.OK, **state, message=message)
        except OSError:
            return self.send_json(HTTPStatus.SERVICE_UNAVAILABLE,
                                  message='연결이나 파일을 확인해 주세요. 게임이 켜져 있다면 종료 후 다시 시도해 주세요.')
        except ValueError as error:
            return self.send_json(HTTPStatus.BAD_REQUEST, message=str(error))

    def log_message(self, _format, *args):
        pass


class LauncherServer(ThreadingHTTPServer):
    def __init__(self, data, prism):
        super().__init__(('127.0.0.1', 0), LauncherWindow)
        self.host = f'127.0.0.1:{self.server_port}'
        self.prefix = '/' + secrets.token_urlsafe(18) + '/'
        self.data = data
        self.prism = prism
        self.operation = Lock()
        self.manifest = None
        self.data.mkdir(parents=True, exist_ok=True)

    def installed_notes(self):
        try:
            return release.read_notes(self.data / release.NOTES)
        except (OSError, ValueError):
            return None

    def pending(self, pack, notes):
        if self.manifest is None:
            return False, False
        needs_notes = not notes or release.version(notes['version']) < release.version(self.manifest['version'])
        remote_pack = self.manifest.get('pack')
        needs_pack = bool(pack and remote_pack and
                          release.version(pack[1]) < release.version(remote_pack['version']))
        return needs_notes, needs_pack

    def state(self):
        pack = find_pack(self.prism)
        notes = self.installed_notes()
        needs_notes, needs_pack = self.pending(pack, notes)
        return {
            'available': needs_notes or needs_pack,
            'needsPack': needs_pack,
            'checked': self.manifest is not None,
            'latest': self.manifest['version'] if self.manifest else None,
            'packVersion': pack[1] if pack else None,
            'notes': notes,
        }

    def refresh(self):
        self.manifest = None
        self.manifest = release.read_manifest()
        return '새 업데이트가 있어요.' if self.state()['available'] else '적용할 업데이트가 없어요.'

    def update(self):
        if self.manifest is None:
            raise ValueError('새로고침으로 업데이트를 먼저 확인해 주세요.')
        # Other launcher windows may use the same Prism instance and update files.
        with (self.data / 'update.lock').open('a+b') as gate:
            msvcrt.locking(gate.fileno(), msvcrt.LK_NBLCK, 1)
            pack = find_pack(self.prism)
            needs_notes, needs_pack = self.pending(pack, self.installed_notes())
            if needs_pack:
                release.install_pack(self.manifest['pack'], self.manifest['tag'], pack[0])
            if needs_notes:
                release.install_notes(self.data, self.manifest)
        return '업데이트를 적용했어요.' if needs_notes or needs_pack else '이미 최신 상태예요.'

    def launch(self):
        pack = find_pack(self.prism)
        prism = Path(os.environ['LOCALAPPDATA']) / 'Programs/PrismLauncher/prismlauncher.exe'
        executable = str(prism) if prism.is_file() else shutil.which('prismlauncher.exe')
        if executable is None:
            raise ValueError('먼저 Prism Launcher를 설치해 주세요.')
        command = [executable]
        if pack:
            command.extend(['--launch', pack[0].parents[2].name])
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        if not pack:
            return 'Prism에서 받은 M&M 팩 ZIP을 가져와 실행해 주세요.'
        return 'Prism에 게임 시작을 요청했어요.'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--serve-only', action='store_true')
    args = parser.parse_args()
    edge = Path(os.environ['ProgramFiles(x86)']) / 'Microsoft/Edge/Application/msedge.exe'
    if not args.serve_only and not edge.is_file():
        raise FileNotFoundError('Microsoft Edge 실행 파일을 찾을 수 없습니다.')
    data = Path(os.environ['LOCALAPPDATA']) / 'MAM Launcher'
    prism = Path(os.environ['APPDATA']) / 'PrismLauncher'
    with LauncherServer(data, prism) as server:
        url = f'http://{server.host}{server.prefix}'
        if args.serve_only:
            print(url, flush=True)
            server.serve_forever()
            return
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with TemporaryDirectory(prefix='window-', dir=data, ignore_cleanup_errors=True) as profile:
                process = subprocess.Popen([str(edge), f'--app={url}', f'--user-data-dir={profile}',
                                            '--window-size=1190,730', '--no-first-run', '--disable-background-mode'])
                process.wait()
        finally:
            server.shutdown()
            thread.join()


if __name__ == '__main__':
    main()
