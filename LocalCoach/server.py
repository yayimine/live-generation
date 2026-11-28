"""Local coach with loopback HTTP and stdio transports. Load weights from disk."""
import argparse
import json
import os
import queue
import sys
import threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from inkling_judge import request_rating


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inkling-port", required=True, type=int)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--stdio", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.inkling_port <= 65535:
        parser.error("--inkling-port must be between 1 and 65535")
    if args.stdio:
        replies = sys.stdout
        sys.stdout = sys.stderr
        requests = queue.Queue(maxsize=1)

        def read_requests():
            for line in sys.stdin:
                requests.put(line)
            # The player closes stdin on exit, even if it was terminated.
            os._exit(0)

        threading.Thread(target=read_requests, daemon=True).start()
    source, device = "Inkling 2 Mini (image + text)", "local llama.cpp"

    def review(payload):
        if not isinstance(payload, dict):
            raise ValueError("Expected a replay JSON object.")
        run = payload.get("run", payload)
        if not isinstance(run, dict) or not all(key in run for key in ("inputs", "hits", "level", "duration", "completed")):
            raise ValueError("Missing gameplay data.")
        return request_rating(run, payload.get("imagePng"), args.inkling_port,
                              payload.get("generateLevel") is True)

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, value):
            body = json.dumps(value, allow_nan=False).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_GET(self):
            self.reply(200 if self.path == '/health' else 404, {'source': source, 'device': device})

        def do_POST(self):
            if self.path != '/review':
                return self.reply(404, {'error': 'unknown route'})
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 4_000_000:
                    raise ValueError('invalid payload size')
                run = json.loads(self.rfile.read(size))
                self.reply(200, review(run))
            except (ValueError, KeyError, TypeError, AttributeError) as error:
                self.reply(422, {'error': str(error)})
            except Exception as error:
                self.reply(500, {'error': str(error)})

    if args.stdio:
        print(json.dumps({'ready': True}), file=replies, flush=True)
        while True:
            try:
                result = review(json.loads(requests.get()))
            except Exception as error:
                result = {'error': str(error)}
            print(json.dumps(result, allow_nan=False), file=replies, flush=True)

    print(f'Coach ready: http://127.0.0.1:{args.port} | {source} | {device}', flush=True)
    HTTPServer(('127.0.0.1', args.port), Handler).serve_forever()

if __name__ == '__main__':
    main()
