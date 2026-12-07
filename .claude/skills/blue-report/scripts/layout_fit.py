#!/usr/bin/env python3
"""본문 균형 측정 · 자동 밀도 보정 — 덱을 실제로 그려 보고 장마다 배치를 정한다.

왜 프로그램이 하나
    빈자리를 채우는 장치(.bl-mid 세로 가운데 · .bl-fill 늘리기 · .bl-sl--dense)는 이미 있었다. 그런데 그것을
    붙이는 판단을 본문을 쓰는 AI 에 맡기니, 모델에 따라 본문이 위에 몰리고 아래 3분의 1이 비는 덱이 나왔다.
    크기 · 여백 · 넘침은 눈대중이 아니라 측정의 문제다 — 그려 보고 재서 고른다.

무엇을 재나 (MEASURE_JS — check_live.py 31번과 build_deck.py 가 같은 것을 쓴다)
    장마다 본문 칸(.bl-bd)에서 제목 · 리드 · 눈썹(머리 묶음) 아래 남는 높이를 「쓸 수 있는 높이」로 본다.
    그 안에서 실제로 보이는 것의 경계 — 글자를 가진 잎 요소, 그림(img · svg · canvas), 바탕이나 테두리가 칠해진
    상자 — 만 모은다. 빈 컨테이너 높이 · 워터마크 · 로고 · 숨긴 요소 · 고르지 않은 장면 판은 세지 않는다.
        점유율 = 본문 경계 높이 / 쓸 수 있는 높이   위 빈자리 · 아래 빈자리 · 넘침(px)
    표지 · 목차 · 장 간지 · 마무리 · 부록 간지 · 가운데 정렬 장(.bl-bd--center) · data-fit="off" 장은 의도한 여백이라 재지 않는다.

어떻게 고르나 (fit)
    장마다 후보를 그 자리에서 바꿔 끼워 다시 잰다 — 밀도 tight · close · (보통) · open · airy
    × 세로 배치 (그대로) · mid(가운데) · fill · fill2(표 행 높이 · 목록 간격 · 카드 높이를 목표 높이까지).
    넘치면 탈락, 남은 후보 가운데 점유율이 목표 띠(TARGET)에 가장 가깝고 위아래가 고른 것, 같으면 덜 바꾼 것.
    같은 입력이면 같은 결과다(무작위 없음). 고른 값은 <section data-fit> 으로 정적으로 박는다 — 열 때 다시 계산하지 않는다.
    바꾸는 것은 본문 쪽 변수뿐이다(blue-live.css 「자동 밀도 · 배치」) — 제목 크기 · 자리, 머리띠 · 꼬리띠 · 로고는 그대로.
    내용을 지우거나 고치지 않는다. 가장 빽빽하게 해도 넘치면 그대로 두고 「장을 나눌 것」으로 알린다 — 의미 단위로
    나누는 것은 본문을 쓴 쪽의 몫이다.

    python3 layout_fit.py report decks-out/보고서.html        # 장마다 점유율 · 빈자리 표
    python3 layout_fit.py fit decks-out/보고서.html           # 고르고 파일에 박는다(build_deck.py 가 부른다)
"""
import argparse
import json
import os
import pathlib
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

VIEW = (1600, 900)                 # 16:9 — rem 이 화면을 따르므로 1920×1080 과 같은 배치
TARGET = (0.70, 0.88)              # 점유율 목표 띠 — 하한 아래면 키우고, 상한은 「이만큼 차면 충분」의 뜻(꽉 찬 장은 벌하지 않음)
WARN_OCC = 0.60                    # 이 아래면 check_live 가 주의
WARN_GAP = 0.25                    # 아래 빈자리가 쓸 수 있는 높이의 이 비율을 넘으면 주의
DENSITY = ["tight", "close", "", "open", "airy"]
COST = {"": 0, "close": 1, "open": 1, "tight": 2, "airy": 2}
SHAPE = {"": 0, "mid": 1, "fill": 1, "fill2": 2}   # 세로 배치 후보와 그 비용(덜 바꾼 것을 고른다)
MAX_SECONDS = 60                   # 보정 전체 상한 — 넘으면 그때까지 고른 것만 박는다
SKIP_KINDS = ("bl-sl--cover", "bl-sl--chapter", "bl-sl--apxdiv", "bl-sl--closing", "bl-sl--panel", "bl-sl--panel-l")

MEASURE_JS = r"""(SKIP) => {
  const HEAD = '.bl-title, .bl-lede, .bl-eyebrow, .bl-kicker, .bl-tag, .bl-gist-h';
  const faded = (el, s) => { for (let e = el; e && e !== s; e = e.parentElement) if (getComputedStyle(e).opacity === '0') return true; return false; };
  const painted = cs => {
    const bg = cs.backgroundColor, bi = cs.backgroundImage;
    const hasBg = (bg && bg !== 'rgba(0, 0, 0, 0)' && !/,\s*0\)$/.test(bg)) || (bi && bi !== 'none');
    const hasBd = ['Top', 'Right', 'Bottom', 'Left'].some(k => parseFloat(cs['border' + k + 'Width']) > 0
                   && cs['border' + k + 'Style'] !== 'none');
    return hasBg || hasBd;
  };
  const out = [];
  document.querySelectorAll('#deck > .bl-sl, main > .bl-sl').forEach((s, k) => {
    const rec = {k: k + 1, id: s.id || '', skip: ''};
    out.push(rec);
    const bd = s.querySelector('.bl-bd');
    if (!bd) { rec.skip = '본문 칸 없음'; return; }
    const kind = SKIP.find(c => s.classList.contains(c));
    if (kind) { rec.skip = kind.replace('bl-sl--', ''); return; }
    if ((s.getAttribute('data-fit') || '').split(/\s+/).includes('off')) { rec.skip = 'data-fit=off'; return; }
    if (bd.classList.contains('bl-bd--center') || s.querySelector('.bl-agenda, .bl-fin')) { rec.skip = '구조 장'; return; }
    const B = bd.getBoundingClientRect(), cs = getComputedStyle(bd);
    const rf = s.querySelector('.bl-rf'), R = s.getBoundingClientRect();
    let top = B.top + parseFloat(cs.paddingTop);
    const bot = Math.min(B.bottom - parseFloat(cs.paddingBottom), rf ? rf.getBoundingClientRect().top : R.bottom);
    const heads = Array.from(bd.children).filter(c => c.matches(HEAD));
    heads.forEach(h => { const r = h.getBoundingClientRect(); if (r.height) top = Math.max(top, r.bottom); });
    let minY = 1e9, maxY = -1e9, over = 0, n = 0;
    bd.querySelectorAll('*').forEach(el => {
      if (heads.some(h => h === el || h.contains(el))) return;
      const st = getComputedStyle(el);
      if (st.display === 'none' || st.visibility === 'hidden' || st.position === 'fixed') return;
      if (el.closest('.br-watermark, .br-mark, .bl-scene:not(.is-cur)')) return;
      if (faded(el, s)) return;
      const r = el.getBoundingClientRect();
      if (r.width < 1 || r.height < 1) return;
      const hasText = Array.from(el.childNodes).some(n => n.nodeType === 3 && n.textContent.trim());
      const pic = /^(IMG|SVG|CANVAS|VIDEO|svg|I)$/.test(el.tagName) && !el.children.length;
      if (!(hasText || pic || painted(st))) return;
      n++; minY = Math.min(minY, r.top); maxY = Math.max(maxY, r.bottom);
      over = Math.max(over, r.bottom - bot, r.right - R.right);
    });
    const avail = bot - top;
    if (!n || avail < 40) { rec.skip = '본문 없음'; return; }
    rec.avail = Math.round(avail); rec.used = Math.round(maxY - minY);
    rec.occ = +((maxY - minY) / avail).toFixed(3);
    rec.gapTop = Math.round(minY - top); rec.gapBottom = Math.round(bot - maxY);
    rec.over = Math.max(0, Math.round(over));
    rec.fit = s.getAttribute('data-fit') || '';
    rec.dense = s.classList.contains('bl-sl--dense');
    rec.hasMid = !!bd.querySelector('.bl-mid, .bl-fill');
  });
  return out;
}"""


def browser():
    from ensure_deps import need_browser
    return need_browser()


def _open(path):
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    br = pw.chromium.launch(executable_path=browser())
    pg = br.new_page(viewport={"width": VIEW[0], "height": VIEW[1]}, reduced_motion="reduce")
    pg.goto(pathlib.Path(path).resolve().as_uri())
    pg.wait_for_timeout(1200)
    # 단계(data-f)를 모두 연 최대 모습으로 잰다 — 발표 중 마지막 단계가 넘치면 안 된다
    pg.evaluate("() => document.querySelectorAll('[data-f]').forEach(e => e.classList.add('is-on', 'is-shown'))")
    return pw, br, pg


def measure(path):
    pw, br, pg = _open(path)
    try:
        return _ints(pg.evaluate(MEASURE_JS, list(SKIP_KINDS)))
    finally:
        br.close(); pw.stop()


def score(r):
    """작을수록 좋다. 넘침은 탈락(무한대)."""
    if r.get("over", 0) > 1:
        return float("inf")
    lo, hi = TARGET
    occ = r["occ"]
    miss = max(0.0, lo - occ)                     # 꽉 찬 것은 벌하지 않는다 — 넘치지만 않으면 된다
    tilt = abs(r["gapBottom"] - r["gapTop"]) / max(r["avail"], 1)
    return miss * 10 + tilt


def fit(path, log=print):
    """장마다 data-fit 을 고르고 파일에 박는다. 반환: (바꾼 장 수, 장별 기록)."""
    t0 = time.time()
    pw, br, pg = _open(path)
    chosen, notes = {}, []
    try:
        base = _ints(pg.evaluate(MEASURE_JS, list(SKIP_KINDS)))
        for r in base:
            if r.get("skip") or r.get("fit"):          # 손으로 단 data-fit 은 존중한다
                continue
            if time.time() - t0 > MAX_SECONDS:
                notes.append(f"{r['k']:02d}장 — 시간 상한({MAX_SECONDS}초)으로 보정하지 않음")
                continue
            # 고칠 장만 고친다 — 넘치거나, 비었거나, 본문이 위에 몰려 아래가 크게 빈 장
            ok = r["over"] <= 1 and r["occ"] >= TARGET[0] and r["gapBottom"] <= WARN_GAP * r["avail"]
            if ok:
                continue
            dens = DENSITY if not r["dense"] else ["tight", "close", ""]
            shapes = [""] if r["hasMid"] else ["", "mid", "fill", "fill2"]
            best, best_key = None, None
            for d in dens:
                for m in shapes:
                    val = " ".join(x for x in (d, m) if x)
                    got = pg.evaluate("""([k, v, SKIP, JS]) => {
                        const s = document.querySelectorAll('#deck > .bl-sl, main > .bl-sl')[k - 1];
                        if (v) s.setAttribute('data-fit', v); else s.removeAttribute('data-fit');
                        return (new Function('return ' + JS))()(SKIP)[k - 1];
                    }""", [r["k"], val, list(SKIP_KINDS), MEASURE_JS])
                    if not got or got.get("skip"):
                        continue
                    got = _ints([got])[0]
                    key = (score(got), COST[d] + SHAPE[m])
                    if best_key is None or key < best_key:
                        best, best_key = (val, got), key
            # 고른 값으로 되돌려 놓는다(다음 장 측정에 영향 없게 — 장끼리는 독립이지만 깔끔하게)
            val, got = best if best else ("", r)
            pg.evaluate("""([k, v]) => { const s = document.querySelectorAll('#deck > .bl-sl, main > .bl-sl')[k - 1];
                           if (v) s.setAttribute('data-fit', v); else s.removeAttribute('data-fit'); }""", [r["k"], val])
            if best_key and best_key[0] == float("inf"):
                notes.append(f"{r['k']:02d}장 {r['id']} — 가장 빽빽하게 해도 {got.get('over', r['over'])}px 넘침 · 장을 나눌 것")
                val = "tight" if r["over"] > 1 else ""
            if val:
                chosen[r["k"]] = val
                log(f"  {r['k']:02d}장 {r['id'] or '':14s} 점유 {r['occ']:.0%} → {got['occ']:.0%} · "
                    f"아래 빈자리 {r['gapBottom']}px → {got['gapBottom']}px · data-fit=\"{val}\"")
    finally:
        br.close(); pw.stop()
    if chosen:
        write(path, chosen)
    for n in notes:
        log("  주의: " + n)
    return len(chosen), notes


SECTION_RE = re.compile(r'<section class="bl-sl\b[^>]*>')


def write(path, chosen):
    """k 번째 장의 여는 태그에 data-fit 을 박는다(이미 있으면 바꾼다)."""
    html = open(path, encoding="utf-8").read()
    k = 0

    def put(m):
        nonlocal k
        k += 1
        tag = m.group(0)
        if k not in chosen:
            return tag
        tag = re.sub(r'\sdata-fit="[^"]*"', "", tag)
        return tag[:-1] + f' data-fit="{chosen[k]}">'
    html = SECTION_RE.sub(put, html)
    open(path, "w", encoding="utf-8").write(html)


def _ints(rows):
    for r in rows:
        for key in ("k", "avail", "used", "gapTop", "gapBottom", "over"):
            if key in r and r[key] is not None:
                r[key] = int(r[key])
    return rows


def table(rows):
    lines = ["장  id              점유   위빈자리 아래빈자리 넘침  data-fit"]
    for r in rows:
        if r.get("skip"):
            lines.append(f"{r['k']:02d}  {r['id'][:14]:14s}  — {r['skip']}")
        else:
            lines.append(f"{r['k']:02d}  {r['id'][:14]:14s}  {r['occ']:4.0%}  {r['gapTop']:7d}px {r['gapBottom']:7d}px "
                         f"{r['over']:4d}  {r['fit']}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="본문 균형 측정 · 자동 밀도 보정")
    ap.add_argument("cmd", choices=["report", "fit"])
    ap.add_argument("html")
    ap.add_argument("--json", action="store_true", help="측정 결과를 JSON 으로")
    a = ap.parse_args()
    if a.cmd == "report":
        rows = measure(a.html)
        print(json.dumps(rows, ensure_ascii=False, indent=1) if a.json else table(rows))
    else:
        n, notes = fit(a.html)
        print(f"자동 배치 — {n}장 보정" + (f" · 주의 {len(notes)}건" if notes else ""))


if __name__ == "__main__":
    main()
