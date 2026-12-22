import json, io, os, re, sys, wave, array, hashlib, urllib.request, urllib.parse

H = 'http://127.0.0.1:50021'
SR = 24000
COMMA = 0.65  # sounds like about 0.7s including the edges of the neighbouring sounds
items = json.load(open(sys.argv[1], encoding='utf-8'))
blocks = {int(k): v for k, v in json.load(open(sys.argv[2], encoding='utf-8')).items()}  # block number -> pause_after_ms


def post(path, params, data=None):
    req = urllib.request.Request(H + path + '?' + urllib.parse.urlencode(params), data=data, method='POST',
                                 headers={'Content-Type': 'application/json'})
    return urllib.request.urlopen(req, timeout=600).read()


def speak(t):
    """The string actually spoken: quote brackets removed, because the engine pauses at every bracket."""
    s = re.sub(r'」\s*「', '、', t)
    return re.sub(r'、{2,}', '、', re.sub(r'[「」]', '', s)).strip().lstrip('、')


def quiet_runs(pcm, seconds):
    n = SR // 100
    loud = [sum(x * x for x in pcm[i:i + n]) / n > 327 ** 2 for i in range(0, len(pcm) - n + 1, n)]
    if True not in loud:
        return 0
    first, last = loud.index(True), len(loud) - 1 - loud[::-1].index(True)
    runs, k = 0, 0
    for v in loud[first:last + 1]:
        k = 0 if v else k + 1
        runs += k == int(seconds * 100)
    return runs


CACHE = sys.argv[3] + '.cache'
os.makedirs(CACHE, exist_ok=True)
out, ng, total = array.array('h'), 0, 0
for i, it in enumerate(items):
    q = json.loads(post('/audio_query', {'text': speak(it['tts']), 'speaker': 14}))
    q['pauseLengthScale'] = 1.0
    phrases, commas = q['accent_phrases'], 0
    for j, p in enumerate(phrases):
        if p.get('pause_mora'):
            if j == len(phrases) - 1:
                p['pause_mora']['vowel_length'] = 0.03
            else:
                p['pause_mora']['vowel_length'] = COMMA
                commas += 1
    body = json.dumps(q).encode()
    f = os.path.join(CACHE, hashlib.sha1(body).hexdigest() + '.wav')
    if not os.path.exists(f):
        data = post('/synthesis', {'speaker': 14}, body)
        with open(f + '.part', 'wb') as h:
            h.write(data)
        os.replace(f + '.part', f)
        print('synth %d/%d' % (i + 1, len(items)), flush=True)
    w = wave.open(f)
    pcm = array.array('h', w.readframes(w.getnframes()))
    heard = quiet_runs(pcm, 0.55)
    inner = re.sub(r'\s', '', speak(it['tts'])).rstrip('、。？！?!')
    written = len(re.findall(r'[、。？！?!]+', inner))
    total += commas
    if heard != commas or commas < written:
        ng += 1
        print('NG #%d %s written=%d set=%d heard=%d' % (i, it['text'], written, commas, heard))
    out.extend(pcm)
    if i + 1 < len(items):
        b = it['block']
        if b == 0 or items[i + 1]['block'] == b:
            sec = 0.9
        else:
            # ordinary paragraphs 0.9s; longer designed pauses (scene changes) are stretched so they are audible
            sec = 0.9 + max(0, blocks[b] - 400) / 1000 * 1.5
        out.extend(array.array('h', [0]) * int(sec * SR))
with wave.open(sys.argv[3], 'wb') as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(out.tobytes())
print('PAUSE_CHECK', 'PASS' if ng == 0 else 'FAIL', 'sentences=%d commas=%d bad=%d' % (len(items), total, ng))
sys.exit(1 if ng else 0)
