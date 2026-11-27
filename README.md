# M&M 유저 위키와 런처

[유저 위키](https://gyeonliz.github.io/mam-distribution/) · [런처 다운로드](https://github.com/gyeonliz/mam-distribution/releases/latest)

## Windows에서 실행

1. Releases의 `MAM-Launcher-Windows-x64.zip`을 내려받아 압축을 풉니다.
2. `Start-MAM.cmd`를 실행하고 **새로고침**을 누릅니다. 받을 파일이 있으면 **업데이트**가 켜집니다.
3. 처음 플레이할 때는 운영팀에서 받은 클라이언트 팩 ZIP을 Prism에 가져옵니다. Prism에서 Microsoft 계정과 Java 17을 선택한 뒤 런처에서 **게임 시작**을 누릅니다.

런처 ZIP에는 Windows x64용 Python 실행 환경이 포함되어 있습니다. 화면은 Microsoft Edge로 열립니다. Minecraft 1.20.1, Forge 47.4.29와 Fair Play 미니맵을 쓰는 M&M 인스턴스를 인식합니다. 해당 인스턴스가 여럿이면 전용 시험 인스턴스를 우선하며, 그 밖의 경우에는 Prism에서 원하는 인스턴스를 직접 실행할 수 있습니다.

## 배포

위키 파일은 `docs/index.html`입니다. `main`에 푸시하면 GitHub Pages에서 다시 게시합니다.

런처가 읽는 배포 목록은 최신 GitHub Release의 `mam-release.json`입니다. 새 런처 자료를 게시할 때는 `release/mam-player-update.json`의 버전과 내역을 갱신한 후 다음을 실행합니다.

```powershell
python -X utf8 release/build_release.py
gh release create launcher-v1.0.0 dist/MAM-Launcher-Windows-x64.zip dist/mam-release.json dist/mam-player-update.json --target main --latest --title "M&M 런처 v1.0.0" --notes-file release/RELEASE.md
```

새 배포에는 위 명령의 태그와 제목에 새 버전을 사용합니다. 새 통합 모드 JAR의 재배포 권한이 확보되면 빌드에 `--pack <mam-modpack-버전.jar>`를 추가하고, 해당 JAR도 같은 릴리스 자산에 넣습니다. 런처는 최신 버전과 SHA-256을 검증하고, 적용 전 모드 JAR을 인스턴스의 `.minecraft/.mam-backup-*`에 저장합니다. JAR은 Minecraft를 종료한 뒤 갱신하세요.

첫 공개 릴리스의 업데이트는 런처 내 패치 안내입니다. Prism 게임 팩은 운영팀이 제공한 ZIP으로 설치합니다.
