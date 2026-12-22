import json, re, sys, difflib, urllib.request, urllib.parse

H = 'http://127.0.0.1:50021'
items = json.load(open(sys.argv[1], encoding='utf-8'))
V = {}
for v, cs in zip('aiueo', ['アァカガサザタダナハバパマヤャラワヮ', 'イィキギシジチヂニヒビピミリ', 'ウゥクグスズツヅッヌフブプムユュルヴ',
                           'エェケゲセゼテデネヘベペメレ', 'オォコゴソゾトドノホボポモヨョロヲ']):
    for c in cs:
        V[c] = v


def norm(s):
    out, prev = [], ''
    for c in re.sub('[^ァ-ヴー]', '', s):
        c = {'ヲ': 'オ', 'ヅ': 'ズ', 'ヂ': 'ジ'}.get(c, c)
        if c == 'ー':
            c = {'a': 'ア', 'i': 'イ', 'u': 'ウ', 'e': 'エ', 'o': 'オ'}.get(prev, '')
        if c == 'ウ' and prev == 'o':
            c = 'オ'
        if c == 'イ' and prev == 'e':
            c = 'エ'
        if c:
            out.append(c)
            prev = V.get(c, prev)
    return ''.join(out)


def speak(t):
    """The string actually spoken: quote brackets removed, because the engine pauses at every bracket."""
    s = re.sub(r'」\s*「', '、', t)
    return re.sub(r'、{2,}', '、', re.sub(r'[「」]', '', s)).strip().lstrip('、')


ng, lines = 0, []
for n, it in enumerate(items):
    url = H + '/audio_query?' + urllib.parse.urlencode({'text': speak(it['tts']), 'speaker': 14})
    q = json.loads(urllib.request.urlopen(urllib.request.Request(url, method='POST'), timeout=600).read())
    engine = ''.join(m['text'] for p in q['accent_phrases'] for m in p['moras'])
    lines.append('#%d\n本文: %s\n入力: %s\n音声の読み: %s\n' % (n, it['text'], it['tts'], engine))
    a, b = norm(it['yomi']), norm(engine)
    if a != b or (not a and re.sub(r'[「」、。？！?!\s]', '', it['text'])):
        ng += 1
        d = ['期待[%s] 音声[%s] 前後:%s' % (a[i1:i2], b[j1:j2], b[max(0, j1 - 4):j2 + 4])
             for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != 'equal']
        print('NG #%d %s\n  %s' % (n, it['text'], '\n  '.join(d)))
open(sys.argv[2], 'w', encoding='utf-8').write('\n'.join(lines))
print('READING_CHECK', 'PASS' if ng == 0 else 'FAIL', 'sentences=%d mismatch=%d' % (len(items), ng))
sys.exit(1 if ng else 0)
