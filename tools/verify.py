#!/usr/bin/env python
"""Verify the rebuilt static site in ./site against the captured Wix originals.

usage:  .venv/bin/python tools/verify.py [--site DIR] [-q] [-v] [slug ...]

No slugs = every page listed in original/urls.txt.  Prints one PASS/FAIL line
per page, the details of failures (and warnings), then `VERIFY: X/N pages pass`.
Exit status is non-zero when any page or any site-level check fails.
See tools/VERIFY-NOTES.txt for what each check means.
"""
import argparse
import bisect
import json
import os
import posixpath
import re
import sys
import unicodedata
from urllib.parse import urlsplit, unquote

from bs4 import BeautifulSoup, NavigableString, Tag

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIG_HOSTS = ('sourcebrokerage.com',)
BANNED_HOSTS = ('wixstatic.com', 'parastorage.com')
# Wix template social icons, deliberately dropped (host without www. + path)
WIX_SOCIAL = {'facebook.com/wix', 'twitter.com/wix', 'instagram.com/wix', 'linkedin.com/company/wix-com'}
# (label, slug) in menu order; '' = home page
MENU = [('About Us', ''), ('Our Services', 'our-services'),
        ('Learning Center', 'disability-insurance-learning-center'),
        ('Our Carriers', 'disability-insurance-carriers'), ('Quotes', 'quotes'),
        ('Testimonials', ''), ('Contact', 'contact-10')]
# Wix helper text that is not real content
IGNORE_TEXT = {'use tab to navigate through the menu items.', 'top of page', 'bottom of page',
               'skip to main content', 'more...', 'more'}
# Text that is in the original HTML but hidden until something happens (form
# success message).  Allowed in the new page, not required.
OPTIONAL_TEXT = {'thanks for submitting!'}

SKIP_TAGS = {'script', 'style', 'noscript', 'svg', 'template', 'head', 'title', 'meta', 'link'}
INLINE_TAGS = {'a', 'span', 'strong', 'b', 'em', 'i', 'u', 's', 'sup', 'sub', 'small', 'mark', 'abbr',
               'cite', 'code', 'font', 'q', 'time', 'wbr', 'big', 'ins', 'del', 'var', 'kbd', 'bdi', 'bdo'}

ZW = re.compile('[​-‏‪-‮⁠-⁤﻿­]')
QUOTE1 = re.compile('[‘’‚‛′ʼ`´]')
QUOTE2 = re.compile('[“”„‟″«»]')
DASH = re.compile('[‐-―−﹘﹣－]')
WS = re.compile(r'\s+')


def norm(s):
    """Comparison form: NFKC, no zero-width chars / nbsp, straight quotes, plain
    hyphens, single spaces, lower case."""
    s = ZW.sub('', s or '')
    s = unicodedata.normalize('NFKC', s)
    s = QUOTE1.sub("'", s)
    s = QUOTE2.sub('"', s)
    s = DASH.sub('-', s)
    return WS.sub(' ', s).strip().lower()


def tidy(s):
    """Display form (keeps case)."""
    return WS.sub(' ', ZW.sub('', s or '').replace('\xa0', ' ')).strip()


def sq(s):
    return norm(s).replace(' ', '')


def strip_star(t):
    """Drop required-field asterisks."""
    t = t.strip()
    while t.endswith('*'):
        t = t[:-1].rstrip()
    while t.startswith('*'):
        t = t[1:].lstrip()
    return t


# ---------------------------------------------------------------- text walk

def wix_anchor(el):
    """Wix page anchors: an invisible <div role=region aria-label=X> holding
    only the anchor's name ("top of page", "Testimonials", ...)."""
    return (el.name == 'div' and el.get('role') == 'region' and 'ignore-focus' in el.get('class', [])
            and tidy(el.get_text()) == tidy(el.get('aria-label', '')))


def text_blocks(root):
    """Visible text of `root` as a list of (text, kind) blocks.  Inline tags are
    glued together, everything else starts a new block.  Also yields input
    placeholders, <option> labels and submit-button values.  kind is 'button'
    for text inside <button>, 'attr' for attribute-derived text, else 'text'."""
    out = []
    buf = []

    def flush(kind):
        if buf:
            t = strip_star(re.sub(r'\s+([,.;:!?])', r'\1', tidy(''.join(buf))))
            del buf[:]
            if t:
                out.append((t, kind))

    def visit(node, kind):
        for c in node.children:
            if isinstance(c, NavigableString):
                if type(c) is NavigableString:  # not Comment / CData / Doctype
                    buf.append(str(c))
                continue
            if not isinstance(c, Tag):
                continue
            n = c.name
            if n in SKIP_TAGS or wix_anchor(c):
                continue
            if n == 'br':
                buf.append(' ')
            elif n in ('input', 'textarea'):
                flush(kind)
                typ = (c.get('type') or '').lower()
                if typ == 'hidden':
                    continue
                if c.get('placeholder') and tidy(c['placeholder']):
                    out.append((tidy(c['placeholder']), 'attr'))
                if n == 'input' and typ in ('submit', 'button', 'reset') and tidy(c.get('value', '')):
                    out.append((tidy(c['value']), 'attr'))
            elif n == 'select':
                flush(kind)
                for o in c.find_all('option'):
                    t = tidy(o.get_text())
                    if t:
                        out.append((t, 'attr'))
            elif n in INLINE_TAGS:
                # a space at inline edges is harmless (comparison ignores
                # spaces) and keeps adjacent <span>s from fusing into one word
                buf.append(' ')
                visit(c, kind)
                buf.append(' ')
            else:
                flush(kind)
                visit(c, 'button' if n == 'button' else kind)
                flush('button' if n == 'button' else kind)

    if root is not None:
        visit(root, 'text')
        flush('text')
    res = []
    for t, k in out:
        if norm(t) in IGNORE_TEXT or not sq(t):
            continue
        # Wix dropdowns render the label and then a button repeating it
        # (and date boxes show "Day" as label and again as placeholder)
        if k in ('button', 'attr') and res and norm(res[-1][0]) == norm(t):
            continue
        res.append((t, k))
    return res


class Hay(object):
    """Whitespace-free haystack that remembers where word/block breaks were, so
    that needles must start and end on a break, and that lets each stretch of
    text satisfy only one needle (so repeated blocks must be repeated)."""

    def __init__(self, texts):
        chars = []
        brk = []
        pending = True
        for ch in ' '.join(norm(t) for t in texts):
            if ch == ' ':
                pending = True
            else:
                chars.append(ch)
                brk.append(pending)
                pending = False
        self.s = ''.join(chars)
        self.brk = brk
        self.used = bytearray(len(self.s))

    def _edge(self, i):
        s = self.s
        return i <= 0 or i >= len(s) or self.brk[i] or not s[i].isalnum() or not s[i - 1].isalnum()

    def take(self, needle, lo=0, hi=None):
        """First free, properly bounded occurrence inside [lo, hi); marks it
        used.  -1 if none."""
        s = self.s
        n = len(needle)
        hi = len(s) if hi is None else hi
        i = s.find(needle, lo, hi)
        while i != -1:
            if self._edge(i) and self._edge(i + n) and self.used.find(b'\x01', i, i + n) == -1:
                self.used[i:i + n] = b'\x01' * n
                return i
            i = s.find(needle, i + 1, hi)
        return -1

    def release(self, i, n):
        self.used[i:i + n] = bytes(n)

    def has(self, needle):
        return needle in self.s

    def prefix_len(self, needle):
        """Length of the longest prefix of needle found anywhere."""
        lo, hi = 0, len(needle)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if needle[:mid] in self.s:
                lo = mid
            else:
                hi = mid - 1
        return lo


def lis_indices(seq):
    """Indices of one longest strictly increasing subsequence of seq."""
    tails, tails_idx, prev = [], [], [-1] * len(seq)
    for i, v in enumerate(seq):
        k = bisect.bisect_left(tails, v)
        if k == len(tails):
            tails.append(v)
            tails_idx.append(i)
        else:
            tails[k] = v
            tails_idx[k] = i
        prev[i] = tails_idx[k - 1] if k else -1
    res = set()
    i = tails_idx[-1] if tails_idx else -1
    while i != -1:
        res.add(i)
        i = prev[i]
    return res


def diverge_hint(hay, text):
    """Where does the new page stop agreeing with this original block?"""
    needle = sq(text)
    k = hay.prefix_len(needle)
    if k < 12 or k >= len(needle):
        return ''
    # map squashed offset k back into the display text
    cnt = 0
    for pos, ch in enumerate(text):
        if cnt >= k:
            return ' [new page differs near: "...%s"]' % text[max(0, pos - 25):pos + 30]
        if sq(ch):
            cnt += len(sq(ch))
    return ''


# ---------------------------------------------------------------- typo fixes

def load_fixes(path):
    if not os.path.exists(path):
        return []
    data = json.load(open(path, encoding='utf-8'))
    out = []
    for f in data:
        if isinstance(f, dict) and f.get('from') and 'to' in f:
            out.append({'slug': f.get('slug', '*') or '*', 'from': f['from'], 'to': f['to'], 'n': 0})
    return out


def replace_fix(cur, a, b):
    """Replace a with b in cur, leaving alone places that already read b
    (e.g. from "the business" to "the business." where the full stop exists)."""
    off = b.find(a)
    res, i = [], 0
    while True:
        j = cur.find(a, i)
        if j == -1:
            break
        if off != -1 and j - off >= 0 and cur[j - off:j - off + len(b)] == b:
            res.append(cur[i:j + len(a)])
        else:
            res.append(cur[i:j] + b)
        i = j + len(a)
    res.append(cur[i:])
    return ''.join(res)


class Fixer(object):
    def __init__(self, fixes, slug):
        home = ('index', 'home', '', '/')
        self.fixes = [f for f in fixes if f['slug'] in ('*', slug) or (slug == 'index' and f['slug'] in home)]
        self.applied = 0
        self.hits = set()

    def __call__(self, text, count=True):
        """Return text with every applicable fix applied (comparison is done on
        normalised text; the result is only ever compared, never shown)."""
        out = text
        for k, f in enumerate(self.fixes):
            a, b = norm(f['from']), norm(f['to'])
            if not a:
                continue
            cur = norm(out)
            new = replace_fix(cur, a, b)
            if a == b:
                # case-only / spacing-only fix: invisible to the comparison
                if a not in cur:
                    continue
            elif new != cur:
                out = new
            elif sq(f['from']) == sq(cur) and sq(f['to']) != sq(cur):
                out = b
            else:
                continue
            if count:
                self.applied += 1
                f['n'] += 1
            self.hits.add(k)
        return out

    def unused(self):
        return [f for k, f in enumerate(self.fixes) if k not in self.hits and f['slug'] != '*']


# ---------------------------------------------------------------- links

def host_of(netloc):
    h = netloc.lower().split('@')[-1].split(':')[0]
    return h[4:] if h.startswith('www.') else h


def host_in(h, hosts):
    return any(h == x or h.endswith('.' + x) for x in hosts)


def classify_orig(href):
    """Original (Wix) href -> (kind, key) ; kind in page/mailto/tel/ext/anchor/social/other."""
    href = (href or '').strip()
    low = href.lower()
    if low.startswith('mailto:'):
        return ('mailto', mail_key(href))
    if low.startswith('tel:'):
        return ('tel', re.sub(r'\D', '', href))
    if low.startswith('#') or low.startswith('./#') or low.startswith('javascript:') or not href:
        return ('anchor', href)
    u = urlsplit(href)
    if not u.netloc:
        p = u.path.strip('./').strip('/')
        return ('page', p) if p or not u.fragment else ('anchor', href)
    h = host_of(u.netloc)
    if host_in(h, ORIG_HOSTS):
        return ('page', unquote(u.path).strip('/'))
    key = ext_key(u)
    if key in WIX_SOCIAL:
        return ('social', key)
    return ('ext', key)


def ext_key(u):
    k = host_of(u.netloc) + unquote(u.path).rstrip('/')
    return k + ('?' + u.query if u.query else '')


def mail_key(href):
    return unquote(href.split(':', 1)[1].split('?', 1)[0]).strip().lower()


def mail_query(href):
    return norm(unquote(href.split('?', 1)[1])) if '?' in href else ''


class Site(object):
    def __init__(self, d):
        self.dir = d
        self.files = set()
        if os.path.isdir(d):
            for base, dirs, files in os.walk(d):
                dirs[:] = [x for x in dirs if x != '.git']
                for f in files:
                    self.files.add(os.path.relpath(os.path.join(base, f), d).replace(os.sep, '/'))
        self._css = {}

    def page_file(self, slug):
        return 'index.html' if slug in ('', 'index') else slug + '.html'

    def resolve(self, ref, base=''):
        """Resolve a relative reference.  Returns (kind, value):
        ('page', slug) / ('file', relpath) / ('missing', relpath) / ('outside', path)."""
        path = unquote(urlsplit(ref).path)
        full = posixpath.normpath(posixpath.join(base, path)) if path else (base or '.')
        if full.startswith('..'):
            return ('outside', full)
        if full in ('.', ''):
            return ('page', '') if 'index.html' in self.files else ('missing', 'index.html')
        isdir = path.endswith('/')
        if not isdir and full in self.files:
            if full.endswith('.html') and '/' not in full:
                s = full[:-5]
                return ('page', '' if s == 'index' else s)
            return ('file', full)
        if not isdir and full + '.html' in self.files:
            return ('page', '' if full == 'index' else full) if '/' not in full else ('file', full + '.html')
        if full + '/index.html' in self.files:
            return ('file', full + '/index.html')
        return ('missing', full)

    def css_refs(self, rel):
        """url()/@import references inside a local CSS file -> list of raw refs."""
        if rel not in self._css:
            try:
                txt = open(os.path.join(self.dir, rel), encoding='utf-8', errors='replace').read()
            except OSError:
                txt = ''
            self._css[rel] = css_urls(txt)
        return self._css[rel]


CSS_URL = re.compile(r'''url\(\s*(['"]?)(.*?)\1\s*\)''', re.I)
CSS_IMPORT = re.compile(r'''@import\s+(['"])(.*?)\1''', re.I)


def css_urls(txt):
    txt = re.sub(r'/\*.*?\*/', '', txt, flags=re.S)
    return [m.group(2).strip() for m in CSS_URL.finditer(txt)] + [m.group(2).strip() for m in CSS_IMPORT.finditer(txt)]


# ---------------------------------------------------------------- originals

def read_soup(path):
    with open(path, encoding='utf-8', errors='replace') as f:
        return BeautifulSoup(f.read(), 'lxml')


def meta_content(soup, name):
    for m in soup.find_all('meta'):
        if (m.get('name') or '').strip().lower() == name:
            return m.get('content', '') or ''
    return None


def json_texts(blocks):
    """Every visible string the JSON extraction recorded for a block list."""
    out = []
    for b in blocks:
        t = b.get('t')
        if t in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p'):
            out.append(BeautifulSoup(b.get('html', ''), 'lxml').get_text())
        elif t in ('ul', 'ol'):
            out.extend(BeautifulSoup(i, 'lxml').get_text() for i in b.get('items', []))
        elif t in ('button', 'btn'):
            out.append(b.get('text', ''))
        elif t == 'form':
            for f in b.get('fields', []):
                if f.get('tag') in ('label', 'legend', 'button'):
                    out.append(f.get('text') or '')
                if f.get('placeholder'):
                    out.append(f['placeholder'])
                out.extend(f.get('options') or [])
    res = []
    for t in out:
        t = strip_star(tidy(t))
        if t and sq(t) and norm(t) not in IGNORE_TEXT:
            res.append(t)
    return res


def form_spec(form):
    """Original form -> {'labels': [text...], 'required': [text...]}."""
    toks = []

    def walk(el):
        for c in el.children:
            if isinstance(c, NavigableString):
                if type(c) is NavigableString and tidy(str(c)):
                    toks.append(('T', tidy(str(c))))
            elif isinstance(c, Tag):
                n = c.name
                if n in SKIP_TAGS:
                    continue
                if n in ('input', 'textarea'):
                    typ = (c.get('type') or n).lower()
                    if typ == 'hidden':
                        continue
                    req = c.has_attr('required') or c.get('aria-required') == 'true'
                    toks.append(('I', typ, req))
                elif n == 'select':
                    toks.append(('I', 'select', c.has_attr('required') or c.get('aria-required') == 'true'))
                    for o in c.find_all('option'):
                        if tidy(o.get_text()):
                            toks.append(('T', tidy(o.get_text())))
                elif n == 'button':
                    t = tidy(c.get_text(' '))
                    if t:
                        toks.append(('B', t))
                else:
                    walk(c)

    walk(form)
    labels, required = [], []
    texts = [i for i, t in enumerate(toks) if t[0] in ('T', 'B') and t[1] != '*']
    for n, i in enumerate(toks):
        if i[0] in ('T', 'B') and i[1] != '*':
            t = strip_star(i[1])
            if not t or norm(t) in OPTIONAL_TEXT or norm(t) in IGNORE_TEXT:
                continue
            if i[0] == 'B' and labels and norm(labels[-1]) == norm(t):
                continue
            labels.append(t)
            if i[1].endswith('*') or (n + 1 < len(toks) and toks[n + 1] == ('T', '*')):
                required.append(t)
        elif i[0] == 'I' and i[2]:
            if i[1] in ('checkbox', 'radio'):
                nxt = [k for k in texts if k > n and toks[k][0] == 'T']
                if nxt:
                    required.append(strip_star(toks[nxt[0]][1]))
            else:
                prv = [k for k in texts if k < n and toks[k][0] == 'T']
                if prv:
                    required.append(strip_star(toks[prv[-1]][1]))
    seen, req = set(), []
    for r in required:
        if r and norm(r) not in seen and norm(r) not in OPTIONAL_TEXT:
            seen.add(norm(r))
            req.append(r)
    return {'labels': labels, 'required': req}


def load_original(slug):
    """slug: 'index' for the home page."""
    soup = read_soup(os.path.join(ROOT, 'original', 'html', slug + '.html'))
    o = {'title': tidy(soup.title.get_text()) if soup.title else '',
         'desc': meta_content(soup, 'description')}
    main = soup.find('main')
    o['main'] = [t for t, k in text_blocks(main)]
    o['footer'] = [t for t, k in text_blocks(soup.find('footer'))]
    o['all'] = [t for t, k in text_blocks(soup.body or soup)]
    o['json_only'] = []
    jpath = os.path.join(ROOT, 'original', 'json', slug + '.json')
    if os.path.exists(jpath):
        j = json.load(open(jpath, encoding='utf-8'))
        mine = Hay(o['main']).s
        for t in json_texts(j.get('main', [])):
            if sq(t) not in mine and norm(t) not in OPTIONAL_TEXT:
                o['json_only'].append(t)
        o['main'].extend(o['json_only'])
        if tidy(j.get('head', {}).get('title', '')) != o['title']:
            o['json_title_differs'] = True
    o['links'] = []
    for part, el in (('main', main), ('footer', soup.find('footer'))):
        for a in (el.find_all('a', href=True) if el else []):
            kind, key = classify_orig(a['href'])
            label = ' '.join(t for t, k in text_blocks(a))
            o['links'].append({'part': part, 'kind': kind, 'key': key, 'href': a['href'], 'label': label,
                               'img': bool(a.find('img')) and not label})
    o['forms'] = [form_spec(f) for f in (main.find_all('form') if main else [])]
    return o


# ---------------------------------------------------------------- page check

class Report(object):
    def __init__(self, slug):
        self.slug = slug
        self.fails = []
        self.warns = []
        self.stats = []

    def fail(self, check, msg):
        self.fails.append('[%s] %s' % (check, msg))

    def warn(self, check, msg):
        self.warns.append('[%s] %s' % (check, msg))


def clip(t, n=100):
    t = tidy(t)
    return t[:n] + ('...' if len(t) > n else '')


def control_required(c):
    return c.has_attr('required') or (c.get('aria-required') or '').lower() == 'true'


def own_label(el):
    return ' '.join(t for t, k in text_blocks(el) if k != 'attr')


def required_state(form, soup, label):
    """Is the field labelled `label` required in the new form?
    -> 'yes' / 'no' / 'marked' (asterisk or class only) / 'unknown'."""
    want = sq(label)
    state = 'unknown'
    rank = {'unknown': 0, 'no': 1, 'marked': 2, 'yes': 3}

    def up(s):
        nonlocal state
        if rank[s] > rank[state]:
            state = s

    def marked(el):
        cls = ' '.join(el.get('class', [])).lower()
        return '*' in el.get_text() or 'required' in cls or el.has_attr('data-required')

    ctl = ['input', 'select', 'textarea']
    for lab in form.find_all('label'):
        if sq(own_label(lab)) != want:
            continue
        targets = []
        if lab.get('for'):
            t = soup.find(id=lab['for'])
            if t is not None:
                targets.append(t)
        targets += lab.find_all(ctl)
        if not targets:
            sib = lab.find_next(ctl)
            if sib is not None and form in sib.parents:
                targets.append(sib)
        if any(control_required(t) for t in targets):
            up('yes')
        elif not targets:
            if marked(lab):
                up('marked')
        else:
            # a radio in a group is required when any radio of that name is
            names = {t.get('name') for t in targets if t.get('type') in ('radio', 'checkbox') and t.get('name')}
            if any(control_required(x) for x in form.find_all('input') if x.get('name') in names):
                up('yes')
            else:
                up('no')
    for leg in form.find_all(['legend']) + form.find_all(attrs={'role': ['group', 'radiogroup']}):
        box = leg.find_parent('fieldset') if leg.name == 'legend' else leg
        if box is None:
            continue
        if leg.name == 'legend':
            name = own_label(leg)
        else:
            name = leg.get('aria-label') or ''
            if leg.get('aria-labelledby'):
                ref = soup.find(id=leg['aria-labelledby'])
                name = own_label(ref) if ref is not None else name
        if sq(strip_star(name)) != want:
            continue
        if control_required(box) or box.has_attr('data-required') or any(control_required(c) for c in box.find_all(ctl)):
            up('yes')
        elif marked(leg) or 'required' in ' '.join(box.get('class', [])).lower():
            up('marked')
        else:
            up('no')
    for c in form.find_all(ctl):
        for attr in ('placeholder', 'aria-label', 'title'):
            if c.get(attr) and sq(strip_star(c[attr])) == want:
                up('yes' if control_required(c) else 'no')
    if state == 'unknown':
        # last resort: any element carrying exactly this text; look at the
        # controls of the smallest enclosing box that has some
        for el in form.find_all(True):
            if el.name in ctl or el.name == 'option' or sq(own_label(el)) != want:
                continue
            box = el
            for _ in range(4):
                if box is form or box.find(ctl) is not None:
                    break
                box = box.parent
            if box is form or box is None:
                continue
            if any(control_required(c) for c in box.find_all(ctl)) or box.has_attr('data-required'):
                up('yes')
            elif '*' in box.get_text():
                up('marked')
    return state


def check_page(slug, site, fixes, opts):
    """slug uses 'index' for home."""
    rep = Report(slug)
    orig = load_original(slug)
    rel = site.page_file(slug)
    # 1 ---------------------------------------------------------------- exists
    if rel not in site.files:
        rep.fail('1 file', 'page file missing: %s' % os.path.join(os.path.relpath(site.dir), rel))
        return rep
    soup = read_soup(os.path.join(site.dir, rel))
    fx = Fixer(fixes, slug)
    main = soup.find('main')
    header = soup.find('header')
    footer = soup.find('footer')
    if main is None:
        rep.fail('2 wording', 'new page has no <main> element (checking <body> instead)')
        main = soup.body or soup
    if len(soup.find_all('main')) > 1:
        rep.warn('2 wording', 'more than one <main> element; only the first is checked')

    # 2/3 ------------------------------------------------------------ wording
    new_main = [t for t, k in text_blocks(main)]
    new_foot = [t for t, k in text_blocks(footer)] if footer is not None and footer not in main.descendants else []
    hay = Hay(new_main + ['\n'] + new_foot)
    items = []  # (part, index, original text, needle, unfixed needle)
    for part in ('main', 'footer'):
        for i, t in enumerate(orig[part]):
            if norm(t) in OPTIONAL_TEXT:
                continue
            fixed = fx(t)
            items.append({'part': part, 'i': i, 'text': t, 'needle': sq(fixed), 'raw': sq(t), 'pos': -1})
    for it in sorted(items, key=lambda x: (-len(x['needle']), x['part'] != 'main', x['i'])):
        if it['needle']:
            it['pos'] = hay.take(it['needle'])
            it['used'] = it['needle']
            if it['pos'] == -1 and it['needle'] != it['raw']:
                it['pos'] = hay.take(it['raw'])
                it['unfixed'] = it['pos'] != -1
                it['used'] = it['raw']
    n_missing = 0
    for it in items:
        if it['pos'] != -1 or not it['needle']:
            continue
        where = '' if it['part'] == 'main' else ' (site footer)'
        n_missing += 1
        if hay.has(it['needle']):
            n = sum(1 for x in items if x['needle'] == it['needle'])
            rep.fail('2 wording', 'text appears fewer times than in the original (%dx there)%s: "%s"'
                     % (n, where, clip(it['text'])))
        else:
            rep.fail('2 wording', 'MISSING%s: "%s"%s' % (where, clip(it['text']), diverge_hint(hay, it['text'])))
    for it in items:
        if it.get('unfixed'):
            rep.warn('3 typo', 'approved typo fix NOT applied in new page%s: "%s"' % (
                '' if it['part'] == 'main' else ' (site footer)', clip(it['text'])))
    found = [it for it in items if it['part'] == 'main' and it['pos'] != -1]
    keep = lis_indices([it['pos'] for it in found])
    # a block that also occurs elsewhere (table of contents, repeated label)
    # may have been matched to the wrong copy: retry between its neighbours
    for n, it in enumerate(found):
        if n in keep:
            continue
        lo = max([found[k]['pos'] + len(found[k]['used']) for k in keep if k < n] or [0])
        hi = min([found[k]['pos'] for k in keep if k > n] or [len(hay.s)])
        hay.release(it['pos'], len(it['used']))
        p = hay.take(it['used'], lo, hi)
        if p == -1:
            hay.take(it['used'], it['pos'], it['pos'] + len(it['used']))
        else:
            it['pos'] = p
            keep.add(n)
    ooo = [it for n, it in enumerate(found) if n not in keep]
    if ooo:
        lim = None if opts.verbose else 4
        rep.warn('2 order', '%d block(s) in a different relative order than the original: %s%s' % (
            len(ooo), ' | '.join('"%s"' % clip(it['text'], 50) for it in ooo[:lim]),
            '' if lim is None or len(ooo) <= lim else ' | ... (-v for all)'))
    for t in orig['json_only']:
        rep.warn('2 wording', 'note: text found only via original/json, not by the HTML walk: "%s"' % clip(t, 60))
    rep.stats.append('text %d/%d' % (len(items) - n_missing, len(items)))

    # 4 ---------------------------------------------------------------- extra
    all_hay = Hay(orig['all'] + [orig['title'], orig['desc'] or '']).s
    all_fixed = Hay([fx(t, count=False) for t in orig['all']]).s
    extra = []
    for t in new_main:
        for sent in re.split(r'(?<=[.!?:;])\s+', t):
            if len(sent.split()) < 6:
                continue
            n = sq(sent.strip(' .!?:;'))
            if n and n not in all_hay and n not in all_fixed and sent not in extra:
                extra.append(sent)
    lim = None if opts.verbose else 5
    for sent in extra[:lim]:
        rep.warn('4 extra', 'text not in the original page: "%s"' % clip(sent))
    if lim and len(extra) > lim:
        rep.warn('4 extra', '... and %d more sentence(s) not in the original (-v for all)' % (len(extra) - lim))

    # collect every link on the new page ------------------------------------
    def part_of(el):
        for p in el.parents:
            if p is main:
                return 'main'
            if p is footer:
                return 'footer'
            if p is header:
                return 'header'
        return 'other'

    ids = {e.get('id') for e in soup.find_all(id=True)} | {e.get('name') for e in soup.find_all('a', attrs={'name': True})}
    new_links = []
    for a in soup.find_all(['a', 'area'], href=True):
        href = a['href'].strip()
        low = href.lower()
        d = {'href': href, 'part': part_of(a), 'label': ' '.join(t for t, k in text_blocks(a)), 'kind': None,
             'key': None, 'frag': '', 'el': a}
        new_links.append(d)
        if low.startswith('mailto:'):
            d['kind'], d['key'] = 'mailto', mail_key(href)
        elif low.startswith('tel:'):
            d['kind'], d['key'] = 'tel', re.sub(r'\D', '', href)
        elif low.startswith(('javascript:', 'data:', 'sms:')):
            d['kind'] = 'other'
        else:
            u = urlsplit(href)
            d['frag'] = u.fragment
            if u.scheme in ('http', 'https') or href.startswith('//'):
                h = host_of(u.netloc)
                if host_in(h, ORIG_HOSTS):
                    rep.fail('6 links', 'href still points at the old site: %s' % href)
                    d['kind'], d['key'] = 'oldsite', unquote(u.path).strip('/')
                elif host_in(h, BANNED_HOSTS):
                    rep.fail('6 links', 'href points at Wix hosting: %s' % clip(href))
                    d['kind'] = 'banned'
                else:
                    d['kind'], d['key'] = 'ext', ext_key(u)
            elif href.startswith('/'):
                rep.fail('6 links', 'root-absolute href breaks when served from a sub-path: %s' % href)
                d['kind'] = 'bad'
            elif not u.path:
                d['kind'], d['key'] = 'page', ('' if slug == 'index' else slug)
                if u.fragment and unquote(u.fragment) not in ids and u.fragment != 'top':
                    rep.warn('6 links', 'in-page anchor %s has no matching id on this page' % href)
            else:
                kind, val = site.resolve(href)
                if kind == 'page':
                    d['kind'], d['key'] = 'page', val
                elif kind == 'file':
                    d['kind'], d['key'] = 'file', val
                else:
                    d['kind'] = 'bad'
                    rep.fail('6 links', 'internal href does not resolve to a file in the site: %s' % href)

    # 5 ----------------------------------------------------------------- menu
    if header is None:
        rep.fail('5 menu', 'new page has no <header> element')
    else:
        menu_labels = {norm(l) for l, s in MENU}
        groups = [n for n in header.find_all('nav')] or [header]
        ok_any = False
        problems = []
        for g in groups:
            got = []
            for d in new_links:
                if d['el'] is g or g not in d['el'].parents:
                    continue
                lab = norm(d['label'])
                if not lab or d['kind'] in ('mailto', 'tel'):
                    continue
                # brand / skip links are not menu items
                if lab not in menu_labels and (d['kind'] == 'page' and (d['key'] == '' or not urlsplit(d['href']).path)):
                    continue
                got.append(d)
            if not got:
                continue
            want = [(norm(l), s) for l, s in MENU]
            have = [(norm(d['label']), d['key'] if d['kind'] == 'page' else d['href']) for d in got]
            if have == want:
                ok_any = True
            else:
                if [h[0] for h in have] != [w[0] for w in want]:
                    problems.append('menu labels are %s ; expected %s' % (
                        [tidy(d['label']) for d in got], [l for l, s in MENU]))
                else:
                    for (hl, hk), (wl, wk), d in zip(have, want, got):
                        if hk != wk:
                            problems.append('menu item "%s" points at "%s" ; expected %s' % (
                                tidy(d['label']), d['href'], wk or 'home page'))
        if problems:
            for p in problems:
                rep.fail('5 menu', p)
        elif not ok_any:
            rep.fail('5 menu', 'no menu links found in <header>')

    # 6 ---------------------------------------------------------------- links
    content_links = [d for d in new_links if d['part'] in ('main', 'footer')]
    n_ok = n_tot = 0
    seen = set()
    for ol in orig['links']:
        if ol['kind'] in ('social', 'anchor'):
            continue
        if ol['kind'] == 'page' and ol['key'] == ('' if slug == 'index' else slug):
            continue  # link to the page itself (Wix "Back to Top")
        ident = (ol['part'], ol['kind'], ol['key'], norm(ol['label']))
        if ident in seen:
            continue
        seen.add(ident)
        n_tot += 1
        pool = [d for d in content_links if d['kind'] == ol['kind'] and d['key'] == ol['key']]
        if ol['kind'] == 'page' and ol['part'] == 'main':
            pool = [d for d in pool if d['part'] == 'main'] or pool
        desc = '%s%s' % (ol['href'], ' ("%s")' % clip(ol['label'], 40) if ol['label'] else ' (image link)')
        if not pool:
            anywhere = [d for d in new_links if d['kind'] == ol['kind'] and d['key'] == ol['key']]
            if ol['part'] == 'footer':
                rep.warn('6 links', 'original footer link not found in new main/footer: %s' % desc)
            elif ol['img'] and ol['kind'] == 'page' and ol['key'] == '' and anywhere:
                rep.warn('6 links', 'original logo/image link to home page is only in the new header: %s' % desc)
            else:
                rep.fail('6 links', 'original link target missing from new page: %s' % desc)
            continue
        n_ok += 1
        if ol['label']:
            want = sq(fx(ol['label'], count=False))
            if not any(want in sq(d['label']) or sq(ol['label']) in sq(d['label']) for d in pool):
                rep.warn('6 links', 'target %s is linked, but not from the original label "%s" (new labels: %s)' % (
                    ol['href'], clip(ol['label'], 40), sorted({tidy(d['label'])[:30] for d in pool})[:4]))
        if ol['kind'] == 'mailto' and not any(mail_query(d['href']) == mail_query(ol['href']) for d in pool):
            rep.warn('6 links', 'mailto %s kept but its subject/query differs from the original (%s)' % (
                ol['key'], ol['href']))
    rep.stats.append('links %d/%d' % (n_ok, n_tot))

    # assets -----------------------------------------------------------------
    def asset(ref, what, base=''):
        ref = (ref or '').strip()
        if not ref or ref.startswith(('data:', '#', 'blob:', 'about:')):
            return
        u = urlsplit(ref)
        if u.scheme in ('http', 'https') or ref.startswith('//'):
            h = host_of(u.netloc)
            if host_in(h, BANNED_HOSTS) or host_in(h, ORIG_HOSTS):
                rep.fail('6 assets', '%s still loads from %s: %s' % (what, h, clip(ref, 90)))
            return
        if u.scheme:
            return
        if ref.startswith('/'):
            rep.fail('6 assets', '%s uses a root-absolute path (breaks on a sub-path): %s' % (what, ref))
            return
        kind, val = site.resolve(ref, base)
        if kind in ('missing', 'outside'):
            rep.fail('6 assets', '%s not found on disk: %s' % (what, ref))
        elif kind == 'file' and val.lower().endswith('.css'):
            for r in site.css_refs(val):
                asset(r, 'url() in %s' % val, posixpath.dirname(val))

    def srcset(v, what):
        for part in (v or '').split(','):
            part = part.strip().split()
            if part:
                asset(part[0], what)

    for img in soup.find_all('img'):
        if not (img.get('src') or '').strip() and not img.get('srcset'):
            rep.fail('6 assets', '<img> without src: %s' % clip(str(img), 80))
        asset(img.get('src'), '<img src>')
        srcset(img.get('srcset'), '<img srcset>')
        if not img.has_attr('alt'):
            rep.warn('9 head', '<img> without alt attribute: %s' % clip(img.get('src', ''), 70))
    for s in soup.find_all('source'):
        asset(s.get('src'), '<source src>')
        srcset(s.get('srcset'), '<source srcset>')
    for s in soup.find_all(['script', 'video', 'audio', 'iframe', 'embed', 'track']):
        asset(s.get('src'), '<%s src>' % s.name)
        asset(s.get('poster'), '<video poster>')
    for l in soup.find_all('link', href=True):
        rels = [r.lower() for r in (l.get('rel') or [])]
        if 'canonical' in rels or 'alternate' in rels:
            u = urlsplit(l['href'])
            if host_in(host_of(u.netloc), ORIG_HOSTS + BANNED_HOSTS):
                rep.fail('6 links', '<link rel=%s> still points at the old site: %s' % (rels[0], l['href']))
            continue
        asset(l['href'], '<link rel=%s href>' % ' '.join(rels))
    for st in soup.find_all('style'):
        for r in css_urls(st.get_text()):
            asset(r, 'url() in <style>')
    for e in soup.find_all(style=True):
        for r in css_urls(e['style']):
            asset(r, 'url() in style attribute')
    for f in soup.find_all('form'):
        act = (f.get('action') or '').strip()
        u = urlsplit(act)
        if host_in(host_of(u.netloc), ORIG_HOSTS + BANNED_HOSTS):
            rep.fail('6 links', 'form action still points at the old site: %s' % act)

    # 8 --------------------------------------------------------------- robots
    robots = meta_content(soup, 'robots')
    toks = {t.strip().lower() for t in (robots or '').split(',')}
    if robots is None:
        rep.fail('8 noindex', 'no <meta name="robots"> tag')
    elif not (toks >= {'noindex', 'nofollow'} or 'none' in toks):
        rep.fail('8 noindex', 'robots meta is "%s" ; need "noindex, nofollow"' % robots)

    # 9 ----------------------------------------------------------------- head
    title = tidy(soup.title.get_text()) if soup.title else ''
    fixed_title = fx(orig['title'])
    if title != orig['title'] and norm(title) != norm(fixed_title):
        rep.fail('9 head', '<title> is "%s" ; original "%s"' % (title, orig['title']))
    desc = meta_content(soup, 'description')
    fixed_desc = norm(fx(orig['desc'])) if orig['desc'] else ''
    if orig['desc']:
        if desc is None:
            rep.fail('9 head', 'meta description missing ; original "%s"' % clip(orig['desc'], 80))
        elif tidy(desc) != tidy(orig['desc']) and norm(desc) != fixed_desc:
            rep.fail('9 head', 'meta description differs: "%s" ; original "%s"' % (clip(desc, 80), clip(orig['desc'], 80)))
    elif desc:
        rep.warn('9 head', 'original had no meta description, new page has: "%s"' % clip(desc, 80))
    n_h1 = len(soup.find_all('h1'))
    if n_h1 != 1:
        rep.warn('9 head', '%d <h1> elements (expected exactly 1)' % n_h1)
    html = soup.find('html')
    if html is None or not (html.get('lang') or '').strip():
        rep.fail('9 head', '<html> has no lang attribute')

    # 10 --------------------------------------------------------------- forms
    new_forms = main.find_all('form')
    for n, of in enumerate(orig['forms']):
        tag = 'form %d' % (n + 1) if len(orig['forms']) > 1 else 'form'
        if not new_forms:
            rep.fail('10 forms', '%s: original page has a form (%d labels), new page has none' % (tag, len(of['labels'])))
            continue
        best = None
        for nf in new_forms:
            fh = Hay([t for t, k in text_blocks(nf)] +
                     [c.get('aria-label', '') for c in nf.find_all(['input', 'select', 'textarea', 'button'])
                      if c.get('aria-label')])
            miss = []
            labs = [(l, sq(fx(l, count=False))) for l in of['labels']]
            for l, needle in sorted(labs, key=lambda x: -len(x[1])):
                if needle and fh.take(needle) == -1 and fh.take(sq(l)) == -1:
                    miss.append(l)
            if best is None or len(miss) < len(best[1]):
                best = (nf, miss)
        nf, miss = best
        order = {l: i for i, l in enumerate(of['labels'])}
        for l in sorted(set(miss), key=lambda x: order.get(x, 0)):
            c = miss.count(l)
            rep.fail('10 forms', '%s: label/option missing from the new form%s: "%s"' % (
                tag, ' (%dx short)' % c if c > 1 else '', clip(l)))
        for r in of['required']:
            if r in miss:
                continue
            st = required_state(nf, soup, fx(r, count=False))
            if st == 'unknown' and fx(r, count=False) != norm(r):
                st = required_state(nf, soup, r)
            if st == 'no':
                rep.fail('10 forms', '%s: field required in the original is not required now: "%s"' % (tag, clip(r, 70)))
            elif st == 'marked':
                rep.warn('10 forms', '%s: "%s" is marked required (asterisk/class) but has no required attribute'
                         % (tag, clip(r, 70)))
            elif st == 'unknown':
                rep.warn('10 forms', '%s: could not determine whether "%s" is required' % (tag, clip(r, 70)))
        rep.stats.append('%s %d/%d labels' % (tag, len(of['labels']) - len(miss), len(of['labels'])))
    if len(new_forms) > len(orig['forms']):
        rep.warn('10 forms', 'new page has %d form(s), original had %d' % (len(new_forms), len(orig['forms'])))

    # 3 ---------------------------------------------------------------- fixes
    rep.stats.append('fixes %d' % fx.applied)
    for f in fx.unused():
        rep.warn('3 typo', 'typo fix for this page never matched the original text: "%s"' % clip(f['from'], 60))
    return rep


# ---------------------------------------------------------------- site level

def site_checks(site):
    fails, notes = [], []
    if not os.path.isdir(site.dir):
        fails.append('site directory does not exist: %s' % site.dir)
        return fails, notes
    if 'robots.txt' not in site.files:
        fails.append('[8 noindex] robots.txt is missing from the site root')
    else:
        txt = open(os.path.join(site.dir, 'robots.txt'), encoding='utf-8', errors='replace').read()
        lines = [re.sub(r'#.*', '', l).strip().lower() for l in txt.splitlines()]
        lines = [l for l in lines if l]
        agent_all = block_all = False
        cur = []
        prev_agent = False
        for l in lines:
            k, _, v = l.partition(':')
            k, v = k.strip(), v.strip()
            if k == 'user-agent':
                cur = cur + [v] if prev_agent else [v]
                prev_agent = True
                agent_all = agent_all or v == '*'
                continue
            prev_agent = False
            if '*' in cur and k == 'disallow' and v == '/':
                block_all = True
            if '*' in cur and k == 'allow' and v:
                fails.append('[8 noindex] robots.txt has an Allow rule for all agents: %s' % l)
        if not (agent_all and block_all):
            fails.append('[8 noindex] robots.txt does not contain "User-agent: *" + "Disallow: /"')
    # menu in the original capture vs the menu we enforce
    try:
        j = json.load(open(os.path.join(ROOT, 'original', 'json', 'index.json'), encoding='utf-8'))
        got = []
        for b in j.get('header', []):
            if b.get('t') in ('ul', 'ol'):
                for item in b['items']:
                    a = BeautifulSoup(item, 'lxml').find('a')
                    if a is not None:
                        got.append((tidy(a.get_text()), classify_orig(a.get('href'))[1]))
        if got != MENU:
            notes.append('[5 menu] original header menu differs from the enforced menu: %s' % got)
    except (OSError, ValueError) as e:
        notes.append('[5 menu] could not read original/json/index.json: %s' % e)
    return fails, notes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('slugs', nargs='*', help='page slugs to check ("index" or "home" = home page); default all')
    ap.add_argument('--site', default=os.path.join(ROOT, 'site'), help='directory of the new static site (default ./site)')
    ap.add_argument('-q', '--quiet', action='store_true', help='do not print warnings')
    ap.add_argument('-v', '--verbose', action='store_true', help='do not truncate long warning lists')
    opts = ap.parse_args()

    all_slugs = []
    for line in open(os.path.join(ROOT, 'original', 'urls.txt'), encoding='utf-8'):
        line = line.strip()
        if line:
            all_slugs.append(urlsplit(line).path.strip('/') or 'index')
    slugs = []
    for s in opts.slugs or all_slugs:
        s = s.strip('/')
        s = s[:-5] if s.endswith('.html') else s
        s = 'index' if s in ('', 'home', '.') else s
        if s not in all_slugs:
            sys.exit('unknown slug: %s (not in original/urls.txt)' % s)
        if s not in slugs:
            slugs.append(s)

    site = Site(os.path.abspath(opts.site))
    fixes_path = os.path.join(ROOT, 'content', 'typo-fixes.json')
    try:
        fixes = load_fixes(fixes_path)
    except ValueError as e:
        sys.exit('content/typo-fixes.json is not valid JSON: %s' % e)

    n_pass = n_warn = 0
    for slug in slugs:
        rep = check_page(slug, site, fixes, opts)
        ok = not rep.fails
        n_pass += ok
        n_warn += len(rep.warns)
        extra = ', '.join(rep.stats + (['%d warning(s)' % len(rep.warns)] if rep.warns else []))
        print('%s  %-52s %s' % ('PASS' if ok else 'FAIL', slug, extra))
        for m in rep.fails:
            print('      FAIL %s' % m)
        if not opts.quiet:
            for m in rep.warns:
                print('      warn %s' % m)

    s_fails, s_notes = site_checks(site)
    for m in s_fails:
        print('SITE FAIL %s' % m)
    for m in s_notes:
        print('SITE note %s' % m)
    if not opts.slugs and os.path.isdir(site.dir):
        expected = {site.page_file(s) for s in all_slugs}
        stray = sorted(f for f in site.files if f.endswith('.html') and '/' not in f and f not in expected and f != '404.html')
        if stray:
            print('SITE note html files that are not one of the 43 pages: %s' % ', '.join(stray))
    used = sum(1 for f in fixes if f['n'])
    if fixes:
        print('typo fixes: %d loaded from content/typo-fixes.json, %d matched on the pages checked' % (len(fixes), used))
    tail = []
    if n_warn:
        tail.append('%d warning(s)' % n_warn)
    if s_fails:
        tail.append('%d SITE-LEVEL FAILURE(S)' % len(s_fails))
    print('VERIFY: %d/%d pages pass%s' % (n_pass, len(slugs), ' (%s)' % ', '.join(tail) if tail else ''))
    sys.exit(0 if n_pass == len(slugs) and not s_fails else 1)


if __name__ == '__main__':
    main()
