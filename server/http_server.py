import json
import os
import subprocess
import time
import tomllib
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from adapters.input.sendinput import Inputs
from adapters.render.kindle_es5 import KindlePage
from adapters.screen.printwindow import Window, find
from adapters.store.sqlite import SQLite
from adapters.vision.multimodal import Vision
from application.load_analysis import Review
from application.start_session import Practice
from domain.rules import parse_submission

ROOT = Path(__file__).resolve().parents[1]
MODULES = ["政治理论", "常识判断", "言语理解与表达", "数量关系", "判断推理", "资料分析"]


def main():
    cfg = tomllib.loads((ROOT / "config.toml").read_text("utf8"))
    window = Window(
        tomllib.loads((ROOT / "adapters/uimap/uimap.toml").read_text("utf8"))
    )
    cfg["vision"]["token"] = os.environ.get(
        "FENBI_VISION_TOKEN", cfg["vision"].get("token", "sk-local")
    )
    vision = Vision(cfg["vision"], window.layout)
    data = ROOT / "data"
    logs = data / "logs"
    logs.mkdir(exist_ok=True, parents=True)
    store = SQLite(data / "fenbi2kindle.db")
    app = Practice(window, Inputs(window), vision, store)
    review = Review(app)
    renderer = KindlePage(ROOT / "web/index.html")
    lock, log_lock = Lock(), Lock()
    job = {"running": False, "error": None}
    host, port = cfg["server"]["host"], cfg["server"]["port"]
    authority = f"{host}:{port}"

    def log(action, params, result, start):
        with log_lock:
            now = time.time()
            screenshots = sorted(logs.glob("*.png"), key=lambda f: f.stat().st_mtime)
            screenshot = None
            if (
                result != 200
                and vision.failed_image
                and action in ("/select", "/submit", "worker")
            ):
                shot = logs / f"{time.time_ns()}.png"
                shot.write_bytes(vision.failed_image)
                screenshot = shot.name
                screenshots.append(shot)
            for shot in screenshots[:-200]:
                shot.unlink(missing_ok=True)
            for old in logs.glob("*.jsonl"):
                if now - old.stat().st_mtime > 30 * 86400:
                    old.unlink(missing_ok=True)
            record = {
                "ts": now,
                "seq": params.get("seq"),
                "action": action,
                "params": params,
                "screenshot": screenshot,
                "result": result,
                "duration_ms": round((time.monotonic() - start) * 1000),
            }
            store.log(store.load().get("id"), record)
            with (logs / time.strftime("%Y-%m-%d.jsonl")).open(
                "a", encoding="utf8"
            ) as out:
                out.write(json.dumps(record, ensure_ascii=False) + "\n")

    def worker(mode):
        start, error = time.monotonic(), None
        try:
            if mode == "select" and not find(None, window.layout["title"]):
                executable = Path(
                    cfg.get("client", {}).get(
                        "executable",
                        r"E:\0_Softwares\FenBi\fenbi-student\fenbi-student.exe",
                    )
                )
                if executable.is_file():
                    subprocess.Popen([str(executable)], cwd=executable.parent)
                    for _ in range(40):
                        if find(None, window.layout["title"]):
                            break
                        time.sleep(0.5)
            window.ready(True)
            if mode == "select":
                app.select(datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8])
            else:
                s = store.load()
                if s["state"] == "SYNCING":
                    s = review.submit(app.sync(s))
                review.analyse(s)
        except Exception as exc:  # noqa: BLE001 - expose worker failures to the Kindle retry screen
            error = str(exc)
        finally:
            with lock:
                job.update(running=False, error=error)
            log(
                "worker",
                {"mode": mode, "seq": store.load().get("seq")},
                error or 200,
                start,
            )

    def launch(mode):
        if not job["running"]:
            job.update(running=True, error=None)
            Thread(target=worker, args=(mode,), daemon=True).start()

    def public(session, full=False):
        keys = (
            "id",
            "state",
            "seq",
            "total",
            "synced_upto",
            "answers",
            "result",
            "analysis_done",
        )
        result = {k: session[k] for k in keys if k in session}
        result.update(job)
        result["synced"] = session.get("synced_upto", 0)
        result["analysis_ready"] = sorted(
            int(k) for k, v in session.get("analyses", {}).items() if v["complete"]
        )
        if full:
            result["questions"] = session.get("questions", [])
        return result

    def route(path, p):
        mime = "application/json; charset=utf-8"
        with lock:
            s = store.load()
            match path:
                case "/":
                    return "text/html; charset=utf-8", renderer.page()
                case "/modules":
                    return mime, MODULES
                case "/paper":
                    return mime, public(s, True)
                case "/result":
                    return mime, public(app.session(p["id"]))
                case "/analysis":
                    s = app.session(p["id"])
                    return mime, s.get("analyses", {}).get(str(int(p["q"])))
                case "/screenshot" if vision.failed_image:
                    return "image/png", vision.failed_image
                case "/select" if p.get("module") == MODULES[0]:
                    if (
                        p.get("new") == "1"
                        and not job["running"]
                        and s.get("state") in ("SUBMITTED", "ANALYZING")
                    ) and p.get("id") == s.get("id"):
                        store.save({"state": "IDLE", "seq": 0, "after_report": True})
                        s = store.load()
                    if not s.get("id") or s["state"] in (
                        "IDLE",
                        "SELECTING",
                        "PRACTICE_READY",
                    ):
                        launch("select")
                    return mime, dict(public(s), ok=True)
                case "/answer":
                    if job["running"]:
                        raise ValueError("粉笔操作进行中，请稍候")
                    s = app.save_answer(p["id"], int(p["seq"]), int(p["q"]), p["c"])
                    return mime, dict(public(s), ok=True)
                case "/submit":
                    s = app.prepare_submit(
                        p["id"], int(p["seq"]), parse_submission(p["a"])
                    )
                    if not s.get("analysis_done"):
                        launch("submit")
                    return mime, dict(public(s), ok=True)
                case _:
                    raise ValueError("请求不存在")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urlsplit(self.path)
            p = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            start = time.monotonic()
            status, mime = 200, "application/json; charset=utf-8"
            try:
                if (
                    self.client_address[0] not in (host, cfg["server"]["client"])
                    or self.headers.get("Host") != authority
                ):
                    raise ValueError("客户端地址不符")
                if (
                    parsed.path in ("/select", "/answer", "/submit")
                    and self.headers.get("X-Fenbi-Request") != "1"
                ):
                    raise ValueError("请从练习页面操作")
                mime, body = route(parsed.path, p)
            except (ValueError, KeyError) as exc:
                status, body = 409, {"error": str(exc)}
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (ConnectionResetError, BrokenPipeError):
                pass
            if parsed.path not in ("/paper", "/result") or status != 200:
                log(parsed.path, p, status, start)

    try:
        window.ready()
    except ValueError as exc:
        job["error"] = str(exc)
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
