"""Immutable local word collections and import adapters."""
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from .catalog import FIELDS, clean, validate
from .projects import fields, require, storage


def collection(name, records):
    name = clean(name, 60)
    require(name, 'Enter a copy name.')
    rows = validate(records)
    body = json.dumps(rows, ensure_ascii=False, separators=(',', ':'))
    require(len(body.encode()) <= 3_600_000, 'Collection exceeds 3.6 MB.')
    return dict(name=name, rows=rows), body


def sqlite_import(request):
    schema = request['action'] == 'schema'
    fields(request, 'action file' if schema else 'action file table mapping')
    require(isinstance(request['file'], str) and len(request['file']) <= 2666668,
            'SQLite file exceeds 2 MB.')
    if not schema:
        mapping = request['mapping']
        require(isinstance(mapping, dict) and 'word' in mapping and mapping.keys() <= set(FIELDS)
                and all(isinstance(c, str) for c in mapping.values()), 'Map the word column.')
    try:
        proc = subprocess.run([sys.executable, '-I', '-S', str(Path(__file__).with_name('sqlite_reader.py'))],
                              input=json.dumps(request).encode(), stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, timeout=4)
        require(proc.returncode == 0, 'SQLite reader failed. Try a CSV export.')
        result = json.loads(proc.stdout)
    except subprocess.TimeoutExpired:
        raise ValueError('SQLite import exceeded four seconds. Try a smaller export.') from None
    if 'error' in result:
        raise ValueError(result['error'])
    return result['value'] if schema else collection('Preview', result['value'])[0]['rows']


def library(request):
    action = request['action']
    if action in ('schema', 'extract'):
        return sqlite_import(request)
    if action in ('copy', 'store'):
        fields(request, 'action name rows')
        item, body = collection(request['name'], request['rows'])
        if action == 'copy':
            return item
    with closing(storage()) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS collections (id TEXT PRIMARY KEY, name TEXT, '
                   'key TEXT UNIQUE, size INTEGER, body TEXT)')
        if action == 'list':
            return [dict(id=i, name=n, size=s) for i, n, s in
                    db.execute('SELECT id,name,size FROM collections ORDER BY key')]
        if action == 'open':
            require(isinstance(request['id'], str))
            row = db.execute('SELECT name,body FROM collections WHERE id=?', (request['id'],)).fetchone()
            require(row, 'Collection not found.')
            return collection(row[0], json.loads(row[1]))[0]
        require(action == 'store')
        name = item['name']
        uid = uuid4().hex
        try:
            db.execute('INSERT INTO collections VALUES (?,?,?,?,?)',
                       (uid, name, name.casefold(), len(item['rows']), body))
        except sqlite3.IntegrityError:
            raise ValueError('Choose a different library name.') from None
        return dict(id=uid, name=name)
