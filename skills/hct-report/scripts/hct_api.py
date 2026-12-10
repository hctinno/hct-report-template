#!/usr/bin/env python3
"""외부 프로그램용 실행 규격 — METIS 같은 호스트가 내부 구현을 몰라도 보고서를 만들게 한다.

    hct.py version       --json                                   판 · 연동 규격 판 · 엔진
    hct.py capabilities  --json                                   매니페스트(지원 문서 · 스타일 · 형식 · 기능 · 실행 환경)
    hct.py generate      --input request.json --output <폴더>     요청 JSON → 산출물 + 결과 JSON
    hct.py validate      --input <파일>                           검사만 → 결과 JSON
    hct.py export        --input <html> --format pdf|pptx|docx    형식 변환 → 결과 JSON
    hct.py manifest      [--write]                                manifest.json 을 만든다(저장소 원본에서만)
    hct.py verify-package <패키지 폴더>                          SHA256SUMS 로 파일 무결성 대조

약속(apiVersion 1)
  · 표준 출력에는 JSON 하나만 낸다. 사람이 읽을 진행 기록은 표준 오류로 간다.
  · 종료 코드 — 0 성공 · 1 검사 실패(산출물은 있다) · 2 만들 수 없는 요청(지원하지 않는 조합 · 판)
                3 요청 형식 오류 · 4 실행 환경 부족(브라우저 · Node 등) · 5 엔진 내부 오류
  · 결과 JSON 은 schemas/result.schema.json, 요청은 schemas/request.schema.json 을 따른다.
  · 디자인 · 부품 · 검사 항목이 바뀌어도 이 규격(apiVersion)은 그대로다. 규격이 깨지는 변경만 apiVersion 을 올린다.
  · 로컬에서만 돈다. 네트워크로 무엇도 보내지 않는다. HCT_OFFLINE=1 이면 설치 · 다운로드도 하지 않는다.
"""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)

API_VERSION = "1.0"
ID = "hct-report-template"
PY = sys.executable

# 요청의 documentType → 엔진의 목적(hct.py PURPOSES)
DOC_TYPES = {"presentation": "present", "document": "document", "dashboard": "board", "external": "external"}
STYLES = ["h", "a"]

EXIT = {"ok": 0, "validation": 1, "unsupported": 2, "request": 3, "runtime": 4, "internal": 5}


# ── 판 · 매니페스트 ──────────────────────────────────────────────────────────
def version():
    """판 — 스킬 안 manifest.json(설치본 · 배포 패키지) → 저장소의 plugin.json 순으로 찾는다."""
    for p in (os.path.join(SKILL, "manifest.json"), os.path.join(SKILL, ".claude-plugin", "plugin.json")):
        if os.path.isfile(p):
            try:
                return json.load(open(p, encoding="utf-8"))["version"]
            except Exception:
                pass
    return "0.0.0"


def manifest():
    """manifest.json 의 원본. 판은 plugin.json(저장소) 하나에서 온다 — 손으로 고치지 않는다."""
    import hct
    plug = os.path.join(SKILL, ".claude-plugin", "plugin.json")
    ver = json.load(open(plug, encoding="utf-8"))["version"] if os.path.isfile(plug) else version()
    fmts, types = set(), {}
    for t, purpose in DOC_TYPES.items():
        p = hct.PURPOSES[purpose]
        types[t] = {
            "purpose": purpose, "name": p["name"],
            "kinds": sorted(p["kinds"]),
            "formats": {f: st for f, (st, _note) in p["formats"].items()},
            "defaultFormats": p["default"],
        }
        fmts |= {f for f, (st, _n) in p["formats"].items() if st in ("ok", "partial")}
    return {
        "id": ID,
        "name": "HCT 보고서 템플릿",
        "version": ver,
        "apiVersion": API_VERSION,
        "compatibleApiVersions": ["1.0"],
        "defaultStyle": "h",
        "supportedStyles": STYLES,
        "retiredStyles": {"c": "1.60.0", "b": "—"},
        "documentTypes": types,
        "supportedFormats": sorted(fmts),
        "capabilities": {
            "presentation": True, "document": True, "dashboard": True, "external": True,
            "autoLayout": True, "layoutValidation": True, "brandCustomization": True,
            "speakerNotes": True, "offline": True, "templatePicker": True,
        },
        "picker": {"cli": "scripts/hct.py pick", "catalog": "scripts/hct.py pick --list",
                   "page": "assets/picker/index.html", "previews": "assets/picker/img/<id>-<n>.webp",
                   "note": "양식 선택판 — 호스트가 자기 화면을 쓰면 catalog 의 picks 와 previews 이미지를 그대로 쓴다"},
        "entry": {"cli": "scripts/hct.py", "python": ">=3.9"},
        "schemas": {"request": "schemas/request.schema.json", "result": "schemas/result.schema.json"},
        "runtime": {
            "type": "python",
            "minimumVersion": "3.9",
            "pythonPackages": ["pyyaml", "pillow", "playwright"],
            "node": {"minimumVersion": "18", "for": ["pptx", "docx"], "env": "HCT_NODE"},
            "browser": {"engine": "chromium", "for": ["pdf", "pptx", "autoLayout", "validate"], "env": "HCT_BROWSER"},
            "offlineEnv": "HCT_OFFLINE",
            "os": ["windows-x64", "linux-x64", "macos"],
        },
        "integrity": {"files": "SHA256SUMS", "algorithm": "sha256",
                      "signature": "패키지 zip 의 sha256 은 릴리스에 함께 싣는다 — 전자서명은 docs/METIS_INTEGRATION.md 「무결성」"},
        "breakingChanges": [
            {"version": "1.60.0", "change": "style c(혼합형) 제거 — 요청에 style:c 면 종료 코드 2"},
        ],
    }


def write_manifest():
    path = os.path.join(SKILL, "manifest.json")
    text = json.dumps(manifest(), ensure_ascii=False, indent=2) + "\n"
    open(path, "w", encoding="utf-8").write(text)
    return path, text


# ── 결과 · 오류 ──────────────────────────────────────────────────────────────
def result(success, **kw):
    out = {"success": success, "apiVersion": API_VERSION, "version": version()}
    out.update(kw)
    out.setdefault("files", [])
    out.setdefault("errors", [])
    out.setdefault("warnings", [])
    return out


def err(code, stage, message, retryable=False, page=None, target=None):
    e = {"code": code, "stage": stage, "message": message, "retryable": retryable}
    if page is not None:
        e["page"] = page
    if target:
        e["target"] = target
    return e


def emit(obj, rc):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=1) + "\n")
    sys.stdout.flush()
    return rc


@contextlib.contextmanager
def quiet():
    """엔진이 찍는 사람용 기록을 표준 오류로 돌린다 — 표준 출력은 JSON 하나만."""
    with contextlib.redirect_stdout(sys.stderr):
        yield


# ── 검사 결과 읽기 ───────────────────────────────────────────────────────────
RESULT_RE = re.compile(r"결과:\s*통과\s*(\d+)\s*·\s*주의\s*(\d+)\s*·\s*실패\s*(\d+)")
ITEM_RE = re.compile(r"^\s{2}(통과|주의|실패)\s{2}(.*)$")
PAGE_RE = re.compile(r"(\d{1,3})장(?:\s+([\w-]+))?")


def parse_check(text):
    """검사기 출력 → {passed, warnings, failed, items[]}. 항목 아래 들여 쓴 줄은 세부(쪽 · 대상)로 붙인다."""
    v = {"passed": 0, "warnings": 0, "failed": 0, "items": []}
    m = RESULT_RE.search(text)
    if m:
        v["passed"], v["warnings"], v["failed"] = (int(x) for x in m.groups())
    cur = None
    for ln in text.splitlines():
        im = ITEM_RE.match(ln)
        if im:
            lv = {"통과": "pass", "주의": "warn", "실패": "fail"}[im.group(1)]
            cur = {"level": lv, "message": im.group(2).strip()} if lv != "pass" else None
            if cur:
                v["items"].append(cur)
            continue
        if cur and ln.startswith("        ") and ln.strip():
            det = {"text": ln.strip()}
            pm = PAGE_RE.search(ln)
            if pm:
                det["page"] = int(pm.group(1))
                if pm.group(2):
                    det["target"] = pm.group(2)
            cur.setdefault("details", []).append(det)
    return v


def run_checker(path, purpose):
    checker = {"present": "check_live.py", "document": "check_doc.py", "external": "check_doc.py",
               "board": "check_board.py"}[purpose]
    r = subprocess.run([PY, os.path.join(HERE, checker), path], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    sys.stderr.write(r.stdout[-4000:] if r.stdout else "")
    v = parse_check(r.stdout + "\n" + r.stderr)
    v["checker"] = checker
    if not RESULT_RE.search(r.stdout + r.stderr):
        v["failed"] = max(v["failed"], 1)
        v["items"].append({"level": "fail", "message": f"{checker} 가 결과 줄을 내지 않았다 — "
                           + ((r.stderr or r.stdout).strip().splitlines() or [""])[-1][:300]})
    return v


def layout_info(path):
    """자동 배치 — 장마다 박힌 data-fit · 점유율 · 넘침."""
    html = open(path, encoding="utf-8").read()
    fitted = len(re.findall(r'<section class="bl-sl\b[^>]*\bdata-fit="(?!off)[^"]+"', html))
    info = {"optimized": fitted > 0, "adjustedPages": fitted, "overflowCount": 0, "pages": []}
    try:
        import layout_fit as LF
        rows = LF.measure(path)
        for r in rows:
            if r.get("skip"):
                continue
            info["pages"].append({"page": r["k"], "id": r["id"], "occupancy": r["occ"], "gapTop": r["gapTop"],
                                  "gapBottom": r["gapBottom"], "overflow": r["over"], "fit": r["fit"]})
        info["overflowCount"] = sum(1 for p in info["pages"] if p["overflow"] > 1)
    except Exception as e:                      # 측정은 보조 정보 — 없어도 결과는 낸다
        info["measured"] = False
        info["note"] = f"측정 생략 — {type(e).__name__}"
    return info


def errors_from(v, stage):
    out = []
    for it in v["items"]:
        if it["level"] != "fail":
            continue
        dets = it.get("details") or [{}]
        for d in dets[:20]:
            out.append(err("E_VALIDATION", stage, it["message"] + (f" — {d['text']}" if d.get("text") else ""),
                           retryable=True, page=d.get("page"), target=d.get("target")))
    return out


# ── 요청 ─────────────────────────────────────────────────────────────────────
def load_request(path):
    try:
        req = json.load(open(path, encoding="utf-8"))
    except Exception as e:
        raise ValueError(f"요청 JSON 을 읽지 못했다 — {e}")
    if not isinstance(req, dict):
        raise ValueError("요청은 JSON 객체여야 한다")
    api = str(req.get("apiVersion", API_VERSION))
    if api.split(".")[0] != API_VERSION.split(".")[0]:
        raise LookupError(f"apiVersion {api} 를 지원하지 않는다 — 이 엔진은 {API_VERSION}")
    dt = req.get("documentType")
    if dt not in DOC_TYPES:
        raise ValueError(f"documentType 은 {' · '.join(DOC_TYPES)} 중 하나 — 받은 값: {dt!r}")
    if dt == "presentation":
        st = str(req.get("style", "h")).lower()
        if st in ("c", "b"):
            raise LookupError(f"style {st} 는 지원하지 않는다(1.60.0 에서 제거) — h(기본) 또는 a")
        if st not in STYLES:
            raise ValueError(f"style 은 {' · '.join(STYLES)} — 받은 값: {st!r}")
    fm = req.get("formats")
    if fm is not None and (not isinstance(fm, list) or not all(isinstance(x, str) for x in fm)):
        raise ValueError("formats 는 문자열 배열이다")
    if not (req.get("source") or req.get("content")):
        raise ValueError("source(기존 원본 경로) 또는 content(본문) 중 하나가 있어야 한다")
    return req


def materialize(req, work):
    """요청 → 엔진이 읽는 원본 폴더. content 는 지금의 작성 방식(조립 목록 + 본문 HTML)을 그대로 담는다."""
    base = os.path.dirname(os.path.abspath(req["_path"]))
    src = req.get("source")
    if src:
        p = src.get("path") if isinstance(src, dict) else src
        p = p if os.path.isabs(p) else os.path.join(base, p)
        if not os.path.exists(p):
            raise ValueError(f"source 경로가 없다: {p}")
        return p
    c = req["content"]
    os.makedirs(work, exist_ok=True)
    dt = req["documentType"]
    if dt == "presentation":
        deck = dict(c.get("deck") or {})
        if not deck:
            raise ValueError("content.deck(조립 목록)이 없다")
        deck.setdefault("title", req.get("title") or "보고서")
        deck["style"] = str(req.get("style", deck.get("style", "h"))).lower()
        if req.get("autoLayout") is False:
            deck["fit"] = False
        slides = c.get("slides")
        if not isinstance(slides, str) or "<section" not in slides:
            raise ValueError("content.slides 는 <section id> 본문 HTML 문자열이다")
        deck["body"] = "slides.html"
        open(os.path.join(work, "slides.html"), "w", encoding="utf-8").write(slides)
        if c.get("evidence"):
            open(os.path.join(work, "evidence.json"), "w", encoding="utf-8").write(
                json.dumps(c["evidence"], ensure_ascii=False, indent=1))
            deck["evidence"] = "evidence.json"
        open(os.path.join(work, "deck.yaml"), "w", encoding="utf-8").write(json.dumps(deck, ensure_ascii=False, indent=1))
        return work
    html = c.get("html")
    if not isinstance(html, str) or "<" not in html:
        raise ValueError("content.html 에 A4 문서 · 보드 HTML 전체를 담는다(hct.py new 로 받은 견본을 채운 것)")
    name = {"document": "doc", "dashboard": "board", "external": "fcc"}[dt] + ".html"
    open(os.path.join(work, name), "w", encoding="utf-8").write(html)
    return work


def safe_name(s):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(s or "report")).strip(" .") or "report"
    return s[:80]


# ── 명령 ─────────────────────────────────────────────────────────────────────
def cmd_version(a):
    return emit({"id": ID, "version": version(), "apiVersion": API_VERSION, "engine": "python",
                 "python": sys.version.split()[0], "defaultStyle": "h"}, 0)


def cmd_capabilities(a):
    m = manifest()
    try:
        from ensure_deps import find_browser
        m["runtimeStatus"] = {
            "browser": bool(find_browser()),
            "node": bool(os.environ.get("HCT_NODE") or shutil.which("node")),
            "pptxModules": os.path.isdir(os.path.join(SKILL, "pptx", "node_modules", "pptxgenjs")),
            "docxModules": os.path.isdir(os.path.join(SKILL, "docx", "node_modules", "docx")),
            "offline": os.environ.get("HCT_OFFLINE", "") not in ("", "0"),
        }
    except Exception:
        pass
    return emit(m, 0)


def cmd_manifest(a):
    if a.write:
        path, text = write_manifest()
        print(f"생성: {path}", file=sys.stderr)
        return emit(json.loads(text), 0)
    if a.check:
        path = os.path.join(SKILL, "manifest.json")
        want = json.dumps(manifest(), ensure_ascii=False, indent=2) + "\n"
        have = open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
        same = have == want
        print("manifest.json — " + ("원본과 일치" if same else "어긋남 · hct.py manifest --write 로 다시 만든다"),
              file=sys.stderr)
        return 0 if same else 1
    return emit(manifest(), 0)


def cmd_generate(a):
    import hct
    try:
        req = load_request(a.input)
    except LookupError as e:
        return emit(result(False, errors=[err("E_UNSUPPORTED", "request", str(e))]), EXIT["unsupported"])
    except ValueError as e:
        return emit(result(False, errors=[err("E_REQUEST", "request", str(e))]), EXIT["request"])
    req["_path"] = a.input
    dt = req["documentType"]
    purpose = DOC_TYPES[dt]
    p = hct.PURPOSES[purpose]
    formats = [f.lower() for f in (req.get("formats") or p["default"] or ["html"])]
    bad = [f for f in formats if p["formats"].get(f, ("planned",))[0] == "planned"
           or (purpose == "external" and f in ("docx", "pptx"))]
    if bad:
        return emit(result(False, documentType=dt, errors=[
            err("E_UNSUPPORTED", "request", f"{p['name']}에서 {f} 형식은 만들 수 없다 — {p['formats'].get(f, ('', '형식 없음'))[1]}")
            for f in bad]), EXIT["unsupported"])
    out = os.path.abspath(a.output)
    os.makedirs(out, exist_ok=True)
    name = safe_name(req.get("name") or req.get("title") or "report")
    work = os.path.join(out, ".work-" + name)
    try:
        src = materialize(req, work)
    except ValueError as e:
        return emit(result(False, documentType=dt, errors=[err("E_REQUEST", "request", str(e))]), EXIT["request"])

    build_fmts = [f for f in formats if f != "html"] or []
    ns = type("A", (), {})()
    ns.src, ns.formats, ns.out, ns.name, ns.title = src, ",".join(["html"] + build_fmts), out, name, req.get("title")
    ns.brand = req.get("brandPath") or (None if req.get("brand", "hct") == "hct" else req.get("brand"))
    ns.no_check = True
    try:
        with quiet():
            rc = hct.cmd_build(ns)
    except SystemExit as e:
        msg = str(e.code) if not isinstance(e.code, int) else f"종료 코드 {e.code}"
        kind = "runtime" if "준비" in msg else "internal"
        return emit(result(False, documentType=dt, errors=[err("E_RUNTIME" if kind == "runtime" else "E_BUILD",
                                                                "build", msg, retryable=kind == "runtime")]), EXIT[kind])
    except Exception as e:
        return emit(result(False, documentType=dt, errors=[err("E_INTERNAL", "build", f"{type(e).__name__}: {e}")]),
                    EXIT["internal"])
    html = os.path.join(out, name + ".html")
    files = [f for f in (name + "." + x for x in ["html"] + build_fmts) if os.path.isfile(os.path.join(out, f))]
    if rc != 0 or not os.path.isfile(html):
        return emit(result(False, documentType=dt, files=files,
                           errors=[err("E_BUILD", "build", "조립 · 변환 실패 — 표준 오류의 기록을 본다", retryable=True)]),
                    EXIT["validation"] if rc == 1 else EXIT["internal"])
    with quiet():
        v = run_checker(html, purpose)
    lay = layout_info(html) if purpose == "present" else None
    if not a.keep_work and src == work:
        shutil.rmtree(work, ignore_errors=True)
    ok = v["failed"] == 0
    res = result(ok, documentType=dt, style=(req.get("style", "h") if dt == "presentation" else None),
                 files=files, validation=v, errors=errors_from(v, "validate"),
                 warnings=[it["message"] for it in v["items"] if it["level"] == "warn"])
    if lay:
        res["layout"] = lay
    return emit(res, 0 if ok else EXIT["validation"])


def cmd_validate(a):
    import hct
    path = a.input
    if not os.path.isfile(path):
        return emit(result(False, errors=[err("E_REQUEST", "request", f"파일이 없다: {path}")]), EXIT["request"])
    if path.lower().endswith(".docx"):
        r = subprocess.run([PY, os.path.join(HERE, "check_docx.py"), path], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        v = parse_check(r.stdout + r.stderr)
        v["checker"] = "check_docx.py"
        purpose = "document"
    else:
        html = open(path, encoding="utf-8").read()
        purpose = ("external" if "fcc-kc" in html else "document" if 'class="bd-doc"' in html
                   else "board" if (re.search(r'<body[^>]*class="bw"', html) or "hct-board" in html) else "present")
        with quiet():
            v = run_checker(path, purpose)
    res = result(v["failed"] == 0, files=[os.path.basename(path)], validation=v,
                 errors=errors_from(v, "validate"), warnings=[it["message"] for it in v["items"] if it["level"] == "warn"])
    if purpose == "present" and not path.lower().endswith(".docx"):
        res["layout"] = layout_info(path)
    return emit(res, 0 if v["failed"] == 0 else EXIT["validation"])


def cmd_export(a):
    import hct
    src = a.input
    if not os.path.isfile(src):
        return emit(result(False, errors=[err("E_REQUEST", "request", f"파일이 없다: {src}")]), EXIT["request"])
    fmt = a.format.lower()
    out = a.output or os.path.splitext(src)[0] + "." + fmt
    brand = hct.brand_path(a.brand) if fmt in ("pptx", "docx") else None
    cmd = {"pdf": [PY, os.path.join(HERE, "to_pdf.py"), src, "-o", out],
           "pptx": [PY, os.path.join(HERE, "deck_to_pptx.py"), src, "--brand", brand or "", "-o", out],
           "docx": [PY, os.path.join(HERE, "doc_to_docx.py"), src, "--brand", brand or "", "-o", out]}.get(fmt)
    if not cmd:
        return emit(result(False, errors=[err("E_UNSUPPORTED", "export", f"형식 {fmt} 은 없다 — pdf · pptx · docx")]),
                    EXIT["unsupported"])
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    sys.stderr.write((r.stdout + r.stderr)[-3000:])
    if r.returncode != 0 or not os.path.isfile(out):
        msg = ((r.stderr or r.stdout).strip().splitlines() or ["변환 실패"])[-1][:400]
        kind = "runtime" if "준비" in msg else "internal"
        return emit(result(False, errors=[err("E_RUNTIME" if kind == "runtime" else "E_EXPORT", "export", msg,
                                              retryable=kind == "runtime")]), EXIT[kind])
    return emit(result(True, files=[os.path.basename(out)], format=fmt), 0)


# ── 무결성 ───────────────────────────────────────────────────────────────────
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def verify_package(root):
    """SHA256SUMS(「해시  상대경로」 줄)와 실제 파일을 대조한다. 빠진 · 바뀐 · 목록에 없는 파일을 모두 낸다."""
    sums = os.path.join(root, "SHA256SUMS")
    if not os.path.isfile(sums):
        return {"ok": False, "missing": ["SHA256SUMS"], "changed": [], "extra": []}
    want = {}
    for ln in open(sums, encoding="utf-8"):
        ln = ln.rstrip("\n")
        if not ln.strip():
            continue
        h, rel = ln.split("  ", 1)
        if rel.startswith("/") or ".." in rel.split("/"):
            return {"ok": False, "missing": [], "changed": [], "extra": [], "error": f"경로 이탈 항목: {rel}"}
        want[rel] = h
    have = set()
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x != "__pycache__"]          # 실행 부산물 — 대조하지 않는다
        for f in files:
            if f.endswith(".pyc"):
                continue
            rel = os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/")
            if rel != "SHA256SUMS":
                have.add(rel)
    missing = sorted(r for r in want if r not in have)
    extra = sorted(r for r in have if r not in want)
    changed = sorted(r for r in want if r in have and sha256(os.path.join(root, r)) != want[r])
    return {"ok": not (missing or changed or extra), "files": len(want),
            "missing": missing, "changed": changed, "extra": extra}


def cmd_verify_package(a):
    v = verify_package(os.path.abspath(a.dir))
    return emit(v, 0 if v["ok"] else 1)


# ── 진입 ─────────────────────────────────────────────────────────────────────
def add_parsers(sub):
    s = sub.add_parser("version", help="[연동] 판 · 연동 규격 판 — JSON")
    s.add_argument("--json", action="store_true", help="(늘 JSON — 호환용)")
    s = sub.add_parser("capabilities", help="[연동] 지원 문서 · 스타일 · 형식 · 기능 · 실행 환경 — JSON")
    s.add_argument("--json", action="store_true", help="(늘 JSON — 호환용)")
    s = sub.add_parser("manifest", help="[연동] manifest.json 보기 · 만들기(--write) · 대조(--check)")
    s.add_argument("--write", action="store_true")
    s.add_argument("--check", action="store_true")
    s = sub.add_parser("generate", help="[연동] 요청 JSON → 산출물 + 결과 JSON")
    s.add_argument("--input", required=True, help="요청 JSON (schemas/request.schema.json)")
    s.add_argument("--output", required=True, help="산출물 폴더")
    s.add_argument("--keep-work", action="store_true", help="content 로 만든 원본 폴더(.work-*)를 남긴다")
    s.add_argument("--json", action="store_true", help="(늘 JSON — 호환용)")
    s = sub.add_parser("validate", help="[연동] 검사만 → 결과 JSON")
    s.add_argument("--input", required=True)
    s.add_argument("--json", action="store_true", help="(늘 JSON — 호환용)")
    s = sub.add_parser("export", help="[연동] HTML → pdf · pptx · docx → 결과 JSON")
    s.add_argument("--input", required=True)
    s.add_argument("--format", required=True)
    s.add_argument("--output")
    s.add_argument("--brand")
    s.add_argument("--json", action="store_true", help="(늘 JSON — 호환용)")
    s = sub.add_parser("verify-package", help="[연동] 배포 패키지 파일 무결성(SHA256SUMS) 대조")
    s.add_argument("dir")
    return {"version": cmd_version, "capabilities": cmd_capabilities, "manifest": cmd_manifest,
            "generate": cmd_generate, "validate": cmd_validate, "export": cmd_export,
            "verify-package": cmd_verify_package}
