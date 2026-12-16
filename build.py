#!/usr/bin/env python3
"""Source Brokerage redesign: builds ./docs from original/json + content/.
Wording comes straight from the captured originals; this file only decides layout."""
import json, os, re, glob, html as htmllib, shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
BASE = 'https://www.sourcebrokerage.com'
SITE = 'docs'
V = '72'  # asset cache-buster

# ---------------------------------------------------------------- content loading
FIXES = []
if os.path.exists('content/typo-fixes.json'):
    FIXES = json.load(open('content/typo-fixes.json'))
MONO = json.load(open('src/monogram.json'))
NOTES = []  # structural repairs made while building, reported to the owner


def esc(s):
    return htmllib.escape(s, quote=True)


def fx(slug, s, is_html=False):
    """apply approved typo fixes to a text or inline-html string"""
    if not s:
        return s
    for f in FIXES:
        if f['slug'] in ('*', slug):
            a, b = f['from'], f['to']
            if is_html:
                a, b = a.replace('&', '&amp;').replace('<', '&lt;'), b.replace('&', '&amp;').replace('<', '&lt;')
            if a in s:
                s = s.replace(a, b)
    return s


def rel(href):
    """original absolute link -> relative, extensionless link"""
    if not href:
        return href
    if href.rstrip('/') == BASE:
        return './'
    if href.startswith(BASE + '/'):
        return href[len(BASE) + 1:]
    return href


def relhtml(s):
    s = re.sub(r'href="%s/?"' % re.escape(BASE), 'href="./"', s)
    s = s.replace('href="%s/' % BASE, 'href="')
    s = re.sub(r'<a href="(https?://[^"]+)"', r'<a href="\1" target="_blank" rel="noopener"', s)
    return s


def load(slug):
    d = json.load(open('original/json/%s.json' % slug))
    out = []
    for b in d['main']:
        if b['t'] == 'section':
            continue
        b = dict(b)
        if 'html' in b:
            b['html'] = relhtml(fx(slug, b['html'], True))
            b['text'] = fx(slug, b['text'])
        if 'items' in b:
            b['items'] = [relhtml(fx(slug, i, True)) for i in b['items']]
        if b['t'] == 'button':
            b['text'] = fx(slug, b['text'])
            b['href'] = rel(b['href'])
        if b['t'] == 'linkopen':
            b['href'] = rel(b['href'])
        out.append(b)
    return d['head'], out


def plain(b):
    """inline html without a wrapping <strong> (headings are bold by design, not by tag)"""
    h = b['html'].strip()
    m = re.fullmatch(r'<strong>(.*)</strong>', h, re.S)
    if m and '<strong>' not in m.group(1):
        h = m.group(1)
    return h.strip()


def nw(html_):
    """keep hyphenated compounds on one line in headings (no wording change)"""
    parts = re.split(r'(<[^>]+>)', html_)
    return ''.join(p if p.startswith('<') else re.sub(r'(\b[\w\u2019\']+(?:-[\w\u2019\']+)+\b)', r'<span class="nw">\1</span>', p) for p in parts)


def addr_lines(html_):
    """street and suite on the first line, city, state and zip on the second; the suite never splits from its number"""
    m = re.match(r'\s*(.*?Blvd\.)\s+(#[\w-]+,)\s+(.*\S)\s*$', html_, re.S)
    if not m:
        return html_
    return '<span class="nw">%s</span> <span class="nw">%s</span><br><span class="nw">%s</span>' % m.groups()


def slugify(s):
    return re.sub(r'[^a-z0-9]+', '-', re.sub(r'<[^>]+>', '', s).lower()).strip('-')[:60]


def ps(blocks):
    return ''.join('<p>%s</p>' % p['html'] for p in blocks)


def img_like(key):
    return next((v for k, v in IMG.items() if key in k), '')


IS_H = ('h1', 'h2', 'h3', 'h4', 'h5', 'h6')
ARROW = '<svg class="arr" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>'
BACK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 12H5M11 6l-6 6 6 6"/></svg>'


def mono(cls='', draw=False):
    """the SB monogram, traced from his logo file. filled by default; draw=True gives the hairline outline"""
    extra = ' pathLength="1"' if draw else ''
    return '<svg class="mono %s" viewBox="0 0 %d %d" aria-hidden="true" focusable="false"><path fill-rule="evenodd"%s d="%s"/></svg>' % (cls, MONO['w'], MONO['h'], extra, MONO['d'])


def art(kind='quiet', bg=''):
    if bg:
        return '<div class="hero-photo" aria-hidden="true" style="background-image:url(%s)"></div>' % bg
    if kind == 'home':
        return '<div class="art art-home" aria-hidden="true">%s</div>' % mono('outline draw', True)
    return '<div class="art art-quiet" aria-hidden="true">%s</div>' % mono('outline', True)


# ---------------------------------------------------------------- shared chrome
NAV = [('About Us', './'), ('Our Services', 'our-services'), ('Learning Center', 'disability-insurance-learning-center'),
       ('Our Carriers', 'disability-insurance-carriers'), ('Quotes', 'quotes'), ('Testimonials', './#testimonials'), ('Contact', 'contact-10')]


def nav_current(slug, kind):
    if slug == 'index':
        return ''
    if slug in ('our-services', 'disability-insurance-carriers', 'contact-10'):
        return slug
    if slug == 'quotes' or kind == 'form':
        return 'quotes'
    return 'disability-insurance-learning-center'


def header(slug, kind):
    cur = nav_current(slug, kind)
    links = []
    for label, href in NAV:
        c = ' aria-current="page"' if href == cur else ''
        k = ' class="nav-cta"' if label == 'Quotes' else ''
        links.append('<li%s><a href="%s"%s><span>%s</span></a></li>' % (k, href, c, label))
    return '''<span id="top"></span>
<a class="skip" href="#main">Skip to content</a>
<header class="site-header">
  <div class="bar">
    <a class="brand" href="./" aria-label="Source Brokerage home">
      %s
      <span class="wordmark" aria-hidden="true">Source Brokerage</span>
    </a>
    <div class="bar-tools">
      <a class="bar-quotes" href="quotes" tabindex="-1" aria-hidden="true">Quotes</a>
      <a class="call" href="tel:888-543-3634" aria-label="Call 888-543-3634"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4h4l2 5-2.500 1.500a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z"/></svg></a>
      <button class="menu-btn" type="button" aria-expanded="false" aria-controls="site-nav" aria-label="Menu"><i></i><i></i></button>
    </div>
    <nav id="site-nav" class="site-nav" aria-label="Main">
      <ul>%s</ul>
    </nav>
  </div>
</header>''' % (mono('brand-mark'), ''.join(links))


def footer(slug):
    t = lambda s: fx(slug, s)
    back = './' if slug == 'index' else slug
    return '''<footer class="site-footer">
  <div class="wrap">
    <div class="foot-top">
      <h2 class="eyebrow">%s</h2>
      <a class="btn btn-gold" href="mailto:keith@sourcebrokerage.com?subject=Athlete%%20Coverage%%20Interest"><span>%s</span>%s</a>
    </div>
    <div class="foot-grid">
      <div>
        <h3 class="label">%s</h3>
        <p>Email: <a href="mailto:quotes@sourcebrokerage.com">quotes@sourcebrokerage.com</a><br>Phone: <a href="tel:888-543-3634">888.543.3634</a></p>
      </div>
      <div>
        <h3 class="label">%s</h3>
        <p>%s</p>
      </div>
      <div>
        <h3 class="label">%s</h3>
        <p>%s<br>%s<br>%s</p>
      </div>
    </div>
    <div class="foot-base">
      %s
      <div>
        <p>%s</p>
        <p class="fine">%s</p>
      </div>
      <a class="totop" href="%s#top"><span>%s</span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6"/></svg></a>
    </div>
  </div>
</footer>''' % (t('CONTACT US'), t("Let's Talk"), ARROW, t('CONTACT'), t('LOCATION'),
                addr_lines(t('13650 Fiddlesticks Blvd. #202-177, Fort Myers, FL 33912')), t('OPENING HOURS'),
                t('Mon - Fri: 9am - 6pm est.'), t('Saturday: Closed'), t('Sunday: Closed'), mono('foot-mark'),
                t('© 2026 Source Brokerage, LLC. All Rights Reserved.'),
                t('Source Brokerage, LLC of Fort Myers, Florida, founded in 1992, is independently owned and operated and is not affiliated with the Indianapolis-based Source Brokerage acquired by Simplicity Group'),
                back, t('Back to Top'))


def page(slug, head, body, kind='article'):
    title = fx(slug, head['title'])
    desc = fx(slug, head['desc'])
    dmeta = '<meta name="description" content="%s">\n' % esc(desc) if desc else ''
    doc = '''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%s</title>
%s<meta name="robots" content="noindex, nofollow">
<meta name="theme-color" content="#1b1918">
<link rel="icon" href="assets/img/favicon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Bodoni+Moda:ital,opsz,wght@0,6..96,400;0,6..96,500;1,6..96,400&family=Hanken+Grotesk:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="assets/site.css?v=%s">
<script>document.documentElement.className='js'</script>
</head>
<body class="k-%s p-%s">
%s
<main id="main">
%s
</main>
%s
<script src="assets/site.js?v=%s" defer></script>
</body>
</html>
''' % (esc(title), dmeta, V, kind, slug, header(slug, kind), body, footer(slug), V)
    out = os.path.join(SITE, ('index' if slug == 'index' else slug) + '.html')
    open(out, 'w').write(doc)


# ---------------------------------------------------------------- generic renderers
def btn(b, cls='btn btn-dark'):
    ext = b['href'].startswith('http')
    return '<a class="%s" href="%s"%s><span>%s</span>%s</a>' % (cls, esc(b['href']), ' target="_blank" rel="noopener"' if ext else '', b['text'], ARROW)


def flow(blocks):
    o = []
    for b in blocks:
        t = b['t']
        if t == 'p':
            o.append('<p>%s</p>' % b['html'])
        elif t in ('ul', 'ol'):
            o.append('<%s>%s</%s>' % (t, ''.join('<li>%s</li>' % i for i in b['items']), t))
        elif t in IS_H:
            o.append('<%s>%s</%s>' % (t, plain(b), t))
        elif t == 'button':
            o.append('<p class="actions">%s</p>' % btn(b))
    return '\n'.join(o)


def hero(title_html, intro_html='', crumb='', extra='', cls='', kind='quiet', bg='', tag='h1', pic=''):
    if title_html.isupper():
        title_html = title_html.title()
    return '''<section class="hero %s%s">
  %s
  <div class="wrap">
    <div class="hero-in">
      %s
      <%s class="hero-title" data-reveal>%s</%s>
      %s
      %s
    </div>%s
  </div>
</section>''' % (cls + (' has-pic' if pic else ''), ' has-photo' if bg else '', art(kind, bg), crumb, tag, nw(title_html), tag,
                 ('<div class="lead" data-reveal style="--d:1">%s</div>' % intro_html) if intro_html else '', extra,
                 ('\n    <div class="hero-pic pic" data-reveal style="--d:1"><img src="%s" alt=""></div>' % pic) if pic else '')


def crumb_link(href, text):
    return '<a class="crumb" href="%s">%s<span>%s</span></a>' % (esc(href), BACK, text)


# ---------------------------------------------------------------- forms
def load_form(name):
    p = 'content/forms/%s.json' % name
    return json.load(open(p)) if os.path.exists(p) else None


STATES = ['Alabama', 'Alaska', 'Arizona', 'Arkansas', 'California', 'Colorado', 'Connecticut', 'Delaware', 'District of Columbia', 'Florida', 'Georgia', 'Hawaii', 'Idaho', 'Illinois', 'Indiana', 'Iowa', 'Kansas', 'Kentucky', 'Louisiana', 'Maine', 'Maryland', 'Massachusetts', 'Michigan', 'Minnesota', 'Mississippi', 'Missouri', 'Montana', 'Nebraska', 'Nevada', 'New Hampshire', 'New Jersey', 'New Mexico', 'New York', 'North Carolina', 'North Dakota', 'Ohio', 'Oklahoma', 'Oregon', 'Pennsylvania', 'Rhode Island', 'South Carolina', 'South Dakota', 'Tennessee', 'Texas', 'Utah', 'Vermont', 'Virginia', 'Washington', 'West Virginia', 'Wisconsin', 'Wyoming']
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']


def form_group(label):
    """which block of the quote form a field belongs to (used only for spacing rules, no added wording)"""
    l = label.lower()
    if 'agent' in l:
        return 'agent'
    if 'understand' in l or 'medical' in l or 'impairment' in l:
        return 'medical'
    if any(k in l for k in ('existing', 'if applicable', 'group', 'coverage', 'in force', 'inforce')):
        return 'coverage'
    if any(k in l for k in ('income', 'benefit', 'elimination', 'desired', 'loan', 'amount', 'expense', 'payout', 'premium', 'valuation', 'value')):
        return 'amounts'
    if any(k in l for k in ('occupation', 'duties', 'employ', 'government', 'business', 'owner', 'company')):
        return 'work'
    return 'client'


def render_form(slug, spec, cls='form', title=''):
    o = ['<form class="%s" novalidate data-preview-form data-title="%s">' % (cls, esc(title))]
    last = None
    solo = set()
    if 'quote' in cls:
        F = spec['fields']

        def is_wide(f):
            return f['kind'] not in ('text', 'email', 'tel', 'date') or len(fx(slug, f['label'])) > 58

        col, prev_g = 0, None
        for i, f in enumerate(F):
            g = form_group(fx(slug, f['label']))
            if prev_g and g != prev_g:
                col = 0
            prev_g = g
            if is_wide(f):
                col = 0
                continue
            if col == 1:
                col = 0
                continue
            nxt = F[i + 1] if i + 1 < len(F) else None
            if nxt is None or is_wide(nxt) or form_group(fx(slug, nxt['label'])) != g:
                solo.add(i)
            else:
                col = 1
    for i, f in enumerate(spec['fields']):
        k = f['kind']
        name = f.get('name') or 'f%d' % i
        fid = 'f-%s-%s' % (slugify(slug)[:12], name)
        raw = fx(slug, f['label'])
        lab = esc(raw)
        req = f.get('required')
        star = ' <span class="req" aria-hidden="true">*</span>' if req else ''
        r = ' required' if req else ''
        if req:
            # keep the required mark attached to the last word so it never wraps onto a line of its own
            cut = lab.rfind(' ')
            lab = lab[:cut + 1] + '<span class="nw">' + lab[cut + 1:] + star + '</span>'
            star = ''
        g = form_group(raw) if 'quote' in cls else ''
        if g and last and g != last:
            o.append('<hr class="form-sep">')
        sep = ''
        last = g or last
        long = ' wide' if (len(raw) > 58 or i in solo) else ''
        if k in ('text', 'email', 'tel'):
            ac = {'email': ' autocomplete="email"', 'tel': ' autocomplete="tel" inputmode="tel"'}.get(k, '')
            ph = ' placeholder="%s"' % esc(f['placeholder']) if f.get('placeholder') else ''
            if re.search(r'taxable income|annual income|benefit amount|loan amount|loan balance|monthly payment', raw.lower()) and '?' not in raw:
                ac = ' inputmode="decimal"'
            if 'state of residence' in raw.lower():
                ac = ' list="us-states" autocomplete="address-level1"'
            o.append('<div class="field%s%s"><label for="%s">%s%s</label><input id="%s" name="%s" type="%s"%s%s%s></div>' % (long, sep, fid, lab, star, fid, name, k, ac, ph, r))
        elif k == 'textarea':
            o.append('<div class="field wide%s"><label for="%s">%s%s</label><textarea id="%s" name="%s" rows="4"%s></textarea></div>' % (sep, fid, lab, star, fid, name, r))
        elif k == 'date':
            parts = f.get('parts') or ['Month', 'Day', 'Year']
            opts = ''.join('<option>%s</option>' % m for m in (f.get('month_options') or MONTHS))
            o.append('<fieldset class="field date%s%s"><legend>%s%s</legend><div class="date-row">'
                     '<label><span>%s</span><select name="%s_month"%s><option value="" selected disabled hidden>%s</option>%s</select></label>'
                     '<label><span>%s</span><input name="%s_day" inputmode="numeric" maxlength="2" autocomplete="off"%s></label>'
                     '<label><span>%s</span><input name="%s_year" inputmode="numeric" maxlength="4" autocomplete="off"%s></label></div></fieldset>'
                     % (sep, ' wide' if i in solo else '', lab, star, esc(parts[0]), name, r, esc(parts[0]), opts, esc(parts[1]), name, r, esc(parts[2]), name, r))
        elif k in ('checkbox_group', 'radio_group'):
            typ = 'radio' if (k == 'radio_group' or f.get('single_choice_likely')) else 'checkbox'
            opts = ''.join('<label class="chip"><input type="%s" name="%s" value="%s"><span>%s</span></label>'
                           % (typ, name, esc(op), esc(fx(slug, op))) for op in f['options'])
            o.append('<fieldset class="field wide choice%s"%s><legend>%s%s</legend><div class="chips">%s</div></fieldset>'
                     % (sep, ' data-required' if req else '', lab, star, opts))
        elif k == 'consent':
            o.append('<div class="field wide consent%s"><label class="check"><input type="checkbox" name="%s"%s><span>%s%s</span></label></div>' % (sep, name, r, lab, star))
    o.append('<div class="field wide submit"><button class="btn btn-gold" type="submit"><span>%s</span>%s</button><div class="form-note" role="status" aria-live="polite"></div></div>'
             % (esc(fx(slug, spec.get('submit_label') or 'Submit')), ARROW))
    if 'list="us-states"' in ''.join(o):
        o.append('<datalist id="us-states">%s</datalist>' % ''.join('<option value="%s">' % x for x in STATES))
    o.append('</form>')
    return '\n'.join(o)


def contact_section(slug, blocks):
    """the shared 'Contact / Like what you see?' block that closes hub pages. blocks = [h2, p, form]"""
    hs = [b for b in blocks if b['t'] in IS_H]
    pp = [b for b in blocks if b['t'] == 'p']
    spec = load_form('_contact')
    return '''<section class="band band-ivory contact-band">
  <div class="wrap split">
    <div data-reveal>
      <h2 class="display">%s</h2>
      %s
    </div>
    <div>%s</div>
  </div>
</section>''' % (plain(hs[0]) if hs else '', ''.join('<p class="lead-s">%s</p>' % p['html'] for p in pp),
                 render_form(slug, spec, 'form form-contact', 'Website contact') if spec else '')


def split_contact(blocks):
    """split trailing [h2 'Contact', p, form] from a block list"""
    for i, b in enumerate(blocks):
        if b['t'] == 'form':
            j = i
            while j > 0 and not (blocks[j]['t'] in IS_H):
                j -= 1
            return blocks[:j], blocks[j:i + 1], blocks[i + 1:]
    return blocks, [], []


# ---------------------------------------------------------------- article pages
GLOSS = {}  # term(lower) -> (anchor id, display term, definition text), filled when the glossary page is built


def build_article(slug):
    head, bl = load(slug)
    crumb = ''
    if bl and bl[0]['t'] == 'button':
        crumb = crumb_link(bl[0]['href'], bl[0]['text'])
        bl = bl[1:]
    i = next(k for k, b in enumerate(bl) if b['t'] in IS_H)
    title = plain(bl[i])
    PAGE_TITLES[slug] = re.sub(r'<[^>]+>', '', title).lower()
    j = i + 1
    intro = []
    while j < len(bl) and bl[j]['t'] == 'p':
        intro.append(bl[j])
        j += 1
    pre = bl[:i]
    rest = bl[j:]
    # athlete-style picture cards before the first heading: IMG, p(title), p(desc)
    cards = []
    k = 0
    while k + 2 < len(rest) and rest[k]['t'] == 'img' and rest[k + 1]['t'] == 'p' and rest[k + 2]['t'] == 'p':
        cards.append(rest[k:k + 3])
        k += 3
    rest = rest[k:]
    # closing "Continue Learning" block
    tail = []
    for k, b in enumerate(rest):
        if b['t'] in IS_H and b['text'].strip().lower() == 'continue learning':
            tail = rest[k:]
            rest = rest[:k]
            break
    if not crumb and tail:
        tb = [b for b in tail if b['t'] == 'button']
        if tb:
            crumb = crumb_link(tb[0]['href'], tb[0]['text'])

    is_gloss = sum(1 for b in rest if b['t'] in IS_H and len(b['text'].strip()) == 1) > 5
    out, toc, letters = [], [], []
    st = {'faq': False, 'q': False, 'entry': False, 'started': False, 'letter': '', 'term': None, 'nfaq': 0}
    seen = {}

    def close_q():
        if st['q']:
            out.append('</div></details>')
            st['q'] = False

    def close_entry():
        if st['entry']:
            out.append('</section>')
            st['entry'] = False
            st['term'] = None

    def letter(l, html_=None, auto=False):
        close_entry()
        st['letter'] = l
        letters.append(l)
        out.append('<h2 class="letter" id="letter-%s"><span>%s</span></h2>' % (l.lower(), html_ or l))
        if auto:
            NOTES.append('Glossary: added the missing letter divider "%s" (its terms were filed under the previous letter).' % l)

    def term(html_, txt):
        close_entry()
        first = next((c.upper() for c in txt if c.isalpha()), '')
        if first and first != st['letter'] and first not in letters:
            letter(first, auto=True)
        tid = 't-' + slugify(txt)
        out.append('<section class="entry" data-term="%s"><h3 class="term" id="%s">%s</h3>' % (esc(txt.lower()), tid, html_))
        st['entry'] = True
        st['term'] = [tid, txt, None]

    for n, b in enumerate(rest):
        t = b['t']
        nxt = rest[n + 1] if n + 1 < len(rest) else None
        if t in IS_H:
            txt = b['text'].strip()
            if st['faq'] and txt.endswith('?') and t in ('h1', 'h2'):
                close_q()
                st['nfaq'] += 1
                out.append('<details class="faq"%s><summary><h3>%s</h3><i aria-hidden="true"></i></summary><div class="faq-a">' % (' open', nw(plain(b))))
                st['q'] = True
                continue
            close_q()
            if is_gloss and len(txt) == 1:
                st['started'] = True
                letter(txt, plain(b))
                continue
            if is_gloss and st['started']:
                if t != 'h3':
                    NOTES.append('Glossary: "%s" was styled as a section heading on the original; it is now a term like the others.' % txt)
                term(plain(b), txt)
                continue
            if t in ('h1', 'h2'):
                st['faq'] = txt.lower().startswith('frequently asked')
                hid = slugify(txt) or 's'
                seen[hid] = seen.get(hid, 0) + 1
                if seen[hid] > 1:
                    hid += '-%d' % seen[hid]
                toc.append((hid, plain(b)))
                out.append('<h2 id="%s">%s</h2>' % (hid, nw(plain(b))))
            else:
                out.append('<h3>%s</h3>' % nw(plain(b)))
        elif t == 'p':
            # a short unpunctuated paragraph directly followed by a definition is a term the original left unstyled
            if is_gloss and st['started'] and len(b['text']) < 60 and not b['text'].rstrip().endswith(('.', ':', '?')) and nxt and nxt['t'] == 'p':
                NOTES.append('Glossary: "%s" was plain text on the original; it is now a term like the others.' % b['text'].strip())
                term(b['html'], b['text'].strip())
            else:
                if st['term'] and st['term'][2] is None:
                    st['term'][2] = b['text']
                    GLOSS[st['term'][1].lower()] = tuple(st['term'])
                out.append('<p>%s</p>' % (b['html'] if (is_gloss or st['q'] is None) else link_terms(b['html'], slug)))
        elif t in ('ul', 'ol'):
            out.append('<%s>%s</%s>' % (t, ''.join('<li>%s</li>' % x for x in b['items']), t))
        elif t == 'button':
            out.append('<p class="actions">%s</p>' % btn(b))
        elif t == 'img':
            out.append('<figure><img src="%s" alt="%s" loading="lazy"></figure>' % (IMG.get(b['src'], ''), esc(b['alt'])))
    close_q()
    close_entry()

    cards_html = ''
    if cards:
        cs = []
        for n, (im, tt, dd) in enumerate(cards):
            cs.append('<article class="pic-card" data-reveal style="--d:%d"><div class="pic"><img src="%s" alt="%s" loading="lazy"></div><div class="pic-body"><h2>%s</h2><p>%s</p></div></article>'
                      % (n, IMG.get(im['src'], ''), esc(im['alt']), tt['html'], dd['html']))
        cards_html = '<section class="band band-paper pic-band"><div class="wrap"><div class="pic-grid">%s</div></div></section>' % ''.join(cs)

    if is_gloss:
        tools = '''<div class="gloss-tools">
  <label class="vh" for="gloss-q">Search the glossary</label>
  <input id="gloss-q" class="gloss-q" type="search" placeholder="Search terms" autocomplete="off">
  <nav class="az" aria-label="Glossary letters">%s</nav>
</div>''' % ''.join(('<a href="#letter-%s">%s</a>' % (l.lower(), l)) if l in letters else '<span aria-hidden="true">%s</span>' % l for l in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')
        layout = '<div class="wrap gloss">%s<article class="prose prose-gloss">%s<p class="gloss-none" hidden>No matching terms.</p></article></div>' % (tools, '\n'.join(out))
    else:
        side = ''
        if len(toc) >= 3:
            side = '<details class="toc" open><summary><span class="label">On this page</span><b class="toc-now" aria-hidden="true"></b><i aria-hidden="true"></i></summary><ol>%s</ol></details>' % ''.join(
                '<li><a href="#%s">%s</a></li>' % (h, nw(re.sub(r'<[^>]+>', '', x))) for h, x in toc)
        layout = '<div class="wrap article%s">%s<article class="prose">%s</article></div>' % ('' if side else ' no-toc', side, '\n'.join(out))

    tail_html = ''
    if tail:
        btns = [b for b in tail if b['t'] == 'button']
        others = [b for b in tail[1:] if b['t'] != 'button']
        tail_html = '''<section class="band band-ivory next-band">
  <div class="wrap center" data-reveal>
    <h2 class="display">%s</h2>
    %s
    <p class="actions">%s</p>
  </div>
</section>''' % (plain(tail[0]), flow(others), ' '.join(btn(b, 'btn btn-dark') for b in btns))

    body = hero(title, ps(intro), crumb, cls='hero-article') + flow(pre) + cards_html + \
        '<section class="band band-paper body-band">%s</section>' % layout + tail_html
    page(slug, head, '<div class="progress" aria-hidden="true"><i></i></div>' + body, 'gloss' if is_gloss else 'article')


def link_terms(html_, slug):
    """first mention of a glossary term in an article paragraph becomes a quiet link to its definition (wording unchanged)"""
    if not GLOSS:
        return html_
    used = LINKED.setdefault(slug, set())
    if len(used) >= 12:
        return html_
    title_l = PAGE_TITLES.get(slug, '')
    parts = re.split(r'(<a\b.*?</a>|<[^>]+>)', html_, flags=re.S)
    for term_l in sorted(GLOSS, key=len, reverse=True):
        if term_l in used or len(used) >= 12:
            continue
        tid, disp, definition = GLOSS[term_l]
        core = re.sub(r'\s*\([^)]*\)\s*$', '', term_l).strip()
        # never link the page's own subject, or terms too general to be worth a definition here
        if core in SKIP_TERMS or core in title_l or title_l.replace('-', ' ') in core.replace('-', ' '):
            continue
        variants = [disp]
        base = re.sub(r'\s*\([^)]*\)\s*$', '', disp).strip()
        if base != disp:
            variants.append(base)
        pat = re.compile(r'(?<![\w-])(%s)(?![\w-])' % '|'.join(re.escape(v) for v in variants), re.I)
        for k, part in enumerate(parts):
            if not part or part.startswith('<'):
                continue
            m = None
            for cand in pat.finditer(part):
                before = part[:cand.start()]
                pm = re.search(r"([A-Za-z][\w'\u2019-]*)\s+$", before)
                am = re.match(r"\s+([A-Z][\w-]*)", part[cand.end():])
                if pm and pm.group(1)[0].isupper() and pm.group(1).lower() not in STOPW and cand.group(1)[0].isupper():
                    continue  # e.g. "Total Disability" inside "Permanent Total Disability"
                if am and cand.group(1)[0].isupper() and am.group(1).lower() not in STOPW and am.group(1) not in ('Insurance',):
                    continue
                if am and am.group(1) == 'Insurance' and not term_l.endswith('insurance'):
                    continue
                m = cand
                break
            if m:
                parts[k] = part[:m.start()] + '<a class="gl" href="disability-insurance-glossary#%s" data-def="%s">%s</a>' % (tid, esc(definition or ''), m.group(1)) + part[m.end():]
                parts = re.split(r'(<a\b.*?</a>|<[^>]+>)', ''.join(parts), flags=re.S)
                used.add(term_l)
                break
    return ''.join(parts)


LINKED = {}
STOPW = set('a an the this that these those each every some any many most all both such our your their its his her no if when while where once unlike with without under and or but for to of in on at by from as is are was were may can will should must not rather because although though than then also even only either neither whether one two three four it they we you i he she'.split())
PAGE_TITLES = {}
SKIP_TERMS = {'disability insurance', 'income protection', 'individual disability insurance', 'insured', 'premium', 'policy', 'benefit amount', 'occupation'}


# ---------------------------------------------------------------- hub pages (card grids)
def build_hub(slug):
    head, bl = load(slug)
    crumb = ''
    if bl and bl[0]['t'] == 'button':
        crumb = crumb_link(bl[0]['href'], bl[0]['text'])
        bl = bl[1:]
    bl, contact, _ = split_contact(bl)
    title = plain(bl[0])
    j = 1
    intro = []
    while bl[j]['t'] == 'p':
        intro.append(bl[j])
        j += 1
    rest = bl[j:]
    grid_h = ''
    if rest and rest[0]['t'] in IS_H and 'choose a topic' in rest[0]['text'].lower():
        grid_h = plain(rest[0])
        rest = rest[1:]
    # Wix DOM order is loose: card titles can trail the cards, and the "Need Help" heading can sit among them.
    last_more = max([k for k, b in enumerate(rest) if b['t'] == 'button' and b['text'].strip().lower() == 'learn more'] or [-1])
    grid, after = rest[:last_more + 1], rest[last_more + 1:]
    need = [b for b in rest if b['t'] in IS_H and b['text'].strip().lower().startswith('need help')]
    titles = [b for b in rest if b['t'] in IS_H and b not in need]
    helpb = need + [b for b in after if b['t'] not in IS_H] if need else []
    pairs = []
    cur = []
    for b in grid:
        if b['t'] == 'p':
            cur.append(b)
        elif b['t'] == 'button':
            pairs.append((cur, b))
            cur = []
    assert len(titles) == len(pairs), (slug, len(titles), len(pairs))
    cards = []
    for n, (tb, (pp, bb)) in enumerate(zip(titles, pairs)):
        cards.append('''<article class="card" data-reveal style="--d:%d">
  <h3>%s</h3>
  %s
  <a class="more" href="%s"><span>%s</span>%s</a>
</article>''' % (n % 3, plain(tb), ps(pp), esc(bb['href']), bb['text'], ARROW))
    help_html = ''
    if helpb:
        hb = [b for b in helpb if b['t'] != 'button']
        btns = [b for b in helpb if b['t'] == 'button']
        pp = hb[1:]
        last = pp[-1] if pp else None
        help_html = '''<section class="band band-ink help-band">
  <div class="wrap split">
    <div data-reveal><h2 class="display">%s</h2></div>
    <div data-reveal style="--d:1">
      %s
      <div class="help-cta">%s<p class="actions">%s</p></div>
    </div>
  </div>
</section>''' % (plain(hb[0]), ps(pp[:-1]), '<p class="cta-line">%s</p>' % last['html'] if last else '', ' '.join(btn(b, 'btn btn-gold') for b in btns))
    body = hero(title, ps(intro), crumb, cls='hero-hub') + '''<section class="band band-paper grid-band">
  <div class="wrap">
    %s
    <div class="cards">%s</div>
  </div>
</section>''' % ('<h2 class="eyebrow center" data-reveal>%s</h2>' % grid_h if grid_h else '', ''.join(cards)) + help_html + (contact_section(slug, contact) if contact else '')
    page(slug, head, body, 'hub')


# ---------------------------------------------------------------- home
def lead_items(ul, cls, numbered=False):
    o = []
    for n, it in enumerate(ul['items']):
        m = re.match(r'\s*<strong>(.*?)</strong>\s*(.*)', it, re.S)
        if m:
            ttl, txt = m.group(1).strip(), m.group(2).strip()
        else:
            m2 = re.match(r'\s*([^:]{3,40}:)\s*(.*)', it, re.S)
            ttl, txt = (m2.group(1), m2.group(2)) if m2 else ('', it)
        num = '<span class="num" aria-hidden="true">%02d</span>' % (n + 1) if numbered else ''
        o.append('<li class="%s" data-reveal style="--d:%d">%s<div><strong>%s</strong> <span>%s</span></div></li>' % (cls, n % 2, num, ttl, txt))
    return ''.join(o)


def build_home():
    slug = 'index'
    head, bl = load(slug)
    H = [b for b in bl if b['t'] in IS_H]
    P = [b for b in bl if b['t'] == 'p']
    U = [b for b in bl if b['t'] == 'ul']
    B = [b for b in bl if b['t'] == 'button']
    # H: Source Brokerage(h2), statement(h3), ABOUT US, OUR SERVICES, WHO WE ARE, WHAT SETS US APART, OUR SERVICES(h6), TESTIMONIALS, quote(h4)
    name, statement, about_h, serv_h, who_h, apart_h, serv2_h, test_h, quote = H[:9]
    about_p = P[:2]
    who_p, ready_p, attrib = P[2], P[3], P[4]
    st = plain(statement)
    m = re.match(r'(.*?\.)\s+(.*)', st, re.S)
    s1, s2 = (m.group(1), m.group(2)) if m else (st, '')
    photo = img_like('2f83f5_ade3')

    body = '''<section class="hero hero-home">
  %s
  <div class="wrap">
    <div class="hero-in">
      <h1 class="eyebrow" data-reveal>%s</h1>
      <p class="statement" data-reveal style="--d:1">%s</p>
      <p class="statement-rest" data-reveal style="--d:2">%s</p>
      <p class="actions" data-reveal style="--d:3">%s</p>
    </div>
  </div>
</section>

<section class="band band-paper about" id="about">
  <div class="wrap about-grid">
    <div>
      <h2 class="eyebrow" data-reveal>%s</h2>
      <p class="big" data-reveal style="--d:1">%s</p>
    </div>
    <p class="big-2" data-reveal style="--d:2">%s</p>
  </div>
</section>

<div class="photo-band"><img src="%s" alt="" loading="lazy"></div>

<section class="band band-ivory services" id="services">
  <div class="wrap">
    <h2 class="display sec-title" data-reveal>%s</h2>
    <div class="row">
      <h3 class="row-h" data-reveal>%s</h3>
      <p class="row-lead" data-reveal style="--d:1">%s</p>
    </div>
    <div class="row">
      <h3 class="row-h" data-reveal>%s</h3>
      <ul class="features">%s</ul>
    </div>
    <div class="row">
      <h3 class="row-h" data-reveal>%s</h3>
      <ol class="steps">%s</ol>
    </div>
    <p class="closing" data-reveal>%s</p>
  </div>
</section>

<section class="band band-ink testimonials" id="testimonials">
  <div class="wrap">
    <h2 class="eyebrow" data-reveal>%s</h2>
    <figure class="quote" data-reveal style="--d:1">
      <blockquote><p>%s</p></blockquote>
      <figcaption>%s</figcaption>
    </figure>
  </div>
</section>''' % (art('home'), plain(name), s1, s2, btn(B[0], 'btn btn-gold'),
                 plain(about_h), about_p[0]['html'], about_p[1]['html'], photo,
                 plain(serv_h).title() if plain(serv_h).isupper() else plain(serv_h), plain(who_h), who_p['html'], plain(apart_h), lead_items(U[0], 'feature'),
                 plain(serv2_h), lead_items(U[1], 'step', True), ready_p['html'],
                 plain(test_h), plain(quote), attrib['html'])
    page(slug, head, body, 'home')


# ---------------------------------------------------------------- our services
def build_services():
    slug = 'our-services'
    head, bl = load(slug)
    H = [b for b in bl if b['t'] in IS_H]
    P = [b for b in bl if b['t'] == 'p']
    U = [b for b in bl if b['t'] == 'ul']
    B = [b for b in bl if b['t'] == 'button']
    IM = [b for b in bl if b['t'] == 'img']
    # H: OUR SERVICES(h2), tagline(h4), WHO WE ARE, WHAT SETS US APART, OUR SERVICES(h6), Need Further Support?(h2), 3x "Advisor <---> Advisor"(h1)
    top_h, tag, who_h, apart_h, serv_h, need_h = H[:6]
    models_h = H[6:9]
    who_p, ready_p, need_p, offer_p, why_p = P[0], P[1], P[2], P[3], P[4]
    mp = P[5:]
    # model paragraphs in DOM order: Wholesale | Fishing On Your Own, desc | Specialist, Closes | Fishing With A Guide, desc | Specialist Opens & Closes | Fishing For You, desc
    models = [dict(tag=[mp[0]], h=models_h[0], name=mp[1], desc=mp[2], img=IM[0]),
              dict(tag=[mp[3], mp[4]], h=models_h[1], name=mp[5], desc=mp[6], img=IM[1]),
              dict(tag=[mp[7]], h=models_h[2], name=mp[8], desc=mp[9], img=IM[2])]
    mods = []
    for n, m in enumerate(models):
        hh = re.sub(r'\s*&lt;---(?:&gt;|>)\s*', ' <span class="lr" aria-hidden="true"></span><span class="vh"> &lt;---&gt; </span> ', plain(m['h']))
        mods.append('''<article class="model" data-reveal style="--d:%d">
  <div class="model-pic"><img src="%s" alt="%s" loading="lazy">
    <div class="model-cap"><p class="model-tag">%s</p><h3>%s</h3></div>
  </div>
  <div class="model-body">
    <p class="model-name">%s</p>
    <p>%s</p>
  </div>
</article>''' % (n, IMG.get(m['img']['src'], ''), esc(m['img']['alt']), ' '.join('<span>%s</span>' % t['html'] for t in m['tag']), hh, m['name']['html'], m['desc']['html']))

    def kv(it):
        m = re.match(r'\s*([^:]{3,40}:)\s*(.*)', it, re.S)
        return '<strong>%s</strong> <span>%s</span>' % (m.group(1), m.group(2)) if m else it

    offer = ['<li data-reveal style="--d:%d">%s</li>' % (n, kv(it)) for n, it in enumerate([it for u in U[2:-1] for it in u['items']])]
    why = ['<li>%s</li>' % kv(it) for it in U[-1]['items']]

    body = hero(plain(top_h), '<p class="tagline">%s</p>' % plain(tag), extra='<p class="actions" data-reveal style="--d:2">%s</p>' % btn(B[0], 'btn btn-gold'), cls='hero-services') + '''
<section class="band band-ivory services">
  <div class="wrap">
    <div class="row first">
      <h2 class="row-h" data-reveal>%s</h2>
      <p class="row-lead" data-reveal style="--d:1">%s</p>
    </div>
    <div class="row">
      <h2 class="row-h" data-reveal>%s</h2>
      <ul class="features">%s</ul>
    </div>
    <div class="row">
      <h2 class="row-h" data-reveal>%s</h2>
      <ol class="steps">%s</ol>
    </div>
    <div class="closing-row" data-reveal><p class="closing">%s</p>%s</div>
  </div>
</section>

<section class="band band-paper support">
  <div class="wrap">
    <div class="support-head">
      <h2 class="display" data-reveal>%s</h2>
      <p class="lead-s" data-reveal style="--d:1">%s</p>
    </div>
    <h3 class="label" data-reveal>%s</h3>
    <ul class="offer">%s</ul>
    <div class="why" data-reveal>
      <h3 class="label">%s</h3>
      <ul>%s</ul>
    </div>
    <div class="models">%s</div>
  </div>
</section>''' % (plain(who_h), who_p['html'], plain(apart_h), lead_items(U[0], 'feature'), plain(serv_h), lead_items(U[1], 'step', True),
                 ready_p['html'], btn(B[1], 'btn btn-dark'),
                 plain(need_h), need_p['html'], offer_p['html'], ''.join(offer), why_p['html'], ''.join(why), ''.join(mods))
    page(slug, head, body, 'services')


# ---------------------------------------------------------------- learning center landing
def build_learning():
    slug = 'disability-insurance-learning-center'
    head, bl = load(slug)
    H = [b for b in bl if b['t'] in IS_H]
    P = [b for b in bl if b['t'] == 'p']
    B = [b for b in bl if b['t'] == 'button']
    what_h, explore_h, why_h, how_h, explore2_h = H[:5]
    what_p = P[0:2]
    sub_p = P[2]
    end_p = P[3:5]

    def split_br(b):
        parts = re.split(r'\s*<br>\s*', plain(b), maxsplit=1)
        return parts[0], (parts[1] if len(parts) > 1 else '')

    wt, wb = split_br(why_h)
    ht, hb = split_br(how_h)
    # original order kept: What is Disability Insurance? -> Explore the Learning Center -> Why / How -> Explore our Learning Center
    body = hero(plain(what_h), ps(what_p), cls='hero-learning', tag='h2') + '''
<section class="band band-paper explore-band">
  <div class="wrap explore">
    <div data-reveal>
      <h1 class="display">%s</h1>
    </div>
    <div data-reveal style="--d:1">
      <p class="lead-s">%s</p>
      <p class="actions">%s</p>
    </div>
  </div>
</section>
<section class="band band-ivory">
  <div class="wrap duo">
    <article class="panel" data-reveal><h3>%s</h3><p>%s</p></article>
    <article class="panel" data-reveal style="--d:1"><h3>%s</h3><p>%s</p></article>
  </div>
</section>
<section class="band band-ink next-band">
  <div class="wrap narrow center" data-reveal>
    <h3 class="display">%s</h3>
    %s
    <p class="actions">%s</p>
  </div>
</section>''' % (plain(explore_h), sub_p['html'], btn(B[0], 'btn btn-dark'), wt, wb, ht, hb, plain(explore2_h), ps(end_p), btn(B[1], 'btn btn-gold'))
    page(slug, head, body, 'learning')


# ---------------------------------------------------------------- carriers
CARRIERS = {'https://www.ameritas.com/': ('Ameritas', 1.15), 'https://www.assurity.com/': ('Assurity', 1.1), 'https://www.illinoismutual.com/': ('Illinois Mutual', 1.38),
            'https://www.principal.com/': ('Principal', 1.04), 'https://www.standard.com/': ('The Standard', .98), 'https://www.lloyds.com/': ("Lloyd's", 1.0),
            'https://www.reliancestandard.com/home/': ('Reliance Standard', 1.04), 'https://www.fslins.com/': ('Fidelity Security Life', 1.04)}


def build_carriers():
    slug = 'disability-insurance-carriers'
    head, bl = load(slug)
    bl, contact, _ = split_contact(bl)
    title = next(b for b in bl if b['t'] in IS_H)
    logos = []
    href = None
    n = 0
    for b in bl:
        if b['t'] == 'linkopen':
            href = b['href']
        elif b['t'] == 'linkclose':
            href = None
        elif b['t'] == 'img' and href:
            name, sc = CARRIERS.get(href, ('', 1))
            logos.append('<li data-reveal style="--d:%d"><a href="%s" target="_blank" rel="noopener" aria-label="%s"><img src="%s" alt="%s" style="--s:%s" loading="lazy"></a></li>'
                         % (n % 4, esc(href), esc(name), IMG.get(b['src'], ''), esc(name), sc))
            n += 1
    body = hero(plain(title), cls='hero-slim', pic=img_like('c26d60fa')) + '''<section class="band band-paper logos-band">
  <div class="wrap"><ul class="logos">%s</ul></div>
</section>''' % ''.join(logos) + (contact_section(slug, contact) if contact else '')
    page(slug, head, body, 'carriers')


# ---------------------------------------------------------------- quotes
def build_quotes():
    slug = 'quotes'
    head, bl = load(slug)
    H = [b for b in bl if b['t'] in IS_H]
    B = [b for b in bl if b['t'] == 'button']
    lead = plain(H[1])
    cards = ''.join('<a class="q-card" href="%s" data-reveal style="--d:%d"><span class="q-t">%s</span>%s</a>'
                    % (esc(b['href']), n % 3, b['text'], ARROW) for n, b in enumerate(B))
    body = hero(plain(H[0]), cls='hero-slim hero-quotes', extra='<h2 class="lead lead-h" data-reveal style="--d:1">%s</h2>' % lead) + '''<section class="band band-paper q-band">
  <div class="wrap"><div class="q-grid">%s</div></div>
</section>''' % cards
    page(slug, head, body, 'quotes')


# ---------------------------------------------------------------- quote forms
def build_form(slug):
    head, bl = load(slug)
    spec = load_form(slug)
    title = fx(slug, (spec or {}).get('title') or head['title'].split('|')[0]).strip()
    form = render_form(slug, spec, 'form form-quote', title) if spec else '<p>Form unavailable.</p>'
    body = hero(esc(title), crumb=crumb_link('quotes', 'Quotes'), cls='hero-slim hero-form', bg=img_like('8a70e43f')) + '''<section class="band band-ivory form-band">
  <div class="wrap form-wrap">%s</div>
</section>''' % form
    page(slug, head, body, 'form')


# ---------------------------------------------------------------- contact
def build_contact():
    slug = 'contact-10'
    head, bl = load(slug)
    H = [b for b in bl if b['t'] in IS_H]
    P = [b for b in bl if b['t'] == 'p']
    B = [b for b in bl if b['t'] == 'button']
    say, phone_h, emails_h, office_h, addr_h, hours_h = H[:6]
    intro, phone = P[0], P[1]
    groups = []
    k = 2
    while k < len(P) and ('mailto:' in P[k]['html'] or P[k]['text'].endswith(':')):
        if 'mailto:' not in P[k]['html']:
            groups.append([P[k]['html'], []])
        else:
            groups[-1][1].append(P[k]['html'])
        k += 1
    addr = P[k]
    days = P[k + 1:k + 4]
    times = P[k + 4:k + 7]
    spec = load_form('_contact')
    g = ''.join('<div class="mail-g"><p class="mail-l">%s</p>%s</div>' % (l, ''.join('<p>%s</p>' % e for e in es)) for l, es in groups)
    hours = ''.join('<div class="hr"><p>%s</p><p>%s</p></div>' % (d['html'], t['html']) for d, t in zip(days, times))
    body = hero(plain(say), '<p>%s</p>' % intro['html'], cls='hero-contact') + '''<section class="band band-paper">
  <div class="wrap split contact-split">
    <div>
      <div class="c-block" data-reveal>
        <h3 class="label">%s</h3>
        <p class="phone"><a href="tel:888-543-3634">%s</a></p>
      </div>
      <div class="c-block" data-reveal style="--d:1">
        <h5 class="label">%s</h5>
        <div class="mails">%s</div>
      </div>
    </div>
    <div>%s</div>
  </div>
</section>
<section class="band band-ivory office">
  <div class="wrap office-grid">
    <a class="office-logo" href="./" data-reveal><img src="assets/img/sb-logo.png" alt="Source Brokerage" width="1500" height="1500" loading="lazy"></a>
    <div class="office-info">
      <h2 class="display" data-reveal>%s</h2>
      <div class="office-cols">
        <div data-reveal style="--d:1">
          <h3 class="label">%s</h3>
          <p class="addr">%s</p>
        </div>
        <div data-reveal style="--d:2">
          <h3 class="label">%s</h3>
          <div class="hours">%s</div>
        </div>
      </div>
      <p class="actions" data-reveal>%s</p>
    </div>
  </div>
</section>''' % (plain(phone_h), phone['html'], plain(emails_h), g, render_form(slug, spec, 'form form-contact', 'Website contact') if spec else '',
                 plain(office_h), plain(addr_h), addr_lines(addr['html']), plain(hours_h), hours, btn(B[0], 'btn btn-dark'))
    page(slug, head, body, 'contact')


# ---------------------------------------------------------------- assets
IMG = {}


def prepare_images():
    """copy/resize original images into docs/assets/img and fill IMG map (original src -> site path).
    content/images.json remembers the mapping so the site rebuilds without the (git-ignored) originals."""
    os.makedirs(SITE + '/assets/img', exist_ok=True)
    if os.path.exists('content/images.json') and not os.path.exists('original/img/index.json'):
        IMG.update(json.load(open('content/images.json')))
        return
    from PIL import Image
    idx = json.load(open('original/img/index.json'))
    for src, meta in idx.items():
        f = 'original/img/' + meta['file']
        ext = meta['file'].rsplit('.', 1)[-1].lower() if '.' in meta['file'] else ''
        if ext not in ('jpg', 'jpeg', 'png', 'gif') or meta.get('bytes', 0) < 500 or not os.path.exists(f):
            continue
        base = re.sub(r'[^a-z0-9]+', '-', meta['file'].rsplit('.', 1)[0].lower())[:28].strip('-')
        big = ext in ('jpg', 'jpeg') and meta.get('bytes', 0) > 400000
        out = 'assets/img/%s.%s' % (base, 'jpg' if big else ext)
        if not os.path.exists(SITE + '/' + out):
            if big:
                im = Image.open(f).convert('RGB')
                im.thumbnail((2000, 2000))
                im.save(SITE + '/' + out, quality=80, optimize=True, progressive=True)
            else:
                shutil.copy(f, SITE + '/' + out)
        IMG[src] = out
        if meta['file'].startswith('1c1eb5_df2fdb3f'):
            im = Image.open(f).convert('RGBA')
            im = im.crop(im.getchannel('A').point(lambda a: 255 if a > 8 else 0).getbbox())
            im.save(SITE + '/assets/img/sb-logo.png')
        if meta['file'].startswith('1c1eb5_c603470a'):
            shutil.copy(f, SITE + '/assets/img/favicon.png')
    json.dump(IMG, open('content/images.json', 'w'), indent=1)


def build_redirects():
    """old page addresses that the live site forwards today: a small forwarding page for each, plus a rules file for hosts that support real redirects"""
    p = 'redirects/redirects.json'
    if not os.path.exists(p):
        return 0
    rules = []
    for r in json.load(open(p))['forwarded']:
        old = r['old'].strip('/')
        new = r['to'].strip('/')
        if not old or '/' in old or '.' in old or not os.path.exists(os.path.join(SITE, (new or 'index') + '.html')):
            continue
        target = new or './'
        open(os.path.join(SITE, old + '.html'), 'w').write(
            '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>Source Brokerage</title>\n'
            '<meta name="robots" content="noindex, nofollow">\n<link rel="canonical" href="%s/%s">\n'
            '<meta http-equiv="refresh" content="0; url=%s">\n</head>\n<body>\n<p><a href="%s">This page has moved.</a></p>\n</body>\n</html>\n'
            % (BASE, new, target, target))
        rules.append('/%s  /%s  301' % (old, new))
    open(os.path.join(SITE, '_redirects'), 'w').write('\n'.join(rules) + ('\n' if rules else ''))
    return len(rules)


HUBS = ['disability-insurance-resources', 'individual-disability-insurance', 'business-disability-insurance',
        'specialized-disability-insurance-solutions', 'disability-insurance-markets']
FORMS = ['long-term-disability-quote-request', 'copy-of-long-term-disability-quote-re-2', 'business-overhead-expense-quote',
         'copy-of-business-overhead-quote-request', 'copy-of-long-term-disability-quote-re', 'copy-of-long-term-disability-quote-re-1']
CUSTOM = {'index': build_home, 'our-services': build_services, 'disability-insurance-learning-center': build_learning,
          'disability-insurance-carriers': build_carriers, 'quotes': build_quotes, 'contact-10': build_contact}


def main():
    os.makedirs(SITE + '/assets', exist_ok=True)
    prepare_images()
    shutil.copy('src/site.css', SITE + '/assets/site.css')
    shutil.copy('src/site.js', SITE + '/assets/site.js')
    open(SITE + '/robots.txt', 'w').write('User-agent: *\nDisallow: /\n')
    open(SITE + '/.nojekyll', 'w').write('')
    slugs = sorted(os.path.basename(f)[:-5] for f in glob.glob('original/json/*.json'))
    # the glossary is built first so articles can link their first mention of each term to its definition
    order = ['disability-insurance-glossary'] + [s for s in slugs if s != 'disability-insurance-glossary']
    for s in order:
        if s in CUSTOM:
            CUSTOM[s]()
        elif s in HUBS:
            build_hub(s)
        elif s in FORMS:
            build_form(s)
        else:
            build_article(s)
    nred = build_redirects()
    json.dump(sorted(set(NOTES)), open('content/build-notes.json', 'w'), indent=1)
    print('old addresses carried:', nred)
    print('built', len(slugs), 'pages;', len(GLOSS), 'glossary terms;', sum(len(v) for v in LINKED.values()), 'term links;', len(set(NOTES)), 'notes')


if __name__ == '__main__':
    main()
