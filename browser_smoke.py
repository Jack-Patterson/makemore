"""Optional Chromium end-to-end check. Run against python -m workshop."""
import json
import os
from playwright.sync_api import sync_playwright

origin = 'http://127.0.0.1:8765'
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
    page = browser.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))

    def local(route):
        if route.request.url.startswith(origin + '/'):
            route.continue_()
        else:
            errors.append(route.request.url)
            route.abort()

    page.route('**/*', local)
    page.goto(origin)
    page.wait_for_selector('.word')
    for width in (1340, 390):
        page.set_viewport_size(dict(width=width, height=850))
        assert page.evaluate('document.body.scrollWidth') <= width
        assert page.locator('.word').count() == 12
    page.click('#advanced summary')
    page.fill('[data-rule=favor]', 'sh:0')
    page.click('#go')
    page.wait_for_selector('#status:has-text("weights")')
    page.click('#clearRules')
    page.click('#inspect')
    page.wait_for_selector('.row')
    assert page.locator('.row').count() == 24
    page.click('#close')
    page.select_option('#preset', index=1)
    page.wait_for_selector('.word')
    assert all(w.startswith('val') for w in page.locator('.word').all_text_contents())
    page.select_option('#preset', index=2)
    page.wait_for_selector('.word')
    assert set(page.locator('.card small').all_text_contents()) == {'CVCVCV'}
    page.click('#add')
    page.set_input_files('input[type=file]', dict(name='demo.csv',mimeType='text/csv',
        buffer=b'word,language,topic,meaning,provenance\nzena,T,Test,worried,fixture\nloma,T,Test,worried,fixture'))
    page.fill('[name=title]', 'Cafe\u0301')
    page.click('#upload button')
    page.select_option('[name=topic]', 'Test')
    page.fill('[name=meaning]', 'worried')
    page.click('#inspect')
    page.wait_for_selector('.row')
    assert 'Café · 2 / 2' in page.inner_text('#content')
    page.click('#close')
    page.click('#go')
    page.wait_for_selector('.word')
    assert 'Café (2)' in page.inner_text('#stats')
    page.locator('.word').first.click()
    assert 'Shared letter pairs' in page.inner_text('#content')
    page.click('#close')
    page.locator('[aria-pressed]').first.click()
    page.click('#saves')
    assert page.locator('.row').count() == 1
    page.click('#close')
    with page.expect_download() as download:
        page.click('#export')
    batch = json.loads(download.value.path().read_text())
    assert batch['words'] and 'fixture' not in str(batch)
    assert batch['recipe']['sources'][-1]['name'] == 'Café'
    page.click('#add')
    page.set_input_files('input[type=file]', dict(name='more.txt', mimeType='text/plain', buffer=b'zena'))
    for title, error in [('Café', 'unique'), ('bad\u200bname', 'plain text')]:
        page.fill('[name=title]', title)
        page.click('#upload button')
        page.wait_for_selector(f'[role=alert]:has-text("{error}")')
    page.click('#close')
    print('Import and export', len(batch['words']))
    page.select_option('#preset',index=0)
    page.wait_for_selector('.word')
    if os.getenv('TEST_MLP'):
        page.select_option('[name=neural]', 'yes')
        page.click('#go')
        page.wait_for_selector('.word')
        page.locator('.word').first.click()
        assert 'MLP mean' in page.inner_text('#content')
    assert not errors, errors
    browser.close()
    print('Passed')
