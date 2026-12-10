#!/usr/bin/env python3
"""양식 선택판 — 미리보기 이미지와 선택창의 양식 목록을 만든다.

    python3 scripts/build_picker.py              # 미리보기 이미지 + 목록을 다시 만든다(1~2분)
    python3 scripts/build_picker.py --list-only  # 목록(index.html 안 JSON)만 — 이미지는 그대로
    python3 scripts/build_picker.py --check      # 목록 · 이미지가 picks.py 와 맞는지만 본다(verify_repo 가 부른다)
    python3 scripts/build_picker.py --only deck-a  # 그 양식만 다시 찍는다

기준은 `.claude/skills/blue-report/scripts/picks.py` 하나다. 여기서 만드는 것은 둘이다.
  · assets/picker/img/<id>-<n>.webp — 그 양식의 실제 견본을 엔진으로 조립 · 렌더해 찍은 쪽(가로 960px · 조작판 숨김)
  · assets/picker/index.html 안 <script id="hct-catalog"> — 카드 목록(JSON)
선택창 HTML 의 나머지(화면 · 동작)는 사람이 고치는 원본이다. 목록 블록만 이 스크립트가 덮는다.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, ".claude", "skills", "blue-report")
SCRIPTS = os.path.join(SKILL, "scripts")
PICKER = os.path.join(SKILL, "assets", "picker")
IMG = os.path.join(PICKER, "img")
INDEX = os.path.join(PICKER, "index.html")
BRAND = os.path.join(ROOT, "brand", "hct", "brand.json")
WIDTH = 960
QUALITY = 62
sys.path.insert(0, SCRIPTS)
import picks as P  # noqa: E402

BLOCK = re.compile(r'(<script type="application/json" id="hct-catalog">)(.*?)(</script>)', re.S)


def catalog_json():
    return json.dumps(P.catalog(), ensure_ascii=False, separators=(",", ":"))


def run(cmd, what):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit(f"[실패] {what}\n{(r.stdout + r.stderr)[-1500:]}")
    return r


def to_webp(png, dst, crop_ratio=None):
    from PIL import Image
    im = Image.open(png).convert("RGB")
    if crop_ratio:                       # 보드처럼 세로로 긴 전체 화면 — 위쪽 한 화면만
        w, h = im.size
        im = im.crop((0, 0, w, min(h, int(w / crop_ratio))))
    w, h = im.size
    if w > WIDTH:
        im = im.resize((WIDTH, round(h * WIDTH / w)), Image.LANCZOS)
    im.save(dst, "WEBP", quality=QUALITY, method=6)


def shoot_deck(pick, tmp):
    """발표 덱 — 기준 견본을 그 스타일로 조립하고 장마다 찍는다(조작판은 숨긴다)."""
    src = os.path.join(SKILL, "examples", "standard")
    work = os.path.join(tmp, "src")
    shutil.copytree(src, work)
    if pick["style"] != "h":
        p = os.path.join(work, "deck.yaml")
        open(p, "a", encoding="utf-8").write(f"\nstyle: {pick['style']}\n")
    html = os.path.join(tmp, "deck.html")
    run([sys.executable, os.path.join(SCRIPTS, "build_deck.py"), os.path.join(work, "deck.yaml"),
         "--brand", BRAND, "--single-file", "-o", html], "덱 조립")
    sys.path.insert(0, SCRIPTS)
    from ensure_deps import need_browser
    from playwright.sync_api import sync_playwright
    out = []
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=need_browser())
        pg = br.new_page(viewport={"width": 1600, "height": 900})
        pg.goto(Path(html).resolve().as_uri())
        pg.wait_for_timeout(900)
        pg.add_style_tag(content=".bl-hud{display:none!important}")
        n = pg.evaluate("() => document.querySelectorAll('.bl-sl').length")
        for k in pick["shots"]:
            if k > n:
                continue
            pg.evaluate("(k) => { const s = document.querySelectorAll('.bl-sl')[k];"
                        " if (window.blDeck) blDeck.go(k); else s.scrollIntoView(); }", k - 1)
            pg.wait_for_timeout(450)
            png = os.path.join(tmp, f"s{k:02d}.png")
            pg.screenshot(path=png, full_page=False)
            out.append((png, None))
        br.close()
    return out


def build_html(purpose, kind, tmp):
    """hct.py new · build 로 그 종류의 견본 HTML 을 만든다(검사 생략 — 견본은 verify_repo 가 따로 본다)."""
    hct = os.path.join(SCRIPTS, "hct.py")
    work = os.path.join(tmp, f"src-{kind}")
    run([sys.executable, hct, "new", purpose, work, "--kind", kind], "뼈대")
    run([sys.executable, hct, "build", work, "--formats", "html", "--no-check", "-o", tmp, "--name", kind], "조립")
    return os.path.join(tmp, kind + ".html")


def shoot_other(pick, tmp):
    """문서 · 보드 — 견본을 만들어 쪽(.bd-page)마다 찍는다. 문서 뷰어 조작 막대(#bd-hud)는 숨긴다.
    shots 가 [종류, 쪽] 이면 종류마다 따로 만든다 — 한 카드에 묶은 양식의 대표 쪽을 하나씩 보인다."""
    sys.path.insert(0, SCRIPTS)
    from ensure_deps import need_browser
    from playwright.sync_api import sync_playwright
    want = [(s[0], s[1]) if isinstance(s, list) else (pick["kind"], s) for s in pick["shots"]]
    pages = {}
    out = []
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=need_browser())
        built = {}
        for kind, k in want:
            if kind not in built:
                built[kind] = build_html(pick["purpose"], kind, tmp)
            html = built[kind]
            if pick["purpose"] == "board":
                pg = br.new_page(viewport={"width": 1440, "height": 900})
                pg.goto(Path(html).resolve().as_uri())
                pg.wait_for_timeout(900)
                png = os.path.join(tmp, f"{kind}-board.png")
                pg.screenshot(path=png, full_page=False)
                out.append((png, None))
                pg.close()
                continue
            if kind not in pages:
                pg = br.new_page(viewport={"width": 1000, "height": 1300})
                pg.goto(Path(html).resolve().as_uri())
                pg.wait_for_timeout(1200)        # 뷰어가 쪽을 나누고 쪽번호를 채울 때까지
                pg.add_style_tag(content="#bd-hud{display:none!important}")
                pg.wait_for_timeout(100)
                pages[kind] = (pg, pg.query_selector_all(".bd-page"))
            pg, els = pages[kind]
            if k > len(els):
                sys.exit(f"[실패] {pick['id']} — {kind} 는 {len(els)}쪽인데 {k}쪽을 찍으라고 했다(picks.py shots)")
            png = os.path.join(tmp, f"{kind}-{k:02d}.png")
            els[k - 1].screenshot(path=png)
            out.append((png, None))
        br.close()
    return out


def copy_logos():
    """선택창 머리의 회사 로고 — brand/hct 에서 가져와 높이 56px 로 줄인다(밝은 · 어두운 화면)."""
    from PIL import Image
    for src, dst in (("hct-logo-color.png", "logo-color.png"), ("hct-logo-white.png", "logo-white.png")):
        im = Image.open(os.path.join(ROOT, "brand", "hct", src))
        w, h = im.size
        im = im.resize((round(w * 56 / h), 56), Image.LANCZOS)
        im.save(os.path.join(PICKER, dst), optimize=True)


def write_catalog():
    html = open(INDEX, encoding="utf-8").read()
    if not BLOCK.search(html):
        sys.exit("index.html 에 <script type=\"application/json\" id=\"hct-catalog\"> 블록이 없다")
    new = BLOCK.sub(lambda m: m.group(1) + catalog_json() + m.group(3), html, count=1)
    if new != html:
        open(INDEX, "w", encoding="utf-8", newline="\n").write(new)
    return new != html


def check():
    """목록 블록이 picks.py 와 같은지 · 이미지가 다 있는지 · 남는 이미지가 없는지. 실패 목록."""
    fails = []
    html = open(INDEX, encoding="utf-8").read()
    m = BLOCK.search(html)
    if not m:
        fails.append("index.html 에 목록 블록이 없다")
    elif m.group(2) != catalog_json():
        fails.append("index.html 목록이 picks.py 와 다르다 — python3 scripts/build_picker.py --list-only")
    want = set()
    for p in P.PICKS:
        for i in range(1, len(p["shots"]) + 1):
            want.add(f"{p['id']}-{i}.webp")
    have = {os.path.basename(f) for f in glob.glob(os.path.join(IMG, "*.webp"))}
    if want - have:
        fails.append("미리보기 없음 — " + ", ".join(sorted(want - have)) + " — python3 scripts/build_picker.py")
    for logo in ("logo-color.png", "logo-white.png"):
        if not os.path.isfile(os.path.join(PICKER, logo)):
            fails.append(f"로고 없음 — assets/picker/{logo} — python3 scripts/build_picker.py")
    if have - want:
        fails.append("쓰지 않는 미리보기 — " + ", ".join(sorted(have - want)))
    return fails


def main():
    ap = argparse.ArgumentParser(description="양식 선택판 미리보기 · 목록")
    ap.add_argument("--list-only", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--only", help="쉼표로 양식 id")
    a = ap.parse_args()
    if a.check:
        fails = check()
        for f in fails:
            print("실패  " + f)
        print(f"양식 {len(P.PICKS)}종 · " + ("일치" if not fails else f"어긋남 {len(fails)}건"))
        sys.exit(1 if fails else 0)
    if not a.list_only:
        only = set(a.only.split(",")) if a.only else None
        os.makedirs(IMG, exist_ok=True)
        for pick in P.PICKS:
            if only and pick["id"] not in only:
                continue
            with tempfile.TemporaryDirectory() as tmp:
                shots = shoot_deck(pick, tmp) if pick["purpose"] == "present" else shoot_other(pick, tmp)
                for old in glob.glob(os.path.join(IMG, f"{pick['id']}-*.webp")):
                    os.remove(old)
                for i, (png, crop) in enumerate(shots, 1):
                    to_webp(png, os.path.join(IMG, f"{pick['id']}-{i}.webp"), crop)
                kb = sum(os.path.getsize(f) for f in glob.glob(os.path.join(IMG, f"{pick['id']}-*.webp"))) // 1024
                print(f"  {pick['id']:13} {len(shots)}장 · {kb}KB")
        # 목록에서 빠진 양식의 이미지는 지운다
        ids = {p["id"] for p in P.PICKS}
        for f in glob.glob(os.path.join(IMG, "*.webp")):
            if os.path.basename(f).rsplit("-", 1)[0] not in ids:
                os.remove(f)
    if not a.list_only:
        copy_logos()
    changed = write_catalog()
    total = sum(os.path.getsize(f) for f in glob.glob(os.path.join(IMG, "*.webp"))) // 1024
    print(f"양식 {len(P.PICKS)}종 · 목록 {'갱신' if changed else '그대로'} · 미리보기 합계 {total}KB")
    fails = check()
    for f in fails:
        print("실패  " + f)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
