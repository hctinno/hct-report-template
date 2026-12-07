# 외부 호출 견본 — `hct.py` JSON 규격

외부 프로그램(METIS 등)이 엔진을 부르는 방법의 견본이다. 규격은 `docs/METIS_INTEGRATION.md`(저장소) ·
`schemas/request.schema.json` · `schemas/result.schema.json`.

| 파일 | 내용 | 기대 결과 |
|---|---|---|
| `request-presentation.json` | 발표 덱 — 본문(조립 목록 + 장 HTML)을 요청에 담음 · HTML · PDF · PPTX | 종료 코드 0 · `success: true` |
| `request-document.json` | A4 회의록 — 기존 원본 경로(`source`) · HTML · PDF · Word | 종료 코드 0 · `success: true` |
| `request-unsupported.json` | 없앤 스타일 `c` | 종료 코드 2 · `E_UNSUPPORTED` |

```bash
python3 <스킬>/scripts/hct.py version
python3 <스킬>/scripts/hct.py capabilities
python3 <스킬>/scripts/hct.py generate --input request-presentation.json --output out
python3 <스킬>/scripts/hct.py validate --input out/사업계획\ 견본.html
python3 <스킬>/scripts/hct.py export --input out/사업계획\ 견본.html --format pdf
```

표준 출력에는 JSON 하나만 나온다. 진행 기록은 표준 오류로 간다. 내용은 가상이다.
