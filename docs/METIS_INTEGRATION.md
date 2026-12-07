# 외부 프로그램 연동 — METIS 인계 문서

HCT 보고서 템플릿을 METIS 같은 데스크톱 프로그램이 **프로그램 재빌드 없이** 쓰고 새 판으로 바꿀 수 있게 하는 규격이다.
GitHub 저장소가 공통 원본이고, 외부 프로그램은 **독립 배포 패키지**를 받아 로컬에서 실행한다.

- 기준: 템플릿 v1.60.0 · 연동 규격 `apiVersion` 1.0
- 이 문서의 범위: GitHub 쪽이 제공하는 것(패키지 · 실행 규격 · 스키마 · 무결성 · 업데이트 규격 · 시험)
- METIS 쪽 몫: 패키지 내려받기 · 설치 · 업데이트 정책 · 권한 · 화면 연동(아래 「역할 나눔」)

---

## 1. 구조

```text
GitHub hctinno/hct-report-template  (공통 원본 — 디자인 · 엔진 · 자동 배치 · 검사 · 지침)
        │  scripts/build_package.py
        ▼
hct-report-template-vX.Y.Z.zip  +  .zip.sha256        (독립 배포 패키지 — 릴리스에 싣는다)
        │
        ├── Claude Code · Codex · Goose  (skills/hct-report 설치본 — 같은 엔진)
        └── METIS  ──  로컬 패키지 폴더  ──  python scripts/hct.py <명령>  ──  JSON
```

같은 판 · 같은 입력(본문 파일) · 같은 실행 환경이면 산출물과 검사 결과가 같다. 자동 배치도 무작위가 없다.
단, 본문을 쓰는 AI 가 다르면 본문 자체가 달라진다 — 보장 범위는 「같은 본문 → 같은 결과」다.

## 2. 패키지

| 항목 | 내용 |
|---|---|
| 이름 | `hct-report-template-v<판>/` (zip 안 최상위 폴더 하나) |
| 진입점 | `scripts/hct.py` (Python 3.9+) |
| 판 · 규격 | `manifest.json` — `version` · `apiVersion` · 지원 문서 · 스타일 · 형식 · 기능 · 실행 환경 · 깨지는 변경 |
| 스키마 | `schemas/request.schema.json` · `schemas/result.schema.json` (JSON Schema 2020-12) |
| 호출 견본 | `examples/integration/` — 발표 · A4 · 거절 요청 |
| 무결성 | `SHA256SUMS`(파일마다) · 릴리스의 `<zip>.sha256` |
| 사람용 | `PACKAGE.md` · `SKILL.md` · `DESIGN.md` · `LAYOUTS.md` · `COMPONENTS.md` |

빼는 것 — Git 이력, 개발 전용(`dist` · `shots` · `__pycache__` · `.claude-plugin`), 비밀값(묶기 전 검사가 막는다).

### 묶는 법 (GitHub 쪽)

```bash
python3 scripts/build_package.py                                   # 엔진만(라이브러리는 호스트가 댄다)
python3 scripts/build_package.py --vendor-node \
        --vendor-python win_amd64 --python-version 3.12            # Windows 용 라이브러리 동봉판
```

| 판 | zip 크기(실측 · v1.59 기준) | 들어 있는 것 |
|---|---|---|
| 엔진만 | 약 2.7MB | 엔진 · 틀 · 부품 · 글꼴 · 검사기 · 브랜드 |
| Windows 동봉판 | 약 58MB | + `vendor/python`(PyYAML · Pillow · Playwright, win_amd64 · Python 3.12) + `pptx/` · `docx/` 의 `node_modules` |

Chromium · Node.js · Python 실행 파일 자체는 넣지 않는다(아래 「실행 환경」).

## 3. 실행 규격 (apiVersion 1)

```text
python scripts/hct.py version                                         판 · 규격 판
python scripts/hct.py capabilities                                    manifest + 지금 실행 환경 상태(runtimeStatus)
python scripts/hct.py generate --input 요청.json --output <폴더>      산출물 + 결과
python scripts/hct.py validate --input <html 또는 docx>                검사만
python scripts/hct.py export --input <html> --format pdf|pptx|docx    형식 변환
python scripts/hct.py verify-package <패키지 폴더>                    파일 무결성
```

- **표준 출력에는 JSON 하나만** 나온다. 진행 기록은 표준 오류로 간다 — 진행 표시에 써도 되고 버려도 된다.
- **종료 코드:**

  | 코드 | 뜻 |
  |---|---|
  | 0 | 성공 |
  | 1 | 검사 실패 — 산출물은 있다. `errors[]` 의 쪽 · 대상을 고쳐 다시 부른다 |
  | 2 | 지원하지 않는 요청 — 형식 · 스타일 · 판 |
  | 3 | 요청 형식 오류 |
  | 4 | 실행 환경 부족 — 브라우저 · Node 등 |
  | 5 | 엔진 내부 오류 |

### 요청 (`schemas/request.schema.json`)

```json
{
  "apiVersion": "1.0",
  "documentType": "presentation",
  "style": "h",
  "title": "2027년 사업계획",
  "name": "2027 사업계획",
  "brand": "hct",
  "autoLayout": true,
  "formats": ["html", "pdf", "pptx"],
  "content": {
    "deck":   {"title": "2027년 사업계획", "cover": {"date": "2027-01", "org": "사업기획팀"},
               "chapters": [{"name": "계획", "slides": ["goal", "plan"]}]},
    "slides": "<section id=\"goal\" data-name=\"목표\" data-notes=\"…\">…</section>…",
    "evidence": {"ev": {}}
  }
}
```

- `documentType` 은 넷이다.

  | 값 | 문서 | 담는 것 |
  |---|---|---|
  | `presentation` | 발표 덱 | `content.deck`(= `deck.yaml` 과 같은 키) + `content.slides`(장마다 `<section id>` 본문만) |
  | `document` | A4 문서 | `content.html`(`hct.py new document` 로 받은 견본을 채운 전체 HTML) |
  | `dashboard` | 관리보드 | `content.html` |
  | `external` | FCC/KC 대외 제출 | `content.html` |

  이미 원본 파일이 있으면 `content` 대신 `"source": "경로"` 를 준다.
- **본문 형식을 좁히지 않았다.** 발표 덱 본문은 사람 · AI 가 지금 쓰는 그대로의 HTML 이다 — 부품(`COMPONENTS.md`) ·
  짜임(`LAYOUTS.md`) · 맞춤 도식(`<style data-own>`)을 그대로 쓴다. 틀(머리띠 · 꼬리띠 · 로고 · 표지 · 목차)은 엔진이 단다.
- `style` 은 `h`(기본) · `a`. `c` 는 1.60.0 에서 뺐다 — 종료 코드 2 · `E_UNSUPPORTED`.

### 결과 (`schemas/result.schema.json`)

```json
{
  "success": true, "apiVersion": "1.0", "version": "1.60.0",
  "documentType": "presentation", "style": "h",
  "files": ["2027 사업계획.html", "2027 사업계획.pdf", "2027 사업계획.pptx"],
  "validation": {"checker": "check_live.py", "passed": 29, "warnings": 2, "failed": 0, "items": [ … ]},
  "layout": {"optimized": true, "adjustedPages": 3, "overflowCount": 0,
             "pages": [{"page": 2, "id": "goal", "occupancy": 0.71, "gapTop": 40, "gapBottom": 52, "overflow": 0, "fit": "airy fill2"}]},
  "errors": [], "warnings": ["본문 균형 — …"]
}
```

실패하면 `errors[]` 에 `code`(E_REQUEST · E_UNSUPPORTED · E_RUNTIME · E_BUILD · E_VALIDATION · E_EXPORT · E_INTERNAL) ·
`stage` · `message` · `page`(장 번호) · `target`(장 id) · `retryable` 이 온다.
METIS 의 AI 는 **그 장만** 고쳐 같은 요청을 다시 보내면 된다.

## 4. 실행 환경 — 직원 PC 에 아무것도 설치하지 않는다

엔진은 Python(조립 · 검사) · Node.js(PowerPoint · Word 생성기) · Chromium(렌더 검사 · PDF · 자동 배치 · PowerPoint 그림) 세 가지를 쓴다.

| 필요한 것 | 권장 공급 | 환경 변수 |
|---|---|---|
| Python 3.9+ 실행 파일 | METIS 가 격리 Python(예: Windows embeddable 3.12)을 들고 있다 | — (그 python 으로 `hct.py` 를 부른다) |
| Python 라이브러리 | 패키지 `vendor/python`(동봉판) — 엔진이 스스로 경로에 넣는다 | — |
| Node.js | **METIS(Electron)의 실행 파일** — `ELECTRON_RUN_AS_NODE=1` 과 함께 | `HCT_NODE` |
| Node 라이브러리 | 패키지 `pptx/node_modules` · `docx/node_modules`(동봉판) | — |
| Chromium | **METIS(Electron)의 Chromium 또는 별도 Chromium** | `HCT_BROWSER` |
| 설치 금지 | 엔진이 인터넷으로 무엇도 받지 않게 | `HCT_OFFLINE=1` |

- `PYTHONIOENCODING` · 콘솔 UTF-8 은 엔진이 스스로 켠다 — 한글 기록 · JSON 이 cp949 콘솔에서 깨지지 않는다.
- 한글 · 공백이 든 Windows 경로를 지원한다. 파일 URL 은 표준 인코딩(`Path.as_uri`)으로 만든다.
- 일반 사용자 권한으로 돈다. 패키지 폴더에 쓰지 않는다(`__pycache__` 도 만들지 않는다 — 무결성 대조와 읽기 전용 설치를 위해).
- **확인하지 못한 것:** Electron 에 들어 있는 Chromium 을 `HCT_BROWSER` 로 넘겨 Playwright 가 띄울 수 있는지는 GitHub 쪽에서
  시험하지 않았다(Electron 판에 따라 다를 수 있다). 안 되면 Playwright 판에 맞는 Chromium 을 METIS 가 함께 배포한다.
  CI 는 Playwright 가 받은 Chromium 으로 시험한다.

### 왜 이 방식인가 — 이중 개발 해소

| 방식 | 판단 |
|---|---|
| 공통 Node.js 엔진(Python 전체 재작성) | 하지 않는다 — 지금 METIS 의 Node 이식과 같은 이중 개발을 반대 방향으로 되풀이한다 |
| 독립 실행 파일(PyInstaller 등) | 보류 — 판마다 실행 파일 재빌드 · 백신 오탐 · 크기. 필요해지면 같은 엔진으로 만든다 |
| **공통 엔진(Python) + 실행 어댑터** | **채택** — 엔진은 하나(GitHub), 실행 환경만 호스트가 경로로 대 준다. 디자인 · 검사 · 자동 배치가 바뀌어도 METIS 코드는 그대로 |

METIS 쪽은 **한 번** 구조를 바꿔야 한다 — 지금 Rust 에 내장된 생성 경로를 떼고, 패키지의 `hct.py` 를 부르게.
그 뒤로는 호환되는 판(`apiVersion` 주 번호가 같은 판)을 재빌드 없이 갈아 끼운다.

## 5. 무결성 · 서명

| 단계 | 방법 |
|---|---|
| 받기 전 | 릴리스의 `<zip>.sha256` 과 내려받은 zip 의 sha256 을 대조 |
| 풀 때 | zip 항목이 절대 경로이거나 `..` 를 품으면 거절(경로 이탈). 심볼릭 링크는 패키지에 없다(묶을 때 막는다) |
| 푼 뒤 | `python scripts/hct.py verify-package <폴더>` — `SHA256SUMS` 와 파일마다 대조(빠진 · 바뀐 · 목록에 없는 파일) |
| 서명 | **회사 결정 사항.** zip 해시에 전자서명을 건다 — 코드서명 인증서(Authenticode)든 GitHub 빌드 출처 증명(Sigstore 계열)이든 서명 키는 저장소에 두지 않는다. 정해지면 릴리스 절차에 넣는다 |

실행 코드가 든 패키지다 — 대조에 실패한 판은 활성화하지 않는다.

## 6. 업데이트 · 되돌리기 (METIS 가 구현할 순서)

```text
설치된 판 확인(manifest.json)  →  공식 릴리스 판 확인  →  apiVersion 주 번호 대조(다르면 건너뜀)
→ 내려받기  →  zip sha256 · (서명) 대조  →  별도 폴더에 풀기  →  verify-package
→ 기본 동작 검사: version · capabilities · examples/integration/request-presentation.json 생성(산출물 3개 · success)
→ 활성 판 전환(폴더 이름 바꾸기 · 링크 교체 등 원자적으로)  →  이전 판 보관
```

- 정식 릴리스(태그)만 받는다. 개발 브랜치 · 최신 소스를 실행할 때마다 받지 않는다.
- 진행 중인 작업은 시작한 판으로 끝낸다 — 판 폴더를 경로로 고정해 부른다.
- 업데이트가 실패하면 기존 판을 그대로 쓴다. 이미 만든 산출물 · 사용자 파일은 건드리지 않는다(엔진은 출력 폴더에만 쓴다).
- 인터넷이 없으면 설치된 판으로 계속 쓴다. 사내 배포 서버 · 오프라인 zip 도 같은 절차(해시 · 대조)로 받는다.

## 7. 보안 원칙

- 생성 · 검사는 로컬에서만 돈다. 엔진은 네트워크로 아무것도 보내지 않는다(`HCT_OFFLINE=1` 이면 설치 · 다운로드도 없다).
- API 키 · 토큰 · 비밀번호는 패키지에 없다 — 묶기 전에 비밀값 패턴을 검사해 막는다.
- 엔진은 요청한 출력 폴더와 패키지 안 파일만 읽고 쓴다. 권한을 넓히지 않는다.
- 생성된 HTML 은 데이터다 — 덱 뷰어 JS 는 패키지의 것만 묶는다. 외부 URL 에서 실행 코드를 받지 않는다.

## 8. AI 지침과 엔진의 판 일치

`SKILL.md` · `DESIGN.md` · `LAYOUTS.md` · `COMPONENTS.md` · 엔진 · 검사기 · 자동 배치가 **한 패키지 · 한 판**이다.
METIS 의 AI 에게는 패키지 안 지침을 그 판 그대로 준다 — 구 지침으로 신 엔진을 부르는 일이 없다.

컨텍스트를 아끼려면 필요한 것만 읽힌다.

| 상황 | 읽힐 것 |
|---|---|
| 처음 | `SKILL.md`(진입) |
| 발표 덱 | `DESIGN.md`(한 장) → 필요한 짜임 · 부품 카드만 `LAYOUTS.md` · `COMPONENTS.md` 에서 |
| A4 | `design/RULES.md` · `design/BRAND.md` |

글꼴 데이터 · base64 이미지 · `assets/*.css` · `live-viewer.js` · 예제 HTML 전체는 AI 에게 넣지 않는다 — 엔진이 쓰는 파일이다.

## 9. 역할 나눔

| GitHub(템플릿) | METIS |
|---|---|
| 디자인 시스템 · H 기본값 | Rust 내장 생성 경로 분리(한 번) |
| 자동 배치 · 검사 · 변환 | 패키지 내려받기 · 설치 · 업데이트 · 되돌리기 |
| 실행 규격(CLI · JSON) · 스키마 | 업데이트 정책(자동 · 관리자 승인) |
| 패키지 · 무결성 · 판 관리 | AI 요청 연결 · 진행 표시 · 결과 미리보기 |
| 이 문서 · 호출 견본 · 시험 | 실행 · 파일 접근 권한, 기존 산출물 보존 |

## 10. 시험 — GitHub 쪽에서 매번 도는 것

| 시험 | 어디서 | 무엇을 |
|---|---|---|
| 독립 실행 · Linux | `scripts/verify_repo.py` 「독립 배포 패키지」 | 패키지를 한글 · 공백 경로에 풀고 저장소 없이 · 오프라인으로 version · capabilities · 무결성 · 발표 HTML · PDF · PPTX(자동 배치) · validate · 거절(종료 2) · 변조 감지 · 결과 스키마 대조 |
| 독립 실행 · Windows | `.github/workflows/verify.yml` `package-windows` | 동봉판(win_amd64)을 한글 · 공백 경로에 풀고 **아무 패키지 없는 빈 Python** 으로 오프라인 실행 — 발표 HTML · PDF · PPTX, A4 HTML · PDF · Word, validate, 거절, 무결성, 변조 감지 |
| 수동 재현 | `examples/integration/README.md` | 같은 명령을 손으로 |

## 11. 릴리스 (승인 후)

판올림 → `verify_repo.py` 실패 0 → `python3 scripts/build_package.py --vendor-node --vendor-python win_amd64 --python-version 3.12`
→ zip · `.sha256` 을 GitHub 릴리스(태그 `v<판>`)에 싣는다. **실제 릴리스 발행 · 외부 배포는 별도 승인 후 한다.**
