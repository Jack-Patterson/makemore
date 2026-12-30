import importlib.util
import unittest
from unittest.mock import patch

from workshop.catalog import clean, demos, parse, select, spelling
from workshop.engine import pairs, run


def request(**settings):
    return dict(sources=[dict(name=k, rows=v, weight=5) for k, v in demos().items()], **settings)


class Workshop(unittest.TestCase):
    def test_nfc_expansion_limits(self):
        qa = '\u0958'  # NFC expands this into KA and NUKTA.
        with self.assertRaisesRegex(ValueError, 'NFC'):
            clean(qa * 31, 60)
        with self.assertRaisesRegex(ValueError, 'NFC'):
            parse(dict(format='txt', text='zena', language=qa * 61))
        name = clean(qa * 30, 60)
        rows = parse(dict(format='txt', text='zena', language=qa * 60))
        language = rows[0]['language']
        self.assertEqual((len(name), len(language)), (60, 120))
        source = dict(name=name, weight=1, rows=rows)
        self.assertEqual(run(dict(sources=[source], language=language))['matches'], {name: [0]})

    def test_import(self):
        for fmt, raw in [('txt', 'Éloïse'), ('csv', 'word,meaning\nÉloïse,person'),
                         ('json', '[{"word":"Éloïse","gloss":"person"}]')]:
            rows = parse(dict(text=raw, format=fmt, language='French', gloss='person'))
            self.assertEqual(rows[0]['gloss'], 'person')
            self.assertEqual(rows[0]['language'], 'French')
            self.assertEqual(spelling(rows[0]['word'], True), 'eloise')

    def test_unicode(self):
        self.assertEqual(spelling('E\u0301mile', False), 'émile')
        self.assertEqual(spelling('سلام', False), 'سلام')
        with self.assertRaises(ValueError):
            spelling('سلام', True)

    def test_romanization(self):
        rows = parse(dict(format='csv', text='word,romanization\nسلام,salam'))
        data = dict(sources=[dict(name='Demo', weight=1, rows=rows)])
        self.assertEqual(select(data)[1], {'سلام'})
        self.assertEqual(select(dict(data, romanize=True, fold=True))[1], {'salam'})

    def test_source_marks(self):
        rows = parse(dict(format='csv', text='word,romanization\nİstanbul,istanbul\nعَلَم,alam'))
        data = dict(sources=[dict(name='Cafe\u0301', weight=2, rows=rows)])
        self.assertEqual(run(dict(data, inspect=True))['matches'], {'Café': [0, 1]})
        self.assertEqual(rows[1]['word'], 'عَلَم')
        self.assertEqual(select(dict(data, romanize=True))[1], {'istanbul', 'alam'})
        self.assertEqual(spelling('İstanbul', True), 'istanbul')
        with self.assertRaisesRegex(ValueError, 'romanization'):
            select(data)
        with self.assertRaises(ValueError):
            parse(dict(format='txt', text='\u0301a'))

    def test_filtered_fold(self):
        rows = [dict(word='zena', topic='keep'), dict(word='سلام'), dict(word='Émile')]
        data = dict(sources=[dict(name='Mix', weight=1, rows=rows)], topic='keep',
                    fold=True, min=5, max=5, prefix='emile')
        self.assertTrue(run(dict(data, novel=False))['results'][0]['corpus'])
        with self.assertRaisesRegex(ValueError, 'No result'):
            run(data)
        with self.assertRaisesRegex(ValueError, 'ASCII'):
            run(dict(data, topic=''))

    def test_duplicate_headers(self):
        for header in ['word,word', 'word,gloss,gloss']:
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                parse(dict(format='csv', text=header+'\na,b,c'))

    def test_empty_pairs(self):
        data = request(min=1, max=1, count=2)
        self.assertEqual(len(run(data)['results']), 2)
        self.assertEqual(len(run(dict(data, diversity=1))['results']), 1)

    def test_filter(self):
        data = request(meaning='WORRIED', topic='Emotion')
        groups, known, matches = select(data)
        self.assertEqual(list(groups), ['Coast','Dunes','Vale'])
        self.assertEqual(len(matches['Coast']), 8)
        self.assertIn('émile', known)
        self.assertEqual(list(select(dict(data, language='Imaginary'))[0]), ['Vale'])
        with self.assertRaises(ValueError):
            run(dict(data, meaning='worry'))

    def test_offline_seed(self):
        with patch('socket.socket', side_effect=AssertionError):
            self.assertEqual(run(request()), run(request()))
            self.assertNotEqual(run(request()), run(request(seed=1)))

    def test_rules(self):
        data = request(prefix='Val', infix='li', suffix='n', pattern='CVCVCVC',
                       allow='valinmterso', ban='s', blocked='te,ro', diversity=30)
        results = run(data)['results']
        self.assertGreater(len(results), 1)
        for i, row in enumerate(results):
            word = row['word']
            self.assertRegex(word, '^val[aeio][vlmntr][aeio]n$')
            self.assertIn('li', word)
            self.assertNotRegex(word, 'te|ro|s')
            self.assertFalse(row['corpus'])
            for prev in results[:i]:
                a, b = pairs(word), pairs(prev['word'])
                self.assertGreaterEqual(len(a ^ b)/len(a | b), .3)

    def test_jamo_composition(self):
        rows = [dict(word=w) for w in ('가', 'ᄀ', 'ᅡ')]
        data = dict(sources=[dict(name='K', weight=1, rows=rows)],
                    prefix='ᄀ', suffix='ᅡ', min=2, max=2, count=1)
        for novel in (True, False):
            with self.assertRaisesRegex(ValueError, 'No result'):
                run(dict(data, novel=novel))
        self.assertEqual(run(dict(data, suffix='가'))['results'][0]['word'], 'ᄀ가')
        composed = dict(data, prefix='가', suffix='', min=1, max=1)
        with self.assertRaisesRegex(ValueError, 'No result'):
            run(composed)
        self.assertTrue(run(dict(composed, novel=False))['results'][0]['corpus'])

    def test_novel(self):
        data = request(prefix='Émile', min=5, max=5, topic='Emotion')
        with self.assertRaises(ValueError):
            run(data)
        self.assertTrue(run(dict(data, novel=False))['results'][0]['corpus'])

    def test_impossible_and_bounds(self):
        for settings in [dict(prefix='a',ban='a'),dict(prefix='ab',suffix='cd',min=2,max=2),
                         dict(count=49),dict(max=25),dict(pattern='XXX'),dict(seed=-1)]:
            with self.assertRaises(ValueError):
                run(request(**settings))
        for text in ['x'*512001,'aa\n'*5001,'two words']:
            with self.assertRaises(ValueError):
                parse(dict(format='txt',text=text))

    def test_weight(self):
        def starts(weight):
            data = dict(sources=[dict(name='A',weight=weight,rows=[dict(word='aaaaa')]),
                                 dict(name='B',weight=11-weight,rows=[dict(word='bbbbb')]*20)],
                        count=1,novel=False)
            return sum(run(dict(data,seed=i))['results'][0]['word'][0]=='a' for i in range(60))
        self.assertGreater(starts(10)-starts(1), 35)

    def test_preference(self):
        results = run(request(prefer='val',bias=100))['results']
        self.assertTrue(all(r['preferred'] for r in results))
        self.assertFalse(any(r['preferred'] for r in run(request(prefer='zz',bias=0))['results']))

    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ['torch','tensorboard']), 'optional MLP')
    def test_neural(self):
        data = request(neural=True,meaning='worried')
        out = run(data)
        self.assertEqual(out,run(data))
        scores = [r['score'] for r in out['results']]
        self.assertTrue(all(s < 0 for s in scores))
        self.assertEqual(scores,sorted(scores,reverse=True))

    def test_model_controls(self):
        for settings in [dict(neural='unknown'), dict(neural=0), dict(temperature=True),
                         dict(temperature=.19), dict(temperature=2.1), dict(temperature=float('nan')),
                         dict(topK=False), dict(topK=129), dict(topK=1.5)]:
            with self.assertRaises(ValueError):
                run(request(**settings))
        with patch.dict('sys.modules', {'torch': None}), self.assertRaisesRegex(ValueError, 'Install'):
            run(request(neural='sample'))


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ['torch','tensorboard']), 'optional MLP')
class Sampling(unittest.TestCase):
    def test_greedy_logits(self):
        # Independently decode using the complete prefix and upstream start token.
        from workshop.neural import train
        data = request(neural='sample', meaning='worried', seed=8, min=8, max=8,
                       novel=False, topK=1, ban='r')
        torch, model, dataset, *_ = train(select(data)[0], [], 8)
        ids = [0]
        with torch.no_grad():
            for _ in range(8):
                values = model(torch.tensor([ids]))[0][0,-1]
                ids.append(max((i for i,c in dataset.itos.items() if c != 'r'),
                               key=lambda i: values[i].item()))
        out = run(data)
        self.assertEqual([r['word'] for r in out['results']], [dataset.decode(ids[1:])])
        self.assertEqual(out['attempts'], 512)

    def test_rules(self):
        data = request(neural='sample', meaning='worried', prefix='É', infix='ra', suffix='n',
                       pattern='VCVCVCVC', allow='éarnvlomi', ban='m', blocked='la,ri')
        out = run(data)
        self.assertEqual(out, run(data))
        self.assertTrue(out['results'])
        for r in out['results']:
            w = r['word']
            self.assertRegex(w, '^é[rnvl][aio][rnvl][aio][rnvl][aio]n$')
            self.assertIn('ra', w)
            self.assertNotRegex(w, 'la|ri')
            self.assertIsNone(r['score'])
        normal = request(neural='sample', meaning='worried')
        self.assertNotEqual(run(normal)['results'], run(dict(normal,temperature=.2))['results'])
        preferred = run(dict(normal, prefer='val', bias=100))
        self.assertTrue(all(r['word'].startswith('val') for r in preferred['results']))

    def test_no_fallback(self):
        data = dict(neural='sample', min=2, max=2, sources=[
            dict(name='K', weight=1, rows=[dict(word=w) for w in ('가','ᄀ','ᅡ','가나')])])
        for extra in [dict(allow='x'),dict(prefix='가나'),dict(prefix='ᄀ', suffix='ᅡ', novel=False),
                      dict(prefix='가', blocked='가')]:
            with self.assertRaisesRegex(ValueError, '512'):
                run(dict(data, **extra))

    def test_training_mix(self):
        def sample(weight):
            sources = [dict(name=k, weight=n, rows=[dict(word=w, topic='Sky')]*size)
                       for k,n,w,size in [('A',weight,'aaaa',1), ('B',11-weight,'bbbb',20)]]
            sources.append(dict(name='Other',weight=10,rows=[dict(word='zzz')]))
            out = run(dict(neural='sample', sources=sources, topic='Sky', novel=False,
                           min=1, max=1, count=1, topK=1))
            self.assertEqual(set(out['training']), {'A','B'})
            self.assertEqual(sum(out['training'].values()), 128)
            self.assertGreater(out['training']['A' if weight == 10 else 'B'], 100)
            return out['results'][0]['word']
        self.assertEqual((sample(10), sample(1)), ('a','b'))
