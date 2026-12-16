"""Address always breaks the standard way: street + suite on line one, city/state/zip on line two (kept for the record)."""
p = 'build.py'
s = open(p).read()
if 'def addr_lines' not in s:
    s = s.replace("def slugify(s):", '''def addr_lines(html_):
    """street and suite on the first line, city, state and zip on the second; the suite never splits from its number"""
    m = re.match(r'\\s*(.*?Blvd\\.)\\s+(#[\\w-]+,)\\s+(.*\\S)\\s*$', html_, re.S)
    if not m:
        return html_
    return '<span class="nw">%s</span> <span class="nw">%s</span><br><span class="nw">%s</span>' % m.groups()


def slugify(s):''', 1)
    a = "t('13650 Fiddlesticks Blvd. #202-177, Fort Myers, FL 33912'), t('OPENING HOURS'),"
    assert a in s
    s = s.replace(a, "addr_lines(t('13650 Fiddlesticks Blvd. #202-177, Fort Myers, FL 33912')), t('OPENING HOURS'),", 1)
    a = "plain(office_h), plain(addr_h), addr['html'], plain(hours_h)"
    assert a in s
    s = s.replace(a, "plain(office_h), plain(addr_h), addr_lines(addr['html']), plain(hours_h)", 1)
    s = s.replace("V = '70'", "V = '71'")
    open(p, 'w').write(s)
c = open('src/r3.css').read()
if '.addr{max-width:none' not in c:
    open('src/r3.css', 'w').write(c.rstrip() + '\n.addr{max-width:none;font-size:clamp(1.2rem,1.6vw,1.4rem)}\n')
print('address patched')
