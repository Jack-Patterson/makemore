import base64
import json
import hashlib
import os
import sqlite3
import subprocess
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from workshop.library import library


def fixture(path, extra=''):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('CREATE TABLE "Word ""bank""" ("select" TEXT, lang, topic, gloss, provenance, romanization)')
        db.executemany('INSERT INTO "Word ""bank""" VALUES (?,?,?,?,?,?)', [
            ('E\u0301lara','A','Sky','worried','fixture A','elara'),
            ('Zéna','A','Sky','worried','fixture B','zena'),
            ('Vela','A','Sky','calm','fixture C',None),
            ('Mora','B','Sea','worried','fixture D',None),
            ('Nera','A','Sea','worried','fixture E',None),
            ('Kara','B','Sky','worried','fixture F',None)])
        db.execute('CREATE TABLE other (word)')
        db.execute("INSERT INTO other VALUES ('luma')")
        if extra:
            db.execute(extra)


def encoded(path):
    return base64.b64encode(path.read_bytes()).decode()


class Library(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'selected.db'
        patcher = patch.dict(os.environ, MAKEMORE_HOME=temp.name)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_readonly(self):
        fixture(self.path)
        before = hashlib.sha256(self.path.read_bytes()).digest()
        data = encoded(self.path)
        schema = library(dict(action='schema', file=data))
        table = 'Word "bank"'
        self.assertEqual(schema[table][0], 'select')
        mapping = {'language' if c == 'lang' else c:c for c in schema[table][1:]}
        request = dict(action='extract', file=data, table=table, mapping=dict(mapping, word='select'))
        rows = library(request)
        self.assertEqual(rows[0], dict(word='Élara', language='A', topic='Sky', gloss='worried',
                                       provenance='fixture A', romanization='elara'))
        self.assertEqual(rows[2]['romanization'], '')
        for change in [dict(table='bad'), dict(mapping=dict(word='absent')), dict(mapping={}),
                       dict(mapping=dict(word='select', surprise='lang')), dict(path='/tmp')]:
            with self.assertRaises(ValueError):
                library(dict(request, **change))
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).digest(), before)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_unsupported(self):
        for i, sql in enumerate(['CREATE VIEW v AS SELECT * FROM other',
                'CREATE INDEX x ON other(word)',
                'CREATE TRIGGER t AFTER DELETE ON other BEGIN SELECT 1; END',
                'CREATE TABLE g(x, y AS (x))',
                'CREATE VIRTUAL TABLE v USING fts5(x)']):
            path = self.path.with_suffix('.'+str(i))
            try:
                fixture(path, sql)
            except sqlite3.OperationalError as e:
                if 'no such module' in str(e):
                    continue
                raise
            with self.assertRaises(ValueError):
                library(dict(action='schema', file=encoded(path)))
        fixture(self.path)
        raw = self.path.read_bytes()
        for data in [base64.b64encode(raw[:-1024]).decode(),
                     base64.b64encode(raw[:18] + b'\2\2' + raw[20:]).decode(), 'broken', 'a'*2666669, base64.b64encode(b'SQLite format 3\0' + bytes(100)).decode()]:
            with self.assertRaises(ValueError):
                library(dict(action='schema', file=data))
        with patch('workshop.library.subprocess.run', side_effect=subprocess.TimeoutExpired('read',4)):
            with self.assertRaisesRegex(ValueError, 'seconds'):
                library(dict(action='schema', file=''))

    def test_limits(self):
        fixture(self.path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executemany('INSERT INTO other VALUES (?)', [('ala',)]*5000)
        with self.assertRaisesRegex(ValueError, '5,000'):
            library(dict(action='extract', file=encoded(self.path), table='other', mapping=dict(word='word')))

    def test_isolation(self):
        data = dict(action='store', name='Cafe\u0301', rows=[dict(word='Véla', provenance='test')])
        entry = library(data)
        for change in [dict(name='CAFÉ'), dict(name=''), dict(name='X',rows=[]),
                       dict(name='X',rows=[dict(word='n', language=False)])]:
            with self.assertRaises(ValueError):
                library(dict(data, **change))
        self.assertEqual(library(dict(action='list')), [dict(entry, size=1)])
        get = dict(action='open', id=entry['id'])
        item = library(get)
        item['rows'][0]['topic'] = 'Sky'
        library(dict(item, action='store', name='Edited'))
        self.assertEqual(library(get)['rows'][0]['topic'], '')

    def test_author(self):
        entry = dict(word='Ve\u0301la', gloss='worried', topic='Mood', language='Lore',
                     romanization='vela', provenance='=Note')
        data = dict(action='author', name='First', base=None, entry=entry)
        saved = library(data)
        original = dict(entry, word='Véla')
        old = dict(action='open', id=saved['id'])
        data.update(name='Second', base=saved['id'])
        for change in [dict(gloss=' '), dict(language=False), dict(topic='x'*121),
                       dict(word='VÉLA', language='lore'), dict(word='a!'),
                       dict(word='Ola', score=2), dict(word='Ola', romanization='1')]:
            with self.assertRaises(ValueError):
                library(dict(data, entry=dict(entry, **change)))
        added = dict(entry, word='Ola', romanization='')
        second = library(dict(data, entry=added))
        self.assertEqual(library(old)['rows'], [original])
        self.assertEqual(library(dict(action='open', id=second['id']))['rows'], [original, added])

    def test_library_restore_transaction(self):
        from workshop.library import archive
        for name in ['A', 'B']:
            library(dict(action='store', name=name, rows=[dict(word='Rai')]))
        all_items = json.loads(library(dict(action='backup', id=None)))
        restore = dict(action='restore', prefix='Copy', archive=all_items)
        library(dict(action='store', name='copy B', rows=[dict(word='Else')]))
        before = library(dict(action='list'))
        with self.assertRaisesRegex(ValueError, 'different library name'):
            library(restore)
        self.assertEqual(library(dict(action='list')), before)
        entries = all_items['library']['collections']
        for bad in [dict(all_items, sha256='x'), dict(all_items, library=dict(version=True, collections=entries)),
                    archive([entries[0], dict(entries[1], rows=[dict(word='bad!')])]),
                    archive([entries[0], dict(entries[1], rows=[dict(word='MissingFields')])])]:
            with self.assertRaises(ValueError):
                library(dict(restore, archive=bad, prefix='Next'))
            self.assertEqual(library(dict(action='list')), before)
        for items in [[], entries * 51, ['x' * 3800000]]:
            with self.assertRaises(ValueError):
                archive(items)
        self.assertEqual(library(dict(restore, prefix='Next')), dict(count=2))
        final = library(dict(action='list'))
        self.assertEqual(len({r['id'] for r in final}), 5)
        result = json.loads(library(dict(action='backup', id=final[-1]['id'])))
        self.assertEqual(result, archive([dict(entries[1], name='Next B')]))
