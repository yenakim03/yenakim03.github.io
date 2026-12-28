"""Check a synced note in an anonymous browser without publishing its contents."""
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright

day = os.environ.get('CHECK_DAY', '2027-01-01')
server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory='_site'))
Thread(target=server.serve_forever, daemon=True).start()
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='chrome')
    page = browser.new_page()
    url = os.environ.get('CHECK_URL') or f'http://127.0.0.1:{server.server_port}/'
    for instant, month, count in [
        ('2026-12-28T00:00:00Z', 'January 2027', 31),
        ('2028-01-31T15:00:00Z', 'February 2028', 29),
    ]:
        page.clock.set_fixed_time(instant)
        page.set_viewport_size(dict(width=390, height=850))
        assert page.goto(url).ok
        assert page.inner_text('.switch strong') == month
        assert page.locator('#grid span,#grid a').count() == count
        assert page.evaluate('document.documentElement.scrollWidth') == 390
        page.click('[aria-label="Next month"]')
        page.click('[aria-label="Previous month"]')
        assert page.inner_text('.switch strong') == month
        page.set_viewport_size(dict(width=1280, height=850))
        page.wait_for_selector('[aria-label="Previous year"]')
        assert page.inner_text('.switch strong') == month[-4:]
        assert page.locator('#grid b').count() == 12
    page.clock.set_fixed_time(day + 'T00:00:00Z')
    for old, path in [('studies','selected'), ('daily','daily')]:
        assert page.goto(url+path+'/').ok
        assert page.reload().ok
        assert page.locator('main nav [aria-current]').get_attribute('href') == '/'+path+'/'
        page.goto(url+'#'+old)
        page.wait_for_url(url+path+'/')
    page.click('main nav a[href="/selected/"]')
    page.go_back()
    page.wait_for_selector('#grid')
    cell = page.locator(f'#grid a[href="/daily/?date={day}"]')
    if cell.count() != 1:
        if 'CHECK_DAY' in os.environ:
            raise SystemExit('Expected date missing from calendar')
        cell = page.locator('#grid a').first
        if not cell.count():
            print('Calendar verified. No daily PDF for this year.')
            browser.close()
            raise SystemExit(0)
    cell.click()
    frame = page.locator('iframe')
    frame.wait_for()
    assert frame.get_attribute('src').endswith('/preview')
    print('Calendar and reader verified')
    try:
        page.frame_locator('iframe').locator('img, canvas').first.wait_for(state='attached')
        page.wait_for_function('document.readyState === "complete"')
        viewer = frame.element_handle().content_frame()
        viewer.wait_for_function("""() => [...document.querySelectorAll('img, canvas')].some(el => {
            const box = el.getBoundingClientRect()
            return box.width > 300 && box.height > 300 &&
              (el.naturalWidth > 300 || (el.tagName === 'CANVAS' && el.width > 300))
        })""", timeout=45000)
    except Exception:
        raise SystemExit('Could not confirm rendered PDF page')
    browser.close()
