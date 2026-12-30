import csv
import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from .catalog import clean, demos, parse
from .engine import run
from .library import library
from .rules import Rules
from .projects import backup, project, restore

busy = Lock()
assets = {'/library.js': ('library.js', 'text/javascript'),
          '/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
          '/style.css': ('style.css', 'text/css')}


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError('Duplicate JSON fields.')
    return record


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, *args):
        pass

    def reply(self, body, status=200, mime='application/json'):
        if mime == 'application/json':
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'")
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(body)

    def valid_host(self):
        return self.headers.get('Host') == f'127.0.0.1:{self.server.server_port}'

    def do_GET(self):
        if not self.valid_host():
            return self.reply({}, 403)
        if self.path == '/demo':
            return self.reply(demos())
        if self.path not in assets:
            return self.reply({}, 404)
        file, mime = assets[self.path]
        self.reply(Path(__file__).with_name(file).read_bytes(), mime=mime)

    def do_POST(self):
        if (not self.valid_host() or self.headers.get('Content-Type') != 'application/json'
                or self.headers.get('Origin') != 'http://' + self.headers['Host']):
            return self.reply({}, 403)
        if self.path not in ('/library', '/parse', '/run', '/rules', '/project', '/backup', '/restore'):
            return self.reply({}, 404)
        try:
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 4000000:
                return self.reply(dict(error='Request exceeds 4 MB. Select fewer rows.'), 413)
            data = json.loads(self.rfile.read(size), object_pairs_hook=unique_fields)
            with busy:
                if self.path == '/project':
                    answer = project(data)
                elif self.path == '/library':
                    answer = library(data)
                elif self.path == '/rules':
                    Rules(data)
                    answer = {}
                elif self.path == '/backup':
                    answer = backup(data)
                elif self.path == '/restore':
                    answer = restore(data)
                elif self.path == '/parse':
                    name = clean(data['title'], 60)
                    if not name:
                        raise ValueError('Enter a collection name.')
                    answer = dict(name=name, rows=parse(data))
                else:
                    answer = run(data)
            self.reply(answer)
        except (sqlite3.Error, OSError):
            self.reply(dict(error='Local storage unavailable. Check the directory or export a backup.'), 503)
        except (ValueError, csv.Error) as exc:
            self.reply(dict(error=str(exc)), 400)
        except (TypeError, KeyError, AttributeError, RecursionError, OverflowError):
            self.reply(dict(error='Invalid input format.'), 400)


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1', 8765), Handler) as server:
        print('Open http://127.0.0.1:8765 • Ctrl+C stops the workshop', flush=True)
        server.serve_forever()
