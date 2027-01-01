"""Optional end-to-end checks for the built offline file. Run after tools/build.py."""
from pathlib import Path
import os

from playwright.sync_api import sync_playwright

DIST = Path(__file__).resolve().parents[1] / 'dist'


def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'))
        page = browser.new_page(offline=True)
        page.set_default_timeout(5000)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('request', lambda request: errors.append(request.url) if request.url.startswith('http') else None)
        page.goto((DIST / 'AI-FixPack.html').as_uri())
        assert page.locator('#result').input_value() == (DIST / 'AI-FixPack-en.txt').read_text('utf-8')
        for lang in ('ru', 'en'):
            page.click('#' + lang)
            for width in (320, 390, 740, 800, 1280):
                page.set_viewport_size({'width':width, 'height':820})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width,lang)
        page.click('#ru')
        page.locator('[role="switch"]').first.click()
        assert page.inner_text('#count') == '9 / 10'
        page.locator('.info').first.click()
        assert page.locator('#example-0').is_visible()
        page.click('#profile-none')
        assert page.locator('#copy').is_disabled()
        page.click('#profile-all')
        assert page.locator('#result').input_value() == (DIST / 'AI-FixPack-ru.txt').read_text('utf-8')
        with page.expect_download() as downloaded:
            page.click('#save')
        assert downloaded.value.path().read_bytes() == (DIST / 'AI-FixPack-ru.txt').read_bytes()
        page.click('#local')
        frame = page.frame_locator('#image')
        frame.locator('html[lang=ru]').wait_for(state='attached')
        assert frame.locator('#leaks').inner_text() == '0'
        page.click('#close')
        with page.expect_download() as zip_download:
            page.click('#bundle')
        assert zip_download.value.path().read_bytes() == (DIST / zip_download.value.suggested_filename).read_bytes()
        assert not errors, errors
        browser.close()


if __name__ == '__main__':
    run()
