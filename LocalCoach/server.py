"""Local coach with loopback HTTP and stdio transports. Load weights from disk."""
import argparse
import json
import sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from game_config import parse_config
from inkling_judge import request_forecast, request_rating
from time_forecast import default_runs, next_arrangement, recent_history, validate_history


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inkling-port", required=True, type=int)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--stdio", action="store_true")
    parser.add_argument("--history-dir", type=Path, action="append")
    args = parser.parse_args()
    if not 1 <= args.inkling_port <= 65535:
        parser.error("--inkling-port must be between 1 and 65535")
    if args.stdio:
        replies = sys.stdout
        sys.stdout = sys.stderr
    source, device = "Inkling 2 Mini (image + text)", "local llama.cpp"
    folders = args.history_dir or default_runs()

    def review(payload):
        if not isinstance(payload, dict):
            raise ValueError("Expected a replay JSON object.")
        run = payload.get("run", payload)
        if "targetLayout" in payload:
            config = parse_config(payload["targetLayout"])
            if config["layout"] != "fixed":
                raise ValueError("A forecast needs a fixed target layout.")
            history = (validate_history(payload["history"]) if "history" in payload else
                       recent_history(run if isinstance(run, dict) and "duration" in run else None, folders))
            return request_forecast(config["level"], config["playerSpeed"], history, args.inkling_port,
                                    timed=payload.get("timed") is True)
        if not isinstance(run, dict) or not all(key in run for key in ("inputs", "hits", "level", "duration", "completed")):
            raise ValueError("Missing gameplay data.")
        if payload.get("predictTime") is True:
            history = recent_history(run, folders)
            level, estimate = next_arrangement(run, history)
            return request_forecast(level, level["playerSpeed"], history, args.inkling_port,
                                    timed=True, local_estimate=estimate)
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
        for line in sys.stdin:
            try:
                result = review(json.loads(line))
            except Exception as error:
                result = {'error': str(error)}
            print(json.dumps(result, allow_nan=False), file=replies, flush=True)
        return

    with HTTPServer(('127.0.0.1', args.port), Handler) as server:
        print(f'Coach ready: http://127.0.0.1:{args.port} | {source} | {device}', flush=True)
        server.serve_forever()

if __name__ == '__main__':
    main()
