import os, re, json, math, time, wave, random, asyncio, subprocess, requests
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

# ---------------- SETTINGS ----------------
CHANNEL = os.environ.get("CHANNEL_NAME") or "Raat Ki Chitthi"
VOICE = "hi-IN-MadhurNeural"
RATE, PITCH = "-4%", "-10Hz"
MODELS = [os.environ.get("GEMINI_MODEL") or "gemini-3.8-flash", "gemini-flash-latest", "gemini-flash-lite-latest"]
RULES = 7
PRIVACY = os.environ.get("PRIVACY") or "public"
TEST = os.environ.get("TEST") == "1"          # 1 = chhota sample, upload nahi
W, H, FPS, SR = 1280, 720, 15, 44100
TOPIC = (os.environ.get("TOPIC") or "").strip()
SETTINGS = ["purani haveli", "raat ki aakhri train", "gaon ka kuan", "hostel ka kamra number 13",
            "jungle wala dhaba", "shaadi ki raat", "band pada school", "shamshan ke paas wala ghar",
            "pahadi raasta", "nani ka purana ghar", "hospital ki night duty", "nadi ka ghaat"]
PLACES = ["house", "forest", "room", "road", "well", "train"]
SFX = ["none", "knock", "thunder", "heartbeat", "payal", "whisper"]

# ---------------- STORY (Gemini) ----------------
def gemini(prompt, check):
    key = os.environ["GEMINI_API_KEY"]
    last = None
    for attempt in range(8):
        m = MODELS[attempt % len(MODELS)]
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                headers={"x-goog-api-key": key}, timeout=300,
                json={"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"responseMimeType": "application/json"}})
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:150]}")
            parts = r.json()["candidates"][0]["content"]["parts"]
            data = json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))
            check(data)
            return data
        except Exception as e:
            last = e
            print("Gemini retry:", m, str(e)[:150])
            time.sleep(min(15 * (attempt + 1), 90))
    raise RuntimeError(f"Gemini fail: {last}")

def make_story():
    setting = TOPIC or random.choice(SETTINGS)
    def check_plan(d):
        assert d["title"] and d["thumb1"] and d["thumb2"]
        assert len(d["chapters"]) >= RULES + 2
    plan = gemini(f"""You write an ORIGINAL Hindi horror 'raat ke niyam' (rules horror) YouTube story.
Setting: {setting}. Do not copy any existing channel, story or character. Suspense and fear, no gore,
no suicide, no sexual content, no real people, no religion insulted.
Return JSON:
title: Hindi hook like "Agar ... ho jaye to ... mat karna" in Devanagari + " | <English> Horror Story", max 90 chars
thumb1: 1-2 Hindi words (white), thumb2: 1-2 Hindi words (red), very curious
description: Hindi, 80-120 words, hashtags at end
tags: 12 strings
hero: name of the main character
chapters: exactly {RULES + 2} objects {{heading: Hindi max 4 words, summary: 2 English sentences}}.
First = hook and the old chitthi with {RULES} rules; next {RULES} = one rule each, tension rising,
a twist after the middle; last = shocking twist ending that teases the next story.""", check_plan)

    scenes, previous = [], ""
    chapters = plan["chapters"][:RULES + 2]
    for i, ch in enumerate(chapters):
        def check_ch(d):
            assert len(d["scenes"]) >= 4 and all(s["text"].strip() for s in d["scenes"])
        d = gemini(f"""Story title: {plan['title']}. Hero: {plan['hero']}.
Full plan: {json.dumps(chapters, ensure_ascii=False)}
Previous narration ended: {previous[-400:]}
Write chapter {i + 1} only. JSON: {{"scenes": [6 objects]}}. Each object:
text: Hindi (Devanagari) narration, 25-40 words, short punchy sentences, dialogue, spoken like a
grandmother's scary story. {"The very first line must be a gripping hook. " if i == 0 else ""}End the chapter on suspense.
place: one of {PLACES}
people: 0-3
ghost: true/false (true only at scary moments)
shot: one of ["wide","close","eyes","note"]  (note = the old letter is shown)
sfx: one of {SFX}""", check_ch)
        for k, s in enumerate(d["scenes"]):
            s["chapter"] = ch["heading"]
            s["first"] = k == 0
            scenes.append(s)
        previous = " ".join(s["text"] for s in d["scenes"])
        print(f"Chapter {i + 1}/{len(chapters)} ready")
    return plan, scenes

def sample_story():
    plan = {"title": "रात को दरवाज़ा मत खोलना | Haveli Horror Story", "thumb1": "दरवाज़ा",
            "thumb2": "मत खोलना", "description": "Test", "tags": ["horror"]}
    base = [("रात के ठीक तीन बजे किसी ने दरवाज़ा खटखटाया। आवाज़ नानी की थी।", "house", 1, False, "wide", "knock"),
            ("चिट्ठी में पहला नियम लिखा था। तीन बजे के बाद दरवाज़ा मत खोलना।", "room", 1, False, "note", "none"),
            ("रोहन ने खिड़की से बाहर देखा। और वो जम गया।", "house", 1, True, "eyes", "heartbeat"),
            ("क्योंकि नानी तो उसके पीछे खड़ी थी।", "room", 2, True, "close", "thunder")]
    return plan, [dict(text=t, place=p, people=n, ghost=g, shot=s, sfx=x, chapter="पहला नियम", first=i == 0)
                  for i, (t, p, n, g, s, x) in enumerate(base)]

# ---------------- VOICE + SOUND ----------------
def run(cmd):
    subprocess.run(cmd, check=True)

def read_wav(path):
    with wave.open(path) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768

def write_wav(path, a):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())

def voice(text, i):
    mp3, wav = f"work/v{i}.mp3", f"work/v{i}.wav"
    async def save():
        import edge_tts
        await edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH).save(mp3)
    for attempt in range(3):
        try:
            asyncio.run(save())
            break
        except Exception as e:
            print("TTS retry:", str(e)[:100]); time.sleep(5)
    else:
        try:
            from gtts import gTTS
            gTTS(text, lang="hi").save(mp3)
        except Exception as e:
            if not TEST:
                raise
            print("Test mode: awaaz nahi bani, khamoshi:", str(e)[:80])
            return np.zeros(SR * 4, np.float32)
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-ac", "1", "-ar", str(SR), wav])
    return read_wav(wav)

def sfx(kind):
    n = int(SR * 2.2)
    t = np.arange(n) / SR
    noise = np.random.uniform(-1, 1, n)
    out = np.zeros(n)
    def hit(at, f, decay, amp):
        m = t >= at
        out[m] += amp * np.sin(2 * np.pi * f * (t[m] - at)) * np.exp(-(t[m] - at) / decay)
    if kind == "knock":
        for a in (0, .35, .7):
            hit(a, 110, .07, .8); hit(a, 240, .03, .4)
    elif kind == "heartbeat":
        for a in (0, .25, .9, 1.15):
            hit(a, 55, .1, .9)
    elif kind == "thunder":
        low = np.convolve(noise, np.ones(120) / 120, "same")
        out = low * 6 * np.exp(-t / .8)
    elif kind == "payal":
        for a in np.arange(0, 1.8, .22):
            hit(a, 3100, .05, .18); hit(a + .03, 4200, .04, .12)
    elif kind == "whisper":
        out = np.diff(noise, prepend=0) * .12 * np.abs(np.sin(2 * np.pi * 2.3 * t)) * np.sin(np.pi * t / 2.2)
    return out.astype(np.float32)

# ---------------- DRAWING ----------------
def font(size):
    for p in ["/usr/share/fonts/truetype/noto/NotoSansDevanagari-Black.ttf",
              "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
              "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf", "font.ttf"]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

def glow(img, x, y, r, color, alpha):
    g = Image.radial_gradient("L").resize((r * 2, r * 2))
    mask = g.point(lambda v: int(max(0, 181 - v) * 1.4 * alpha))
    img.paste(Image.new("RGB", (r * 2, r * 2), color), (x - r, y - r), mask)

def background(place, seed):
    rnd = random.Random(seed)
    y = np.linspace(0, 1, H)[:, None]
    top, bot = np.array([5, 9, 24]), np.array([28, 45, 68])
    sky = (top + (bot - top) * y[..., None]).astype(np.uint8)
    img = Image.fromarray(np.repeat(sky, W, axis=1))
    d = ImageDraw.Draw(img)
    for _ in range(90):
        sx, sy = rnd.randrange(W), rnd.randrange(330)
        d.point((sx, sy), (170, 180, 200))
    glow(img, 1060, 130, 150, (190, 205, 220), .55)
    d.ellipse([1012, 82, 1108, 178], fill=(226, 232, 220))
    d.rectangle([0, 560, W, H], fill=(10, 14, 20))
    k = (7, 10, 17)
    if place == "house":
        d.rectangle([230, 230, 850, 565], fill=(22, 27, 40))
        d.polygon([(190, 235), (540, 90), (890, 235)], fill=k)
        for x in (290, 430, 710):
            d.rectangle([x, 300, x + 75, 400], fill=(225, 150, 55) if x == 710 else k, outline=(60, 62, 75), width=6)
        d.rectangle([545, 390, 645, 565], fill=k, outline=(90, 65, 45), width=8)
    elif place == "forest":
        for _ in range(16):
            x, top_y = rnd.randrange(W), rnd.randrange(80, 280)
            d.line([(x, 600), (x + rnd.randrange(-20, 20), top_y)], fill=k, width=rnd.randrange(14, 34))
            for _ in range(5):
                by = rnd.randrange(top_y, 460)
                d.line([(x, by), (x + rnd.randrange(-130, 130), by - rnd.randrange(30, 110))], fill=k, width=7)
    elif place == "room":
        d.rectangle([0, 0, W, 560], fill=(27, 24, 34))
        d.rectangle([0, 560, W, H], fill=(17, 13, 14))
        d.rectangle([850, 140, 1080, 380], fill=(20, 33, 55), outline=(75, 55, 40), width=14)
        d.line([(965, 140), (965, 380)], fill=(75, 55, 40), width=8)
        d.rectangle([150, 190, 330, 560], fill=(46, 30, 24), outline=k, width=8)
        glow(img, 520, 330, 260, (230, 140, 50), .45)
    elif place == "road":
        d.polygon([(560, 450), (720, 450), (1100, H), (180, H)], fill=(24, 26, 32))
        for i in range(5):
            yy = 470 + i * i * 12
            d.line([(640, yy), (640, yy + 12 + i * 5)], fill=(160, 150, 110), width=4 + i)
        d.polygon([(0, 560), (220, 330), (470, 560)], fill=k)
        d.polygon([(820, 560), (1080, 300), (W, 560)], fill=k)
    elif place == "well":
        d.ellipse([430, 430, 850, 530], fill=(3, 3, 6), outline=(80, 75, 70), width=18)
        d.rectangle([430, 480, 850, 600], fill=(44, 40, 42))
        for x in (450, 820):
            d.line([(x, 480), (x, 180)], fill=k, width=18)
        d.line([(440, 185), (830, 185)], fill=k, width=18)
        d.line([(640, 185), (640, 440)], fill=(120, 100, 70), width=4)
    else:  # train
        d.rectangle([0, 190, W, 540], fill=(30, 36, 46))
        for x in range(60, W, 220):
            d.rounded_rectangle([x, 260, x + 150, 380], 18, fill=(205, 160, 80) if rnd.random() < .3 else k)
        for x in range(120, W, 260):
            d.ellipse([x, 505, x + 80, 585], fill=k)
        d.line([(0, 590), (W, 590)], fill=(110, 110, 120), width=8)
    return img

def person(d, x, y, s, t, coat, scared):
    bob = math.sin(t * 2 + x) * 3 * s
    y += bob
    d.line([(x - 18 * s, y - 70 * s), (x - 24 * s, y)], fill=(12, 12, 16), width=int(16 * s))
    d.line([(x + 18 * s, y - 70 * s), (x + 24 * s, y)], fill=(12, 12, 16), width=int(16 * s))
    d.polygon([(x - 32 * s, y - 190 * s), (x + 32 * s, y - 190 * s), (x + 52 * s, y - 65 * s), (x - 52 * s, y - 65 * s)], fill=coat)
    for side in (-1, 1):
        d.line([(x + side * 30 * s, y - 180 * s), (x + side * 60 * s, y - (170 if scared else 100) * s)], fill=coat, width=int(14 * s))
    hy = y - 232 * s
    d.ellipse([x - 44 * s, hy - 44 * s, x + 44 * s, hy + 44 * s], fill=(205, 165, 132))
    d.chord([x - 46 * s, hy - 48 * s, x + 46 * s, hy + 30 * s], 180, 360, fill=(18, 14, 16))
    blink = (t + x) % 3.4 < .12
    for side in (-1, 1):
        ex, ey = x + side * 16 * s, hy + 4 * s
        r = (10 if scared else 7) * s
        if blink:
            d.line([(ex - r, ey), (ex + r, ey)], fill=(20, 10, 10), width=3)
        else:
            d.ellipse([ex - r, ey - r, ex + r, ey + r], fill=(245, 245, 240))
            d.ellipse([ex - 3 * s, ey - 3 * s, ex + 3 * s, ey + 3 * s], fill=(10, 8, 8))
    mh = (10 if scared else 3) * s * (0.5 + abs(math.sin(t * 8)) * .5)
    d.ellipse([x - 9 * s, hy + 22 * s - mh / 2, x + 9 * s, hy + 22 * s + mh / 2], fill=(60, 20, 20))

def ghost(img, x, y, s, t):
    """Lambe baalon wali parchhai, laal aankhein."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    y += math.sin(t * 1.3) * 14
    hem = [(x + (i - 3) * 34 * s, y + (24 if i % 2 else -12) * s + math.sin(t * 3 + i) * 8) for i in range(6, -1, -1)]
    d.polygon([(x - 45 * s, y - 250 * s), (x + 45 * s, y - 250 * s)] + hem, fill=(178, 190, 194, 215))
    d.ellipse([x - 62 * s, y - 350 * s, x + 62 * s, y - 225 * s], fill=(3, 3, 6, 255))
    d.polygon([(x - 60 * s, y - 295 * s), (x - 85 * s, y - 100 * s), (x - 20 * s, y - 230 * s)], fill=(3, 3, 6, 255))
    d.polygon([(x + 60 * s, y - 295 * s), (x + 85 * s, y - 100 * s), (x + 20 * s, y - 230 * s)], fill=(3, 3, 6, 255))
    for side in (-1, 1):
        ex, ey, r = x + side * 20 * s, y - 285 * s, 7 * s
        d.ellipse([ex - r, ey - r, ex + r, ey + r], fill=(255, 30, 20, 255))
    a = min(1.0, t / 1.5)
    img.paste(layer, (0, 0), layer.split()[3].point(lambda v: int(v * a)))

def note(img, t):
    d = ImageDraw.Draw(img)
    d.polygon([(380, 110), (900, 130), (885, 560), (395, 545)], fill=(214, 190, 142))
    d.text((640, 175), "नियम", font=font(56), fill=(120, 15, 10), anchor="mm")
    for i in range(6):
        yy = 250 + i * 45
        d.line([(440, yy), (440 + min(400, max(0, t * 300 - i * 130)), yy + 4)], fill=(70, 45, 30), width=6)
    glow(img, 640, 340, 330, (255, 170, 70), .12 + .05 * math.sin(t * 11))

def eyes(img, t):
    img.paste((2, 2, 5), (0, 0, W, H))
    d = ImageDraw.Draw(img)
    op = min(1.0, t / 1.2)
    if (t % 3.1) < .12:
        op = .08
    for x in (450, 830):
        glow(img, x, 340, 190, (200, 10, 5), .7 * op)
        d.ellipse([x - 95, 340 - 45 * op, x + 95, 340 + 45 * op], fill=(225, 215, 200))
        d.ellipse([x - 20, 340 - 38 * op, x + 20, 340 + 38 * op], fill=(150, 0, 0))
        d.ellipse([x - 7, 340 - 24 * op, x + 7, 340 + 24 * op], fill=(0, 0, 0))

def fog_layer():
    rnd = random.Random(5)
    m = Image.new("L", (W * 2, H), 0)
    d = ImageDraw.Draw(m)
    for _ in range(45):
        x, y = rnd.randrange(W), rnd.randrange(480, 700)
        for off in (0, W):
            d.ellipse([x + off - 160, y - 40, x + off + 160, y + 40], fill=rnd.randrange(30, 75))
    return m.filter(ImageFilter.GaussianBlur(35))

def vignette():
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.hypot(xx / W - .5, yy / H - .5) / .707
    return Image.fromarray((np.clip((r - .35) / .65, 0, 1) * 235).astype(np.uint8))

def wrap(d, text, f, width):
    lines = [""]
    for word in text.split():
        test = (lines[-1] + " " + word).strip()
        if d.textlength(test, font=f) <= width or not lines[-1]:
            lines[-1] = test
        else:
            lines.append(word)
    return lines

def captions(text, dur):
    words = text.split()
    chunks = [" ".join(words[i:i + 6]) for i in range(0, len(words), 6)]
    total, at, out = sum(map(len, chunks)), 0, []
    for c in chunks:
        end = at + dur * len(c) / total
        out.append((at, end, c)); at = end
    return out

def render_scene(i, sc, audio, fog, vig):
    dur = len(audio) / SR
    place = sc.get("place") if sc.get("place") in PLACES else "house"
    bg = background(place, PLACES.index(place))
    caps = captions(sc["text"], max(dur - .4, 1))
    cf, hf, sf = font(38), font(52), font(24)
    wav, out = f"work/a{i}.wav", f"work/s{i:03d}.mp4"
    write_wav(wav, audio)
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264",
                          "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac",
                          "-b:a", "160k", "-ar", str(SR), "-shortest", out], stdin=subprocess.PIPE)
    shot, people = sc.get("shot"), max(0, min(3, int(sc.get("people") or 0)))
    coats = [(150, 70, 45), (45, 105, 110), (125, 110, 60)]
    for n in range(int(dur * FPS)):
        t = n / FPS
        img = bg.copy()
        if shot == "eyes":
            eyes(img, t)
        elif shot == "note":
            note(img, t)
        else:
            if sc.get("ghost"):
                ghost(img, 800 if shot == "close" else 1000, 610, 1.1 if shot == "close" else 1.0, t)
            d = ImageDraw.Draw(img)
            for k in range(people):
                person(d, 300 + k * 210, 640, 1.2, t, coats[k], bool(sc.get("ghost")))
            shift = int(t * 25) % W
            img.paste((120, 135, 155), (0, 0), fog.crop((shift, 0, shift + W, H)))
        z = 1 + (.35 if shot == "close" else 0) + .09 * t / dur
        sh = 9 if sc.get("sfx") in ("thunder", "knock") and t < .8 else 0
        cw, ch = W / z, H / z
        x0 = min(max((W - cw) * (.3 if i % 2 else .7) + random.uniform(-sh, sh), 0), W - cw)
        y0 = min(max((H - ch) * .65 + random.uniform(-sh, sh), 0), H - ch)
        img = img.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
        img.paste((0, 0, 0), (0, 0), vig)
        if sc.get("sfx") == "thunder" and (t < .12 or .25 < t < .32):
            img = Image.blend(img, Image.new("RGB", (W, H), (220, 230, 255)), .7)
        d = ImageDraw.Draw(img)
        d.text((30, 22), CHANNEL, font=sf, fill=(190, 170, 130))
        if sc.get("first") and t < 3.5:
            d.text((W / 2, 110), sc["chapter"], font=hf, fill=(255, 205, 90), anchor="mm",
                   stroke_width=4, stroke_fill=(0, 0, 0))
        for a, b, c in caps:
            if a <= t < b:
                lines = wrap(d, c, cf, 1080)
                for j, line in enumerate(lines):
                    d.text((W / 2, 665 - (len(lines) - 1 - j) * 52), line, font=cf, fill=(255, 255, 255),
                           anchor="mm", stroke_width=5, stroke_fill=(0, 0, 0))
        if t < .35:
            img = Image.blend(Image.new("RGB", (W, H)), img, t / .35)
        p.stdin.write(img.tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg scene fail")
    return out, int(dur * FPS) / FPS

def thumbnail(plan):
    img = background("house", 3)
    ghost(img, 930, 1080, 2.6, 9)
    glow(img, 930, 340, 230, (200, 0, 0), .35)
    d = ImageDraw.Draw(img)
    for side in (-1, 1):
        x, y = 930 + side * 52, 1080 - 285 * 2.6 + math.sin(9 * 1.3) * 14
        d.ellipse([x - 24, y - 15, x + 24, y + 15], fill=(255, 35, 20))
    img.paste((0, 0, 0), (0, 0), vignette())
    d = ImageDraw.Draw(img)
    for text, y, color in ((plan["thumb1"], 250, (255, 255, 255)), (plan["thumb2"], 450, (235, 25, 20))):
        size = 170
        while size > 70 and d.textlength(text, font=font(size)) > 680:
            size -= 6
        d.text((50, y), text, font=font(size), fill=color, anchor="lm", stroke_width=10, stroke_fill=(0, 0, 0))
    d.rounded_rectangle([50, 40, 400, 115], 12, fill=(200, 20, 15))
    d.text((225, 77), "डरावनी कहानी", font=font(38), fill=(255, 255, 255), anchor="mm")
    img.save("thumb.jpg", quality=92)

# ---------------- FINAL + UPLOAD ----------------
def assemble(files, total):
    with open("work/list.txt", "w") as f:
        f.writelines(f"file '{os.path.basename(x)}'\n" for x in files)
    t = np.arange(SR * 20) / SR            # darawni drone, 20s loop
    drone = (.5 * np.sin(2 * np.pi * 55 * t) + .3 * np.sin(2 * np.pi * 58.25 * t)
             + .12 * np.sin(2 * np.pi * 164.8 * t)) * (.6 + .4 * np.sin(2 * np.pi * .1 * t))
    write_wav("work/drone.wav", drone * .5)
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "work/list.txt",
         "-stream_loop", "-1", "-i", "work/drone.wav", "-filter_complex",
         "[1:a]volume=0.22[b];[0:a][b]amix=inputs=2:duration=first:dropout_transition=0,"
         "volume=2,alimiter=limit=0.9[a]", "-map", "0:v", "-map", "[a]", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.2f}", "final_video.mp4"])

def upload(plan, chapters):
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from google.oauth2.credentials import Credentials
    creds = Credentials(None, refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.environ["YOUTUBE_CLIENT_ID"],
                        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"])
    yt = build("youtube", "v3", credentials=creds)
    stamps = "\n".join(f"{int(s) // 60}:{int(s) % 60:02d} {h}" for s, h in chapters)
    desc = f"{plan['description']}\n\n{stamps}\n\nYe ek kalpanik kahani hai."
    req = yt.videos().insert(
        part="snippet,status",
        body={"snippet": {"title": re.sub(r"[<>]", "", plan["title"])[:100],
                          "description": re.sub(r"[<>]", "", desc).encode()[:4800].decode("utf-8", "ignore"),
                          "tags": [str(x)[:30] for x in plan.get("tags", [])][:12],
                          "categoryId": "24", "defaultLanguage": "hi"},
              "status": {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": False}},
        media_body=MediaFileUpload("final_video.mp4", chunksize=8 * 1024 * 1024, resumable=True))
    res = None
    while res is None:
        _, res = req.next_chunk(num_retries=5)
    print("Uploaded: https://youtu.be/" + res["id"])
    try:
        yt.thumbnails().set(videoId=res["id"], media_body=MediaFileUpload("thumb.jpg")).execute()
    except Exception as e:
        print("Thumbnail error (channel verify karo):", str(e)[:200])

if __name__ == "__main__":
    os.makedirs("work", exist_ok=True)
    plan, scenes = sample_story() if TEST else make_story()
    thumbnail(plan)
    fog, vig = fog_layer(), vignette()
    files, chapters, total = [], [], 0.0
    for i, sc in enumerate(scenes):
        speech = voice(sc["text"], i)
        audio = np.concatenate([speech, np.zeros(int(SR * .45), np.float32)])
        if sc.get("sfx") in SFX[1:]:
            lead = np.zeros(int(SR * .7), np.float32)   # pehle awaaz-effect, phir narration
            audio = np.concatenate([lead, audio])
            e = sfx(sc["sfx"])[:len(audio)]
            audio[:len(e)] += e * .6
        path, dur = render_scene(i, sc, audio, fog, vig)
        if sc.get("first"):
            chapters.append((total, sc["chapter"]))
        files.append(path); total += dur
        print(f"Scene {i + 1}/{len(scenes)} done")
    assemble(files, total)
    print("Video ready, minutes:", round(total / 60, 1))
    if not TEST:
        upload(plan, chapters)
