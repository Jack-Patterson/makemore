import json
import os
import sqlite3
import unittest
from contextlib import closing
from copy import deepcopy
from tempfile import TemporaryDirectory
from unittest.mock import patch

from workshop.catalog import parse
from workshop.projects import backup, project, restore, snapshot


def example():
    source = dict(name='A', weight=3)
    rows = parse(dict(format='txt', text='Émile', language='French'))
    collection = dict(source, id='a'*32, rows=rows)
    current = dict(sources=[source], seed=7, count=8, min=4, max=7, diversity=20,
                   bias=80, novel=True, romanize=False, fold=False, neural='',
                   prefix='Val', suffix='', infix='', allow='', ban='', prefer='',
                   pattern='', meaning='', blocked='', language='French', topic='')
    return dict(version=1, collections=[collection], current=current, recipes=[], bookmarks=[])


class Projects(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        env = patch.dict(os.environ, MAKEMORE_HOME=self.folder.name)
        env.start()
        self.addCleanup(env.stop)
        self.data = example()
        self.meta = project(dict(action='save', name='Alpha', data=self.data))

    def read(self):
        return project(dict(action='open', id=self.meta['id']))['data']

    def test_conflicts(self):
        with self.assertRaisesRegex(ValueError, 'different'):
            project(dict(action='save', name='ALPHA', data=self.data))
        other = deepcopy(self.data)
        other['current']['seed'] = 2
        update = project(dict(action='save', **self.meta, data=other))
        self.assertEqual(update['revision'], 2)
        with self.assertRaisesRegex(ValueError, 'elsewhere'):
            project(dict(action='save', **self.meta, data=self.data))
        self.assertEqual(self.read(), other)

    def test_failed_write(self):
        with closing(sqlite3.connect(os.path.join(self.folder.name, 'workshop.sqlite3'))) as db:
            db.execute("""CREATE TRIGGER fail AFTER UPDATE ON projects
                          BEGIN SELECT RAISE(ABORT, 'injected failure'); END""")
        original = self.read()
        self.data['current']['seed'] += 1
        with self.assertRaises(sqlite3.IntegrityError):
            project(dict(action='save', **self.meta, data=self.data))
        self.assertEqual(self.read(), original)
        self.assertEqual(project(dict(action='list')), [self.meta])

    def test_isolated_copy(self):
        meta = project(dict(action='save', name='../copy', data=self.data))
        self.assertNotEqual(meta['id'], self.meta['id'])
        self.assertEqual(os.listdir(self.folder.name), ['workshop.sqlite3'])
        self.assertEqual(restore(json.loads(backup(self.data))), self.data)
        with self.assertRaisesRegex(ValueError, 'checksum'):
            restore(json.loads(backup(self.data).replace('Émile', 'Émila')))

    def test_validation(self):
        b = self.data['collections'][0]
        for change in [dict(version=True), dict(version=2), dict(bookmarks=[False]),
                       dict(collections=[b, dict(b, name='B')]),
                       dict(collections=[b, dict(b, id='b'*32)]),
                       dict(current=dict(self.data['current'], seed=True)),
                       dict(current=dict(self.data['current'], sources=[dict(name='B',weight=2)]))]:
            with self.assertRaises(ValueError):
                project(dict(action='save', **self.meta, data=dict(self.data, **change)))
        self.assertEqual(self.read(), self.data)
        with patch('workshop.projects.LIMIT', 10), self.assertRaisesRegex(ValueError, 'MB'):
            snapshot(self.data)

    def test_bad_metadata(self):
        for value in [False, 0, None]:
            for key in ['meaning','gloss','language','topic','source','provenance','romanization']:
                with self.assertRaises(ValueError):
                    parse(dict(format='json', text=json.dumps([{'word':'zena', key:value}])))

    def test_sampling_snapshot(self):
        recipe = dict(self.data['current'], neural='sample', temperature=.7, topK=4)
        data = dict(self.data, version=2, current=recipe)
        self.assertEqual(restore(json.loads(backup(data))), data)
        for change in [dict(temperature=False),dict(topK=-1),dict(neural=True),dict(neural='bad')]:
            with self.assertRaises(ValueError):
                snapshot(dict(data, recipes=[dict(name='test', recipe=dict(recipe, **change))]))
        with self.assertRaises(ValueError):
            snapshot(dict(self.data, current=dict(self.data['current'], neural='sample')))
        self.assertEqual(self.read(), self.data)

    def test_evidence_bounds(self):
        candidate = dict(word='val', pattern='CVC', preferred=False, corpus=False,
                         score=None, overlaps={'A':['va']})
        recipe = self.data['current']
        recipe['sources'][0]['matched'] = 1
        self.data['bookmarks'] = [dict(recipe=recipe, candidate=candidate)]
        snapshot(self.data)
        candidate['overlaps']['A'].append('va')
        with self.assertRaises(ValueError):
            snapshot(self.data)
        candidate['overlaps']['A'].pop()
        recipe['sources'][0]['matched'] = 2
        with self.assertRaises(ValueError):
            snapshot(self.data)
