"""One-off third-pass edits to build.py and site.js (kept for the record)."""
import re

p = 'build.py'
s = open(p).read()
a = "(' open' if st['nfaq'] == 1 else '', nw(plain(b)))"
if a in s:
    s = s.replace(a, "(' open', nw(plain(b)))")
a = "            if 'state of residence' in raw.lower():"
if a in s and 'inputmode="decimal"' not in s:
    s = s.replace(a, "            if re.search(r'taxable income|annual income|benefit amount|loan amount|loan balance|monthly payment', raw.lower()) and '?' not in raw:\n"
                     "                ac = ' inputmode=\"decimal\"'\n" + a)
open(p, 'w').write(s)

j = open('src/site.js').read()
start = j.index("      var p = d.createElement('p');\n      p.textContent = 'Design preview")
end = j.index("note.classList.add('show');", start) + len("note.classList.add('show');")
j = j[:start] + """      var h = d.createElement('strong'); h.textContent = 'Ready to send.';
      var a = d.createElement('a'); a.className = 'btn btn-dark'; a.href = href;
      a.innerHTML = '<span>Send by email</span>';
      var p = d.createElement('p'); p.className = 'small';
      p.textContent = 'This is a design preview, so the form is not connected to Source Brokerage\\u2019s inbox yet. The button opens an email to quotes@sourcebrokerage.com with everything you entered.';
      note.appendChild(h); note.appendChild(a); note.appendChild(p); note.classList.add('show');""" + j[end:]
start = j.index("  // the home monogram leans very slightly toward the pointer")
end = j.index("  // table of contents", start)
j = j[:start] + """  // photographs arrive in black and white and warm to colour once
  var pics = $$('.pic, .model-pic');
  if (pics.length) {
    if (reduce || !('IntersectionObserver' in window)) pics.forEach(function (el) { el.classList.add('lit'); });
    else {
      var po = new IntersectionObserver(function (es) {
        es.forEach(function (e) { if (e.isIntersecting) { setTimeout(function () { e.target.classList.add('lit'); }, 350); po.unobserve(e.target); } });
      }, { threshold: 0.45 });
      pics.forEach(function (el) { po.observe(el); });
    }
  }

""" + j[end:]
open('src/site.js', 'w').write(j)

c = open('src/site.css').read()
frag = open('src/r3.css').read()
if 'r3: after council round 2' not in c:
    open('src/site.css', 'w').write(c.rstrip() + '\n\n' + frag)
print('patched')
