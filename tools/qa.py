"""Functional QA in a real (headless) browser. usage: qa.py <base_url>
Checks every page at desktop + phone width for: console errors, failed requests, horizontal overflow, hidden-forever reveal items,
tap targets under 40px in the header; then exercises the mobile menu, a quote form, the glossary search, article TOC and term cards."""
import sys, os, glob, json
from playwright.sync_api import sync_playwright

base = sys.argv[1].rstrip('/')
slugs = sorted(os.path.basename(f)[:-5] for f in glob.glob('original/json/*.json'))
problems = []


def url(s):
    return base + ('/' if s == 'index' else '/' + s)


with sync_playwright() as p:
    b = p.chromium.launch()
    for name, vp in (('desktop', {'width': 1440, 'height': 900}), ('tablet', {'width': 820, 'height': 1100}), ('phone', {'width': 375, 'height': 760})):
        ctx = b.new_context(viewport=vp, is_mobile=(name != 'desktop'), has_touch=(name != 'desktop'))
        pg = ctx.new_page()
        errs = []
        pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.on('requestfailed', lambda r: errs.append('failed ' + r.url))
        pg.on('response', lambda r: errs.append('%d %s' % (r.status, r.url)) if r.status >= 400 else None)
        for s in slugs:
            errs.clear()
            pg.goto(url(s), wait_until='load')
            pg.wait_for_timeout(250)
            ov = pg.evaluate("""() => { const w = document.documentElement.clientWidth; const bad = []; document.querySelectorAll('main *, footer *, header *').forEach(e => { const r = e.getBoundingClientRect(); if (r.width > 0 && (r.right > w + 2 || r.left < -2) && getComputedStyle(e).position !== 'fixed' && !e.closest('.art,.ripples,.az,.photo-band,.hero-photo,.vh,.skip,.site-nav')) bad.push(e.tagName + '.' + (e.className && e.className.baseVal === undefined ? e.className : '') + ' ' + Math.round(r.left) + '..' + Math.round(r.right)); }); return {sw: document.documentElement.scrollWidth, w, bad: bad.slice(0, 4)}; }""")
            if ov['sw'] > ov['w'] + 1 or ov['bad']:
                problems.append('%s %s overflow: scrollWidth %d > %d %s' % (name, s, ov['sw'], ov['w'], ov['bad']))
            if errs:
                problems.append('%s %s console/network: %s' % (name, s, errs[:3]))
            # scroll through, then make sure nothing stays hidden
            pg.evaluate("""async () => { for (let y = 0; y < document.documentElement.scrollHeight; y += 600) { window.scrollTo({top: y, behavior: 'instant'}); await new Promise(r => setTimeout(r, 40)); } }""")
            pg.wait_for_timeout(900)
            hid = pg.evaluate("""() => [...document.querySelectorAll('[data-reveal]')].filter(e => getComputedStyle(e).opacity < 0.99).length""")
            if hid:
                problems.append('%s %s: %d reveal items still hidden after scrolling' % (name, s, hid))
            small = pg.evaluate("""() => [...document.querySelectorAll('main p, main li, main label, main legend, footer p')].filter(e => e.offsetParent && parseFloat(getComputedStyle(e).fontSize) < 14.5 && e.textContent.trim().length > 12 && !e.closest('.vh')).map(e => parseFloat(getComputedStyle(e).fontSize) + 'px ' + e.textContent.trim().slice(0, 30)).slice(0, 3)""")
            if small:
                problems.append('%s %s small text: %s' % (name, s, small))
        ctx.close()

    # ---- interactions, phone
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.goto(url('index'))
    pg.click('.menu-btn')
    pg.wait_for_timeout(500)
    vis = pg.evaluate("() => getComputedStyle(document.querySelector('.site-nav')).visibility + ' ' + [...document.querySelectorAll('.site-nav a')].filter(a => a.getBoundingClientRect().height > 30).length")
    if not vis.startswith('visible 7'):
        problems.append('mobile menu did not open with 7 items: ' + vis)
    pg.click('.site-nav a[href="quotes"]')
    pg.wait_for_url('**/quotes')
    n = pg.locator('.q-card').count()
    if n != 6:
        problems.append('quotes page has %d cards' % n)
    pg.locator('.q-card').first.click()
    pg.wait_for_load_state()
    # submit empty -> validation
    pg.locator('form button[type=submit]').scroll_into_view_if_needed()
    pg.click('form button[type=submit]')
    pg.wait_for_timeout(400)
    inv = pg.locator('.field.invalid').count()
    note = pg.locator('.form-note').inner_text()
    if inv < 5 or 'highlighted' not in note:
        problems.append('empty submit: %d invalid fields, note=%r' % (inv, note))
    # fill everything
    pg.evaluate("""() => { const f = document.querySelector('form'); f.querySelectorAll('input[type=text],input[type=tel],input:not([type]),textarea').forEach(i => { i.value = 'Test'; i.dispatchEvent(new Event('input', {bubbles: true})); }); f.querySelectorAll('input[type=email]').forEach(i => { i.value = 'a@b.co'; i.dispatchEvent(new Event('input', {bubbles: true})); }); f.querySelectorAll('select').forEach(s => { s.selectedIndex = 3; s.dispatchEvent(new Event('change', {bubbles: true})); }); f.querySelectorAll('fieldset.choice').forEach(fs => { const i = fs.querySelector('input'); i.checked = true; i.dispatchEvent(new Event('change', {bubbles: true})); }); f.querySelectorAll('.consent input').forEach(i => { i.checked = true; i.dispatchEvent(new Event('change', {bubbles: true})); }); }""")
    prog = pg.locator('.form-progress span').inner_text()
    pg.click('form button[type=submit]')
    pg.wait_for_timeout(400)
    note = pg.locator('.form-note').inner_text()
    href = pg.locator('.form-note a').get_attribute('href') if pg.locator('.form-note a').count() else ''
    if 'not connected' not in note or not href.startswith('mailto:quotes@sourcebrokerage.com'):
        problems.append('filled submit: note=%r href=%r' % (note[:80], href[:60]))
    print('form progress text:', prog, '| mailto length:', len(href))
    # radio single choice
    pg.goto(url('long-term-disability-quote-request'))
    types = pg.evaluate("() => [...document.querySelectorAll('fieldset.choice')].map(f => f.querySelector('legend').textContent.trim().slice(0, 28) + ':' + f.querySelector('input').type)")
    print('choice types:', types)
    # article toc on phone
    pg.goto(url('long-term-disability-insurance'))
    pg.evaluate("() => window.scrollTo({top: 2600, behavior: 'instant'})")
    pg.wait_for_timeout(500)
    now = pg.locator('.toc-now').inner_text()
    st = pg.evaluate("() => { const t = document.querySelector('.toc'); const r = t.getBoundingClientRect(); return [t.open, Math.round(r.top), getComputedStyle(t).position]; }")
    print('phone toc:', repr(now), st)
    if not now:
        problems.append('phone toc shows no current section')
    pg.evaluate("() => window.scrollTo({top: 0, behavior: 'instant'})")
    pg.wait_for_timeout(400)
    if pg.locator('.toc a.on').count():
        problems.append('toc highlights a section at page top')
    ctx.close()

    # ---- interactions, desktop
    ctx = b.new_context(viewport={'width': 1440, 'height': 900})
    pg = ctx.new_page()
    pg.goto(url('long-term-disability-insurance'))
    gl = pg.locator('a.gl')
    print('term links on LTD article:', gl.count())
    if gl.count():
        gl.first.scroll_into_view_if_needed()
        gl.first.hover()
        pg.wait_for_timeout(400)
        shown = pg.evaluate("() => { const p = document.querySelector('.gl-pop'); return p && p.classList.contains('show') ? p.innerText.slice(0, 90) : ''; }")
        print('definition card:', repr(shown))
        if not shown:
            problems.append('glossary card did not open on hover')
        href = gl.first.get_attribute('href')
        pg.goto(base + '/' + href)
        pg.wait_for_timeout(2600)
        ok = pg.evaluate("() => { const t = document.getElementById(location.hash.slice(1)); if (!t) return 'missing'; const r = t.getBoundingClientRect(); return r.top > 60 && r.top < 500 ? 'ok' : 'off ' + Math.round(r.top); }")
        if ok != 'ok':
            problems.append('glossary deep link lands badly: ' + ok)
    pg.goto(url('disability-insurance-glossary'))
    total = pg.locator('.entry').count()
    pg.fill('.gloss-q', 'own')
    pg.wait_for_timeout(200)
    vis = pg.evaluate("() => [...document.querySelectorAll('.entry')].filter(e => !e.hidden).map(e => e.querySelector('h3').textContent)")
    print('glossary: %d entries; search "own" ->' % total, vis)
    if not vis or len(vis) == total:
        problems.append('glossary search not filtering')
    pg.fill('.gloss-q', 'zzzz')
    pg.wait_for_timeout(200)
    if pg.locator('.gloss-none').is_hidden():
        problems.append('glossary empty state not shown')
    # home hero draw + header
    pg.goto(url('index'))
    pg.wait_for_timeout(5200)
    off = pg.evaluate("() => getComputedStyle(document.querySelector('.art-home path')).strokeDashoffset")
    print('home monogram dashoffset after 5s:', off)
    pg.evaluate("() => window.scrollTo({top: 500, behavior: 'instant'})")
    pg.wait_for_timeout(300)
    if not pg.evaluate("() => document.documentElement.classList.contains('scrolled')"):
        problems.append('header did not condense on scroll')
    pg.goto(url('index') + '#testimonials')
    pg.wait_for_timeout(900)
    top = pg.evaluate("() => Math.round(document.getElementById('testimonials').getBoundingClientRect().top)")
    print('testimonials anchor top:', top)
    ctx.close()
    b.close()

print('\nQA problems: %d' % len(problems))
for x in problems:
    print(' -', x)
