# M&M 유저 위키와 런처

[유저 위키](https://gyeonliz.github.io/mam-distribution/) · [런처 다운로드](https://github.com/gyeonliz/mam-distribution/releases/latest)

## Windows에서 실행

1. Prism Launcher에서 Microsoft 계정으로 로그인하고, 처음 플레이할 때는 접속 공지의 유저용 Prism 모드팩 ZIP을 가져옵니다.
2. Releases의 `MAM-Launcher-Windows-x64.zip`을 내려받아 압축을 풀고 `Start-MAM.exe`를 실행합니다.
3. **새로고침 → 업데이트**로 `play.mamcraft.com`의 요구 버전을 적용한 뒤 **게임 시작**을 누릅니다. 설치본이 여러 개면 **설치본 변경**에서 직접 고를 수 있습니다.

0.9.13부터는 런처 **1.0.2 이상**을 사용하세요. 새 런처가 서버 버전에 맞춰 TiledCauldron을 설치합니다.

게임은 Minecraft 1.20.1, Forge 47.4.29, 64비트 Java 17을 사용합니다. 업데이트는 게임이 종료된 상태에서 진행하세요. [자세한 접속 방법](https://gyeonliz.github.io/mam-distribution/#connect)

## 배포

위키 파일은 `docs/index.html`입니다. `main`에 푸시하면 GitHub Pages에서 다시 게시합니다.

런처 다운로드는 `launcher-v*` 릴리스 중 최신 릴리스에 둡니다. 게임 패치는 서버가 요구하는 버전의 `client-v*` 릴리스에서 `mam-client.json`, `mam-client-notes.json`과 해당 모드 JAR을 읽습니다. 클라이언트 릴리스를 만들 때는 런처 다운로드가 최신 릴리스에 남도록 설정합니다.

런처는 파일 크기와 SHA-256을 확인하고 교체 전 모드 폴더를 `.minecraft/.mam-mods-previous`에 보관합니다. 0.9.7부터 재빌드한 통합 팩도 같은 파일명에서 SHA-256으로 구분합니다. 기존 서버의 `clientVersion`은 해당 공개 릴리스가 확인된 뒤 전환합니다. [패치 노트](https://gyeonliz.github.io/mam-distribution/#release-notes)
