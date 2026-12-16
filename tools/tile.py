"""Cut full-page screenshots into reviewable sheets. usage: tile.py <shots_dir>
desktop: 1440x1700 slices, two side by side per sheet. mobile: 390x1700 slices, six side by side per sheet. Output: <shots_dir>/sheets/"""
import sys, os, glob
from PIL import Image

src = sys.argv[1]
out = os.path.join(src, 'sheets')
os.makedirs(out, exist_ok=True)
for f in sorted(glob.glob(os.path.join(src, '*.jpg'))):
    name = os.path.basename(f)[:-4]
    im = Image.open(f).convert('RGB')
    w, h = im.size
    mobile = name.endswith('-mobile')
    sl, per = 1700, (6 if mobile else 2)
    slices = [im.crop((0, y, w, min(h, y + sl))) for y in range(0, h, sl)]
    gap = 24
    for i in range(0, len(slices), per):
        grp = slices[i:i + per]
        sheet = Image.new('RGB', (len(grp) * w + (len(grp) - 1) * gap, sl), (255, 0, 255) if False else (90, 90, 90))
        for k, s in enumerate(grp):
            sheet.paste(s, (k * (w + gap), 0))
        if not mobile:
            sheet = sheet.resize((sheet.size[0] * 2 // 3, sheet.size[1] * 2 // 3), Image.LANCZOS)
        p = os.path.join(out, '%s-%02d.jpg' % (name, i // per + 1))
        sheet.save(p, quality=80)
print(len(glob.glob(os.path.join(out, '*.jpg'))), 'sheets in', out)
