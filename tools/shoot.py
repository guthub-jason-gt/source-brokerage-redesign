"""Screenshot pages. usage: shoot.py <base_url> <outdir> <slug> [slug...]   (slug 'index' = home)
Scrolls the page first so lazy content and scroll-reveal animations settle. Writes <slug>-desktop.jpg and <slug>-mobile.jpg"""
import sys, os
from playwright.sync_api import sync_playwright

base, outdir, slugs = sys.argv[1].rstrip('/'), sys.argv[2], sys.argv[3:]
os.makedirs(outdir, exist_ok=True)
SCROLL = """async () => { const h = () => document.documentElement.scrollHeight; for (let y = 0; y < h(); y += 500) { window.scrollTo({top: y, behavior: 'instant'}); await new Promise(r => setTimeout(r, 140)); } window.scrollTo({top: 0, behavior: 'instant'}); await new Promise(r => setTimeout(r, 1300)); }"""
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, vp, mobile in (('desktop', {'width': 1440, 'height': 900}, False), ('mobile', {'width': 390, 'height': 844}, True)):
        ctx = b.new_context(viewport=vp, device_scale_factor=1, is_mobile=mobile, has_touch=mobile,
                            user_agent=('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1' if mobile else None))
        pg = ctx.new_page()
        for s in slugs:
            url = base + ('/' if s == 'index' else '/' + s)
            try:
                pg.goto(url, wait_until='networkidle', timeout=45000)
            except Exception as e:
                print('warn', s, str(e)[:80])
            pg.evaluate(SCROLL)
            if pg.query_selector('.art-home'):
                pg.wait_for_timeout(4200)
            out = os.path.join(outdir, '%s-%s.jpg' % (s, name))
            pg.screenshot(path=out, full_page=True, type='jpeg', quality=70)
            print(out)
        ctx.close()
    b.close()
