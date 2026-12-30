import hashlib
import importlib.util
import json
import unittest

from test_workshop import request
from workshop.engine import run
from workshop.projects import snapshot
from test_projects import example


def blend(mode=''):
    return run(request(meaning='worried', neural=mode, blocked='aa,rr', count=24,
                       rules=dict(starts='sh, kh', ends='en, ir', any='i, o', all='r, a',
                                  repeat=1, consonants=2, vowels=2, favor='sh:3, ar:2')))


class RulesTest(unittest.TestCase):
    def test_reference(self):
        data = request(meaning='worried', neural='', seed=0)
        out = run(data)
        self.assertEqual(out, run(dict(data, rules={})))
        self.assertEqual(hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest(),
                         '0aeafdbea2230e28241c4d8af8646dc158495369cd836210154fbd0d57367cbd')

    def check_blend(self, out):
        self.assertEqual(sum(map(len, out['matches'].values())), 24)
        scores = []
        for item in out['results']:
            w = item['word']
            self.assertTrue(w.startswith(('sh', 'kh')) and w.endswith(('en', 'ir')))
            self.assertTrue({'a', 'r'} <= set(w) and set('io') & set(w))
            self.assertNotRegex(w, r'(.)\1|[aeiouy]{3}|[^aeiouy]{3}')
            expected = {s: n for s, n in [('sh', 3), ('ar', 2)] if s in w}
            self.assertEqual(item['hits'], expected)
            scores.append(sum(expected.values()))
        self.assertGreater(len(set(scores)), 1)
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_blend(self):
        self.check_blend(blend())

    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ['torch','tensorboard']), 'optional MLP')
    def test_neural_blend(self):
        for mode in ('yes', 'sample'):
            out = blend(mode)
            self.check_blend(out)
            self.assertEqual(out, blend(mode))
            self.assertTrue(all((r['score'] is None) == (mode == 'sample') for r in out['results']))

    def test_french(self):
        rules = dict(starts='Val, Ve\u0301l', ends='ine, ie', favor='ine:3, val:2')
        data = request(language='French', rules=rules, count=48)
        words = [r['word'] for r in run(data)['results']]
        self.assertEqual({w[:3] for w in words}, {'val','vél'})
        self.assertTrue(all(w.endswith(('ine','ie')) for w in words))
        fixed = run(dict(data, prefix='Vel', fold=True, infix='el'))
        self.assertTrue(all(r['word'].startswith('vel') for r in fixed['results']))

    def test_soft_and_overlap(self):
        data = request(prefix='val', min=5, max=5, rules=dict(
            starts='va', ends='lie', all='val, ali', any='lie, va', favor='zzz:9'))
        self.assertEqual(run(data)['results'][0]['hits'], {})
        for conflict in [dict(blocked='lie'), dict(ban='i'), dict(pattern='VVVVV'),
                         dict(rules=dict(starts='ra')), dict(rules=dict(all='zzz, a')),
                         dict(rules=dict(ends='aa', repeat=1)), dict(rules=dict(vowels=1, ends='ie'))]:
            with self.assertRaises(ValueError):
                run(dict(data, **conflict))

    def test_validation(self):
        data = example()
        data.update(version=3, current=dict(data['current'], temperature=1, topK=0))
        for bad in [None, [], dict(all='a,,b'), dict(any='a, b, c, d, e, f, g'),
                    dict(favor='a:0'), dict(favor='ar:10'), dict(starts='a:2'),
                    dict(ends='é, E\u0301'), dict(repeat=True), dict(vowels=25),
                    dict(consonants=-1), dict(pattern='.*'), dict(any='a.*')]:
            data['current']['rules'] = bad
            with self.assertRaises(ValueError):
                run(request(rules=bad))
            with self.assertRaises(ValueError):
                snapshot(data)
