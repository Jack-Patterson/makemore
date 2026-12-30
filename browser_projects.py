"""End-to-end project test with an isolated data directory and real process restart."""
import hashlib
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright, expect

sampling = os.getenv('TEST_MLP')
SERVER = """
from workshop.__main__ import Handler, ThreadingHTTPServer
with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
    print(server.server_port, flush=True)
    server.serve_forever()
"""


@contextmanager
def session(browser, home, width):
    proc = subprocess.Popen([sys.executable, '-B', '-c', SERVER], stdout=subprocess.PIPE,
                            env=dict(os.environ, MAKEMORE_HOME=home))
    try:
        origin = 'http://127.0.0.1:' + str(int(proc.stdout.readline()))
        page = browser.new_page(viewport=dict(width=width, height=860))
        expect.set_options(timeout=20000)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('dialog', lambda dialog: dialog.accept())

        def intercept(route):
            if route.request.url.startswith(origin + '/'):
                route.continue_()
            else:
                errors.append(route.request.url)
                route.abort()

        page.route('**/*', intercept)
        api = page.request
        url = origin + '/project'
        assert api.get(url).status == 404
        assert api.post(url, data={'action':'list'}, headers={'Origin':'https://invalid.example'}).status == 403
        assert api.post(url, data={'action':'list'}, headers={'Origin':origin}).ok
        page.goto(origin)
        page.wait_for_selector('.word')
        assert page.evaluate('document.body.scrollWidth') <= width
        yield page
        page.close()
        assert not errors, errors
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def status(page, text):
    expect(page.locator('#projectState')).to_contain_text(text)


def save(page, title, button='#save'):
    page.click(button)
    page.get_by_label('Project name').fill(title)
    page.get_by_text('Save project', exact=True).click()
    status(page, title + ' · v1 · Saved')


def open_project(page, title, version=1):
    page.click('#open')
    page.get_by_text(f'{title} · v{version}', exact=True).click()
    status(page, f'{title} · v{version} · Saved')


def backup(page):
    with page.expect_download() as pending:
        page.click('#backup')
    return pending.value.path().read_bytes()


def restore(page, content):
    page.click('#restore')
    page.get_by_label('Project backup').set_input_files(dict(
        name='project.json', mimeType='application/json', buffer=content))


def check_projects(home, pw):
    browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
    with session(browser, home, 1320) as p:
        if sampling:
            for name in ('constructor', 'toString', '__proto__'):
                p.click('#add')
                p.set_input_files('#upload input[type=file]', dict(
                    name='other.txt', mimeType='text/plain', buffer=b'other'))
                p.fill('[name=title]', name)
                p.click('#upload button')
                p.wait_for_selector('#modal', state='hidden')
        p.click('#add')
        p.set_input_files('#upload input[type=file]', dict(name='words.csv', mimeType='text/csv',
            buffer=b'word,language,topic,meaning,source,romanization\nzena,T,Sky,worried,sample,zina\nloma,T,Sky,worried,sample,luma'))
        p.fill('[name=title]', 'Cloud')
        p.click('#upload button')
        p.select_option('[name=topic]', 'Sky')
        p.select_option('[name=language]', 'T')
        p.fill('[name=seed]', '85')
        p.fill('[name=prefix]', 'Val')
        p.click('#more summary')
        p.check('[name=romanize]')
        p.click('#advanced summary')
        for key, value in dict(starts='Val, Zel', ends='an, ia', any='u, i',
                               repeat='1', favor='an:4, val').items():
            p.fill(f'[data-rule={key}]', value)
        if sampling:
            p.select_option('[name=neural]', 'sample')
            p.fill('[name=temperature]', '0.85')
            p.fill('[name=topK]', '3')
        p.locator('.source input[type=range]').last.press('End')
        p.locator('.source input[type=range]').nth(3).press('Home')
        p.click('#go')
        p.locator('[aria-pressed]').first.click()
        if sampling:
            expect(p.locator('#stats')).to_contain_text('Cloud (128)')
            draws = p.inner_text('#stats').split('MLP training draws with replacement · ')[1]
            assert 'constructor (0) + toString (0) + __proto__ (0) + Cloud (128)' in draws, draws
            words = p.locator('.word').all_text_contents()
            assert all(w.startswith('val') and set(w[3:]) <= set('zinalum') for w in words)
        p.locator('.word').first.click()
        expect(p.locator('#content')).to_contain_text('val +1')
        p.click('#close')
        p.click('#recipes')
        p.get_by_label('Recipe name').fill('Val words')
        p.get_by_text('Add current recipe').click()
        p.wait_for_selector('#content .projectChoice')
        p.click('#close')
        save(p, 'Alpha')
        first = backup(p)
        data = json.loads(first)['project']
        assert data['collections'][-1]['rows'][0]['provenance'] == 'sample'
        assert data['collections'][3]['weight'] == 1
        assert data['current']['sources'][-1]['weight'] == 10
        assert len(data['bookmarks']) == len(data['recipes']) == 1
        p.reload()
        p.wait_for_selector('.word')
        open_project(p, 'Alpha')
        assert backup(p) == first
        p.click('#new')
        p.select_option('#preset', index=1)
        p.wait_for_selector('.word')
        p.fill('[name=seed]', '517')
        p.click('#go')
        p.locator('[aria-pressed]').first.click()
        save(p, 'Beta')
        p.fill('[name=seed]', '519')
        p.click('#save')
        status(p, 'Beta · v2 · Saved')
        second = backup(p)
        assert b'Cloud' not in second and first != second

    with session(browser, home, 390) as p:
        open_project(p, 'Beta', 2)
        assert backup(p) == second
        open_project(p, 'Alpha')
        assert backup(p) == first
        if sampling:
            p.select_option('[name=neural]', '')
        p.click('#clearRules')
        p.fill('[name=prefix]', 'Other')
        p.click('#recipes')
        p.get_by_text('Val words', exact=True).click()
        assert p.input_value('[name=prefix]') == 'Val'
        assert p.input_value('[data-rule=ends]') == 'an, ia'
        p.click('#go')
        expect(p.locator('[aria-pressed]').first).to_have_attribute('aria-pressed','true')
        if sampling:
            assert p.input_value('[name=neural]') == 'sample'
            assert p.input_value('[name=temperature]') == '0.85'
            assert p.input_value('[name=topK]') == '3'
            assert p.locator('.word').all_text_contents() == words
            assert p.evaluate('document.body.scrollWidth') <= 390
        for raw in (b'{', b'{"version":2}', first.replace(b'zena', b'zero'), b'x'*4000001):
            restore(p, raw)
            p.wait_for_selector('#content [role=alert]')
            p.click('#close')
            assert backup(p) == first
        restore(p, second)
        status(p, 'Untitled · Unsaved')
        assert backup(p) == second
        p.click('#save')
        p.get_by_label('Project name').fill('alpha')
        p.get_by_text('Save project', exact=True).click()
        expect(p.locator('#content [role=alert]')).to_contain_text('different project name')
        p.click('#close')
        status(p, 'Untitled · Unsaved')
        assert backup(p) == second
        save(p, 'Restored')
        save(p, 'Fork', '#copy')
        open_project(p, 'Alpha')
        assert backup(p) == first
        open_project(p, 'Restored')
        assert backup(p) == second
        assert p.evaluate('document.body.scrollWidth') <= 390
        restore(p, first)
        status(p, 'Untitled · Unsaved')
        assert backup(p) == first
        p.click('#clearRules')
        p.click('#saves')
        p.get_by_text('Use recipe').click()
        assert p.input_value('[data-rule=favor]') == 'an:4, val'
        # Recreate older files with all three recipe locations.
        data['version'] = 2
        del data['bookmarks'][0]['candidate']['hits']
        for r in [data['current'], data['recipes'][0]['recipe'], data['bookmarks'][0]['recipe']]:
            del r['rules']
        raw = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()
        restore(p, json.dumps(dict(project=data, sha256=hashlib.sha256(raw).hexdigest())).encode())
        expect(p.locator('[data-rule=favor]')).to_have_value('')
        assert json.loads(backup(p))['project'] == dict(data, version=3)
        open_project(p, 'Alpha')
        data['version'] = 1
        for r in [data['current'], data['recipes'][0]['recipe'], data['bookmarks'][0]['recipe']]:
            r['neural'] = 'yes'
            del r['temperature'], r['topK']
        raw = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()
        restore(p, json.dumps(dict(project=data, sha256=hashlib.sha256(raw).hexdigest())).encode())
        status(p, 'Untitled · Unsaved')
        upgraded = json.loads(backup(p))['project']
        assert upgraded['version'] == 3
        for r in [upgraded['current'], upgraded['recipes'][0]['recipe'], upgraded['bookmarks'][0]['recipe']]:
            assert (r['neural'], r['temperature'], r['topK']) == ('yes', 1, 0)
        open_project(p, 'Alpha')
        assert backup(p) == first
    browser.close()
    print('Project reload, restart, isolation, invalid restore, copy and backup passed.')


if __name__ == '__main__':
    with TemporaryDirectory() as home, sync_playwright() as pw:
        check_projects(home, pw)
