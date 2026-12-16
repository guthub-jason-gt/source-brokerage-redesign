"""Fifth-pass edits to build.py (kept for the record)."""
p = 'build.py'
s = open(p).read()


def rep(old, new):
    global s
    assert old in s, old[:60]
    s = s.replace(old, new, 1)


# home is reached by both "About Us" and "Testimonials"; mark neither as the current page there
rep("""    if slug == 'index':
        return './'""", """    if slug == 'index':
        return ''""")
# the Month box says what it is
rep("""<option value="" selected disabled hidden></option>%s</select>""", """<option value="" selected disabled hidden>%s</option>%s</select>""")
rep("""% (sep, ' wide' if i in solo else '', lab, star, esc(parts[0]), name, r, opts,""", """% (sep, ' wide' if i in solo else '', lab, star, esc(parts[0]), name, r, esc(parts[0]), opts,""")
# hero can carry a framed picture beside the title (used for the carriers collage, shown whole)
rep("""def hero(title_html, intro_html='', crumb='', extra='', cls='', kind='quiet', bg='', tag='h1'):""",
    """def hero(title_html, intro_html='', crumb='', extra='', cls='', kind='quiet', bg='', tag='h1', pic=''):""")
rep("""      %s
      %s
    </div>
  </div>
</section>''' % (cls, ' has-photo' if bg else '', art(kind, bg), crumb, tag, nw(title_html), tag,""",
    """      %s
      %s
    </div>%s
  </div>
</section>''' % (cls + (' has-pic' if pic else ''), ' has-photo' if bg else '', art(kind, bg), crumb, tag, nw(title_html), tag,""")
rep("""                 ('<div class="lead" data-reveal style="--d:1">%s</div>' % intro_html) if intro_html else '', extra)


def crumb_link""", """                 ('<div class="lead" data-reveal style="--d:1">%s</div>' % intro_html) if intro_html else '', extra,
                 ('\\n    <div class="hero-pic pic" data-reveal style="--d:1"><img src="%s" alt=""></div>' % pic) if pic else '')


def crumb_link""")
rep("""body = hero(plain(title), cls='hero-slim', bg=img_like('c26d60fa'))""", """body = hero(plain(title), cls='hero-slim', pic=img_like('c26d60fa'))""")
s = s.replace("V = '60'", "V = '70'")
open(p, 'w').write(s)

sh = open('tools/shoot.py').read()
if 'art-home' not in sh:
    sh = sh.replace("            pg.evaluate(SCROLL)", "            pg.evaluate(SCROLL)\n            if pg.query_selector('.art-home'):\n                pg.wait_for_timeout(4200)")
    open('tools/shoot.py', 'w').write(sh)
print('patched r5')
