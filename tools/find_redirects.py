"""Find old addresses that the live Wix site still forwards. Writes redirects/redirects.json and prints a table.
Sources: Internet Archive paths (redirects/wayback-paths.txt), Google site: listing (path given as argv[1]), and common Wix patterns."""
import json, re, sys, subprocess, os, glob, time

BASE = 'https://www.sourcebrokerage.com'
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36'
current = set(os.path.basename(f)[:-5] for f in glob.glob('original/json/*.json'))
current.discard('index')
cand = {}


def add(path, src):
    path = '/' + path.strip().lstrip('/')
    path = re.sub(r'[?#].*$', '', path).rstrip('/')
    if not path or path == '/':
        return
    cand.setdefault(path, set()).add(src)


for ln in open('redirects/wayback-paths.txt'):
    if ln.strip():
        add(ln, 'archive')
if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
    t = open(sys.argv[1]).read()
    try:
        d = json.loads(t[t.index('{'):])
        for it in (d['tasks'][0]['result'] or [{}])[0].get('items') or []:
            u = it.get('url') or ''
            if 'sourcebrokerage.com' in u:
                add(re.sub(r'^https?://(www\.)?sourcebrokerage\.com', '', u), 'google')
    except Exception as e:
        print('google listing unreadable:', e)
for u in re.findall(r'https?://(?:www\.)?sourcebrokerage\.com(/[^\s"\'<>\\]*)', open('redirects/google-raw.txt').read() if os.path.exists('redirects/google-raw.txt') else ''):
    add(u, 'google')
# common Wix page-address patterns and plain-English guesses
for stem, n in (('services', 14), ('general', 10), ('blank', 10), ('about', 4), ('contact', 12), ('team', 4), ('copy-of-services', 6), ('copy-of-general', 6), ('copy-of-quotes', 4), ('new-page', 6), ('page', 6), ('quotes', 4), ('carriers', 3), ('copy-of-contact', 4)):
    add(stem, 'pattern')
    for i in range(1, n + 1):
        add('%s-%d' % (stem, i), 'pattern')
for g in ('about-us', 'about', 'home', 'services', 'our-team', 'the-team', 'team', 'carriers', 'our-carriers', 'carrier-menu', 'testimonials', 'contact', 'contact-us', 'learning-center', 'resources', 'glossary',
          'blog', 'faq', 'privacy-policy', 'terms', 'disclaimer', 'quote', 'get-a-quote', 'request-a-quote', 'long-term-disability', 'short-term-disability', 'business-overhead-expense', 'key-person', 'buy-sell',
          'disability-insurance', 'individual-disability', 'business-disability', 'athletes', 'pilots', 'physicians', 'doctors', 'dentists', 'executives', 'underwriting', 'markets', 'streamlined-program',
          'copy-of-buy-sell-quote-request', 'copy-of-client-quote', 'copy-of-quotes', 'general-clean', 'general-clean-1', 'general-clean-2', 'general-5', 'services-2', 'services-4', 'index.html', 'index.asp', 'default.asp'):
    add(g, 'pattern')

rows = []
for path in sorted(cand):
    slug = path.lstrip('/')
    if slug in current:
        continue
    r = subprocess.run(['curl', '-s', '-o', '/dev/null', '-m', '25', '-A', UA, '-w', '%{http_code} %{redirect_url}', BASE + path], capture_output=True, text=True)
    out = r.stdout.strip().split(' ', 1)
    code = out[0]
    loc = out[1] if len(out) > 1 else ''
    hops = 0
    final = loc
    while final and hops < 4:
        r2 = subprocess.run(['curl', '-s', '-o', '/dev/null', '-m', '25', '-A', UA, '-w', '%{http_code} %{redirect_url}', final], capture_output=True, text=True)
        o2 = r2.stdout.strip().split(' ', 1)
        if o2[0].startswith('3') and len(o2) > 1 and o2[1]:
            final = o2[1]
            hops += 1
        else:
            break
    rows.append({'old': path, 'status': code, 'to': re.sub(r'^https?://(www\.)?sourcebrokerage\.com', '', final) or ('/' if final else ''), 'sources': sorted(cand[path])})
    time.sleep(0.25)

fwd = [r for r in rows if r['status'].startswith('3')]
live = [r for r in rows if r['status'] == '200']
dead = [r for r in rows if r['status'] not in ('200',) and not r['status'].startswith('3')]
json.dump({'forwarded': fwd, 'live_not_in_sitemap': live, 'dead': dead}, open('redirects/redirects.json', 'w'), indent=1)
print('candidates tested: %d | forwarded: %d | answering 200 but not in the sitemap: %d | dead: %d' % (len(rows), len(fwd), len(live), len(dead)))
print('\nFORWARDED BY WIX TODAY')
for r in fwd:
    print('  %-44s %s -> %-48s [%s]' % (r['old'], r['status'], r['to'], ','.join(r['sources'])))
print('\nANSWERING 200 (not in sitemap)')
for r in live:
    print('  %-44s [%s]' % (r['old'], ','.join(r['sources'])))
print('\nDEAD (from archive or google only)')
for r in dead:
    if 'pattern' not in r['sources'] or len(r['sources']) > 1:
        print('  %-44s %s [%s]' % (r['old'], r['status'], ','.join(r['sources'])))
