import os, re, json, base64, math, time, wave, random, asyncio, subprocess, requests
import numpy as np
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

# ---------------- SETTINGS ----------------
CHANNEL = os.environ.get("CHANNEL_NAME") or "Raat Ki Chitthi"
VOICE = os.environ.get("VOICE") or "Algenib"   # bhaari mard; aur try karo: Charon, Gacrux, Enceladus
VOICE_STYLE = ("deep, low, slow Hindi horror storyteller at midnight; hushed and tense, "
               "long suspenseful pauses, whispering at scary lines")
TTS_MODELS = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]
MODELS = [m for m in [os.environ.get("GEMINI_MODEL"), "gemini-3.8-flash", "gemini-3.5-flash-lite",
                      "gemini-3.1-flash-lite", "gemini-3-flash-preview", "gemini-flash-lite-latest"] if m]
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
WHO = ["hero", "nani", "man", "woman", "child"]
ACTIONS = ["stand", "walk", "run", "knock", "sit", "scared", "point"]
PROPS = ["none", "door_closed", "door_open", "clock", "lantern", "phone", "mirror", "doll", "footprints", "hand"]
GHOSTS = ["none", "far", "behind", "window", "close"]

STYLE = ("2D Indian cartoon animation still, clean bold outlines, flat cel shading, richly detailed "
         "painted background, cinematic night lighting, eerie horror mood, expressive faces, "
         "subjects in the middle, no text, no letters, no watermark. ")

# ---------------- STORY (Gemini) ----------------
def gemini(prompt, check):
    """429 (limit) wale model ko chhod kar agla; 503 (busy) par ruk kar dobara."""
    key = os.environ["GEMINI_API_KEY"]
    last, dead = None, set()
    for rnd in range(6):
        for m in [x for x in MODELS if x not in dead]:
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                    headers={"x-goog-api-key": key}, timeout=600,
                    json={"contents": [{"parts": [{"text": prompt}]}],
                          "generationConfig": {"responseMimeType": "application/json"}})
                if r.status_code == 404 or (r.status_code == 429 and ("PerDay" in r.text or rnd >= 2)):
                    dead.add(m)
                if r.status_code != 200:
                    raise RuntimeError(f"HTTP {r.status_code}: {r.text[:150]}")
                parts = r.json()["candidates"][0]["content"]["parts"]
                data = json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))
                check(data)
                return data
            except Exception as e:
                last = e
                print("Gemini retry:", m, str(e)[:120].replace("\n", " "))
        if len(dead) == len(MODELS):
            break
        time.sleep(60 * min(rnd + 1, 3))
    raise SystemExit(f"Gemini ki free limit khatam ya server busy. Dopahar 1:30 ke baad dobara chalao. {last}")

def make_story():
    setting = TOPIC or random.choice(SETTINGS)
    def check(d):
        assert d["title"] and d["thumb1"] and d["thumb2"]
        assert len(d["chapters"]) >= RULES + 2
        for c in d["chapters"]:
            assert c["heading"] and len(c["scenes"]) >= 4 and all(s["text"].strip() for s in c["scenes"])
    plan = gemini(f"""You write an ORIGINAL Hindi horror 'raat ke niyam' (rules horror) YouTube story.
Setting: {setting}. Do not copy any existing channel, story or character. Suspense and fear, no gore,
no suicide, no sexual content, no real people, no religion insulted.
Return JSON:
title: Hindi hook like "Agar ... ho jaye to ... mat karna" in Devanagari + " | <English> Horror Story", max 90 chars
thumb1: 1-2 Hindi words (white), thumb2: 1-2 Hindi words (red), very curious
description: Hindi, 80-120 words, hashtags at end
tags: 12 strings
hero: name of the main character
characters: object, each name -> fixed English look (age, face, hair, exact clothes and colours), max 4
chapters: exactly {RULES + 2} objects {{heading: Hindi max 4 words, summary: 2 English sentences}}.
First = hook and the old chitthi with {RULES} rules; next {RULES} = one rule each, tension rising,
a twist after the middle; last = shocking twist ending that teases the next story.

Every chapter object ALSO has "scenes": [6 objects]. Write ALL chapters now, as one continuous story. Each scene object:
text: Hindi (Devanagari) narration, 25-35 words, short punchy sentences. The very first line must be a gripping hook. End every chapter on suspense.
The video shows ONLY what these fields can draw. The narration MUST match them exactly: never describe an
object, person or action on screen that is not listed here. Pick fields first, then write the text for them.
image: English, 30-45 words, ONLY the empty background of this scene (location, time, light, camera view).
No people, no ghosts, no animals: characters are animated separately. The hero is the young man "hero".
speaker: the one from who who is talking aloud in this scene, or "none"
place: one of {PLACES}
who: list of 0-3 from {WHO}
action: one of {ACTIONS} (what the first person in who does)
prop: one of {PROPS} (the main object the text talks about; clock shows 3:00; hand = a pale hand reaching; use door_* only with place room)
ghost: one of {GHOSTS} (a long-haired figure with red eyes; "none" unless the text mentions it)
shot: one of ["wide","close","eyes","note"] (eyes = only red eyes in dark; note = the old letter)
sfx: one of {SFX} (only if the text mentions that sound)""", check)

    scenes = []
    for ch in plan["chapters"][:RULES + 2]:
        for k, sc in enumerate(ch["scenes"]):
            sc["chapter"], sc["first"] = ch["heading"], k == 0
            scenes.append(sc)
    print("Kahani ready:", plan["title"], "| scenes:", len(scenes))
    return plan, scenes

_cf_over = False

def cf_image(prompt):
    global _cf_over
    if _cf_over:
        return None
    url = (f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID']}"
           "/ai/run/@cf/black-forest-labs/flux-1-schnell")
    for attempt in range(3):
        try:
            r = requests.post(url, headers={"Authorization": f"Bearer {os.environ['CF_API_TOKEN']}"},
                              json={"prompt": prompt[:2000], "steps": 4}, timeout=180)
            if r.status_code == 429 and "daily free allocation" in r.text:
                _cf_over = True
                print("Cloudflare ki aaj ki free limit khatam. Baaki background code se banenge.")
                return None
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:150]}")
            img = Image.open(BytesIO(base64.b64decode(r.json()["result"]["image"]))).convert("RGB")
            w, h = img.size
            top = (h - w * 9 // 16) // 2
            img = img.crop((0, top, w, h - top)).resize((W, H), Image.LANCZOS)
            return ImageEnhance.Sharpness(img).enhance(1.4)
        except Exception as e:
            print("Image retry:", str(e)[:150])
            time.sleep(5 * (attempt + 1))
            prompt = prompt.replace("horror", "mystery")
    return None

def make_images(plan, scenes):
    """Har adhyay + jagah ka ek hi background (free limit bachane ke liye)."""
    if not (os.environ.get("CF_ACCOUNT_ID") and os.environ.get("CF_API_TOKEN")):
        print("Cloudflare secret nahi mila, background code se banenge")
        return
    cache = {}
    for i, sc in enumerate(scenes):
        key = (sc.get("chapter"), sc.get("place"))
        if key not in cache and len(cache) < 12:
            img = cf_image(STYLE + "Empty background, absolutely no people, no characters, clear open ground "
                           "in the lower half. " + (sc.get("image") or "dark empty village street at night"))
            cache[key] = None
            if img:
                cache[key] = f"work/bg{i:03d}.png"
                img.save(cache[key])
        sc["art"] = cache.get(key)
    print("AI background:", sum(1 for v in cache.values() if v))

def sample_story():
    plan = {"title": "रात को दरवाज़ा मत खोलना | Haveli Horror Story", "thumb1": "दरवाज़ा",
            "thumb2": "मत खोलना", "description": "Test", "tags": ["horror"]}
    base = [("रात के ठीक तीन बजे, घड़ी रुक गई।", "room", ["hero"], "scared", "clock", "none", "wide", "heartbeat"),
            ("रोहन धीरे से दरवाज़े के पास गया, और किसी ने खटखटाया।", "room", ["hero"], "walk", "door_closed", "none", "wide", "knock"),
            ("दरवाज़ा अपने आप खुल गया। बाहर कोई खड़ी थी।", "room", ["hero"], "scared", "door_open", "far", "wide", "none"),
            ("और नानी ने फुसफुसाकर कहा, पीछे मत देखना।", "room", ["hero", "nani"], "scared", "lantern", "behind", "wide", "whisper")]
    keys = ["text", "place", "who", "action", "prop", "ghost", "shot", "sfx"]
    plan["characters"] = {"Rohan": "a 20 year old Indian boy, short black hair, orange kurta, teal scarf",
                          "Nani": "a 70 year old Indian grandmother, white hair bun, cream saree"}
    pics = ["old Indian bedroom at night, dim lamp light, wooden floor",
            "old Indian house corridor at night, moonlight from a window",
            "old Indian house hall at night, open ground, cold blue light",
            "old Indian room lit by a warm lantern, dark corners"]
    return plan, [dict(zip(keys, row), chapter="पहला नियम", first=i == 0, image=pics[i])
                  for i, row in enumerate(base)]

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

_tts_last = [0.0]

def gemini_tts(text, path):
    key = os.environ["GEMINI_API_KEY"]
    last = None
    for model in TTS_MODELS:
        for attempt in range(2):
            time.sleep(max(0, 22 - (time.time() - _tts_last[0])))     # free limit: 3 call/minute
            _tts_last[0] = time.time()
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": key}, timeout=600,
                    json={"contents": [{"role": "user", "parts": [
                              {"text": text, "speech_metadata": {"style": VOICE_STYLE}}]}],
                          "generationConfig": {"responseModalities": ["AUDIO"],
                                               "speechConfig": {"voiceConfig": {"voice": VOICE}}}})
                if r.status_code != 200:
                    raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
                part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
                with open(path, "wb") as f:
                    f.write(base64.b64decode(part["data"]))
                return
            except Exception as e:
                last = e
                print("TTS retry:", model, str(e)[:200])
                if "429" in str(e):
                    break
    raise SystemExit(f"Gemini awaaz nahi bani (free limit khatam ho sakti hai): {last}")

def chapter_voices(scenes):
    """Ek adhyay = ek TTS call (free limit bachti hai), phir pause par scene me kaato."""
    groups = []
    for sc in scenes:
        if sc["first"] or not groups:
            groups.append([])
        groups[-1].append(sc)
    result = []
    for g, group in enumerate(groups):
        raw, wav = f"work/c{g}_raw.wav", f"work/c{g}.wav"
        if TEST and not os.environ.get("GEMINI_API_KEY"):
            result += [np.zeros(SR * 4, np.float32) for _ in group]
            continue
        gemini_tts(" <long pause> ".join(s["text"] for s in group), raw)
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-af", "loudnorm=I=-17:TP=-2",
             "-ac", "1", "-ar", str(SR), wav])
        a = read_wav(wav)
        step = SR // 20
        loud = np.array([np.sqrt(np.mean(a[k:k + step] ** 2)) for k in range(0, len(a), step)])
        total = sum(len(s["text"]) for s in group)
        cuts, seen = [0], 0
        for sc in group[:-1]:
            seen += len(sc["text"])
            guess = int(len(loud) * seen / total)
            lo, hi = max(cuts[-1] // step + 20, guess - 60), min(len(loud) - 1, guess + 60)
            if lo >= hi:
                best = max(guess, cuts[-1] // step + 1)
            else:   # sabse shaant jagah, andaaze ke paas
                best = min(range(lo, hi), key=lambda k: loud[max(0, k - 4):k + 5].mean() + abs(k - guess) * .0001)
            cuts.append(min(best * step, len(a)))
        cuts.append(len(a))
        result += [a[x:y] for x, y in zip(cuts, cuts[1:])]
        print(f"Awaaz {g + 1}/{len(groups)} ready")
    return result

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

LOOKS = {"hero": ((128, 38, 52), (38, 52, 92), (22, 18, 20)),
         "nani": ((116, 84, 140), (222, 214, 190), (200, 200, 205)),
         "man": ((52, 104, 72), (70, 62, 56), (30, 24, 20)),
         "woman": ((196, 46, 92), (150, 30, 70), (20, 14, 18)),
         "child": ((226, 172, 48), (58, 96, 140), (26, 20, 18))}
SKIN, LINE = (214, 160, 118), (32, 20, 24)

def drawn_person(img, x, y, s, t, kind, action, mouth):
    """2x size par banakar chhota karte hain, taaki kinare saaf rahein. (x, y) = pair."""
    shirt, pants, hair = LOOKS[kind]
    if kind == "child":
        s *= .76
    k = 2 * s
    layer = Image.new("RGBA", (int(500 * k), int(640 * k)), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    P = lambda a, b: (a * k, b * k)
    B = lambda a, b, c, e: [a * k, b * k, c * k, e * k]
    def oval(box, fill, line=4):
        d.ellipse(B(*box), fill=fill, outline=LINE if line else None, width=int(line * k))
    def shape(pts, fill):
        q = [P(*p) for p in pts]
        d.polygon(q, fill=fill)
        d.line(q + q[:2], fill=LINE, width=int(4 * k), joint="curve")
    def limb(a, b, c, color, w):
        for col, extra in ((LINE, 8), (color, 0)):
            d.line([P(*a), P(*b), P(*c)], fill=col, width=int((w + extra) * k), joint="curve")
            for px, py in (a, c):
                r = (w + extra) / 2
                d.ellipse(B(px - r, py - r, px + r, py + r), fill=col)

    moving = action in ("walk", "run")
    ph = t * (11 if action == "run" else 6.5)
    scared = action in ("scared", "run")
    breathe = math.sin(t * 2.2) * 3 - (abs(math.cos(ph)) * 9 if moving else 0)
    lean = math.sin(t * 40) * 2 if action == "scared" else 0
    cx = 250 + lean
    hip, sh = 440 + breathe * .4, 300 + breathe
    for side in (-1, 1):
        sw = math.sin(ph) * side if moving else 0
        foot = (250 + side * 32 + sw * 52, 590 - max(0, math.cos(ph) * side) * 30 * moving)
        knee = (250 + side * 28 + sw * 24, 515)
        limb((cx + side * 25, hip), knee, foot, pants, 36)
        oval((foot[0] - 27, foot[1] - 8, foot[0] + 27, foot[1] + 24), (50, 34, 30))

    ease = min(1.0, t / .55)
    ease = ease * ease * (3 - 2 * ease)                 # pose naram tareeke se badle
    jump = math.sin(min(1.0, t / .35) * math.pi) * 26 if action == "scared" else 0
    hip, sh = hip - jump, sh - jump
    arms = {}
    for side in (-1, 1):
        sw = -math.sin(ph) * side if moving else 0
        talk = (math.sin(t * 3.1 + side * 1.9) * 26 + 22 * (side == 1)) * min(1.0, mouth * 1.6)
        elbow = (cx + side * 98, sh + 80 - talk)
        hand = (cx + side * 100 + sw * 45, sh + 160 - talk * 2.4)
        if action == "scared":
            elbow, hand = (cx + side * 115, sh + 45), (cx + side * 82, sh - 35)
        if side == 1 and action == "point":
            elbow, hand = (cx + 125, sh + 30), (cx + 195, sh + 5)
        if side == 1 and action == "knock":
            j = abs(math.sin(t * 9)) * 32
            elbow, hand = (cx + 110, sh + 55), (cx + 140 + j, sh - 10)
        if not moving:
            rest = ((cx + side * 98, sh + 80), (cx + side * 100, sh + 160))
            elbow, hand = [(a[0] + (b[0] - a[0]) * ease, a[1] + (b[1] - a[1]) * ease)
                           for a, b in zip(rest, (elbow, hand))]
        arms[side] = (elbow, hand)

    if kind in ("woman", "nani"):
        oval((cx - 98, sh - 215, cx + 98, sh + 45), hair)
    shape([(cx - 66, sh), (cx + 66, sh), (cx + 78, hip + 22), (cx - 78, hip + 22)], shirt)
    if kind in ("woman", "nani"):
        shape([(cx - 72, hip - 15), (cx + 72, hip - 15), (cx + 98, 562), (cx - 98, 562)], pants)
        shape([(cx - 66, sh), (cx - 24, sh), (cx + 74, hip), (cx + 40, hip + 10)], pants)
    else:
        d.line([P(cx, sh + 25), P(cx, hip + 15)], fill=LINE, width=int(3 * k))
        for i in range(3):
            oval((cx - 6, sh + 40 + i * 34, cx + 6, sh + 52 + i * 34), (236, 210, 140), 2)
    for side, (elbow, hand) in arms.items():
        limb((cx + side * 60, sh + 18), elbow, hand, shirt, 32)
        oval((hand[0] - 19, hand[1] - 19, hand[0] + 19, hand[1] + 19), SKIN)

    hy = sh - 98 + math.sin(t * 1.7) * 2 + math.sin(t * 7) * 5 * mouth      # bolte waqt sir hile
    # chehra ghoomta hai: chalte/ishara karte aage, warna idhar-udhar dekhta hai
    turn = 15 * ease if action in ("walk", "run", "point", "knock") else math.sin(t * .8 + x) * 9
    limb((cx, sh + 4), (cx, sh - 10), (cx, sh - 25), SKIN, 34)
    for side in (-1, 1):
        oval((cx + side * 78 - 17, hy - 14, cx + side * 78 + 17, hy + 28), SKIN)
    oval((cx - 80, hy - 90, cx + 80, hy + 85), SKIN)
    d.chord(B(cx - 86, hy - 102, cx + 86, hy + 36), 180, 360, fill=hair, outline=LINE, width=int(4 * k))
    if kind in ("hero", "man", "child"):
        shape([(cx - 84, hy - 38), (cx - 58, hy - 102), (cx + 5, hy - 112), (cx + 72, hy - 88),
               (cx + 84, hy - 34), (cx + 20, hy - 58)], hair)
    if kind == "nani":
        oval((cx - 36, hy - 132, cx + 36, hy - 82), hair)
    blink = (t + x * .013) % 3.6 < .13
    look = turn * .4
    for side in (-1, 1):
        ex, ey = cx + turn + side * 33, hy + 4
        rx, ry = (23, 27) if scared else (21, 19)
        if blink:
            d.line([P(ex - rx, ey), P(ex + rx, ey)], fill=LINE, width=int(5 * k))
        else:
            oval((ex - rx, ey - ry, ex + rx, ey + ry), (250, 248, 242))
            r = 7 if scared else 10
            oval((ex + look - r, ey - r, ex + look + r, ey + r), (48, 26, 18), 0)
            oval((ex + look - 5, ey - 6, ex + look, ey - 1), (255, 255, 255), 0)
        lift = 14 if scared else 0
        d.line([P(ex - side * 22, ey - 30 - lift), P(ex + side * 22, ey - 32)], fill=hair if kind == "nani" else LINE,
               width=int(8 * k))
    d.line([P(cx + 3 + turn * 1.3, hy + 14), P(cx - 7 + turn * 1.3, hy + 36), P(cx + 5 + turn * 1.3, hy + 38)], fill=(150, 98, 70), width=int(4 * k))
    if kind in ("woman", "nani"):
        oval((cx + turn - 6, hy - 38, cx + turn + 6, hy - 26), (170, 10, 20), 0)
    if kind == "nani":
        for side in (-1, 1):
            d.ellipse(B(cx + turn + side * 33 - 29, hy - 24, cx + turn + side * 33 + 29, hy + 33), outline=(90, 70, 40), width=int(4 * k))
    if kind == "man":
        shape([(cx + turn - 40, hy + 46), (cx + turn, hy + 40), (cx + turn + 40, hy + 46), (cx + turn, hy + 54)], hair)
    op = max(mouth, .55 if action == "scared" else 0)
    if op > .08:
        oval((cx + turn - 20, hy + 56 - op * 7, cx + turn + 20, hy + 58 + op * 20), (92, 24, 30), 3)
    else:
        d.arc(B(cx + turn - 24, hy + 40, cx + turn + 24, hy + 66), 25, 155, fill=LINE, width=int(5 * k))

    alpha = layer.split()[3]
    shade = Image.new("L", layer.size, 0)
    ImageDraw.Draw(shade).rectangle(B(cx + 18, 0, 500, 640), fill=62)
    shade = shade.filter(ImageFilter.BoxBlur(14 * k))
    layer.paste((20, 8, 34), (0, 0), Image.fromarray((np.array(shade) * (np.array(alpha) > 0)).astype(np.uint8)))
    layer.putalpha(alpha)

    small = layer.resize((int(500 * s), int(640 * s)), Image.LANCZOS)
    px, py = int(x - 250 * s), int(y - 600 * s)
    shadow = ImageDraw.Draw(img, "RGBA")
    shadow.ellipse([x - 90 * s, y + 2 * s, x + 90 * s, y + 34 * s], fill=(0, 0, 0, 110))
    small_rgb = ImageEnhance.Brightness(small.convert("RGB")).enhance(.88)
    img.paste(small_rgb, (px, py), small.split()[3])

_sprites = {}

def sprite(kind, pose):
    """characters/<kind>_<pose>.png (ya .jpg) - hara background apne aap hat jata hai."""
    key = (kind, pose)
    if key not in _sprites:
        _sprites[key] = None
        for ext in ("png", "jpg", "jpeg"):
            path = f"characters/{kind}_{pose}.{ext}"
            if not os.path.exists(path):
                continue
            a = np.array(Image.open(path).convert("RGBA")).astype(np.int16)
            r, g, b = a[..., 0], a[..., 1], a[..., 2]
            green = (g > 90) & (g - np.maximum(r, b) > 40)
            a[..., 3] = np.where(green, 0, a[..., 3])
            a[..., 1] = np.minimum(g, np.maximum(r, b) + 25)      # hari kinari hatao
            img = Image.fromarray(a.astype(np.uint8), "RGBA")
            box = img.split()[3].point(lambda v: 255 if v > 40 else 0).getbbox()
            if box:
                img = img.crop(box)
                _sprites[key] = img.resize((max(1, img.width * 500 // img.height), 500), Image.LANCZOS)
            break
    return _sprites[key]

def person(img, x, y, s, t, kind, action, mouth):
    base = sprite(kind, "stand")
    if base is None:                      # tasveer nahi di to code wala character
        return drawn_person(img, x, y, s, t, kind, action, mouth)
    pose, lift, angle, shake = "stand", 0, math.sin(t * 1.6) * .8, 0
    if action in ("walk", "run"):
        speed = 9 if action == "run" else 5
        pose = "walk1" if int(t * speed / 1.6) % 2 else "walk2"
        lift = abs(math.sin(t * speed)) * 12
        angle = -3 if action == "run" else math.sin(t * speed) * 1.5
    elif action == "scared":
        pose, shake = "scared", math.sin(t * 38) * 3
    elif action in ("point", "knock"):
        pose = "point"
        shake = abs(math.sin(t * 9)) * 14 if action == "knock" else 0
    elif mouth > .35:
        pose = "talk"
    pic = sprite(kind, pose) or base
    size = s * (.76 if kind == "child" else 1) * (1 + .012 * math.sin(t * 2.2) + .015 * mouth)
    pic = pic.resize((max(1, int(pic.width * size)), max(1, int(pic.height * size))), Image.BILINEAR)
    pic = pic.rotate(angle, resample=Image.BICUBIC, expand=True, center=(pic.width // 2, pic.height))
    ImageDraw.Draw(img, "RGBA").ellipse([x - 90 * s, y - 8, x + 90 * s, y + 24], fill=(0, 0, 0, 100))
    shown = ImageEnhance.Brightness(pic.convert("RGB")).enhance(.88)
    img.paste(shown, (int(x + shake - pic.width / 2), int(y + 10 - lift - pic.height)), pic.split()[3])

def prop(img, kind, t):
    d = ImageDraw.Draw(img)
    wood, dark = (95, 62, 40), (3, 3, 6)
    if kind in ("door_closed", "door_open"):
        d.rectangle([760, 250, 960, 620], fill=dark, outline=wood, width=14)
        w = 180 if kind == "door_closed" else max(30, 180 - int(t * 60))
        d.polygon([(770, 260), (770 + w, 260 + (180 - w) // 5), (770 + w, 610 - (180 - w) // 5), (770, 610)],
                  fill=(70, 44, 30), outline=wood)
        d.ellipse([750 + w, 430, 764 + w, 444], fill=(200, 170, 90))
    elif kind == "clock":
        d.ellipse([760, 120, 1020, 380], fill=(215, 205, 180), outline=wood, width=16)
        for k in range(12):
            a = k * math.pi / 6
            d.line([(890 + 95 * math.sin(a), 250 - 95 * math.cos(a)),
                    (890 + 112 * math.sin(a), 250 - 112 * math.cos(a))], fill=dark, width=5)
        d.line([(890, 250), (962, 250)], fill=dark, width=12)
        d.line([(890, 250), (890, 160)], fill=dark, width=7)
    elif kind == "lantern":
        glow(img, 860, 500, 200, (255, 160, 60), .55 + .15 * math.sin(t * 13))
        d = ImageDraw.Draw(img)
        d.rectangle([830, 455, 890, 545], fill=(255, 190, 80), outline=dark, width=8)
        d.arc([830, 420, 890, 480], 180, 360, fill=dark, width=7)
        d.line([(860, 545), (860, 610)], fill=dark, width=10)
    elif kind == "phone":
        j = math.sin(t * 50) * 4
        glow(img, 860, 350, 230, (80, 170, 255), .45)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([790 + j, 200, 930 + j, 500], 24, fill=(15, 15, 22), outline=(130, 130, 140), width=5)
        d.rectangle([805 + j, 235, 915 + j, 450], fill=(120, 180, 225))
        d.ellipse([840 + j, 300, 880 + j, 340], fill=(40, 60, 90))
        d.chord([825 + j, 340, 895 + j, 420], 180, 360, fill=(40, 60, 90))
    elif kind == "mirror":
        d.ellipse([750, 150, 990, 570], fill=(70, 95, 115), outline=(150, 115, 60), width=18)
        d.ellipse([835, 270, 905, 350], fill=dark)
        d.polygon([(820, 480), (870, 340), (920, 480)], fill=dark)
        for x in (855, 885):
            d.ellipse([x - 6, 300, x + 6, 312], fill=(255, 30, 20))
    elif kind == "doll":
        d.polygon([(860, 500), (815, 610), (905, 610)], fill=(150, 30, 40))
        d.ellipse([825, 440, 895, 510], fill=(220, 190, 160), outline=dark, width=3)
        d.line([(838, 465), (854, 481)], fill=dark, width=5)
        d.line([(854, 465), (838, 481)], fill=dark, width=5)
        d.ellipse([868, 465, 882, 479], fill=(255, 30, 20))
    elif kind == "footprints":
        for k in range(min(8, int(t * 3) + 1)):
            x, y = 1120 - k * 90, 610 + (k % 2) * 35
            d.ellipse([x - 22, y - 11, x + 16, y + 11], fill=(120, 15, 15))
            for q in range(3):
                d.ellipse([x - 36, y - 12 + q * 9, x - 28, y - 4 + q * 9], fill=(120, 15, 15))
    elif kind == "hand":
        x, skin = max(720, 1280 - t * 180), (170, 185, 180)
        d.line([(W, 470), (x + 90, 440)], fill=skin, width=44)
        d.ellipse([x + 55, 405, x + 125, 475], fill=skin)
        for k in range(4):
            d.line([(x + 80, 415 + k * 17), (x, 385 + k * 34 + math.sin(t * 6 + k) * 8)], fill=skin, width=12)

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
    shot = sc.get("shot")
    who = [w for w in (sc.get("who") or []) if w in WHO][:3]
    action = sc.get("action") if sc.get("action") in ACTIONS else "stand"
    thing = sc.get("prop") if sc.get("prop") in PROPS else "none"
    spook = sc.get("ghost") if sc.get("ghost") in GHOSTS else "none"
    step = SR // FPS
    env = np.array([np.sqrt(np.mean(audio[a:a + step] ** 2)) for a in range(0, len(audio), step)])
    env = np.clip(env / (np.percentile(env, 92) + 1e-6), 0, 1)
    speaker = sc.get("speaker")
    art = Image.open(sc["art"]).convert("RGB") if sc.get("art") else None
    for n in range(int(dur * FPS)):
        t = n / FPS
        img = (art or bg).copy()
        mouth = float(env[min(n, len(env) - 1)])
        if shot == "eyes":
            eyes(img, t)
        elif shot == "note":
            note(img, t)
        else:
            if spook == "window":
                d = ImageDraw.Draw(img)
                d.rectangle([950, 130, 1180, 390], fill=(30, 50, 75), outline=(95, 62, 40), width=14)
                d.ellipse([1010, 180, 1120, 320], fill=(3, 3, 6))
                for x in (1045, 1085):
                    d.ellipse([x - 9, 230, x + 9, 248], fill=(255, 30, 20))
            elif spook != "none":
                gx, gy, gs = {"far": (1130, 570, .65), "behind": (300, 600, 1.35), "close": (820, 800, 1.7)}[spook]
                ghost(img, gx, gy, gs, t)
            prop(img, thing, t)
            for k, kind in enumerate(who):
                x, act = 300 + k * 290, action if k == 0 else ("scared" if action in ("scared", "run") else "stand")
                if k == 0 and act in ("walk", "run"):
                    x = 130 + min(1.0, t / dur) * 480
                    if t > dur * .92:
                        act = "stand"
                if k == 0 and act == "knock":
                    x = 600
                person(img, x, 650, .9, t, kind, act, mouth if kind == speaker else 0)
            shift = int(t * 25) % W
            img.paste((120, 135, 155), (0, 0), fog.crop((shift, 0, shift + W, H)))
        close = shot == "close" and who and action not in ("walk", "run")
        z = (1.85 if close else 1) + .09 * (t / dur if i % 2 else 1 - t / dur) + .01
        sh = 9 if sc.get("sfx") in ("thunder", "knock") and t < .8 else 0
        cw, ch = W / z, H / z
        fx, fy = (300 - cw / 2, 310 - ch / 2) if close else ((W - cw) * (.3 if i % 2 else .7), (H - ch) * .65)
        x0 = min(max(fx + random.uniform(-sh, sh), 0), W - cw)
        y0 = min(max(fy + random.uniform(-sh, sh), 0), H - ch)
        img = img.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
        img.paste((0, 0, 0), (0, 0), vig.point(lambda v: v // 2) if art else vig)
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
    art = None
    if os.environ.get("CF_API_TOKEN"):
        art = cf_image(STYLE + "Extreme close up thumbnail: a terrified face on the right side, a ghostly woman "
                       "with glowing red eyes behind, dark empty left side. " + str(plan.get("characters", ""))[:600])
    if art:
        img = ImageEnhance.Color(art).enhance(1.35)
        shade = np.tile(np.clip(1 - np.arange(W) / (W * .65), 0, 1) * 220, (H, 1)).astype(np.uint8)
        img.paste((0, 0, 0), (0, 0), Image.fromarray(shade))
    else:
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
         "[1:a]volume=0.16[b];[0:a][b]amix=inputs=2:duration=first:dropout_transition=0,"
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
    make_images(plan, scenes)
    fog, vig = fog_layer(), vignette()
    files, chapters, total = [], [], 0.0
    voices = chapter_voices(scenes)
    for i, (sc, speech) in enumerate(zip(scenes, voices)):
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
