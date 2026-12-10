"""양식 선택판 — `hct.py pick`. 사용자의 PC 브라우저에 선택창을 띄우고 고른 결과를 JSON 으로 돌려준다.

    hct.py pick                     # 창을 띄우고 고를 때까지 기다린다(기본 15분) → 결과 JSON
    hct.py pick --start             # 창만 띄우고 바로 돌아온다 → {"status":"waiting","resultFile":…}
    hct.py pick --result <파일> [--wait 초]   # --start 의 결과를 읽는다(기다릴 초 · 기본 0)
    hct.py pick --list              # 양식 목록 JSON — 화면이 없는 곳에서 글로 묻는 데 쓴다
    hct.py pick --no-open           # 창을 열지 않고 주소만 알린다(직접 열거나 시험할 때)

표준 출력은 JSON 하나. status 는 selected · cancelled · waiting · expired · no-display.
종료 코드 0 고름(또는 --start · --result 의 정상 응답) · 1 고르지 않고 닫음 · 4 화면 없음 · 시간 초과.

안전
  · 127.0.0.1 에만 묶는다 — 다른 PC 에서 닿지 않는다.
  · 주소에 한 번 쓰는 토큰을 싣고, 저장 요청은 그 토큰이 맞을 때만 받는다(다른 웹 페이지가 끼어들지 못하게).
  · assets/ 안 선택창 · 글꼴 · 디자인 파일만 내준다. 요청 크기 상한 64KB. 고르거나 시간이 다 되면 스스로 끝난다.
  · 인터넷에 아무것도 보내지 않는다.
"""
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
ASSETS = os.path.join(SKILL, "assets")
sys.path.insert(0, HERE)
import picks as P  # noqa: E402

SERVE = ("picker/", "fonts/", "hct-web.css")      # 내주는 것 — 이 밖은 404
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".webp": "image/webp", ".png": "image/png", ".woff2": "font/woff2", ".json": "application/json"}
MAX_BODY = 64 * 1024
TIMEOUT = 900
EXIT = {"selected": 0, "waiting": 0, "cancelled": 1, "expired": 4, "no-display": 4}


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=1))
    return EXIT.get(obj.get("status"), 0)


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def clean(sel):
    """화면에서 온 선택을 목록과 대조해 정리한다 — 목록에 없는 양식 · 형식은 받지 않는다."""
    if not isinstance(sel, dict):
        raise ValueError("selection 이 없다")
    p = P.by_id(str(sel.get("id", "")))
    if not p:
        raise ValueError("모르는 양식")
    fmts = [f for f in sel.get("formats") or [] if f in p["formats"]] or list(p["default"])
    kind = str(sel.get("kind") or "")
    if kind not in P.kinds_of(p):            # 묶은 카드(긴 문서)는 고른 종류, 아니면 카드의 종류
        kind = p["kind"]
    kname = next((k["name"] for k in p.get("kinds") or [] if k["kind"] == kind), None)
    txt = lambda k, n: str(sel.get(k) or "").strip()[:n]
    aud = txt("audience", 40)
    return {"id": p["id"], "name": p["name"] + (f" — {kname}" if kname else ""), "group": p["group"],
            "purpose": p["purpose"], "kind": kind,
            "style": p.get("style"), "title": txt("title", 200), "audience": aud if aud in P.AUDIENCES else P.AUDIENCES[0],
            "length": txt("length", 40) or p["pages"], "formats": fmts, "memo": txt("memo", 2000)}


def next_steps(sel):
    """고른 양식으로 무엇을 부르는지 — 에이전트가 그대로 따른다."""
    d = "decks-out/<보고서 이름>"
    if sel["purpose"] == "present":
        new = f"python3 <스킬>/scripts/hct.py new present {d}" + (f" --style {sel['style']}" if sel.get("style") and sel["style"] != "h" else "")
        guide = "DESIGN.md 를 읽고 deck.yaml · slides.html 의 견본 내용을 실제 내용으로 바꾼다(본문만 쓴다 — 틀은 빌드가 단다)"
    else:
        new = f"python3 <스킬>/scripts/hct.py new {sel['purpose']} {d} --kind {sel['kind']}"
        guide = "만든 HTML 의 견본 문구 · 수치 · 부서명을 실제 내용으로 모두 바꾼다"
    return [new, guide, f"python3 <스킬>/scripts/hct.py build {d} --formats {','.join(sel['formats'])}"]


def result(status, sel=None, **kw):
    out = {"status": status}
    if sel:
        out["selection"] = sel
        out["next"] = next_steps(sel)
    out.update(kw)
    return out


def has_display():
    if os.environ.get("HCT_PICK_NO_BROWSER"):
        return False
    if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return "microsoft" in open("/proc/version").read().lower() if os.path.exists("/proc/version") else False  # WSL 은 Windows 브라우저를 연다
    return True


class Picker:
    def __init__(self, result_file, timeout):
        self.token = secrets.token_urlsafe(18)
        self.result_file = result_file
        self.timeout = timeout
        self.done = threading.Event()
        self.outcome = None
        picker = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):   # 진행 기록은 표준 출력을 더럽히지 않는다
                pass

            def _send(self, code, body, ctype="application/json"):
                data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                path = unquote(urlparse(self.path).path).lstrip("/")
                if path in ("", "picker", "picker/"):
                    path = "picker/index.html"
                full = os.path.realpath(os.path.join(ASSETS, path))
                inside = full.startswith(os.path.realpath(ASSETS) + os.sep)
                if not inside or not any(path == s or (s.endswith("/") and path.startswith(s)) for s in SERVE) \
                        or not os.path.isfile(full):
                    return self._send(404, {"error": "not found"})
                ext = os.path.splitext(full)[1].lower()
                with open(full, "rb") as f:
                    self._send(200, f.read(), TYPES.get(ext, "application/octet-stream"))

            def do_POST(self):
                route = urlparse(self.path).path
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_BODY:
                    return self._send(413, {"error": "too large"})
                try:
                    body = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                except ValueError:
                    return self._send(400, {"error": "bad json"})
                if not secrets.compare_digest(str(body.get("token", "")), picker.token):
                    return self._send(403, {"error": "token"})
                if route == "/api/select":
                    try:
                        sel = clean(body.get("selection"))
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                    picker.finish(result("selected", sel))
                    return self._send(200, {"ok": True})
                if route == "/api/cancel":
                    picker.finish(result("cancelled"))
                    return self._send(200, {"ok": True})
                return self._send(404, {"error": "not found"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/picker/index.html?t={self.token}"

    def finish(self, outcome):
        if self.done.is_set():
            return
        self.outcome = outcome
        if self.result_file:
            write_json(self.result_file, outcome)
        self.done.set()

    def run(self):
        t = threading.Thread(target=self.server.serve_forever, daemon=True)
        t.start()
        if not self.done.wait(self.timeout):
            self.finish(result("expired", message=(f"{self.timeout // 60}분" if self.timeout >= 60 else f"{self.timeout}초") + " 동안 고르지 않았다"))
        time.sleep(0.6)                  # 완료 화면이 응답을 받을 틈
        self.server.shutdown()
        return self.outcome


def default_result_file():
    return os.path.join(tempfile.gettempdir(), f"hct-pick-{os.getpid()}-{secrets.token_hex(4)}.json")


def cmd_pick(a):
    if a.list:
        return emit({"status": "list", **P.catalog(),
                     "howto": "화면이 없으면 groups · picks 의 name · summary · fits · pages 를 사용자에게 보이고 id 하나와 "
                              "제목 · 대상 · 형식을 글로 받는다"})
    if a.result:
        deadline = time.time() + max(0, a.wait or 0)
        while True:
            if os.path.isfile(a.result):
                try:
                    obj = json.load(open(a.result, encoding="utf-8"))
                except ValueError:
                    obj = None
                if obj and obj.get("status") != "waiting":
                    return emit(obj)
                if obj and obj.get("pid") and not _alive(obj["pid"]):
                    return emit(result("expired", message="선택창이 닫혔다(고르지 않음)"))
            elif not a.wait:
                return emit({"status": "expired", "message": f"결과 파일이 없다: {a.result}"})
            if time.time() >= deadline:
                return emit({"status": "waiting", "resultFile": a.result,
                             "message": "아직 고르지 않았다 — 잠시 뒤 같은 명령을 다시 부른다"})
            time.sleep(1)

    if not a.no_open and not has_display():
        return emit(result("no-display", message="이 환경에는 화면(브라우저)이 없다 — `hct.py pick --list` 로 목록을 받아 "
                                                 "사용자에게 글로 묻는다", list="hct.py pick --list"))

    if a.start:                          # 창을 띄운 채 바로 돌아온다 — 서버는 따로 돈다
        rf = os.path.abspath(a.result_file or default_result_file())
        cmd = [sys.executable, os.path.join(HERE, "hct.py"), "pick", "--serve", "--result-file", rf,
               "--timeout", str(a.timeout)] + (["--no-open"] if a.no_open else [])
        kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if os.name == "nt":
            kw["creationflags"] = 0x00000008 | 0x00000200        # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        else:
            kw["start_new_session"] = True
        subprocess.Popen(cmd, **kw)
        for _ in range(100):             # 서버가 주소를 적을 때까지(최대 10초)
            if os.path.isfile(rf):
                try:
                    obj = json.load(open(rf, encoding="utf-8"))
                    return emit(obj)
                except ValueError:
                    pass
            time.sleep(0.1)
        return emit({"status": "expired", "message": "선택창 서버가 뜨지 않았다"})

    pk = Picker(a.result_file, a.timeout)
    if a.serve and a.result_file:        # --start 가 띄운 자식 — 기다리는 동안의 상태를 파일에 남긴다
        write_json(a.result_file, {"status": "waiting", "url": pk.url, "resultFile": a.result_file, "pid": os.getpid(),
                                   "message": "사용자가 고르는 중 — `hct.py pick --result <resultFile> --wait 60` 으로 결과를 읽는다"})
    print(f"선택창: {pk.url}", file=sys.stderr)
    if not a.no_open:
        try:
            webbrowser.open(pk.url)
        except Exception:
            pass
    out = pk.run()
    if a.serve:
        return 0
    return emit(out)


def _alive(pid):
    try:
        if os.name == "nt":
            r = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}", "/NH"], capture_output=True, text=True)
            return str(pid) in r.stdout
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


def add_parser(sub):
    s = sub.add_parser("pick", help="양식 선택판 — 브라우저에 미리보기 창을 띄워 양식을 고르게 한다")
    s.add_argument("--list", action="store_true", help="양식 목록 JSON(화면이 없는 곳)")
    s.add_argument("--start", action="store_true", help="창만 띄우고 바로 돌아온다 — 결과는 --result 로")
    s.add_argument("--result", help="--start 가 알려 준 resultFile 을 읽는다")
    s.add_argument("--wait", type=int, default=0, help="--result 에서 기다릴 초")
    s.add_argument("--no-open", action="store_true", help="브라우저를 열지 않고 주소만 알린다")
    s.add_argument("--timeout", type=int, default=TIMEOUT, help="고를 때까지 기다릴 초(기본 900)")
    s.add_argument("--result-file", help=argparse_hidden())
    s.add_argument("--serve", action="store_true", help=argparse_hidden())
    return cmd_pick


def argparse_hidden():
    import argparse
    return argparse.SUPPRESS
