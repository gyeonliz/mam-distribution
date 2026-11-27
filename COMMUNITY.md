# M&M 유저 정보공유 게시판

가이드북 왼쪽 메뉴나 상단의 **유저 정보공유**를 누르면 같은 위키 본문에 게시판이 열립니다. 누구나 글과 댓글을 읽을 수 있습니다. 글을 쓰려면 Google 로그인과 게시판 닉네임 등록이 필요합니다. 게시글 주소는 `#community/<게시글 ID>`입니다.

운영 프로젝트는 `mam-community-gyeonliz`이며 Firestore는 서울(`asia-northeast3`)에 있습니다. 공개 위키 주소로 `gyeonliz.github.io`를 허용했습니다.

## 초기 설정

1. Firebase 프로젝트에 웹 앱을 추가합니다. Firebase Console에서 **Authentication → Sign-in method**의 Google 로그인과 **Cloud Firestore**를 활성화합니다.
2. **Authentication → Settings → Authorized domains**에 `gyeonliz.github.io`를 등록합니다. 로컬에서 실계정 로그인을 확인할 때는 해당 로컬 호스트도 허용합니다.
3. 이 저장소 루트에서 `firebase deploy --project <프로젝트 ID> --only firestore:rules,firestore:indexes`를 실행합니다. 기존에 다른 용도로 쓰던 Firebase 프로젝트는 먼저 현재 데이터와 규칙을 확인합니다. 이 파일은 M&M 게시판 전용 프로젝트를 기준으로 작성했습니다.
4. Firebase 웹 앱 설정을 `docs/community/config.js`의 `firebaseConfig`에 입력합니다. 브라우저용 설정만 사용합니다. 서비스 계정 키나 Firebase Admin 자격 증명은 서버에서 관리합니다.
5. Firestore에서 인덱스 생성이 끝난 뒤 GitHub Pages에 `docs` 변경분을 반영합니다. 공개 주소에서 읽기와 Google 로그인, 닉네임 등록, 게시글과 댓글 등록을 확인합니다.

## 글과 계정

- 가입 단계에서 닉네임을 한 번 등록합니다. 한글·영문·숫자·밑줄 2~16자이며 영문 대소문자는 같은 이름으로 취급합니다. Google 이름과 이메일은 게시판에 저장하거나 노출하지 않습니다.
- 분류는 팁·공략, 질문·답변, 자유 공유입니다. 제목·본문·닉네임 검색은 선택한 분류의 최근 글 최대 120개를 조회합니다. 목록과 댓글은 여러 페이지로 나눠 불러옵니다.
- 작성자는 자기 글을 수정·삭제하고 자기 댓글을 삭제할 수 있습니다. Google 계정의 Firebase 사용자에게 `boardAdmin: true` 커스텀 클레임을 부여하면 다른 사람의 글·댓글을 삭제할 수 있습니다. 신뢰할 수 있는 Firebase Admin 환경에서만 권한을 부여하고, 해당 운영자는 로그아웃 후 다시 로그인합니다.
- 게시글을 삭제하면 댓글도 공개 화면과 API에서 사라집니다. Firestore의 하위 댓글 원본까지 지울 때는 Firebase Console 또는 승인된 관리자 환경에서 해당 게시글의 하위 컬렉션을 재귀 삭제합니다.

## 로컬 확인

Firebase CLI에서 `firebase emulators:start --project demo-mam-community --only auth,firestore`를 실행합니다. 로컬 테스트 복사본의 `config.js`에서 `firebaseEmulators = true`로 설정하고 `firebaseConfig`에 테스트 앱 설정을 넣은 뒤 `docs`를 로컬 HTTP로 엽니다. 에뮬레이터는 테스트 계정으로 Google 로그인 화면을 재현합니다.
