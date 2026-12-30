"""Immutable local word collections and import adapters."""
import hashlib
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


def opened(db, uid):
    require(isinstance(uid, str))
    row = db.execute('SELECT name,body FROM collections WHERE id=?', (uid,)).fetchone()
    require(row, 'Collection not found.')
    return collection(row[0], json.loads(row[1]))[0]


def insert(db, item, body):
    name = item['name']
    uid = uuid4().hex
    try:
        db.execute('INSERT INTO collections VALUES (?,?,?,?,?)',
                   (uid, name, name.casefold(), len(item['rows']), body))
    except sqlite3.IntegrityError:
        raise ValueError(f'Choose a different library name. Already saved: {name}') from None
    return dict(id=uid, name=name)


def author(db, request):
    fields(request, 'action name base entry')
    entry = request['entry']
    fields(entry, ' '.join(FIELDS))
    row, = validate([entry])
    require(all(row[k] for k in ('gloss', 'language', 'topic')),
            'Enter an intended meaning, language and topic.')
    rows = [] if request['base'] is None else opened(db, request['base'])['rows']
    require(not any(r['word'].casefold() == row['word'].casefold() and
                    r['language'].casefold() == row['language'].casefold() for r in rows),
            'That word already exists in this language.')
    return insert(db, *collection(request['name'], rows + [row]))


def compact(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def archive(items):
    require(1 <= len(items) <= 100, 'Back up 1–100 collections. Try a single collection.')
    payload = dict(version=1, collections=items)
    raw = compact(payload).encode()
    require(len(raw) <= 3_800_000, 'Library exceeds 3.8 MB. Back up collections separately.')
    return dict(library=payload, sha256=hashlib.sha256(raw).hexdigest())


def export_library(db, request):
    fields(request, 'action id')
    if request['id'] is not None:
        return compact(archive([opened(db, request['id'])]))
    items = []
    size = 0
    for name, body in db.execute('SELECT name,body FROM collections ORDER BY key LIMIT 101'):
        size += len(body.encode())
        require(size <= 3_800_000, 'Library exceeds 3.8 MB. Back up collections separately.')
        items.append(collection(name, json.loads(body))[0])
    return compact(archive(items))


def import_library(db, request):
    fields(request, 'action archive prefix')
    envelope = request['archive']
    fields(envelope, 'library sha256')
    payload = envelope['library']
    fields(payload, 'version collections')
    items = payload['collections']
    require(type(payload['version']) is int and payload['version'] == 1 and isinstance(items, list),
            'Expected version 1 library backup.')
    require(archive(items)['sha256'] == envelope['sha256'], 'Library checksum mismatch.')
    prefix = clean(request['prefix'], 60)
    for item in items:
        fields(item, 'name rows')
        original, body = collection(item['name'], item['rows'])
        require(original == item, 'Expected exact normalized library records.')
        if prefix:
            original['name'] = clean(prefix + ' ' + original['name'], 60)
        insert(db, original, body)
    return dict(count=len(items))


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
            return opened(db, request['id'])
        if action == 'author':
            return author(db, request)
        if action == 'backup':
            return export_library(db, request)
        if action == 'restore':
            return import_library(db, request)
        require(action == 'store')
        return insert(db, item, body)
