# NexonPlug for Decky

SteamOS 게이밍 모드에서 한국판 NexonPlug를 설치하고 비 Steam 게임 바로가기를 관리하는 Decky Loader 플러그인입니다.

## Steam Deck에서 사용하기

1. Steam 라이브러리의 도구에서 **Proton 10.0**, **Proton 11.0**, **Proton Experimental** 중 하나와 해당 **Steam Linux Runtime**을 설치합니다. 플러그인이 내부 저장소와 추가 Steam 라이브러리에서 설치된 도구를 찾습니다. Experimental은 설치된 버전의 Runtime 요구사항을 따릅니다.
2. Decky Loader 개발자 설정의 ZIP 설치 기능에서 `NexonPlug.zip`을 선택합니다.
3. Decky 메뉴의 **NexonPlug 설치**를 누르고 넥슨 설치 약관에 동의합니다. 진행 창에서 다운로드, 넥슨 게임 매니저 및 런처 설치, Steam 바로가기 등록 상태를 확인할 수 있습니다.
4. 이후 Steam 라이브러리의 **NexonPlug** 바로가기로 실행합니다. 세로 커버, 가로 커버, 히어로 배경, 투명 로고, 아이콘은 플러그인이 기본 PNG로 생성합니다.

**NexonPlug 삭제**는 현재 Steam 계정의 바로가기를 지웁니다. 플러그인이 관리하는 마지막 바로가기를 삭제하면 전용 Proton 환경과 그 안에 설치한 게임도 삭제됩니다. 런처를 종료한 다음 삭제하세요.

Steam 라이브러리의 **NexonPlug → 속성 → 호환성**에서 실행에 사용할 Proton을 바꿀 수 있습니다. Steam 실행 옵션을 편집할 때는 기존 `.../nexonplug-decky/launch.sh" %command%`를 남기고 환경 변수는 그 앞에 추가하세요. 실행 스크립트가 기존 전용 Proton 환경과 화면 표시 보정을 연결합니다.

## 빌드와 배포

```powershell
npm ci --ignore-scripts
npm run build
pwsh -File scripts/package.ps1
```

ZIP은 `release/NexonPlug.zip`에 생성됩니다. 로컬 빌드에 업데이트 저장소를 지정하려면 패키징할 때 `-Repository owner/repo`를 추가합니다.

공개 GitHub 저장소에 이 소스를 올리고 `package.json` 버전과 일치하는 태그(예: `v0.1.0`)를 푸시하면, 포함된 GitHub Actions 워크플로가 저장소 이름을 패키지에 넣고 GitHub Releases에 `NexonPlug.zip`을 게시합니다. 후속 배포 시 `npm version`으로 버전과 잠금 파일을 함께 갱신하세요.

플러그인 맨 아래 **업데이트 확인**을 누르면 GitHub의 최신 정식 릴리스를 조회합니다. 현재 버전보다 새 ZIP이 있으면 GitHub의 SHA-256과 대조한 뒤 SteamOS 사용자의 `Downloads`에 저장합니다. 적용하려면 다운로드한 ZIP을 Decky 개발자 설정에서 설치합니다.
