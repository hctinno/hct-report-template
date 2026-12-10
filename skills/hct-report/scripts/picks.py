"""양식 선택판에 나오는 양식 목록 — 유일한 기준.

선택창(assets/picker/index.html)의 카드 · `hct.py pick --list` · 미리보기 이미지(scripts/build_picker.py)가
모두 이 표를 읽는다. 양식을 더하거나 빼면 여기만 고치고 `python3 scripts/build_picker.py` 를 돌린다.

각 항목
  id        선택 결과에 실리는 이름(영문 · 짧게)
  group     선택창의 묶음
  purpose   hct.py 목적(present · document · board · external)
  kind      hct.py new --kind 값(발표 덱은 deck)
  style     발표 덱만 — h(기본) · a
  name      카드 제목
  badge     카드 표식(없으면 빈 문자열)
  summary   한 줄 설명
  fits      어울리는 보고 — 쉼표로
  pages     보통 분량
  formats   고를 수 있는 형식(hct.py formats 의 ok · partial 만)
  default   기본으로 체크할 형식
  shots     미리보기로 쓸 쪽(1부터) — 발표 덱은 장 번호, 문서는 쪽 번호, 보드는 화면 1
"""

GROUPS = ["발표 보고", "문서 보고", "현황 관리", "대외 제출"]

PICKS = [
    {"id": "deck-h", "group": "발표 보고", "purpose": "present", "kind": "deck", "style": "h",
     "name": "발표 덱 · H 사선 패널형", "badge": "기본",
     "summary": "깊은 코발트 사선 패널 · 머리 탭 · 큰 수치. 가장 많이 쓰는 기본 발표 양식",
     "fits": "경영 보고, 사업계획, 월간·주간 보고, 제안, 프로젝트 보고",
     "pages": "8~20장", "formats": ["html", "pdf", "pptx"], "default": ["html", "pdf"],
     "shots": [1, 3, 7, 10]},
    {"id": "deck-a", "group": "발표 보고", "purpose": "present", "kind": "deck", "style": "a",
     "name": "발표 덱 · A 프레임형", "badge": "",
     "summary": "얇은 프레임과 밝은 지면. 차분하고 정돈된 인상의 발표 양식",
     "fits": "교육, 설명회, 기술 검토, 내부 공유",
     "pages": "8~20장", "formats": ["html", "pdf", "pptx"], "default": ["html", "pdf"],
     "shots": [1, 3, 7, 10]},
    {"id": "doc-report", "group": "문서 보고", "purpose": "document", "kind": "report",
     "name": "사내 보고서 (A4)", "badge": "",
     "summary": "요약 · 지표 · 실적 · 리스크 · 요청 · 결재란을 갖춘 결재용 문서",
     "fits": "업무 보고, 실적 보고, 검토 보고, 결재 문서",
     "pages": "2~6쪽", "formats": ["pdf", "html", "docx"], "default": ["pdf", "docx"],
     "shots": [1, 2]},
    {"id": "doc-minutes", "group": "문서 보고", "purpose": "document", "kind": "minutes",
     "name": "회의록 (A4)", "badge": "",
     "summary": "안건 · 논의 · 결정 · 액션아이템(담당 · 기한)",
     "fits": "정기 회의, 프로젝트 회의, 고객 미팅",
     "pages": "1~3쪽", "formats": ["pdf", "html", "docx"], "default": ["pdf", "docx"],
     "shots": [1, 2]},
    {"id": "doc-plan", "group": "문서 보고", "purpose": "document", "kind": "plan",
     "name": "종합 계획서 (A4)", "badge": "",
     "summary": "표지 · 목차 · 장 구성의 긴 문서. 연간 계획 · 사업 계획서",
     "fits": "연간 계획, 사업 계획서, 종합 보고서",
     "pages": "10~25쪽", "formats": ["pdf", "html", "docx"], "default": ["pdf", "docx"],
     "shots": [1, 2, 4]},
    {"id": "doc-policy", "group": "문서 보고", "purpose": "document", "kind": "policy",
     "name": "규정 · 사규 (A4)", "badge": "",
     "summary": "조 · 항 · 호 체계와 개정 이력 · 결재란",
     "fits": "사규 제정 · 개정, 업무 기준, 지침",
     "pages": "2~10쪽", "formats": ["pdf", "html", "docx"], "default": ["pdf", "docx"],
     "shots": [1, 2]},
    {"id": "doc-manual", "group": "문서 보고", "purpose": "document", "kind": "manual",
     "name": "매뉴얼 · 가이드 (A4)", "badge": "",
     "summary": "목차 · 단계별 절차 · 화면 캡처 자리",
     "fits": "업무 매뉴얼, 사용 가이드, 온보딩 자료",
     "pages": "3~15쪽", "formats": ["pdf", "html", "docx"], "default": ["pdf", "docx"],
     "shots": [1, 2]},
    {"id": "doc-notice", "group": "문서 보고", "purpose": "document", "kind": "notice",
     "name": "공지 (A4 1쪽)", "badge": "",
     "summary": "제목 · 요지 · 세부 · 문의처를 한 쪽에",
     "fits": "사내 공지, 안내문, 일정 알림",
     "pages": "1쪽", "formats": ["pdf", "html", "docx"], "default": ["pdf"],
     "shots": [1]},
    {"id": "board-manage", "group": "현황 관리", "purpose": "board", "kind": "manage",
     "name": "관리보드 (웹)", "badge": "",
     "summary": "과제 · 지표 · 일정을 화면에서 고쳐 가며 보는 현황판",
     "fits": "과제 현황판, 프로젝트 관리, 점검표, 대시보드",
     "pages": "화면 1개", "formats": ["html"], "default": ["html"],
     "shots": [1]},
    {"id": "fcc-a", "group": "대외 제출", "purpose": "external", "kind": "a",
     "name": "FCC/KC 인증 보고 · 경영 요약", "badge": "",
     "summary": "결정 · 승인용 요약 보고",
     "fits": "인증 결과 보고, 고객 제출 요약",
     "pages": "2~4쪽", "formats": ["pdf", "html"], "default": ["pdf"],
     "shots": [1, 2]},
    {"id": "fcc-b", "group": "대외 제출", "purpose": "external", "kind": "b",
     "name": "FCC/KC 인증 보고 · 분석 대시보드", "badge": "",
     "summary": "측정 수치 비교 · 추이 중심",
     "fits": "측정 결과 분석, 기술 검토",
     "pages": "3~6쪽", "formats": ["pdf", "html"], "default": ["pdf"],
     "shots": [1, 2]},
    {"id": "fcc-c", "group": "대외 제출", "purpose": "external", "kind": "c",
     "name": "FCC/KC 인증 보고 · 근거 자료집", "badge": "",
     "summary": "재현 · 감사 대응용 근거 묶음",
     "fits": "감사 대응, 재현 자료, 상세 근거",
     "pages": "5쪽 이상", "formats": ["pdf", "html"], "default": ["pdf"],
     "shots": [1, 2]},
]

# 선택창에서 함께 받는 것 — 선택 결과(selection)의 키
FIELDS = {
    "title": "보고서 제목 · 주제",
    "audience": "보고 대상",
    "length": "분량",
    "formats": "출력 형식",
    "memo": "꼭 들어갈 내용 · 메모",
}
AUDIENCES = ["경영진", "팀 · 부서", "전사 공유", "고객 · 외부", "교육 대상"]

FORMAT_NAMES = {"html": "HTML(브라우저 · 발표)", "pdf": "PDF(배포 · 인쇄)", "pptx": "PowerPoint",
                "docx": "Word(고쳐 쓸 판)"}


def by_id(pid):
    for p in PICKS:
        if p["id"] == pid:
            return p
    return None


def catalog():
    """선택창 · --list 가 쓰는 공개 목록(JSON 으로 직렬화할 수 있는 것만)."""
    return {"groups": GROUPS, "picks": PICKS, "fields": FIELDS, "audiences": AUDIENCES,
            "formatNames": FORMAT_NAMES}
