"""Dump a form as an ordered token stream: visible text and inputs. usage: formtokens.py slug"""
import sys, re, json
from bs4 import BeautifulSoup, NavigableString, Tag


def clean(t):
    return re.sub(r'\s+', ' ', t.replace('​', '').replace('\xa0', ' ')).strip()


def tokens(el, out):
    for c in el.children:
        if isinstance(c, NavigableString):
            t = clean(str(c))
            if t:
                out.append(('T', t))
        elif isinstance(c, Tag):
            if c.name in ('script', 'style', 'svg', 'noscript'):
                continue
            if c.name in ('input', 'textarea'):
                out.append(('I', {'tag': c.name, 'type': c.get('type') or c.name, 'name': c.get('name'), 'ph': c.get('placeholder'),
                                  'req': c.has_attr('required') or c.get('aria-required') == 'true', 'value': c.get('value'),
                                  'hidden': c.get('type') == 'hidden' or c.get('aria-hidden') == 'true'}))
                continue
            if c.name == 'select':
                out.append(('I', {'tag': 'select', 'type': 'select', 'name': c.get('name'), 'options': [clean(o.get_text()) for o in c.find_all('option')]}))
                continue
            if c.name == 'button':
                out.append(('B', clean(c.get_text(' ')), c.get('aria-label'), c.get('type')))
                continue
            tokens(c, out)


if __name__ == '__main__':
    s = BeautifulSoup(open('original/html/%s.html' % sys.argv[1]).read(), 'lxml')
    for i, f in enumerate(s.find('main').find_all('form')):
        print('--- form', i)
        out = []
        tokens(f, out)
        for t in out:
            print(t)
