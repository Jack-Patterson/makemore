"""Versioned local snapshots. File locations are never taken from requests."""
import hashlib
import json
import math
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from .catalog import clean, validate, spelling
from .engine import pairs, shape
from .neural import controls
from .rules import Rules

LIMIT = 3_900_000


def require(ok, message='Invalid project data.'):
    if not ok:
        raise ValueError(message)


def fields(item, names):
    require(isinstance(item, dict) and item.keys() == set(names.split()))


def items(values, limit):
    require(isinstance(values, list) and len(values) <= limit)
    return values


def integer(n, low, high):
    require(type(n) is int and low <= n <= high)


def label(name):
    require(clean(name, 60) == name and name)
    return name


def check_recipe(recipe, books, filters, version):
    bounds = dict(seed=(0, 2147483647), count=(1, 48), min=(1, 24), max=(1, 24),
                  diversity=(0, 100), bias=(0, 100))
    text = 'prefix suffix infix allow ban prefer pattern meaning blocked language topic'
    flags = 'novel fold romanize'
    extra = 'temperature topK ' if version >= 2 else ''
    if version == 3 and 'rules' in recipe:
        extra += 'rules '
        Rules(recipe)
    fields(recipe, extra + 'sources neural ' + text + ' ' + flags + ' ' + ' '.join(bounds))
    for key, limits in bounds.items():
        integer(recipe[key], *limits)
    for key in text.split():
        clean(recipe[key], 120 if key in ('meaning', 'blocked', 'language', 'topic')
              else 24 if key == 'pattern' else 40)
    for key in flags.split():
        require(type(recipe[key]) is bool)
    mode, _, _ = controls(recipe)
    require(version >= 2 or mode != 'sample')
    for key in filters:
        require(recipe[key] in filters[key])
    names = set()
    total = 0
    for source in items(recipe['sources'], 16):
        if 'matched' in source:
            fields(source, 'name weight matched')
        else:
            fields(source, 'name weight')
        name = source['name']
        require(name in books and name not in names)
        if 'matched' in source:
            integer(source['matched'], 0, books[name])
        names.add(name)
        integer(source['weight'], 1, 10)
        total += books[name]
    require(total <= 5000, 'Select at most 5,000 rows per recipe.')
    return names


def snapshot(data):
    fields(data, 'version collections current recipes bookmarks')
    integer(data['version'], 1, 3)
    books, ids = {}, set()
    filters = {'language': {''}, 'topic': {''}}
    for book in items(data['collections'], 16):
        fields(book, 'id name weight rows')
        name, uid = label(book['name']), book['id']
        require(isinstance(uid, str) and len(uid) == 32 and
                all(c in '0123456789abcdef' for c in uid))
        require(name not in books and uid not in ids, 'Duplicate collection name or ID.')
        ids.add(uid)
        integer(book['weight'], 1, 10)
        rows = validate(book['rows'])
        require(rows == book['rows'], 'Invalid collection metadata.')
        books[name] = len(rows)
        for key in filters:
            filters[key].update(row[key] for row in rows)
    require(books, 'A project needs a collection.')
    check_recipe(data['current'], books, filters, data['version'])
    weights = {b['name']: b['weight'] for b in data['collections']}
    require(all(weights[s['name']] == s['weight'] for s in data['current']['sources']))
    names = set()
    for entry in items(data['recipes'], 100):
        fields(entry, 'name recipe')
        name = label(entry['name'])
        require(name not in names, 'Duplicate recipe.')
        names.add(name)
        check_recipe(entry['recipe'], books, filters, data['version'])
    words = set()
    for entry in items(data['bookmarks'], 500):
        fields(entry, 'recipe candidate')
        sources = check_recipe(entry['recipe'], books, filters, data['version'])
        r = entry['candidate']
        rules = Rules(entry['recipe'])
        extra = ' hits' if rules.groups['favor'] else ''
        fields(r, 'word pattern score preferred corpus overlaps' + extra)
        w = r['word']
        require(spelling(w, False) == w and len(w) <= 24 and w not in words)
        if extra:
            require(r['hits'] == rules.hits(w) and all(type(n) is int for n in r['hits'].values()))
        words.add(w)
        require(r['pattern'] == ''.join(map(shape, w)))
        require(type(r['preferred']) is bool and type(r['corpus']) is bool)
        score = r['score']
        require(score is None or type(score) in (float, int) and math.isfinite(score))
        require(isinstance(r['overlaps'], dict) and r['overlaps'].keys() <= sources)
        for shared in r['overlaps'].values():
            require(set(items(shared, 23)) <= pairs(w) and len(shared) == len(set(shared)))
    body = json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    # Leave room for two new controls on all 601 recipes in a full v1 project.
    limit = LIMIT + (20_000 if data['version'] >= 2 else 0)
    require(len(body.encode()) <= limit, f'Project exceeds {limit/1e6:g} MB.')
    return body


def backup(data):
    body = snapshot(data)
    return json.dumps(dict(sha256=hashlib.sha256(body.encode()).hexdigest(), project=data),
                      ensure_ascii=False, separators=(',', ':'))


def restore(envelope):
    fields(envelope, 'sha256 project')
    body = snapshot(envelope['project'])
    require(envelope['sha256'] == hashlib.sha256(body.encode()).hexdigest(),
            'Backup checksum mismatch. The file may have been edited or damaged.')
    return envelope['project']


def storage():
    folder = Path(os.environ.get('MAKEMORE_HOME', Path.home() / '.makemore'))
    require(folder.is_absolute(), 'MAKEMORE_HOME must be an absolute local directory.')
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return sqlite3.connect(folder / 'workshop.sqlite3', timeout=3)


def project(request):
    action = request['action']
    if action == 'save':
        body = snapshot(request['data'])
    with closing(storage()) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, name TEXT, '
                   'key TEXT UNIQUE, revision INTEGER, body TEXT)')
        if action == 'list':
            return [dict(id=i, name=n, revision=r) for i, n, r in
                    db.execute('SELECT id,name,revision FROM projects ORDER BY key')]
        uid = request.get('id')
        require(uid is None or isinstance(uid, str))
        if action == 'open':
            row = db.execute('SELECT name,revision,body FROM projects WHERE id=?', (uid,)).fetchone()
            require(row, 'Project not found.')
            name, rev, raw = row
            data = json.loads(raw)
            snapshot(data)
            return dict(id=uid, name=name, revision=rev, data=data)
        require(action == 'save')
        if uid is None:
            name = label(clean(request['name'], 60))
            uid, rev = uuid4().hex, 1
            try:
                db.execute('INSERT INTO projects VALUES (?,?,?,?,?)',
                           (uid, name, name.casefold(), rev, body))
            except sqlite3.IntegrityError as exc:
                raise ValueError('Choose a different project name.') from exc
        else:
            rev = request['revision']
            integer(rev, 1, 2**53-1)
            result = db.execute('UPDATE projects SET body=?,revision=revision+1 '
                                'WHERE id=? AND revision=?', (body, uid, rev))
            require(result.rowcount, 'Project changed elsewhere. Save as a copy or reopen.')
            rev += 1
            name = db.execute('SELECT name FROM projects WHERE id=?', (uid,)).fetchone()[0]
        return dict(id=uid, name=name, revision=rev)
