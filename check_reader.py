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
    page.goto(os.environ.get('CHECK_URL') or f'http://127.0.0.1:{server.server_port}/')
    cell = page.locator(f'#grid a[href="#{day}"]')
    if cell.count() != 1:
        raise SystemExit('Expected date missing from calendar')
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
