import json, subprocess, os, sys
import numpy as np, soundfile as sf
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from kokoro_onnx import Kokoro
VOICE = sys.argv[1] if len(sys.argv) > 1 else 'af_heart'
D = '/tmp/vid'; OUT = f'{D}/out_{VOICE}'; os.makedirs(OUT, exist_ok=True)
SCRIPT = [
 ('title', "Hi there! Welcome to Make 24. Let me show you how to play."),
 ('hand', "You get four cards. Use all four numbers, each one exactly once, to make twenty-four."),
 ('ops', "You can add, subtract, multiply, and divide."),
 ('hand2', "Let's try one together. Our cards are six, four, two, and one."),
 ('t2', "First, tap the two."),
 ('tminus', "Then tap minus."),
 ('r1', "Then tap the one. Two minus one makes one, and it becomes a new card."),
 ('t6', "Next, tap the six."),
 ('ttimes', "Then times."),
 ('r24', "Then four. Six times four is twenty-four!"),
 ('t24', "But we still have a card left. Your twenty-four is already picked,"),
 ('ttimes2', "so tap times,"),
 ('win', "then the one. Twenty-four times one is twenty-four. You did it!"),
 ('help', "Stuck? Tap Undo to go back a step, or Hint for a clue."),
 ('whole', "Every hand can be solved with whole numbers, so you never need fractions."),
 ('m_daily', "Play the Daily 24, where everyone gets the same hand."),
 ('m_chal', "Challenge your friends."),
 ('m_person', "Play in person, around one phone."),
 ('m_solo', "Or practice solo, at your own pace."),
 ('outro', "Now it's your turn. Let's make twenty-four!"),
]
shots = {s['name']: s for s in json.load(open(f'{D}/shots.json'))}
k = Kokoro('/tmp/tts/kokoro-v1.0.onnx', '/tmp/tts/voices-v1.0.bin')
lang = 'en-gb' if VOICE.startswith('b') else 'en-us'
W, H = 1080, 1920
PX, PY, PW, PH = 108, 70, 864, 1536
S = PW / 390
f_cap = ImageFont.truetype(f'{D}/Manrope-800.ttf', 50)
f_big = ImageFont.truetype(f'{D}/Fraunces-700.ttf', 150)
f_mid = ImageFont.truetype(f'{D}/Fraunces-700.ttf', 64)
f_sm = ImageFont.truetype(f'{D}/Manrope-700.ttf', 40)
# felt background like the app: navy, soft spotlight, dark edges, grain, + − × ÷
rng = np.random.default_rng(3)
yy, xx = np.mgrid[0:H, 0:W]
spot = np.exp(-(((xx - W/2) / (W*0.55))**2 + ((yy - H*0.22) / (H*0.40))**2))
vig = np.clip((np.sqrt(((xx - W/2)/(W*0.8))**2 + ((yy - H*0.4)/(H*0.8))**2) - 0.55) / 0.45, 0, 1)
base = np.array([15, 35, 80], float)
img = base[None, None, :] + spot[..., None] * (np.array([63, 111, 196]) - base) * 0.55
img = img * (1 - 0.55 * vig[..., None]) + rng.normal(0, 4, (H, W, 1))
bg = Image.fromarray(np.clip(img, 0, 255).astype('uint8'))
pat = Image.new('RGBA', (W, H), (0, 0, 0, 0)); pd = ImageDraw.Draw(pat)
for gy in range(-200, H + 200, 168):
    for gx in range(-200, W + 200, 168):
        c = (201, 214, 255, 30); w = 6
        pd.line([gx+14, gy, gx+14, gy+28], fill=c, width=w); pd.line([gx, gy+14, gx+28, gy+14], fill=c, width=w)
        pd.line([gx+84, gy+14, gx+112, gy+14], fill=c, width=w)
        pd.line([gx+4, gy+88, gx+28, gy+112], fill=c, width=w); pd.line([gx+28, gy+88, gx+4, gy+112], fill=c, width=w)
        pd.line([gx+84, gy+100, gx+112, gy+100], fill=c, width=w); pd.ellipse([gx+94, gy+84, gx+102, gy+92], fill=c); pd.ellipse([gx+94, gy+108, gx+102, gy+116], fill=c)
pat = pat.rotate(-14, resample=Image.BICUBIC)
bg = Image.alpha_composite(bg.convert('RGBA'), pat).convert('RGB')
mask = Image.new('L', (PW, PH), 0); ImageDraw.Draw(mask).rounded_rectangle([0, 0, PW-1, PH-1], 46, fill=255)
shadow = Image.new('RGBA', (W, H), (0, 0, 0, 0)); ImageDraw.Draw(shadow).rounded_rectangle([PX, PY+18, PX+PW, PY+PH+18], 46, fill=(0, 0, 0, 150))
shadow = shadow.filter(ImageFilter.GaussianBlur(26))
def wrap(text, font, maxw):
    words, lines, cur = text.split(), [], ''
    for w_ in words:
        t = (cur + ' ' + w_).strip()
        if font.getlength(t) <= maxw: cur = t
        else: lines.append(cur); cur = w_
    lines.append(cur); return lines
def caption(d, text):
    lines = wrap(text, f_cap, W - 140)
    y0 = PY + PH + (H - PY - PH - len(lines) * 64) // 2 - 6
    for i, l in enumerate(lines):
        d.text((W/2, y0 + i * 64), l, font=f_cap, fill=(255, 255, 255), anchor='ma')
def frame(name, text):
    im = bg.copy().convert('RGBA')
    if name not in ('title', 'outro'): im = Image.alpha_composite(im, shadow)
    if name in ('title', 'outro'):
        d = ImageDraw.Draw(im)
        # Logo E: two fanned cards, then the words
        for (cx, rot, digit, red) in [(430, 9, '2', False), (650, -8, '4', True)]:
            c = Image.new('RGBA', (240, 336), (0, 0, 0, 0)); cd = ImageDraw.Draw(c)
            cd.rounded_rectangle([0, 0, 239, 335], 28, fill=(224, 49, 63) if red else (251, 247, 238))
            if not red: cd.rounded_rectangle([14, 14, 225, 321], 18, outline=(224, 49, 63, 110), width=3)
            cd.text((120, 175), digit, font=f_big, fill=(251, 247, 238) if red else (20, 33, 61), anchor='mm')
            c = c.rotate(rot, expand=True, resample=Image.BICUBIC)
            sh = Image.new('RGBA', c.size, (0, 0, 0, 0)); sh.paste((0, 0, 0, 120), mask=c.split()[3]); sh = sh.filter(ImageFilter.GaussianBlur(14))
            im.alpha_composite(sh, (cx - c.width//2 + 8, 600 - c.height//2 + 22)); im.alpha_composite(c, (cx - c.width//2, 600 - c.height//2))
        d = ImageDraw.Draw(im)
        d.text((W/2, 1010), 'Make', font=f_big, fill=(255, 255, 255), anchor='rs')
        d.text((W/2 + 30, 1010), '24', font=f_big, fill=(255, 90, 103), anchor='ls')
        d.text((W/2, 1080), 'HOW TO PLAY' if name == 'title' else 'YOUR TURN', font=f_sm, fill=(255, 210, 122), anchor='ma')
        caption(d, text)
        return im.convert('RGB')
    shot = Image.open(f'{D}/{name}.jpg').convert('RGB').resize((PW, PH), Image.LANCZOS)
    im.paste(shot, (PX, PY), mask)
    d = ImageDraw.Draw(im)
    for r in shots[name]['rings']:
        x, y, w, h = r
        x0, y0, x1, y1 = PX + x*S - 14, PY + y*S - 14, PX + (x+w)*S + 14, PY + (y+h)*S + 14
        glow = Image.new('RGBA', (W, H), (0, 0, 0, 0)); ImageDraw.Draw(glow).rounded_rectangle([x0, y0, x1, y1], 30, outline=(255, 210, 122, 200), width=22)
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(12)))
        d = ImageDraw.Draw(im); d.rounded_rectangle([x0, y0, x1, y1], 30, outline=(255, 210, 122), width=9)
    caption(d, text)
    return im.convert('RGB')
clips, audio = [], []
SR = 24000
for i, (name, text) in enumerate(SCRIPT):
    a, sr = k.create(text, voice=VOICE, speed=0.92, lang=lang)
    pre, post = (0.5 if i == 0 else 0.12), (1.0 if i == len(SCRIPT) - 1 else 0.35)
    seg = np.concatenate([np.zeros(int(pre*SR)), a, np.zeros(int(post*SR))])
    audio.append(seg); dur = len(seg) / SR
    frame(name, text).save(f'{OUT}/f{i:02d}.png')
    tmp = f'{OUT}/c{i:02d}.tmp.mp4'
    vf = f'format=yuv420p,loop=-1:1,trim=duration={dur:.3f}' + (',fade=in:st=0:d=0.4' if i == 0 else '') + (f',fade=out:st={dur-0.6:.3f}:d=0.6' if i == len(SCRIPT)-1 else '')
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-framerate', '30', '-i', f'{OUT}/f{i:02d}.png', '-vf', vf, '-c:v', 'libx264', '-crf', '18', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-r', '30', tmp], check=True)
    os.rename(tmp, f'{OUT}/c{i:02d}.mp4'); clips.append(f'{OUT}/c{i:02d}.mp4')
sf.write(f'{OUT}/voice.wav', np.concatenate(audio), SR)
open(f'{OUT}/list.txt', 'w').write(''.join(f"file '{c}'\n" for c in clips))
subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', f'{OUT}/list.txt', '-c', 'copy', f'{OUT}/video.mp4'], check=True)
subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', f'{OUT}/video.mp4', '-i', f'{OUT}/voice.wav', '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-shortest', f'{OUT}/final.mp4'], check=True)
print('done', sum(len(a) for a in audio) / SR, 'seconds')
