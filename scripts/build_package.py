#!/usr/bin/env python3
"""독립 배포 패키지 — 외부 프로그램(METIS 등)이 Git 저장소 없이 받아 쓰는 묶음을 만든다.

    python3 scripts/build_package.py                                   # decks-out/package/ 에 폴더 + zip + .sha256
    python3 scripts/build_package.py --vendor-node                     # pptx/ · docx/ 의 node_modules 를 넣는다(빌드 때 npm)
    python3 scripts/build_package.py --vendor-python win_amd64 --python-version 3.12
                                                                       # 대상 플랫폼용 Python 라이브러리를 vendor/python 에
    python3 scripts/build_package.py --check <패키지 폴더>              # SHA256SUMS 대조만

무엇이 들어가나
  설치본(scripts/build_hct_skill.py 의 assemble — 엔진 · 틀 · 부품 · 검사기 · 브랜드 · 에이전트용 진입부) +
  manifest.json(판 · 연동 규격 판 · 지원 기능 · 실행 환경) + schemas/(요청 · 결과 JSON) + examples/integration/(호출 견본)
  + PACKAGE.md(실행법) + SHA256SUMS(파일마다 sha256). 개발 전용(dist · shots · __pycache__ · .claude-plugin)과 Git 이력은 뺀다.

무결성
  · 패키지 안 파일마다 sha256 — SHA256SUMS. 받은 쪽은 `hct.py verify-package <폴더>` 또는 같은 규칙으로 대조한다.
  · zip 자체의 sha256 — <zip>.sha256. 릴리스에 함께 싣는다. 전자서명은 회사 서명 수단이 정해지면 이 해시에 건다
    (docs/METIS_INTEGRATION.md 「무결성 · 서명」). 서명 키는 저장소에 두지 않는다.
  · 묶기 전에 막는 것 — 심볼릭 링크, 패키지 밖을 가리키는 경로, 비밀값처럼 보이는 문자열(토큰 · 키 머리).

실행 환경은 넣지 않는 것이 기본이다 — Python 3.9+ · Chromium · Node.js 18+ 는 호스트가 대거나(HCT_BROWSER · HCT_NODE),
--vendor-* 로 라이브러리만 넣는다. 어느 쪽이든 실행 중에는 인터넷으로 아무것도 받지 않는다(HCT_OFFLINE=1).
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import build_hct_skill as SK  # noqa: E402

SECRET_RE = re.compile(r"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{32,}|"
                       r"AKIA[0-9A-Z]{16}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|xox[bpa]-[A-Za-z0-9-]{10,})")
# 검사기 시험용 가짜 키(문서에 널리 쓰이는 견본 값)는 통과시킨다
SECRET_OK = {"AKIAIOSFODNN7EXAMPLE"}
TEXT_EXT = {".py", ".js", ".json", ".md", ".html", ".css", ".yaml", ".yml", ".txt", ".svg"}

PACKAGE_MD = """# HCT 보고서 템플릿 v{version} — 독립 배포 패키지

외부 프로그램이 이 폴더만으로 보고서를 만든다. Git 저장소 · 인터넷이 없어도 된다.
규격 판(apiVersion) {api} · 연동 문서는 저장소 `docs/METIS_INTEGRATION.md` 와 이 폴더의 `manifest.json` · `schemas/`.

## 실행

```
python scripts/hct.py version                                   # 판 · 규격 판 (JSON)
python scripts/hct.py capabilities                              # 지원 문서 · 스타일 · 형식 · 실행 환경 상태 (JSON)
python scripts/hct.py generate --input 요청.json --output 결과폴더  # 산출물 + 결과 JSON
python scripts/hct.py validate --input 결과폴더/보고서.html
python scripts/hct.py export --input 결과폴더/보고서.html --format pdf
python scripts/hct.py verify-package .                          # 파일 무결성(SHA256SUMS)
```

표준 출력은 JSON 하나 · 진행 기록은 표준 오류 · 종료 코드 0 성공 · 1 검사 실패 · 2 지원 안 함 · 3 요청 오류 · 4 실행 환경 부족 · 5 내부 오류.

## 실행 환경 (호스트가 대 준다)

| 환경 변수 | 뜻 |
|---|---|
| `HCT_OFFLINE=1` | 설치 · 다운로드를 하지 않는다 — 패키지 실행은 늘 이것으로 |
| `HCT_BROWSER` | Chromium 실행 파일(렌더 검사 · PDF · 자동 배치 · PowerPoint 그림) |
| `HCT_NODE` | Node.js 실행 파일(PowerPoint · Word). Electron 실행 파일이면 `ELECTRON_RUN_AS_NODE=1` 함께 |
| `PYTHONIOENCODING=utf-8` | 엔진이 스스로 켠다 — 한글 기록 · JSON 이 깨지지 않게 |

라이브러리 동봉: `vendor/python/` {pyv} · `pptx/node_modules` · `docx/node_modules` {nodev}
"""


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def files_of(d):
    out = []
    for base, dirs, files in os.walk(d):
        dirs.sort()
        for f in sorted(files):
            out.append(os.path.join(base, f))
    return out


def guard(dst):
    """심볼릭 링크 · 비밀값 · 이상한 경로를 막는다. 실패 목록."""
    fails = []
    for base, dirs, files in os.walk(dst):
        for n in dirs + files:
            p = os.path.join(base, n)
            if os.path.islink(p):
                fails.append(f"심볼릭 링크 — {os.path.relpath(p, dst)}")
        for f in files:
            p = os.path.join(base, f)
            rel = os.path.relpath(p, dst)
            if rel.startswith("..") or os.path.isabs(rel):
                fails.append(f"패키지 밖 경로 — {rel}")
            if "node_modules" in p.split(os.sep) or "vendor" in p.split(os.sep):
                continue                      # 외부 라이브러리는 받은 그대로 — 해시로만 고정한다
            if os.path.splitext(f)[1].lower() in TEXT_EXT and os.path.getsize(p) < 4_000_000:
                for m in SECRET_RE.finditer(open(p, encoding="utf-8", errors="ignore").read()):
                    if m.group(0) not in SECRET_OK:
                        fails.append(f"비밀값처럼 보이는 문자열 — {rel}: {m.group(0)[:12]}…")
    return fails


def write_sums(dst):
    lines = []
    for p in files_of(dst):
        rel = os.path.relpath(p, dst).replace(os.sep, "/")
        if rel == "SHA256SUMS":
            continue
        lines.append(f"{sha256(p)}  {rel}")
    open(os.path.join(dst, "SHA256SUMS"), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
    return len(lines)


def vendor_node(dst):
    npm = shutil.which("npm")                # Windows 는 npm.cmd — 이름만 주면 CreateProcess 가 못 찾는다
    if not npm:
        sys.exit("[실패] --vendor-node 에 npm 이 필요하다")
    for d, pkg in (("pptx", "pptxgenjs"), ("docx", "docx")):
        here = os.path.join(dst, d)
        lock = os.path.exists(os.path.join(here, "package-lock.json"))
        cmd = [npm, "ci" if lock else "install", "--omit=dev", "--no-audit", "--no-fund", "--loglevel=error"]
        r = subprocess.run(cmd, cwd=here, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0 or not os.path.isdir(os.path.join(here, "node_modules", pkg)):
            sys.exit(f"[실패] {d} node_modules (npm 종료 {r.returncode}) — {((r.stderr or '') + (r.stdout or '')).strip()[-1500:]}")
        # .bin 은 npm 이 거는 실행 링크(심볼릭 링크)다 — 엔진은 쓰지 않고, 링크는 패키지에 넣지 않는다
        shutil.rmtree(os.path.join(here, "node_modules", ".bin"), ignore_errors=True)


def vendor_python(dst, platform, pyver):
    target = os.path.join(dst, "vendor", "python")
    cmd = [sys.executable, "-m", "pip", "install", "--quiet", "--target", target,
           "--only-binary=:all:", "--no-compile", "pyyaml", "pillow", "playwright"]
    if platform:
        cmd += ["--platform", platform, "--implementation", "cp"]
        if pyver:
            cmd += ["--python-version", pyver]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"[실패] vendor/python — {(r.stderr or r.stdout).strip()[-400:]}")


def build(out, vend_node=False, vend_py=None, pyver=None, make_zip=True):
    ver = SK.version()
    # 판이 manifest.json 과 맞는지 — 패키지의 판은 manifest 하나로 읽힌다
    man = json.load(open(os.path.join(SK.ENGINE, "manifest.json"), encoding="utf-8"))
    if man["version"] != ver:
        sys.exit(f"[실패] manifest.json 판 {man['version']} ≠ plugin.json {ver} — hct.py manifest --write")
    name = f"hct-report-template-v{ver}"
    dst = os.path.join(os.path.abspath(out), name)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    SK.assemble(dst)
    if vend_node:
        vendor_node(dst)
    if vend_py is not None:
        vendor_python(dst, vend_py, pyver)
    # 실행 부산물(__pycache__ · .pyc)은 넣지 않는다 — verify-package 도 대조하지 않으므로 SHA256SUMS 에 있으면 「없음」이 된다
    for base, dirs, files in os.walk(dst):
        for x in [x for x in dirs if x == "__pycache__"]:
            shutil.rmtree(os.path.join(base, x))
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        for f in files:
            if f.endswith(".pyc"):
                os.remove(os.path.join(base, f))
    open(os.path.join(dst, "PACKAGE.md"), "w", encoding="utf-8").write(PACKAGE_MD.format(
        version=ver, api=man["apiVersion"],
        pyv="있음" if vend_py is not None else "없음(호스트 Python 에 pyyaml · pillow · playwright)",
        nodev="있음" if vend_node else "없음(PowerPoint · Word 를 쓰려면 --vendor-node 로 다시 묶는다)"))
    fails = guard(dst)
    if fails:
        for f in fails[:20]:
            print("  실패  " + f)
        sys.exit(f"[실패] 묶기 전 검사 {len(fails)}건 — 원인을 없앤 뒤 다시 묶는다")
    n = write_sums(dst)
    z = None
    if make_zip:
        z = dst + ".zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in files_of(dst):
                zf.write(p, os.path.join(name, os.path.relpath(p, dst)).replace(os.sep, "/"))
        open(z + ".sha256", "w", encoding="utf-8", newline="\n").write(f"{sha256(z)}  {os.path.basename(z)}\n")
    return dst, z, n


def main():
    ap = argparse.ArgumentParser(description="독립 배포 패키지")
    ap.add_argument("--out", default=os.path.join(ROOT, "decks-out", "package"))
    ap.add_argument("--vendor-node", action="store_true", help="pptx · docx 의 node_modules 를 넣는다(빌드 때 npm 필요)")
    ap.add_argument("--vendor-python", nargs="?", const="", metavar="PLATFORM",
                    help="Python 라이브러리를 vendor/python 에(플랫폼 예: win_amd64 · manylinux2014_x86_64. 비우면 지금 환경)")
    ap.add_argument("--python-version", help="--vendor-python 대상 Python 판(예: 3.12)")
    ap.add_argument("--no-zip", action="store_true")
    ap.add_argument("--check", metavar="DIR", help="SHA256SUMS 대조만")
    a = ap.parse_args()
    if a.check:
        sys.path.insert(0, os.path.join(a.check, "scripts"))
        import hct_api
        v = hct_api.verify_package(os.path.abspath(a.check))
        print(json.dumps(v, ensure_ascii=False, indent=1))
        sys.exit(0 if v["ok"] else 1)
    dst, z, n = build(a.out, a.vendor_node, a.vendor_python, a.python_version, not a.no_zip)
    print(f"패키지: {dst}  (파일 {n}개 · SHA256SUMS)")
    if z:
        print(f"zip:    {z}  ({os.path.getsize(z) // 1024}KB) · {open(z + '.sha256').read().split()[0][:16]}…")


if __name__ == "__main__":
    main()
