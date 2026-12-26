#!/usr/bin/env python3
"""Reviewers of the story routine, run as small headless sessions (cheaper than subagents). Owner rules are enforced here.
usage: python3 tools/review.py editor | round | save <genre> | ideas   (run from the repository root)"""
import concurrent.futures as cf, datetime, hashlib, os, re, shutil, subprocess, sys

MODEL = 'claude-sonnet-5'
WORK = '/tmp/story'
DRAFT = WORK + '/draft.txt'

PROMPTS = {
    'I': """Read only drafts/ideas.md in the current repository. Do not edit files. For each premise check that its ending is fully prepared by what comes before, that every main event has a stated reason, that it is plausible in everyday life, and that no two premises are alike. Answer in Japanese: for each title, OK or what to fix, briefly.""",
    'E': """You are a strict Japanese fiction editor. Read only /tmp/story/draft.txt. It will be read aloud by one synthetic voice. Do not edit files. Check unnatural or wrong Japanese, contradictions in time, place, who knows what and who is speaking, objects appearing from nowhere, points a listener cannot follow by ear, repetition, and scenes that drag. Answer in Japanese: does it hold together as a finished work (YES/NO), then at most 8 fixes, each with the exact quote and exact replacement text. Only punctuation 、 。 「」 and keep the length.""",
    'A': """You are a specific listener reviewing a short Japanese audio story, NOT an assistant helping someone write. Fully inhabit the persona and be blunt, honest and not kind.
PERSONA: A woman in her sixties. You listen to this podcast in bed just before sleep, through a phone speaker. You doze off when a story drags, has too much flat description, or gives no reason to keep listening. It is read aloud by one synthetic (AI) voice, so flat delivery and awkward rhythm bother you more than in print.
Read only this file (first line is the title, then one paragraph per scene): /tmp/story/draft.txt
Do not read any other file. Judge it purely as something heard read aloud.
ANSWER FORMAT: SCORE: <integer 1-10, how much you want to hear the next episode> then every complaint, each marked STOP (would make you stop or skip) or MINOR, quoting the place. Answer in Japanese, briefly (at most 6 complaints).""",
    'B': """You are a specific listener reviewing a short Japanese audio story, NOT an assistant helping someone write. Fully inhabit the persona and be blunt, honest and not kind.
PERSONA: A delivery driver in their fifties. You listen while driving between stops, through car speakers with road noise. You skip when the opening is slow to get going or when it is unclear who is speaking, since you cannot look at a page. It is read aloud by one synthetic (AI) voice.
Read only this file (first line is the title, then one paragraph per scene): /tmp/story/draft.txt
Do not read any other file. Judge it purely as something heard read aloud.
ANSWER FORMAT: SCORE: <integer 1-10, how much you want to hear the next episode> then every complaint, each marked STOP (would make you stop or skip) or MINOR, quoting the place. Answer in Japanese, briefly (at most 6 complaints).""",
    'C': """You are a specific listener reviewing a short Japanese audio story, NOT an assistant helping someone write. Fully inhabit the persona and be blunt, honest and not kind.
PERSONA: A reader of fiction in their thirties with high standards. You dislike synthetic (AI) voices and you hate over-explanation and moralizing. It is read aloud by one synthetic voice.
Read only this file (first line is the title, then one paragraph per scene): /tmp/story/draft.txt
Do not read any other file. Judge it purely as something heard read aloud.
ANSWER FORMAT: SCORE: <integer 1-10, how much you want to hear the next episode> then every complaint, each marked STOP (would make you stop or skip) or MINOR, quoting the place. Answer in Japanese, briefly (at most 6 complaints).""",
    'D': """You are an independent defect checker for a short Japanese audio story. You are not the writer and not a judge of taste. Read only /tmp/story/draft.txt. It will be heard once, read aloud by one synthetic voice. Do not edit files. Report only real defects: (1) contradictions in time, place, people, objects or who knows what; (2) a solution or key event that depends on something never set up, or that cannot physically happen as told; (3) a place where a listener cannot tell who is speaking or what happened; (4) wrong or broken Japanese that changes or hides the meaning. Do not report taste: pacing, interest, style, a weak or open ending, stock phrases. Before reporting a defect, reread the text and confirm it is really there. Answer in Japanese. The first line must be exactly `DEFECTS: NONE` or `DEFECTS: <number>`, then each defect with the exact quote and the reason, briefly.""",
    'F': """You are a logic auditor for a short Japanese audio story. Read only /tmp/story/draft.txt. Do not edit files. Do not judge taste. Go through the story in order and verify: (1) every fact used to explain or resolve the story, especially near the ending, was actually told or shown earlier: a fact that appears for the first time inside the explanation, or is attributed to a person who never said it, is a defect; (2) every time word (さっき, 昨日, その夜, 数日後 and the like) matches the order of the scenes; (3) every explanation is physically and humanly plausible in everyday life: a person would really do that, in that place; (4) who did each key action and why can be answered from the text; a supernatural element also needs who it is and what it wants, told or clearly shown; (5) cause and effect: take each main event (a death, a move, a loss, a haunting, a decision, the ending) and find the sentence that gives its reason. A reason the listener has to guess is a defect even if the guess seems obvious, for example whether someone died, or why someone moved. Sort every problem as MAJOR or MINOR. MAJOR: a main event with no told reason, a contradiction in time, place, people or objects, a solution that rests on something never told, or a supernatural element with no told identity or wish. MINOR: small matters of everyday plausibility that do not break the story. Before reporting a problem, reread the text and confirm it is really there. Answer in Japanese. The first line must be exactly `DEFECTS: NONE` or `DEFECTS: <number>`, counting MAJOR ones only. Then each MAJOR one with the exact quote, the reason and a suggested fix, then the MINOR ones, each starting with MINOR, briefly.""",
    'G': """You are a third-party reviewer of a short Japanese audio story, reading it fresh as an attentive listener who wants to catch anything that makes no sense. Read only /tmp/story/draft.txt. Do not edit files. Do not judge taste, style or interest. Go scene by scene and ask at each one whether this would really happen and whether it follows from what was said. Look especially for: a reason that does not hold up (a choice or a worry whose stakes make no sense), an action other people would obviously notice or prevent, someone being where they cannot be, time going backwards, a thing that was given away or left behind turning up elsewhere, a character treating as a mystery something they did themselves, someone finding or buying what the story also says cannot be had. Sort every problem as MAJOR (an attentive listener would stop and think this is strange) or MINOR. Before reporting a problem, reread the text and confirm it is really there. Answer in Japanese. The first line must be exactly `DEFECTS: NONE` or `DEFECTS: <number>`, counting MAJOR ones only. Then each MAJOR one with the exact quote, the reason and the smallest fix, then the MINOR ones, each starting with MINOR, briefly.""",
}


def ask(name):
    cmd = ['claude', '-p', '--model', MODEL, '--strict-mcp-config', '--tools', 'Read', '--allowedTools', 'Read',
           '--system-prompt', 'Follow the request exactly.']
    err = ''
    for _ in range(2):
        try:
            p = subprocess.run(cmd, input=PROMPTS[name], capture_output=True, encoding='utf-8', timeout=290, cwd=WORK)
        except subprocess.TimeoutExpired:
            sys.exit('TIMEOUT: %s took too long; run the same command once more' % name)
        except OSError as e:
            sys.exit('FAILED:no-listener-review %s %s' % (name, e))
        if p.returncode == 0 and p.stdout.strip():
            return p.stdout.strip()
        err = (p.stderr or p.stdout or 'empty')[:300]
    sys.exit('FAILED:no-listener-review %s %s' % (name, err))


def many(names):
    with cf.ThreadPoolExecutor(3) as ex:
        return dict(zip(names, ex.map(ask, names)))


def digest():
    text = open(DRAFT, encoding='utf-8').read()
    return hashlib.sha256(re.sub(r'\s', '', text).encode()).hexdigest()


def score(t):
    m = re.search(r'SCORE\W{0,6}(\d+)', t)
    if not m or not 1 <= int(m.group(1)) <= 10:
        sys.exit('FAILED:no-listener-review unreadable score: ' + t[:200])
    return int(m.group(1))


def clean(t):
    lines = [l.strip().strip('*#` ') for l in t.splitlines() if l.strip()]
    found = [l for l in lines if l.startswith('DEFECTS')]
    return bool(found) and all(re.match(r'DEFECTS\W*NONE\b', l) for l in found)


def round_():
    h = digest()
    judged = 'drafts/judged.log'
    os.makedirs('drafts', exist_ok=True)
    if os.path.exists(judged) and h in open(judged).read().split():
        sys.exit('REFUSED: this unchanged text was already judged (owner rule). Revise it first.')
    for f in ('approved.txt', 'review.md'):
        if os.path.exists(WORK + '/' + f):
            os.remove(WORK + '/' + f)
    got = many(['A', 'B', 'C'])
    total = sum(score(got[k]) for k in 'ABC')
    out = ''.join('## Listener %s\n%s\n\n' % (k, got[k]) for k in 'ABC')
    ok = False
    if total >= 15:
        chk = many(['D', 'F', 'G'])
        out += '## Defect check\n%s\n\n## Cause check\n%s\n\n## Listener check\n%s\n\n' % (chk['D'], chk['F'], chk['G'])
        ok = all(clean(chk[k]) for k in 'DFG')
    if digest() != h:
        sys.exit('REFUSED: the draft changed while it was judged')
    open(judged, 'a').write(h + '\n')
    open(WORK + '/review.md', 'w', encoding='utf-8').write(out)
    if ok:
        open(WORK + '/approved.txt', 'w').write('%s %d' % (h, total))
    print(out)
    print('VERDICT: %s total=%d' % ('APPROVED' if ok else 'NOT_APPROVED', total))


def only(names):
    got = many(list(names))
    print(''.join('## %s\n%s\n\n' % (k, got[k]) for k in names))
    if names == 'ABC':
        print('TOTAL %d' % sum(score(got[k]) for k in names))
    else:
        print('CLEAN %s' % all(clean(got[k]) for k in names))


def save(genre):
    p = WORK + '/approved.txt'
    if not os.path.exists(p) or open(p).read().split()[0] != digest():
        sys.exit('REFUSED: this exact draft has no approval')
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    base = now.strftime('%Y%m%d-%H%M%S')
    os.makedirs('stock/reviews', exist_ok=True)
    with open('stock/%s.txt' % base, 'w', encoding='utf-8') as f:
        f.write('genre: %s\n' % genre + open(DRAFT, encoding='utf-8').read())
    shutil.copy(WORK + '/review.md', 'stock/reviews/%s.md' % base)
    os.remove(p)
    print('SAVED stock/%s.txt' % base)


if __name__ == '__main__':
    os.makedirs(WORK, exist_ok=True)
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'editor':
        print(ask('E'))
    elif cmd == 'round':
        round_()
    elif cmd == 'listen':  # measurement only, approves nothing
        only('ABC')
    elif cmd == 'check':  # measurement only, approves nothing
        only('DFG')
    elif cmd == 'save' and len(sys.argv) > 2:
        save(sys.argv[2])
    elif cmd == 'ideas':
        os.makedirs(WORK + '/drafts', exist_ok=True)
        shutil.copy('drafts/ideas.md', WORK + '/drafts/ideas.md')
        print(ask('I'))
    else:
        sys.exit(__doc__)
