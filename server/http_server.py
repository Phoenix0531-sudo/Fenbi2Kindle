import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
import time
import tomllib
from urllib.parse import urlsplit, parse_qs

from adapters.input.sendinput import Inputs
from adapters.screen.printwindow import Window
from adapters.store.sqlite import SQLite
from adapters.vision.multimodal import Vision
from application.start_session import Practice

ROOT = Path(__file__).resolve().parents[1]
MODULES = ['政治理论','常识判断','言语理解与表达','数量关系','判断推理','资料分析']


def main():
    cfg = tomllib.loads((ROOT/'config.toml').read_text('utf8'))
    window = Window(tomllib.loads((ROOT/'adapters/uimap/uimap.toml').read_text('utf8')))
    vision = Vision(cfg['vision'], window.layout)
    data = ROOT/'data'
    logs = data/'logs'
    logs.mkdir(exist_ok=True, parents=True)
    store = SQLite(data/'fenbi2kindle.db')
    app = Practice(window, Inputs(window), vision, store)
    lock = Lock()
    host = cfg['server']['host']
    port = cfg['server']['port']
    authority = f'{host}:{port}'

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urlsplit(self.path)
            p = {k:v[0] for k,v in parse_qs(parsed.query).items()}
            start = time.monotonic()
            status, mime = 200, 'application/json; charset=utf-8'
            try:
                if self.client_address[0] not in (host,cfg['server']['client']) or self.headers.get('Host') != authority:
                    raise ValueError('客户端地址不符')
                if parsed.path in ('/select','/answer') and self.headers.get('X-Fenbi-Request') != '1':
                    raise ValueError('请从练习页面操作')
                with lock:
                    match parsed.path:
                        case '/':
                            mime = 'text/html; charset=utf-8'
                            body = (ROOT/'web/index.html').read_bytes()
                        case '/modules':
                            body = MODULES
                        case '/paper':
                            body = store.load()
                        case '/select' if p.get('module') == MODULES[0]:
                            window.ready(True)
                            body = dict(app.select(), ok=True)
                        case '/answer' if p.get('q') == '1':
                            body = dict(app.sync(int(p['seq']),p['c']), ok=True)
                        case '/screenshot' if vision.failed_image:
                            mime, body = 'image/png', vision.failed_image
                        case _:
                            status, body = 404, {'error':'请求不存在'}
            except Exception as exc:
                status, body = 409, dict(error=str(exc), image=vision.failed_image is not None)
            if not isinstance(body,bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
            record = dict(ts=time.time(), seq=p.get('seq'), action=parsed.path, params=p,
                          screenshot=None, result=status, duration_ms=round((time.monotonic()-start)*1000))
            with (logs/time.strftime('%Y-%m-%d.jsonl')).open('a', encoding='utf8') as out:
                out.write(json.dumps(record, ensure_ascii=False)+'\n')
            self.send_response(status)
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    ThreadingHTTPServer((host,port),Handler).serve_forever()


if __name__ == '__main__':
    main()
