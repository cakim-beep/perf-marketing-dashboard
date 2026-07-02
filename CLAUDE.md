# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 이 폴더의 정체

코드 저장소가 아니라 **마케터·디자이너용 Claude Code 설정 팩**을 받아둔 작업 공간이다.

- `claude-config-pack-marketer-windows.zip` — 배포용 설정 팩 (글로벌 `~/.claude/`에 적용하는 용도)
- `_extracted_pack/claude-config-pack-marketer-windows/` — 압축 해제본
  - `dot-claude/CLAUDE.md` — 글로벌 성격 설정 (한국어 응답, 계획 우선, 결과물 중심)
  - `dot-claude/settings.json` — 플러그인(Notion/playwright), 권한 allow/deny, SessionStart·UserPromptSubmit 훅
  - `install.ps1` / `install_bom.ps1` — Windows 설치 스크립트
  - `README.md` — 팩 설명 (슬래시 커맨드 13개, 스킬 목록)

여기서의 실제 작업은 코드 빌드가 아니라 **브라우저 자동화 + 데이터 수집 → 구글 시트/드라이브 적재**가 중심이다.

## browser-harness (이 환경의 핵심 도구)

웹 상호작용(스크래핑·자동화·사이트 작업)은 전부 `browser-harness`로 한다. CDP로 로컬 Chrome을 직접 제어한다.

### 최초 설치 (이 Windows에는 실제 Python이 없음)

시스템 `python`은 Microsoft Store 스텁이라 동작하지 않는다. `uv`로 설치한다.

```bash
# 1) uv 설치 (없을 때만)
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"

# 2) browser-harness 설치 (uv는 ~/.local/bin 에 들어감)
export PATH="$HOME/.local/bin:$PATH"
uv tool install --python 3.12 --upgrade --force browser-harness
```

설치 경로: 실행 파일 `~/.local/bin/browser-harness.exe`, 패키지·번들 python은
`~/AppData/Local/Packages/Claude_*/LocalCache/Roaming/uv/tools/browser-harness/`.
번들 python(파이썬 헬퍼 직접 실행용): `.../browser-harness/Scripts/python.exe`.

### 사용법

```bash
export PATH="$HOME/.local/bin:$PATH"
browser-harness <<'PY'
new_tab("https://example.com")   # 첫 이동은 goto_url이 아니라 new_tab
wait_for_load()
print(page_info())
PY
```

주요 헬퍼: `new_tab`, `wait_for_load`, `page_info`, `js(expr)`, `click_at_xy(x,y,clicks=)`,
`type_text`, `press_key(key, modifiers=)`, `capture_screenshot(path)`, `cdp(method, **params)`.
진단은 `browser-harness --doctor`.

## Chrome 원격 디버깅 연결 — 반드시 알아야 할 함정

Chrome 147+(M144+)의 "설정 토글식" 원격 디버깅은 클래식 CDP 동작과 다르다. 순서대로 확인:

1. **`/json/version`·`/json/list`가 404를 반환한다.** 기본 프로필에서 HTTP discovery가 막혀 있어서다.
   버그가 아님. harness는 프로필 폴더의 `DevToolsActivePort` 파일(1줄=포트, 2줄=ws 경로)을 읽어 우회한다.
   경로: `~/AppData/Local/Google/Chrome/User Data/DevToolsActivePort`.

2. **체크박스만 켜는 걸로는 부족하다.** 외부 앱이 WebSocket 연결을 "시도하는 순간" Chrome이
   **"원격 디버깅을 허용하시겠습니까?" 팝업**을 띄운다. 사용자가 **허용**을 누르기 전까지 핸드셰이크가
   무한 대기 → `CDP WS handshake failed: timed out` 으로 실패한다.
   → 연결을 재시도하면서 사용자에게 팝업의 **허용** 클릭을 요청할 것. 승인은 세션 동안 유지된다.

3. 응답이 **403**이면 위 팝업이 아직 수락 안 된 상태(`permission-blocked`).

WS 핸드셰이크만 따로 테스트하려면 번들 python + `websockets`로
`ws://127.0.0.1:9222<DevToolsActivePort의 2번째 줄>` 에 `open_timeout=90`으로 붙여본다
(팝업 승인 대기 시간 확보).

## Windows 인코딩 함정 (한국어·이모지)

- **heredoc으로 넘기는 stdin에 한글·이모지 리터럴을 직접 넣지 말 것.** stdin이 UTF-8로 안 읽혀
  `UnicodeEncodeError: surrogates not allowed`(이모지) 또는 모지바케(한글)가 난다.
  → 실행 전 `export PYTHONUTF8=1 PYTHONIOENCODING=utf-8`.
  → 그래도 확실히 하려면 **비ASCII 문자열은 파일에 UTF-8로 써두고 `open(path, encoding="utf-8").read()`로 읽어** 쓴다.
    JS/데이터 페이로드는 **base64로 인코딩해 ASCII로만 전달**하고 브라우저 쪽 `atob`+`TextDecoder`로 복원한다.
- 큰/복잡한 JS는 stdin에 인라인하지 말고 `.js` 파일로 저장 후 `js(open(...).read())`로 주입.
- 검증은 코드포인트로: `[hex(ord(c)) for c in s]` (예: 품=0xd488, 명=0xba85).
- 터미널(Git Bash)에 한글이 깨져 보여도 파일 자체는 UTF-8로 정상인 경우가 많음 — 파일을 Read 도구로 확인.

## 데이터 수집 → 구글 시트 워크플로 (검증된 패턴)

이 환경엔 Google 커넥터(MCP)가 없다. **로그인된 Chrome을 browser-harness로 몰아** 시트를 만든다.

1. **수집**: 대상 페이지에서 `js()`로 카드 요소를 추출. 네이버 쇼핑은 상품 컨테이너 클래스가 해시로 붙는다
   (`div[class*="product_item__"]`, `div[class*="adProduct_item__"]`, `div[class*="superSavingProduct_item__"]`).
   무한 스크롤이므로 `window.scrollBy`로 여러 번 내린 뒤 추출. 링크는 카드별 제목 앵커의 href를 잡되,
   제목 앞 8글자로 매칭해 광고 카드의 링크 중복을 방지. 네이버 링크는 `cr.shopping.naver.com/adcr` /
   `ader.naver.com` 클릭 리다이렉트라 매우 길지만 클릭 시 정상 이동함.
2. **시트 생성**: `new_tab("https://sheets.new")` → 로그인돼 있으면 빈 시트가 즉시 생성됨.
3. **데이터 입력(클립보드 붙여넣기)**: 데이터를 TSV로 만들어 base64 인코딩 →
   페이지에서 임시 `<textarea>`에 넣고 `document.execCommand("copy")`로 OS 클립보드에 복사
   (권한 불필요, 대량 OK) → 그리드 A1 포커스 → **raw CDP로 Ctrl+V**:
   ```python
   cdp("Input.dispatchKeyEvent", type="keyDown", key="v", code="KeyV",
       windowsVirtualKeyCode=86, nativeVirtualKeyCode=86, modifiers=2)  # 2=Ctrl
   cdp("Input.dispatchKeyEvent", type="keyUp",   key="v", code="KeyV",
       windowsVirtualKeyCode=86, nativeVirtualKeyCode=86, modifiers=2)
   ```
   Sheets가 TSV를 셀 그리드로 파싱한다. (붙여넣기 전 `cdp("Page.bringToFront")`로 탭 포커스 확보)
4. **제목 변경**: `.docs-title-input` 입력창. `press_key("a", modifiers=2)`(Ctrl+A)는 이 입력창에서
   글자 'a'가 그냥 입력되는 버그가 있으니 쓰지 말 것. 대신
   `js("var el=document.querySelector('.docs-title-input'); el.focus(); el.select();")`로 전체선택 후
   `type_text(제목)` → `press_key("Enter")`. (제목은 파일에서 UTF-8로 읽어 전달)

`press_key`의 modifiers 비트: 1=Alt, 2=Ctrl, 4=Meta, 8=Shift.

## 임시 파일

프로젝트를 오염시키지 말 것. 임시 스크립트·스크린샷·중간 산출물은 세션 스크래치패드
(`~/AppData/Local/Temp/claude/.../scratchpad`)에 둔다.

## 퍼포먼스 마케팅 데이터 조인 워크플로

매일 채널 데이터 + 앱스플라이어(AF) 데이터를 업로드 → 조인 → 전처리 → 인사이트 추출을 반복한다.
관련 코드: [etl.py](etl.py), [dashboard.py](dashboard.py). 데이터: `data/channel/`, `data/appsflyer/`.

### 파일 운영 규칙

- 파일명: `YYYY-MM-DD_channel.csv`, `YYYY-MM-DD_appsflyer.csv`. 하루 1파일, 해당 날짜 폴더 루트에 바로 배치
  (서브폴더 넣지 말 것 — `etl.py`가 루트의 `*.csv`만 읽음).
- `data/*/demo/` 폴더는 그래프 미리보기용 합성 데이터 전용. 실데이터와 절대 섞지 않는다.
- 전날 데이터가 당일 업로드되는 게 기본 흐름. 이미 있는 날짜 파일이 재업로드되면 덮어쓰기(최신 파일이 우선).
- 업로드 후 `python etl.py`로 조인 검증 → `match_status`가 전부 "매칭"인지 우선 확인.

### 소재 네이밍 컨벤션 (조인 키의 일부이므로 가장 중요)

패턴: `{소재타입}_{카테고리}_{시즌}_{AB그룹}_{버전}` (AB그룹은 생략 가능)

| 구분 | 값 | 의미 |
|------|-----|------|
| 소재타입 | `VID` | 영상 |
| | `IMG` | 이미지(단일 이미지) |
| | `CRS` | 카루셀(복수 이미지 슬라이드) |
| | `TXT` | 텍스트(검색광고 문구) |
| 카테고리 | 자유 텍스트(예: 플러스멤버십, 적립혜택, 할인쿠폰, 특가, 배송혜택, 신상품) | 캠페인 소재 테마. **새 값 추가는 자유롭지만 오탈자 방지를 위해 기존 값 재사용 우선** |
| 시즌 | 예: 겨울, 봄, 여름, 가을 + 필요시 연도 | 시즌 태그 |
| AB그룹 | `A`, `B`, (없음) | AB테스트 소재만 표기. 없으면 생략 |
| 버전 | `v1`, `v2`, ... | 소재 리비전. 크리에이티브 교체 시 버전만 올리고 나머지는 유지 |

**규칙**: 채널 데이터와 AF 데이터의 소재명은 반드시 글자 단위로 동일해야 조인된다. 소재명에 오탈자·공백·전각문자
차이가 있으면 `match_status`가 "채널데이터만" 또는 "앱스플라이어만"으로 빠진다 — 이 경우 추정으로 강제 매칭하지 말고
원본 업로드자에게 확인.

### 매체(채널) 매핑 테이블 — Single Source of Truth

`etl.py`의 `MEDIA_SOURCE_MAP` 딕셔너리가 유일한 매핑 기준이다.

| 채널(채널데이터 표기) | media_source(AF 표기) |
|---|---|
| 구글 | googleadwords_int |
| 메타 | Facebook Ads |
| 네이버 | naver_search |

신규 매체 추가 시: **`etl.py`의 `MEDIA_SOURCE_MAP`에 먼저 추가하고, 이 표도 같이 갱신**. 코드와 문서 중 하나만
갱신되는 걸 방지하기 위해 항상 세트로 수정.

### 조인 키 & 정합성 기준

- 조인 키: `날짜 + 캠페인 + 그룹 + 소재` (채널명은 매핑 후 검증용으로만 사용, 조인 키 아님).
- 매칭 실패율이 **5% 초과**하면 대시보드/리포트 상단에 반드시 경고 표기(이미 `dashboard.py`에 구현됨). 조용히
  누락시키고 넘어가지 않는다.

### 대표값(지표 산출 기준) 정의

같은 지표라도 채널 데이터와 AF 데이터 값이 다를 수 있다 (자체 집계 vs 어트리뷰션 표준의 차이). 기준:

- **노출·클릭·비용**: 채널 데이터 기준 (매체 자체 과금·집행 데이터라 정확).
- **회원가입·구매·매출(전환 성과)**: 앱스플라이어(AF) 데이터 기준 (어트리뷰션 표준, 매체 간 중복 계산 방지).
- 두 값 차이(`click_discrepancy`, `purchase_discrepancy`)는 참고용으로 정합성 탭에만 노출하고 KPI 카드/메인
  지표 계산에는 쓰지 않는다.

### 지표 계산식

- CTR = 클릭 / 노출
- CPC = 비용 / 클릭
- CPA = 비용 / (AF 회원가입 or AF 구매) — 목적에 따라 분모 선택
- ROAS = AF 구매매출 / 비용
- 분모가 0이면 지표는 결측 처리(0으로 나누지 않음, 현재 코드에 반영됨)

### 인사이트 리포트 시 원칙

- 추세는 최소 7일 이상 데이터가 쌓였을 때만 "상승/하락 추세"로 단정. 그 이하는 "일별 변동"으로만 표현.
- 정확도 표기: 채널/AF 값이 다른 지표는 어느 소스 기준인지 리포트에 명시 (글로벌 CLAUDE.md의 "데이터 정확도 명시" 원칙 적용).
- 캠페인/소재 중단·예산 조정 같은 의사결정은 인사이트 제시까지만 하고 실행은 사람이 한다 (Routine 자동화 금지 대상).

## 금지·주의 (글로벌 CLAUDE.md와 함께 적용)

- API/MCP 우선, 브라우저 자동화는 차선.
- 사람 검수가 필요한 작업(카피·디자인·광고 발송)은 무인 자동화 금지.
- 구글 시트/드라이브 공유 권한 변경, 파일 영구 삭제 등은 사용자에게 맡길 것.
