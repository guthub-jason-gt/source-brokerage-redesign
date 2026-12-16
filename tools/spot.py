"""Spot screenshots: header at several widths, phone menu open, quote form label. usage: spot.py <base> <outdir>"""
import sys, os
from playwright.sync_api import sync_playwright

base, out = sys.argv[1].rstrip('/'), sys.argv[2]
os.makedirs(out, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch()
    for w in (1440, 1300, 1100, 980):
        pg = b.new_page(viewport={'width': w, 'height': 700})
        pg.goto(base + '/our-services')
        pg.wait_for_timeout(700)
        pg.screenshot(path='%s/header-%d.png' % (out, w), clip={'x': 0, 'y': 0, 'width': w, 'height': 110})
        ov = pg.evaluate("() => { const n = document.querySelector('.site-nav'), b = document.querySelector('.brand'); const a = n.getBoundingClientRect(), c = b.getBoundingClientRect(); return [Math.round(c.right), Math.round(a.left), Math.round(a.right), document.documentElement.clientWidth]; }")
        print(w, 'brand right, nav left, nav right, width:', ov)
        pg.close()
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.goto(base + '/')
    pg.wait_for_timeout(6000)
    pg.screenshot(path=out + '/phone-home.png')
    pg.click('.menu-btn')
    pg.wait_for_timeout(700)
    pg.screenshot(path=out + '/phone-menu.png')
    print('menu sizes:', pg.evaluate("() => [...document.querySelectorAll('.site-nav a')].map(a => a.textContent.trim() + ' ' + getComputedStyle(a).fontSize)"))
    pg.goto(base + '/long-term-disability-quote-request')
    pg.wait_for_timeout(500)
    el = pg.locator('label:has-text("Occupation (Industry")')
    el.scroll_into_view_if_needed()
    pg.wait_for_timeout(300)
    pg.screenshot(path=out + '/phone-form-label.png')
    b.close()
