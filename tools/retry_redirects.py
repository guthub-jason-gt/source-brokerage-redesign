"""Re-test, slowly, every candidate the live site rate-limited (HTTP 429) in redirects/redirects.json."""
import json, subprocess, time, re

BASE = 'https://www.sourcebrokerage.com'
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36'
d = json.load(open('redirects/redirects.json'))
rows = d['forwarded'] + d['live_not_in_sitemap'] + d['dead']


def probe(url):
    for wait in (0, 20, 60, 120):
        if wait:
            time.sleep(wait)
        r = subprocess.run(['curl', '-s', '-o', '/dev/null', '-m', '30', '-A', UA, '-w', '%{http_code} %{redirect_url}', url], capture_output=True, text=True)
        o = r.stdout.strip().split(' ', 1)
        if o[0] != '429':
            return o[0], (o[1] if len(o) > 1 else '')
    return '429', ''


n = 0
for r in rows:
    if r['status'] != '429':
        continue
    code, loc = probe(BASE + r['old'])
    final = loc
    hops = 0
    while final and hops < 4:
        c2, l2 = probe(final)
        if c2.startswith('3') and l2:
            final = l2
            hops += 1
        else:
            break
    r['status'] = code
    r['to'] = re.sub(r'^https?://(www\.)?sourcebrokerage\.com', '', final) or ('/' if final else '')
    n += 1
    time.sleep(3.5)
fwd = [r for r in rows if r['status'].startswith('3')]
live = [r for r in rows if r['status'] == '200']
dead = [r for r in rows if r['status'] != '200' and not r['status'].startswith('3')]
json.dump({'forwarded': fwd, 'live_not_in_sitemap': live, 'dead': dead}, open('redirects/redirects.json', 'w'), indent=1)
print('retested %d | forwarded: %d | 200 not in sitemap: %d | dead: %d | still rate-limited: %d' % (n, len(fwd), len(live), len(dead), sum(1 for r in rows if r['status'] == '429')))
print('\nFORWARDED BY WIX TODAY')
for r in fwd:
    print('  %-44s %s -> %-48s [%s]' % (r['old'], r['status'], r['to'], ','.join(r['sources'])))
print('\nANSWERING 200 (not in sitemap)')
for r in live:
    print('  %-44s [%s]' % (r['old'], ','.join(r['sources'])))
print('\nDEAD, known from the archive or Google')
for r in dead:
    if r['sources'] != ['pattern']:
        print('  %-44s %s [%s]' % (r['old'], r['status'], ','.join(r['sources'])))
