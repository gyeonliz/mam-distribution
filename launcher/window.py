"""Windows launcher for M&M's Prism client and GitHub release channel."""

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import msvcrt
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from time import monotonic
import winreg

import release
import server_update
from zipfile import BadZipFile


HERE = Path(__file__).resolve().parent
DEFAULT_SERVER = 'play.mamcraft.com'
SUPPORTED = {'net.minecraft': '1.20.1', 'net.minecraftforge': '47.4.29'}
FAIR_PLAY = 'Xaeros_Minimap_FP24.2.0_Forge_1.20.jar'
EXTERNAL_LINKS = {
    'api/open-wiki': 'https://gyeonliz.github.io/mam-distribution/',
    'api/open-releases': 'https://github.com/gyeonliz/mam-distribution/releases',
}


def launcher_browser():
    choice = r'Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice'
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, choice) as key:
            prog_id, _ = winreg.QueryValueEx(key, 'ProgId')
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog_id + r'\shell\open\command') as key:
            command, _ = winreg.QueryValueEx(key, '')
        match = re.match(r'\s*"?([^"]+?\.exe)(?="|\s|$)', command, re.IGNORECASE)
        if match:
            browser = Path(os.path.expandvars(match[1]))
            if browser.name.lower() in {'chrome.exe', 'msedge.exe', 'brave.exe', 'vivaldi.exe'} and browser.is_file():
                return browser
    except OSError:
        pass
    for name in ('ProgramFiles(x86)', 'ProgramFiles'):
        directory = os.environ.get(name)
        if directory:
            edge = Path(directory) / 'Microsoft/Edge/Application/msedge.exe'
            if edge.is_file():
                return edge
    raise FileNotFoundError('런처 창을 열 수 있는 브라우저를 찾을 수 없습니다.')


def running_prism():
    powershell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    query = r"""
        [Console]::OutputEncoding = [Text.Encoding]::UTF8
        Get-CimInstance Win32_Process -Filter "Name = 'prismlauncher.exe'" |
            Where-Object ExecutablePath | Select-Object -First 1 ExecutablePath,CommandLine |
            ConvertTo-Json -Compress
    """
    try:
        result = subprocess.run([str(powershell), '-NoProfile', '-NonInteractive', '-Command', query],
                                capture_output=True, text=True, encoding='utf-8-sig', check=True,
                                timeout=4, creationflags=subprocess.CREATE_NO_WINDOW)
        process = json.loads(result.stdout or '{}')
    except (OSError, subprocess.SubprocessError, ValueError):
        return None, None
    executable = Path(process.get('ExecutablePath') or '')
    if executable.name.lower() != 'prismlauncher.exe' or not executable.is_file():
        return None, None
    custom = re.search(r'(?:^|\s)(?:--dir|-d)(?:=|\s+)(?:"([^"]+)"|(\S+))', process.get('CommandLine') or '')
    location = Path(custom[1] or custom[2]) if custom else None
    return executable, location if location and location.is_absolute() else None


def find_prism(default_data):
    executable, custom = running_prism()
    if not executable:
        candidates = [Path(os.environ['LOCALAPPDATA']) / 'Programs/PrismLauncher/prismlauncher.exe',
                      Path(os.environ['ProgramFiles']) / 'PrismLauncher/prismlauncher.exe']
        registration = r'Software\Microsoft\Windows\CurrentVersion\App Paths\prismlauncher.exe'
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, registration) as key:
                    value, _ = winreg.QueryValueEx(key, '')
                candidates.append(Path(os.path.expandvars(value.strip('"'))))
            except OSError:
                continue
        candidates.extend(Path(drive) / 'PrismLauncher/prismlauncher.exe' for drive in os.listdrives())
        on_path = shutil.which('prismlauncher.exe')
        if on_path:
            candidates.append(Path(on_path))
        executable = next((path for path in candidates if path.is_file()), None)
    data = default_data
    if custom:
        data = custom
    elif os.environ.get('PRISMLAUNCHER_DATA_DIR'):
        data = Path(os.environ['PRISMLAUNCHER_DATA_DIR']).resolve()
    elif executable:
        root = executable.parent
        if (root / 'UserData').is_dir():
            data = root / 'UserData'
        elif (root / 'portable.txt').is_file():
            data = root
    return executable, data


def prism_instances(prism):
    try:
        for line in (prism / 'prismlauncher.cfg').read_text(encoding='utf-8-sig').splitlines():
            key, _, value = line.partition('=')
            if key == 'InstanceDir' and value.strip('"'):
                return prism / value.strip('"')
    except (OSError, UnicodeError):
        pass
    return prism / 'instances'


def find_packs(prism):
    instances = prism_instances(prism)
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
    return sorted(matches, key=lambda pack: (release.version(pack[1]), pack[0].parents[2].name), reverse=True)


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
        if route == 'api/history':
            try:
                return self.send_json(HTTPStatus.OK, history=self.server.history())
            except (OSError, ValueError):
                return self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, message='GitHub 패치 노트 기록을 불러오지 못했어요.')
        if route in self.resources:
            name, content_type = self.resources[route]
            return self.send_content(HTTPStatus.OK, content_type, (HERE / name).read_bytes())
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        route = self.route()
        if route not in {'api/refresh', 'api/update', 'api/launch'} and route not in EXTERNAL_LINKS:
            return self.send_error(HTTPStatus.NOT_FOUND)
        if self.headers.get('Origin') != f'http://{self.server.host}':
            return self.send_json(HTTPStatus.FORBIDDEN, message='런처 창에서 다시 실행해 주세요.')
        try:
            if route in EXTERNAL_LINKS:
                os.startfile(EXTERNAL_LINKS[route])
                return self.send_json(HTTPStatus.OK, opened=True)
            with self.server.operation:
                if route == 'api/refresh':
                    length = int(self.headers.get('Content-Length', '0'))
                    if not 1 <= length <= 1024:
                        raise ValueError('접속할 서버 주소를 입력해 주세요.')
                    request = json.loads(self.rfile.read(length))
                    if not isinstance(request, dict):
                        raise ValueError('접속 서버를 확인해 주세요.')
                    message = self.server.refresh(request.get('instance'))
                else:
                    message = {'api/update': self.server.update, 'api/launch': self.server.launch}[route]()
                state = self.server.state()
            return self.send_json(HTTPStatus.OK, **state, message=message)
        except OSError:
            return self.send_json(HTTPStatus.SERVICE_UNAVAILABLE,
                                  message='연결이나 파일을 확인해 주세요. 게임이 켜져 있다면 종료 후 다시 시도해 주세요.')
        except (ValueError, KeyError, BadZipFile) as error:
            return self.send_json(HTTPStatus.BAD_REQUEST, message=str(error))

    def log_message(self, _format, *args):
        pass


class LauncherServer(ThreadingHTTPServer):
    def __init__(self, data, prism, endpoint=DEFAULT_SERVER):
        super().__init__(('127.0.0.1', 0), LauncherWindow)
        self.host = f'127.0.0.1:{self.server_port}'
        self.prefix = '/' + secrets.token_urlsafe(18) + '/'
        self.data = data
        self.default_prism = prism
        self.prism_executable, self.prism = find_prism(prism)
        self.operation = Lock()
        self.manifest = None
        self.client_notes = None
        self.history_cache = []
        self.history_checked = None
        self.data.mkdir(parents=True, exist_ok=True)
        server_update.address(endpoint)
        self.endpoint = endpoint
        self.instance_file = self.data / 'prism-instance.txt'
        self.instance = self.instance_file.read_text(encoding='utf-8').strip() if self.instance_file.is_file() else ''
        self.target = None

    def history(self):
        if self.history_checked is None or monotonic() - self.history_checked > 300:
            self.history_cache = server_update.patch_history(self.client_notes)
            self.history_checked = monotonic()
        return self.history_cache

    def supports_pack(self, pack):
        return pack[1] == self.manifest['basePack'] or any(
            item['file'].startswith('mam-modpack-') for item in self.manifest['files'])

    def selected_pack(self, packs):
        if self.manifest:
            packs = [pack for pack in packs if self.supports_pack(pack)]
        if self.instance:
            match = next((pack for pack in packs if pack[0].parents[2].name == self.instance), None)
            if match:
                return match
        if packs and self.manifest:
            return next((pack for pack in packs if not server_update.changes(pack[0].parent, self.manifest)), packs[0])
        return packs[0] if len(packs) == 1 else None

    def state(self):
        packs = find_packs(self.prism)
        pack = self.selected_pack(packs)
        needs_pack = bool(pack and self.manifest and server_update.changes(pack[0].parent, self.manifest))
        compatible = bool(pack and self.manifest)
        return {
            'available': compatible and needs_pack,
            'compatible': compatible,
            'needsPack': needs_pack,
            'checked': self.manifest is not None,
            'latest': self.target,
            'requiredPack': self.manifest['basePack'] if self.manifest else None,
            'server': self.endpoint,
            'instances': [choice[0].parents[2].name for choice in packs
                          if self.manifest is None or self.supports_pack(choice)],
            'instance': pack[0].parents[2].name if pack else '',
            'packVersion': pack[1] if pack else None,
            'notes': self.client_notes,
        }

    def refresh(self, instance):
        previous_prism = self.prism
        self.recheck_prism()
        if self.prism != previous_prism:
            instance = None
        self.manifest = None
        self.target = None
        self.client_notes = None
        with (self.data / 'update.lock').open('a+b') as gate:
            msvcrt.locking(gate.fileno(), msvcrt.LK_NBLCK, 1)
            for candidate in prism_instances(self.prism).glob('*'):
                server_update.recover(candidate)
        try:
            self.target = server_update.server_version(self.endpoint)
        except OSError as error:
            raise ValueError(f'{self.endpoint} 서버가 응답하지 않아요. 연결이 열리면 새로고침을 눌러 주세요.') from error
        self.manifest = server_update.read_manifest(self.target)
        try:
            self.client_notes = server_update.read_client_notes(self.manifest)
        except (OSError, ValueError):
            pass
        if instance and not any(pack[0].parents[2].name == instance for pack in find_packs(self.prism)):
            raise ValueError('Prism에서 사용할 M&M 인스턴스를 다시 선택해 주세요.')
        if instance:
            self.instance = instance
            self.instance_file.write_text(instance + '\n', encoding='utf-8')
        state = self.state()
        if not state['packVersion']:
            return self.missing_pack_message()
        return '서버가 요구하는 게임 업데이트가 있어요.' if state['available'] else '접속 서버와 버전이 맞아요.'

    def missing_pack_message(self):
        return f"Prism에서 M&M 기본 팩 v{self.manifest['basePack']} ZIP을 먼저 가져오세요."

    def sync_pack(self):
        if self.manifest is None:
            raise ValueError('새로고침으로 업데이트를 먼저 확인해 주세요.')
        with (self.data / 'update.lock').open('a+b') as gate:
            msvcrt.locking(gate.fileno(), msvcrt.LK_NBLCK, 1)
            if server_update.server_version(self.endpoint) != self.target:
                self.manifest = None
                self.client_notes = None
                self.target = None
                raise ValueError('접속 서버의 버전이 바뀌었어요. 새로고침으로 다시 확인해 주세요.')
            for instance in prism_instances(self.prism).glob('*'):
                server_update.recover(instance)
            pack = self.selected_pack(find_packs(self.prism))
            if not pack:
                raise ValueError(self.missing_pack_message())
            server_update.install(pack[0].parent, self.manifest)
        return pack

    def update(self):
        self.sync_pack()
        return f'서버 v{self.target}에 맞게 게임 파일을 확인했어요.'

    def recheck_prism(self):
        if self.prism_executable is None or not self.prism_executable.is_file():
            executable, data = find_prism(self.default_prism)
            if data != self.prism:
                self.instance = ''
                self.instance_file.write_text('', encoding='utf-8')
            self.prism_executable, self.prism = executable, data

    def launch(self):
        self.recheck_prism()
        if self.prism_executable is None:
            raise ValueError('Prism Launcher 실행 파일을 찾지 못했어요. Prism을 먼저 열고 다시 눌러 주세요.')
        if self.endpoint:
            if self.manifest is None:
                self.refresh(None)
            pack = self.sync_pack()
        else:
            pack = self.selected_pack(find_packs(self.prism))
        command = [str(self.prism_executable), '--dir', str(self.prism)]
        if pack:
            command.extend(['--launch', pack[0].parents[2].name])
            if self.endpoint:
                command.extend(['--server', self.endpoint])
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        if not pack:
            return 'Prism에서 받은 M&M 팩 ZIP을 가져와 실행해 주세요.'
        return 'Prism에 게임 시작을 요청했어요.'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--serve-only', action='store_true')
    parser.add_argument('--qa-server', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.qa_server and (not args.serve_only or server_update.address(args.qa_server)[0] != '127.0.0.1'):
        parser.error('--qa-server requires --serve-only and a loopback address')
    browser = launcher_browser() if not args.serve_only else None
    data = Path(os.environ['LOCALAPPDATA']) / 'MAM Launcher'
    prism = Path(os.environ['APPDATA']) / 'PrismLauncher'
    with LauncherServer(data, prism, args.qa_server or DEFAULT_SERVER) as server:
        url = f'http://{server.host}{server.prefix}'
        if args.serve_only:
            print(url, flush=True)
            server.serve_forever()
            return
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with TemporaryDirectory(prefix='window-', dir=data, ignore_cleanup_errors=True) as profile:
                process = subprocess.Popen([str(browser), f'--app={url}', f'--user-data-dir={profile}',
                                            '--window-size=1190,730', '--no-first-run', '--disable-background-mode'])
                process.wait()
        finally:
            server.shutdown()
            thread.join()


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        if Path(sys.executable).name.lower() == 'pythonw.exe':
            from ctypes import windll
            windll.user32.MessageBoxW(None, str(error), 'M&M 런처 실행 오류', 0x10)
        raise
