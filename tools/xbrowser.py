"""Cross-browser screenshots (Safari engine and Firefox). usage: xbrowser.py <base> <outdir>"""
import sys, os
from playwright.sync_api import sync_playwright

base, out = sys.argv[1].rstrip('/'), sys.argv[2]
os.makedirs(out, exist_ok=True)
PAGES = ['index', 'long-term-disability-insurance', 'long-term-disability-quote-request', 'disability-insurance-carriers', 'disability-insurance-glossary', 'our-services']
with sync_playwright() as p:
    for eng in ('webkit', 'firefox'):
        b = getattr(p, eng).launch()
        for name, vp, kw in (('desktop', {'width': 1280, 'height': 800}, {}), ('ipad', {'width': 820, 'height': 1180}, {'has_touch': True}), ('iphone', {'width': 390, 'height': 844}, {'has_touch': True})):
            if eng == 'firefox' and name != 'desktop':
                continue
            ctx = b.new_context(viewport=vp, **kw)
            pg = ctx.new_page()
            errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)[:120]))
            pg.on('console', lambda m: errs.append(m.text[:120]) if m.type == 'error' else None)
            for s in PAGES:
                pg.goto(base + ('/' if s == 'index' else '/' + s), wait_until='load')
                pg.wait_for_timeout(5200 if s == 'index' else 1200)
                pg.screenshot(path='%s/%s-%s-%s.png' % (out, eng, name, s))
                sw = pg.evaluate('[document.documentElement.scrollWidth, document.documentElement.clientWidth]')
                if sw[0] > sw[1] + 1:
                    print('OVERFLOW', eng, name, s, sw)
            if errs:
                print('ERRORS', eng, name, errs[:4])
            ctx.close()
        b.close()
print('done')
