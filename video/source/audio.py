# ECONARCHIVE EA001 - synthesized score + sound design, mixed with the voiceover
import numpy as np, soundfile as sf, os, json
B = os.path.dirname(os.path.abspath(__file__))
SR = 48000
DUR = 48.0
N = int(DUR * SR)
t = np.arange(N) / SR
rng = np.random.default_rng(1)


def lp(x, fc):  # one-pole low-pass
    a = np.exp(-2 * np.pi * fc / SR)
    y = np.empty_like(x); acc = 0.0
    # vectorised via lfilter-like recursion in chunks
    from scipy.signal import lfilter
    return lfilter([1 - a], [1, -a], x)


def hp(x, fc):
    return x - lp(x, fc)


def env_ad(n, a, d):
    e = np.ones(n)
    na = max(1, int(a * SR))
    e[:na] = np.linspace(0, 1, na)
    e[na:] = np.exp(-np.arange(n - na) / (d * SR))
    return e


def add(buf, sig, at, gain=1.0):
    s = int(at * SR)
    e = min(N, s + len(sig))
    if s < N:
        buf[s:e] += sig[:e - s] * gain


def seg(a, b):
    m = np.zeros(N)
    m[int(a * SR):int(b * SR)] = 1
    return m


def smooth(m, sec):
    k = int(sec * SR)
    return np.convolve(m, np.ones(k) / k, mode='same')


def note(freq, dur, decay, harm=(1, .5, .25, .12)):
    n = int(dur * SR); tt = np.arange(n) / SR
    s = sum(h * np.sin(2 * np.pi * freq * (i + 1) * tt) * np.exp(-tt * (i + 1) * 0.6 / decay) for i, h in enumerate(harm))
    return s * env_ad(n, 0.004, decay)


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


music = np.zeros(N)
# cello drone (D2 / A2) with slow vibrato & swell
vib = 1.0  # steady tone: no vibrato (it read as wobbling)
cello = (np.sin(2 * np.pi * hz(38) * vib * t) + 0.5 * np.sin(2 * np.pi * 2 * hz(38) * vib * t) + 0.3 * np.sin(2 * np.pi * 3 * hz(38) * t)
         + 0.35 * np.sin(2 * np.pi * hz(45) * vib * t))
cello = lp(cello, 900)
cello_env = smooth(seg(1.0, 29.8) * 0.8 + seg(31.6, 41.6) * 0.9, 1.5)
music += cello * cello_env * 0.22
# piano motif (D minor), sparse
motif = [(0.0, 62), (2.8, 65), (5.6, 69), (8.4, 67), (12.0, 65), (14.4, 69), (16.8, 72), (19.6, 62),
         (24.5, 60), (33.0, 62), (35.8, 65), (38.6, 57)]
for (at, m) in motif:
    add(music, note(hz(m), 3.5, 1.4), at, 0.16)
    add(music, note(hz(m - 12), 3.5, 1.8), at, 0.08)
# warm strings in the memory section
pad = sum(np.sin(2 * np.pi * hz(m) * t) for m in [50, 53, 57, 62])
music += lp(pad, 1500) * smooth(seg(11.2, 19.0), 1.2) * 0.06

sfx = np.zeros(N)
amb = np.zeros(N)
# supermarket ambience: room tone + fluorescent hum, muffled during memory
room = lp(rng.standard_normal(N), 400) * 0.6
hum = 0.4 * np.sin(2 * np.pi * 120 * t) + 0.15 * np.sin(2 * np.pi * 240 * t)
inside = smooth(seg(6.0, 32.0), 0.4)
memory = smooth(seg(11.2, 19.0), 0.25)
ambs = room + hum * 0.05
amb += (ambs * (1 - memory) + lp(ambs, 300) * memory * 1.6) * inside * 0.05
# distant checkout beeps & carts in the present
for at in (8.2, 21.5, 25.4):
    n = note(1800, 0.16, 0.05, harm=(1,)); add(amb, n, at, 0.012)
for at in (7.0, 23.0):
    add(amb, lp(rng.standard_normal(int(1.5 * SR)), 900) * env_ad(int(1.5 * SR), 0.5, 0.4), at, 0.02)
# exterior: traffic rumble + wind
ext = smooth(seg(39.0, 42.0), 0.3)
amb += (lp(rng.standard_normal(N), 180) * 0.9 + hp(lp(rng.standard_normal(N), 2500), 600) * 0.25) * ext * 0.07



# ---- v2: motivated rain bed (outside full, inside muffled through glass) ----
def rain_noise(n, seed):
    g = np.random.default_rng(seed)
    x = hp(lp(g.standard_normal(n), 5000), 350)
    imp = (g.random(n) < 0.003) * g.standard_normal(n)
    return x + hp(lp(imp, 7000), 1800) * 4
rain_full = rain_noise(N, 11)
rain_muff = lp(rain_noise(N, 12), 700) * 2.2
out_env = smooth(seg(0.0, 6.3), 0.3) * 0.8 + smooth(seg(39.0, 42.3), 0.25) * 1.5
in_env = np.zeros(N)  # rain is heard only outside
amb += rain_full * out_env * 0.05 + rain_muff * in_env * 0.05
# drips off the awning in scene 1
for at in (0.9, 1.7, 2.45, 3.6, 4.4, 5.3):
    add(amb, note(1150 + 300 * rng.random(), 0.25, 0.05, harm=(1, .3)), at, 0.03)
# door opening lets the storm in for a moment
add(amb, rain_full[:int(1.3 * SR)] * np.sin(np.linspace(0, np.pi, int(1.3 * SR))), 6.0, 0.06)
# heavy rain splashes under footsteps in scene 7
# faint rain on glass behind the end card


# ---- classic shop door bell when he enters ----
def shop_bell():
    n = int(1.8 * SR); tt = np.arange(n) / SR
    sig = np.zeros(n)
    for strike, amp in ((0.0, 1.0), (0.12, 0.65), (0.27, 0.4), (0.45, 0.22)):
        k = int(strike * SR); t2 = tt[:n - k]
        b = sum(a_ * np.sin(2 * np.pi * f * t2 + ph) * np.exp(-t2 * dk)
                for f, a_, dk, ph in ((2093, 1.0, 3.0, 0), (2093 * 2.76, 0.45, 6, 1), (2093 * 5.40, 0.2, 11, 2)))
        sig[k:] += b * amp * env_ad(n - k, 0.0008, 0.9)
    return sig / np.abs(sig).max()
bell_track = np.zeros(N)
add(bell_track, shop_bell(), 6.0, 0.11)

def rustle(d=0.45):
    n = int(d * SR)
    x = hp(lp(rng.standard_normal(n), 6000), 1500)
    am = np.abs(lp(rng.standard_normal(n), 30)); am /= am.max()
    return x * am * env_ad(n, 0.05, d / 2)


def thump(f=70, d=0.25):
    n = int(d * SR); tt = np.arange(n) / SR
    return np.sin(2 * np.pi * f * tt * (1 - 0.3 * tt / d)) * env_ad(n, 0.003, d / 4)


def step():
    n = int(0.12 * SR)
    return lp(rng.standard_normal(n), 1200) * env_ad(n, 0.002, 0.025) * 0.8 + thump(90, 0.12) * 0.6


def step_indoor(k):
    """Leather sole on vinyl tiles: heel strike, then a softer toe roll, with a short room reflection."""
    g = np.random.default_rng(100 + k)
    n = int(0.35 * SR); out = np.zeros(n)
    heel = hp(lp(g.standard_normal(int(0.03 * SR)), 3500 + 400 * g.random()), 700) * env_ad(int(0.03 * SR), 0.0005, 0.006)
    body = lp(g.standard_normal(int(0.06 * SR)), 260) * env_ad(int(0.06 * SR), 0.001, 0.014) * 1.6
    toe = hp(lp(g.standard_normal(int(0.05 * SR)), 2500), 500) * env_ad(int(0.05 * SR), 0.003, 0.012) * 0.45
    out[:len(heel)] += heel; out[:len(body)] += body
    o = int((0.065 + 0.01 * g.random()) * SR); out[o:o + len(toe)] += toe
    refl = np.zeros(n); d = int(0.018 * SR); refl[d:] = out[:-d] * 0.25
    return (out + lp(refl, 2000)) / 2.0


def step_wet(k):
    """Shoe hitting a shallow puddle: low contact, then a short splash spray."""
    g = np.random.default_rng(200 + k)
    n = int(0.4 * SR); out = np.zeros(n)
    body = lp(g.standard_normal(int(0.07 * SR)), 220) * env_ad(int(0.07 * SR), 0.001, 0.016) * 1.4
    spl_n = int(0.25 * SR)
    spray = hp(lp(g.standard_normal(spl_n), 6000), 1200) * env_ad(spl_n, 0.006, 0.05)
    spray *= 1 + 0.6 * (g.random(spl_n) < 0.004) * 6  # a few droplet ticks
    out[:len(body)] += body; o = int(0.008 * SR); out[o:o + spl_n] += spray * 0.7
    return out / 2.0


def sub(d=2.2, f=42):
    n = int(d * SR); tt = np.arange(n) / SR
    return np.sin(2 * np.pi * f * tt * (1 - 0.15 * tt / d)) * env_ad(n, 0.01, d / 3.5) + lp(rng.standard_normal(n), 120) * env_ad(n, 0.005, 0.08) * 0.6


# scene 1: paper rustle
add(sfx, rustle(0.6), 0.3, 0.10); add(sfx, rustle(0.4), 2.6, 0.07)
add(sfx, sub(3.0, 36), 0.0, 0.25)
# scene 2: automatic doors + footsteps
n = int(1.2 * SR)
add(sfx, hp(lp(rng.standard_normal(n), 3000), 300) * np.sin(np.linspace(0, np.pi, n)) ** 2, 6.0, 0.07)
# footsteps synced to the picture: a foot plants every 0.55 s, first at 6.275 s
for k in range(9):
    st = step_indoor(k); add(bell_track, st / np.abs(st).max(), 6.275 + k * 0.55, 0.075 * (1.0 - 0.04 * k))
add(sfx, rustle(0.25), 7.6, 0.05)
# scene 3: slow-motion items landing (muffled)
for i in range(9):
    at = 11 + 0.4 + i * 0.68 + 0.9
    add(sfx, lp(thump(60 + 8 * (i % 3), 0.5), 400), at, 0.22)
# scene 4: coffee crinkle and sub impact as it goes back
add(sfx, rustle(0.6), 23.6, 0.12)
add(sfx, rustle(0.4), 25.6, 0.09)
add(sfx, thump(110, 0.12), 26.2, 0.18)
add(sfx, sub(2.4, 40), 26.25, 0.35)
# scene 5: belt motor, scanner beep, bill tap, coins
add(sfx, lp(rng.standard_normal(int(2.6 * SR)), 220) * 0.6 + 0.3 * np.sin(2 * np.pi * 95 * np.arange(int(2.6 * SR)) / SR), 27.0, 0.05)
add(sfx, note(1900, 0.18, 0.06, harm=(1,)), 28.3, 0.05)
add(sfx, rustle(0.3), 29.9, 0.12); add(sfx, thump(150, 0.06), 30.45, 0.1)
for j, at in enumerate((31.3, 31.45, 31.6)):
    n = int(0.6 * SR); tt = np.arange(n) / SR
    c = sum(np.sin(2 * np.pi * f * tt) * np.exp(-tt * 9) for f in (3150 + j * 210, 4870, 6230 - j * 150))
    add(sfx, c * env_ad(n, 0.001, 0.12), at, 0.035)
# scene 6: impact on "inflation"
vo_meta = json.load(open(os.path.join(B, 'vo.json')))
infl = vo_meta[9]['end'] - 0.55
add(sfx, sub(3.0, 38), infl, 0.45)
# scene 7: wet footsteps
for k in range(6):
    st = step_wet(k); add(bell_track, st / np.abs(st).max(), 39.275 + k * 0.55, 0.09 * (1.0 - 0.1 * k))
# scene 8: end card impacts + paper rustle on the logo
add(sfx, sub(2.0, 40), 42.45, 0.5)
add(sfx, sub(2.0, 46), 44.4, 0.38)
add(sfx, rustle(0.7), 46.3, 0.09)

vo, _ = sf.read(os.path.join(B, 'vo.wav'))
vo = vo[:N] if len(vo) >= N else np.pad(vo, (0, N - len(vo)))
speech_mask = np.zeros(N)
for m_ in vo_meta:
    speech_mask[int(m_['start'] * SR):int(m_['end'] * SR)] = 1
vo_env = np.clip(smooth(smooth(speech_mask, 0.5), 0.5), 0, 1)  # slow, glide-in/glide-out envelope per spoken line
duck = 1 - 0.35 * vo_env
music_mix = music * duck
# silence beat after "Fewer groceries."
quiet = 1 - 0.92 * smooth(seg(30.1, 31.7), 0.3)
music_mix *= quiet
# music fades at end card except the last resolving note
music_mix *= 1 - smooth(seg(42.0, 48.0), 0.8) * 0.85
speech = speech_mask > 0.5
music_mix *= 0.35; sfx *= 0.4; amb *= 0.45
duck2 = 1 - 0.3 * vo_env  # effects & ambience step back gently while a line is spoken
sfx *= duck2; amb *= duck2
bed = music_mix + sfx + amb
rms = lambda x: np.sqrt(np.mean(x ** 2) + 1e-12)
ratio = 20 * np.log10(rms(vo[speech]) / rms(bed[speech]))
if ratio < 18:
    k = 10 ** ((ratio - 18) / 20); music_mix *= k; sfx *= k; amb *= k
    bed = music_mix + sfx + amb
print('voice-to-bed during speech: %.1f dB' % (20 * np.log10(rms(vo[speech]) / rms(bed[speech]))))
print('bed peak outside speech: %.2f, voice peak: %.2f' % (np.abs(bed[~speech]).max(), np.abs(vo).max()))
mix = vo * 1.0 + bed + bell_track
fade = np.ones(N); fade[-int(0.6 * SR):] = np.linspace(1, 0, int(0.6 * SR))
mix *= fade
mix = np.tanh(mix * 0.9) / 0.9
stereo = np.stack([mix, mix], axis=1)
# subtle stereo width on music/ambience
side = lp(music_mix + amb, 4000)
stereo[:, 0] += side * 0.08; stereo[:, 1] -= side * 0.08
sf.write(os.path.join(B, 'mix.wav'), stereo / max(1.0, np.abs(stereo).max() * 1.05), SR)
print('ok')
