"""Render the R13 main-menu list from real theme assets, using the geometry the
emulated launcher produces (rows 26+30*i, icon 10,y+4, text 42,y, focus 1,y 318x31).
usage: preview_menu.py ROOTFS OUT.png"""
import sys
from PIL import Image, ImageDraw, ImageFont
root, out = sys.argv[1], sys.argv[2]
L = root + '/usr/resource/litegui/'
font = ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Unicode.ttf', 16)
labels = ['Category', 'Explorer', 'Settings', 'System Settings']
icons = ['category_f', 'explorer_f', 'playset_f', 'setting_f']
frames = []
for theme in ['theme1', 'theme2', 'theme3']:
    for sel in (0, 2):
        im = Image.open(L + theme + '/list/bg.png').convert('RGBA')
        im.alpha_composite(Image.open(L + theme + '/list/select.png').convert('RGBA'), (1, 26 + 30 * sel))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 319, 24), fill=(16, 20, 26, 255)); d.text((8, 4), '12:00', font=font, fill='#ffffff')
        for i in range(4):
            y = 26 + 30 * i
            im.alpha_composite(Image.open(L + theme + '/launcher/' + icons[i] + '.png').convert('RGBA'), (10, y + 4))
            d.text((42, y + 5), labels[i], font=font, fill='#edb72b' if i == sel else '#ffffff')
        frames.append(im.convert('RGB'))
sheet = Image.new('RGB', (3 * 330 - 10, 2 * 250 - 10), (40, 40, 40))
for k, f in enumerate(frames):
    sheet.paste(f, ((k // 2) * 330, (k % 2) * 250))
sheet.resize((sheet.width * 2, sheet.height * 2), Image.NEAREST).save(out)
