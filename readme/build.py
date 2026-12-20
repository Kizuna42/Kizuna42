#!/usr/bin/env python3
"""Build the profile README images (assets/*.svg) and both READMEs from readme/content.json.

  python3 readme/build.py                 fetch public GitHub data, then build
  python3 readme/build.py --save FILE     also write the fetched data to FILE
  python3 readme/build.py --data FILE     build from data saved with --save (no network)

Only the standard library. Text is drawn from glyph outlines in readme/glyphs.json
(IBM Plex Sans JP / IBM Plex Mono, SIL OFL 1.1), so the images look the same everywhere.
If content.json needs a character that glyphs.json lacks, run readme/fonts.py.

Every number comes from public data only: the public contribution calendar, public
repositories, and searches limited to public pull requests. A personal token never adds
private repositories, because each query filters them out.

Everything is written to a temporary folder first and swapped in only after every image
parses as XML. If anything fails, nothing changes.
"""
import argparse, base64, datetime as dt, html, json, os, re, shutil, subprocess, sys, tempfile, urllib.parse
import xml.etree.ElementTree as ET
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, 'readme')
ASSETS = os.path.join(ROOT, 'assets')
CONTENT = json.load(open(os.path.join(HERE, 'content.json'), encoding='utf-8'))
GLYPHS = json.load(open(os.path.join(HERE, 'glyphs.json'), encoding='utf-8'))
USER = CONTENT['user']
OSS_MIN_STARS = 100
W = 840          # full-width image. On a phone it shows at about 0.4x, so text stays at 20px or more.
HALF = 420       # one of two tiles side by side
GAP = 14         # gutter between tiles, split across the two halves
TOP = 10         # space above each tile, so rows and pairs share one rhythm
PAD = 48
R = 16
MAX_BYTES = 200_000

THEMES: dict[str, dict[str, Any]] = {
    'dark': dict(card='#11161d', card2='#171d25', line='#262e39', fg='#e9edf2', sub='#aab3bf', faint='#7d8796',
                 accent='#ff8c5a', on='#11161d',
                 heat=['#1b222c', '#4d2b1f', '#8c4123', '#d0612f', '#ff8c5a'],
                 langs=['#ff8c5a', '#e9edf2', '#aab3bf', '#76808e', '#4b5462', '#343c47']),
    'light': dict(card='#f7f8fa', card2='#eef1f4', line='#e1e5ea', fg='#16191d', sub='#4b5460', faint='#677180',
                  accent='#c8461a', on='#ffffff',
                  heat=['#eceef1', '#f9d3c0', '#f2a57e', '#de6c37', '#b33f0f'],
                  langs=['#c8461a', '#16191d', '#4b5460', '#8a93a0', '#b8bfc8', '#d6dbe1']),
}
SUBST = {'‘': "'", '’': "'", '“': '"', '”': '"', '–': '-', '—': '-', '…': '...', ' ': ' '}


class Stop(Exception):
    """Abort the build without touching any file."""


# ---------------------------------------------------------------- fetching
def get(url, body=None):
    """Fetch with curl (it uses the system certificate store). The token goes in through stdin, never argv."""
    cmd = ['curl', '-sSfL', '-m', '30', '--retry', '3', '--retry-delay', '3', '--retry-all-errors',
           '-H', 'User-Agent: profile-readme-build', '-K', '-']
    conf = ''
    if url.startswith('https://api.github.com/'):
        cmd += ['-H', 'Accept: application/vnd.github+json']
        if os.environ.get('GITHUB_TOKEN'):
            conf = f'header = "Authorization: Bearer {os.environ["GITHUB_TOKEN"]}"\n'
    if body is not None:
        cmd += ['-H', 'Content-Type: application/json', '--data-binary', json.dumps(body)]
    r = subprocess.run(cmd + [url], input=conf, capture_output=True, text=True)
    if r.returncode:
        raise Stop(f'could not fetch {url}: {r.stderr.strip()}')
    return r.stdout


def api(path):
    return json.loads(get('https://api.github.com/' + path))


def graphql(query, **variables):
    if os.environ.get('GITHUB_TOKEN'):
        res = json.loads(get('https://api.github.com/graphql', dict(query=query, variables=variables)))
    elif shutil.which('gh'):  # on a laptop: let the gh CLI authenticate, the token never leaves it
        args = ['gh', 'api', 'graphql', '-f', 'query=' + query] + [f'-F{k}={v}' for k, v in variables.items()]
        r = subprocess.run(args, capture_output=True, text=True)
        if r.returncode:
            raise Stop(f'gh api graphql failed: {r.stderr.strip()}')
        res = json.loads(r.stdout)
    else:
        raise Stop('the GraphQL query needs GITHUB_TOKEN or the gh CLI (or use --data)')
    if res.get('errors'):
        raise Stop(f'GraphQL error: {res["errors"]}')
    return res['data']


def search_count(q):
    return api('search/issues?per_page=1&q=' + urllib.parse.quote(q))['total_count']


def fetch():
    page = get(f'https://github.com/users/{USER}/contributions')
    days = [(d, int(l)) for d, l in re.findall(r'data-date="(\d{4}-\d\d-\d\d)"[^>]*?data-level="(\d)"', page)]
    total = re.search(r'([\d,]+)\s+contributions?\s+in\s+the\s+last\s+year', page)
    if len(days) < 300 or not total:
        raise Stop('the contribution calendar did not parse')

    repos = [r for r in api(f'users/{USER}/repos?type=owner&per_page=100') if not r['private']]
    own = [r for r in repos if not r['fork']]

    since = (dt.date.today() - dt.timedelta(days=365)).isoformat()
    prs = search_count(f'is:pr author:{USER} is:public created:>={since}')
    merged = search_count(f'is:pr author:{USER} is:public is:merged created:>={since}')

    q = '''query($login: String!) { user(login: $login) { contributionsCollection {
      commitContributionsByRepository(maxRepositories: 100) {
        repository { isPrivate isFork owner { login } primaryLanguage { name } }
        contributions { totalCount } } } } }'''
    langs = {}
    for item in graphql(q, login=USER)['user']['contributionsCollection']['commitContributionsByRepository']:
        repo = item['repository']
        if repo['isPrivate'] or repo['isFork'] or repo['owner']['login'] != USER or not repo['primaryLanguage']:
            continue
        name = repo['primaryLanguage']['name']
        langs[name] = langs.get(name, 0) + item['contributions']['totalCount']

    oss = []
    found = api('search/issues?per_page=50&sort=created&order=desc&q=' +
                urllib.parse.quote(f'is:pr author:{USER} is:public -user:{USER}'))['items']
    for pr in found:
        full = pr['repository_url'].split('/repos/', 1)[1]
        repo = api('repos/' + full)
        if repo['private'] or repo['owner']['login'] == USER or repo['stargazers_count'] < OSS_MIN_STARS:
            continue
        merged_at = (pr.get('pull_request') or {}).get('merged_at')
        if pr['state'] == 'closed' and not merged_at:
            continue  # closed without merging: leave it out
        oss.append(dict(repo=full, stars=repo['stargazers_count'], number=pr['number'], title=pr['title'],
                        url=pr['html_url'], state='Merged' if merged_at else 'Open',
                        date=(merged_at or pr['created_at'])[:10]))
    return dict(days=days, total=int(total.group(1).replace(',', '')), repos=len(own), prs=prs, merged=merged,
                langs=langs, oss=oss)


# ---------------------------------------------------------------- text
class Font:
    def __init__(self, key):
        g = GLYPHS[key]
        self.key, self.upm, self.glyphs, self.kern = key, g['upm'], g['glyphs'], g['kern']
        self.short = {'sans': 'a', 'sans-medium': 'b', 'sans-semibold': 'c', 'mono': 'm', 'mono-medium': 'n'}[key]

    def has(self, ch):
        return ch == ' ' or ch in self.glyphs

    def units(self, s, track=0.0):
        total, prev = 0.0, None
        for ch in s:
            if prev is not None:
                total += self.kern.get(prev + ch, 0) + track
            total += self.glyphs[ch][0]
            prev = ch
        return total

    def width(self, s, size, track=0.0):
        return self.units(s, track * self.upm / size) * size / self.upm


SANS, MEDIUM, SEMI, MONO, MONOM = (Font(k) for k in ('sans', 'sans-medium', 'sans-semibold', 'mono', 'mono-medium'))


def check(s, font, dynamic=False):
    """Static text must be covered; text from the API gets look-alikes or '?'."""
    out = []
    for ch in s:
        ch = SUBST.get(ch, ch)
        if not font.has(ch):
            if not dynamic:
                raise Stop(f'{font.key} has no glyph for {ch!r} in {s!r}: run readme/fonts.py')
            ch = '?'
        out.append(ch)
    return ''.join(out)


def wrap(s, font, size, width, max_lines=None):
    lines, cur = [], ''
    for word in s.split(' '):
        trial = (cur + ' ' + word) if cur else word
        if cur and font.width(trial, size) > width:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and font.width(lines[-1] + '...', size) > width:
            lines[-1] = lines[-1].rsplit(' ', 1)[0] if ' ' in lines[-1] else lines[-1][:-1]
        lines[-1] += '...'
    return lines


def esc(s):
    return html.escape(s, quote=True)


# ---------------------------------------------------------------- svg
class Svg:
    def __init__(self, w: float, h: float, theme: str, label: str):
        self.w, self.h, self.label = w, h, label
        self.t: dict[str, Any] = THEMES[theme]
        self.defs, self.glyph_ids, self.parts = [], set(), []

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, font, size, fill, anchor='start', track=0.0, dynamic=False, opacity=None):
        s = check(s, font, dynamic)
        w = font.width(s, size, track)
        if anchor == 'end':
            x -= w
        elif anchor == 'middle':
            x -= w / 2
        k = size / font.upm
        t_units = track / k
        uses, pen, prev = [], 0.0, None
        for ch in s:
            if prev is not None:
                pen += font.kern.get(prev + ch, 0) + t_units
            if ch != ' ':
                gid = f'{font.short}{ord(ch):x}'
                if gid not in self.glyph_ids:
                    self.glyph_ids.add(gid)
                    self.defs.append(f'<path id="{gid}" d="{font.glyphs[ch][1]}"/>')
                uses.append(f'<use href="#{gid}" x="{round(pen)}"/>')
            pen += font.glyphs[ch][0]
            prev = ch
        op = f' opacity="{opacity}"' if opacity is not None else ''
        self.add(f'<g transform="translate({x:.1f} {y:.1f}) scale({k:.5f} {-k:.5f})" fill="{fill}"{op}>{"".join(uses)}</g>')
        return w

    def rect(self, x, y, w, h, fill: Any = 'none', rx: float = 0, stroke=None, sw=1.5, extra=''):
        st = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ''
        self.add(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" rx="{rx}" fill="{fill}"{st}{extra}/>')

    def line(self, x1, y1, x2, y2, color, sw=1.5):
        self.add(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="{sw}"/>')

    def card(self, x, y, w, h):
        self.rect(x + 0.75, y + 0.75, w - 1.5, h - 1.5, self.t['card'], R, self.t['line'])

    def image(self, path, x, y, w, h, clip_id, clip_shape):
        data = base64.b64encode(open(os.path.join(HERE, path), 'rb').read()).decode()
        self.defs.append(f'<clipPath id="{clip_id}">{clip_shape}</clipPath>')
        self.add(f'<image href="data:image/jpeg;base64,{data}" x="{x}" y="{y}" width="{w}" height="{h}" '
                 f'preserveAspectRatio="xMidYMid slice" clip-path="url(#{clip_id})"/>')

    def render(self):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" '
                f'role="img" aria-label="{esc(self.label)}"><title>{esc(self.label)}</title>'
                f'<defs>{"".join(self.defs)}</defs>{"".join(self.parts)}</svg>\n')


def seal(s, x, y, size):
    """A vermilion seal with 絆 (bond), the second half of the name."""
    t = s.t
    s.rect(x, y, size, size, t['accent'], size * 0.16)
    inset = size * 0.085
    s.rect(x + inset, y + inset, size - 2 * inset, size - 2 * inset, 'none', size * 0.1, t['on'], max(1.5, size * 0.022))
    gsize = size * 0.62
    s.text(x + size / 2, y + size / 2 + gsize * 0.36, '絆', SEMI, gsize, t['on'], anchor='middle')


# ---------------------------------------------------------------- cards
def hero(theme):
    c = CONTENT['hero']
    s = Svg(W, 0, theme, f'{c["name"]} ({c["nameJa"]}). {c["eyebrow"]}. {c["tagline"]}')
    t = s.t
    y = 92
    s.add(f'<circle cx="{PAD + 6}" cy="{y - 8}" r="6" fill="{t["accent"]}"/>')
    s.text(PAD + 24, y, c['eyebrow'], SANS, 24, t['sub'])
    y += 106
    s.text(PAD - 3, y, c['name'], SEMI, 80, t['fg'], track=-1.2)
    y += 52
    s.text(PAD, y, c['nameJa'], SANS, 30, t['faint'], track=6)
    seal(s, W - PAD - 128, 52, 128)
    y += 70
    for line in wrap(c['tagline'], SANS, 32, W - 2 * PAD):
        s.text(PAD, y, line, SANS, 32, t['sub'])
        y += 46
    y += 10
    x = PAD
    for chip in c['chips']:
        w = MONO.width(chip, 21) + 32
        if x + w > W - PAD:
            x, y = PAD, y + 54
        s.rect(x, y - 2, w, 44, t['card2'], 22, t['line'])
        s.text(x + 16, y + 27, chip, MONO, 21, t['fg'])
        x += w + 10
    s.h = y + 42 + PAD
    s.parts.insert(0, '')
    s.card(0, 0, W, s.h)
    s.parts.insert(0, s.parts.pop())  # card first, under everything
    return s


def section(theme, title, note):
    s = Svg(W, 92, theme, f'{title}. {note}' if note else title)
    t = s.t
    s.text(4, 58, title, MEDIUM, 36, t['fg'], track=-0.3)
    if note:
        s.text(W - 4, 58, note, SANS, 23, t['faint'], anchor='end')
    s.line(4, 84, W - 4, 84, t['line'])
    return s


def github(theme, d):
    s = Svg(W, 0, theme, '')
    t = s.t
    s.text(PAD, 80, 'GitHub', MEDIUM, 34, t['fg'])
    s.text(W - PAD, 80, '@' + USER, SANS, 23, t['faint'], anchor='end')
    s.line(PAD, 108, W - PAD, 108, t['line'])

    y = 188
    total = f'{d["total"]:,}'
    w = s.text(PAD - 2, y, total, MONOM, 56, t['fg'])
    s.text(PAD + w + 16, y, 'contributions in the last year', SANS, 24, t['sub'])

    days = sorted((dt.date.fromisoformat(x), l) for x, l in d['days'])
    start = days[0][0] - dt.timedelta(days=(days[0][0].weekday() + 1) % 7)
    cols = (days[-1][0] - start).days // 7 + 1
    pitch = (W - 2 * PAD + 3) / cols
    cell = pitch - 3
    top = 222
    for day, level in days:
        col, row = (day - start).days // 7, (day.weekday() + 1) % 7
        s.rect(PAD + col * pitch, top + row * pitch, cell, cell, t['heat'][min(level, 4)], 2.5)
    y = top + 7 * pitch + 30
    seen = set()
    for day, _ in days:
        col = (day - start).days // 7
        if day.day <= 7 and day.weekday() == 6 and day.month not in seen and col < cols - 2:
            seen.add(day.month)
            s.text(PAD + col * pitch, y, day.strftime('%b'), SANS, 20, t['faint'])
    y += 30
    s.line(PAD, y, W - PAD, y, t['line'])

    stats = [(f'{d["repos"]}', 'Public repositories'), (f'{d["prs"]}', 'Pull requests, 1 year'),
             (f'{d["merged"]}', 'Merged, 1 year')]
    colw = (W - 2 * PAD) / len(stats)
    for i, (v, label) in enumerate(stats):
        x = PAD + i * colw
        s.text(x - 1, y + 70, v, MONOM, 44, t['fg'])
        s.text(x, y + 104, label, SANS, 21, t['faint'])
        if i:
            s.line(x - 20, y + 30, x - 20, y + 112, t['line'])
    y += 140
    s.line(PAD, y, W - PAD, y, t['line'])

    langs = sorted(d['langs'].items(), key=lambda kv: -kv[1])
    total_c = sum(v for _, v in langs) or 1
    top5 = langs[:5]
    rest = sum(v for _, v in langs[5:])
    if rest:
        top5.append(('Other', rest))
    y += 46
    s.text(PAD, y, 'Languages by public commits, last 12 months', SANS, 21, t['faint'])
    y += 24
    x, bw = PAD, W - 2 * PAD
    gap = 3
    usable = bw - gap * (len(top5) - 1)
    for i, (name, v) in enumerate(top5):
        w = max(4, usable * v / total_c)
        s.rect(x, y, w, 12, t['langs'][i], 3)
        x += w + gap
    y += 56
    colw = (W - 2 * PAD) / 3
    for i, (name, v) in enumerate(top5):
        cx, cy = PAD + (i % 3) * colw, y + (i // 3) * 42
        s.rect(cx, cy - 15, 14, 14, t['langs'][i], 3)
        s.text(cx + 24, cy, name, SANS, 23, t['fg'], dynamic=True)
        s.text(cx + colw - 28, cy, f'{100 * v / total_c:.1f}%', MONO, 21, t['faint'], anchor='end')
    y += 42 * ((len(top5) + 2) // 3) + 18
    s.h = y + 10
    s.parts.insert(0, '')
    s.card(0, 0, W, s.h)
    s.parts.insert(0, s.parts.pop())
    lang_alt = ', '.join(f'{n} {100 * v / total_c:.1f}%' for n, v in top5)
    s.label = (f'GitHub: {total} contributions in the last year. {d["repos"]} public repositories, '
               f'{d["prs"]} pull requests and {d["merged"]} merged in the last year. Languages by public commits: {lang_alt}')
    return s


def tile_text_height(item, w):
    desc = wrap(item['desc'], SANS, 23, w)
    return len(desc)


PROMPTS = ('minishell$ ', '$ ', '> ')


def tile(theme, item, side, height, key, code_size=20.0):
    """Half-width tile: picture or terminal on top, then category, name, description and stack."""
    s = Svg(HALF, height, theme, f'{item["name"]}: {item["category"]}. {item["desc"]} {item["stack"]}')
    t = s.t
    x0 = 0 if side == 'left' else GAP // 2
    cw = HALF - GAP // 2
    s.card(x0, TOP, cw, height - TOP)
    ih = round((cw - 1.5) * 9 / 16)
    shape = (f'<path d="M{x0 + 0.75} {TOP + ih} V{TOP + R} a{R - 0.75} {R - 0.75} 0 0 1 {R - 0.75} {-(R - 0.75)} '
             f'H{x0 + cw - R} a{R - 0.75} {R - 0.75} 0 0 1 {R - 0.75} {R - 0.75} V{TOP + ih} Z"/>')
    if item.get('image'):
        s.image(item['image'], x0 + 0.75, TOP + 0.75, cw - 1.5, ih, f'clip-{key}', shape)
    else:
        s.add(shape.replace('<path ', f'<path fill="{t["card2"]}" '))
        for i in range(3):
            s.add(f'<circle cx="{x0 + 30 + i * 18}" cy="{TOP + 28}" r="5" fill="{t["line"]}"/>')
        size, lh = code_size, code_size * 1.62
        y = TOP + 28 + (ih - 28 - (len(item['code']) - 1) * lh) / 2 + size * 0.36
        for line in item['code']:
            prompt = next((p for p in PROMPTS if line.startswith(p)), '')
            x = x0 + 28
            if prompt:
                x += s.text(x, y, prompt, MONO, size, t['accent'])
                line = line[len(prompt):]
            s.text(x, y, line, MONO, size, t['fg'] if prompt else t['sub'])
            y += lh
    s.line(x0 + 0.75, TOP + ih, x0 + cw - 0.75, TOP + ih, t['line'])
    if item.get('label'):
        lw = SANS.width(item['label'], 20) + 40
        s.rect(x0 + 18, TOP + 18, lw, 36, t['card'], 18, t['line'])
        s.add(f'<circle cx="{x0 + 36}" cy="{TOP + 36}" r="5" fill="{t["accent"]}"/>')
        s.text(x0 + 48, TOP + 43, item['label'], SANS, 20, t['fg'])
    tx = x0 + 28
    y = TOP + ih + 46
    s.text(tx, y, item['category'], SANS, 21, t['faint'])
    y += 44
    s.text(tx - 1, y, item['name'], SEMI, 34, t['fg'], track=-0.3)
    y += 42
    for line in wrap(item['desc'], SANS, 23, cw - 56):
        s.text(tx, y, line, SANS, 23, t['sub'])
        y += 33
    s.text(tx, height - 30, item['stack'], MONO, 19, t['faint'])
    return s


def wide(theme, item, key):
    """Full-width tile: text on top, then the top of a screenshot rising from the bottom edge."""
    desc = wrap(item['desc'], SANS, 25, W - 2 * PAD)
    iw, ih = W - 2 * PAD, 300
    iy = TOP + 160 + len(desc) * 37 + 18
    h = iy + ih
    s = Svg(W, h, theme, f'{item["name"]}: {item["category"]}. {item["desc"]} {item["stack"]}')
    t = s.t
    s.card(0, TOP, W, h - TOP)
    y = TOP + 66
    if item.get('label'):
        s.add(f'<circle cx="{PAD + 6}" cy="{y - 8}" r="6" fill="{t["accent"]}"/>')
        w = s.text(PAD + 22, y, item['label'], SANS, 22, t['accent'])
        s.text(PAD + 22 + w + 12, y, '·  ' + item['category'], SANS, 22, t['faint'])
    else:
        s.text(PAD, y, item['category'], SANS, 22, t['faint'])
    s.text(W - PAD, y, item['stack'], MONO, 20, t['faint'], anchor='end')
    y += 66
    s.text(PAD - 2, y, item['name'], SEMI, 52, t['fg'], track=-0.6)
    y += 50
    for line in desc:
        s.text(PAD, y, line, SANS, 25, t['sub'])
        y += 37
    rr = 12
    frame = (f'M{PAD} {h - 0.75} V{iy + rr} a{rr} {rr} 0 0 1 {rr} {-rr} H{PAD + iw - rr} '
             f'a{rr} {rr} 0 0 1 {rr} {rr} V{h - 0.75} Z')
    s.image(item['image'], PAD, iy, iw, ih, f'clip-{key}', f'<path d="{frame}"/>')
    s.add(f'<path d="{frame}" fill="none" stroke="{t["line"]}" stroke-width="1.5"/>')
    s.line(PAD - 8, h - 0.75, PAD + iw + 8, h - 0.75, t['line'])
    return s


def oss(theme, items):
    s = Svg(W, 0, theme, '')
    t = s.t
    s.text(PAD, 80, 'Open source', MEDIUM, 34, t['fg'])
    n = len(items)
    s.text(W - PAD, 80, f'{n} pull request{"s" if n != 1 else ""}', SANS, 23, t['faint'], anchor='end')
    y = 108
    s.line(PAD, y, W - PAD, y, t['line'])
    for it in items:
        y += 50
        s.text(PAD, y, it['repo'], MEDIUM, 25, t['fg'], dynamic=True)
        state = it['state']
        pw = SANS.width(state, 19) + 28
        filled = state == 'Merged'
        s.rect(W - PAD - pw, y - 26, pw, 34, t['accent'] if filled else 'none', 17, None if filled else t['accent'])
        s.text(W - PAD - pw / 2, y - 3, state, SANS, 19, t['on'] if filled else t['accent'], anchor='middle')
        for line in wrap(check(it['title'], SANS, True), SANS, 23, W - 2 * PAD, 2):
            y += 38
            s.text(PAD, y, line, SANS, 23, t['sub'], dynamic=True)
        y += 36
        stars = f'{it["stars"] / 1000:.1f}k' if it['stars'] >= 1000 else str(it['stars'])
        s.text(PAD, y, f'#{it["number"]}  ·  {stars} stars  ·  {it["date"]}', MONO, 19, t['faint'])
        y += 26
        if it is not items[-1]:
            s.line(PAD, y, W - PAD, y, t['line'])
    s.h = y + 22
    s.parts.insert(0, '')
    s.card(0, 0, W, s.h)
    s.parts.insert(0, s.parts.pop())
    s.label = 'Open source pull requests: ' + '; '.join(f'{i["repo"]} #{i["number"]} {i["title"]} ({i["state"]})' for i in items)
    return s


def stack(theme):
    s = Svg(W, 0, theme, 'Stack. ' + '. '.join(f'{k}: {", ".join(v)}' for k, v in CONTENT['stack']))
    t = s.t
    s.text(PAD, 80, 'Stack', MEDIUM, 34, t['fg'])
    y = 108
    s.line(PAD, y, W - PAD, y, t['line'])
    lx = PAD + 168
    rows = CONTENT['stack']
    for i, (label, items) in enumerate(rows):
        y += 22
        s.text(PAD, y + 28, label, SANS, 22, t['faint'])
        x, row = lx, y
        for it in items:
            w = MONO.width(it, 20) + 26
            if x + w > W - PAD:
                x, row = lx, row + 50
            s.rect(x, row, w, 40, t['card2'], 20, t['line'])
            s.text(x + 13, row + 27, it, MONO, 20, t['fg'])
            x += w + 8
        y = row + 40 + 22
        if i < len(rows) - 1:
            s.line(PAD, y, W - PAD, y, t['line'])
    s.h = y + 26
    s.parts.insert(0, '')
    s.card(0, 0, W, s.h)
    s.parts.insert(0, s.parts.pop())
    return s


def footer(theme):
    c = CONTENT['hero']
    s = Svg(W, 110, theme, f'{c["name"]} ({c["nameJa"]})')
    t = s.t
    seal(s, 4, 30, 52)
    s.text(76, 66, c['name'], MEDIUM, 24, t['fg'])
    s.text(76 + MEDIUM.width(c['name'], 24) + 14, 66, c['nameJa'], SANS, 22, t['faint'], track=3)
    s.text(W - 4, 66, f'github.com/{USER}', MONO, 20, t['faint'], anchor='end')
    return s


# ---------------------------------------------------------------- readme
def picture(name, alt, width='100%'):
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{name}-dark.svg">'
            f'<img src="assets/{name}-light.svg" width="{width}" alt="{esc(alt)}"></picture>')


def linked(url, name, alt, width='100%'):
    return f'<a href="{esc(url)}">{picture(name, alt, width)}</a>'


def project_count():
    """Count the projects in the public index, excluding profile links and unlisted repositories."""
    # Catch alternate Markdown list markers before checking the canonical row format.
    item = re.compile(r'^\s*(?:[-*+]|\d{1,9}[.)])(?:[ \t]|$)')
    link = re.compile(rf'^- \*\*\[[^\]]+\]\(https://github\.com/{re.escape(USER)}/([\w.-]+)\)\*\*')
    names = set()
    with open(os.path.join(ROOT, 'PROJECTS.md'), encoding='utf-8') as f:
        for number, line in enumerate(f, 1):
            if not item.match(line):
                continue
            match = link.match(line)
            if not match:
                raise Stop(f'PROJECTS.md:{number} expected - **[name](https://github.com/{USER}/repo)**')
            name = match[1].lower()
            if name in names:
                raise Stop(f'PROJECTS.md:{number} duplicate project')
            names.add(name)
    if not names:
        raise Stop('no projects in PROJECTS.md')
    return len(names)


def readme(lang, alts, has_oss):
    r = CONTENT['readme'][lang]
    out = ['<!-- Generated by readme/build.py from readme/content.json. Edit those files, not this one. -->', '']
    out.append(picture('hero', alts['hero']))
    out += ['', f'<p align="center">{r["links"]}</p>', '']
    out.append(picture('github', alts['github']))
    out.append('')

    for sec in ('work', 'school'):
        block = CONTENT[sec]
        rows = [picture(f'section-{sec}', alts[f'section-{sec}'])]
        items = block['items']
        pair = []
        for it in items:
            if it.get('wide'):
                rows.append(linked(it['url'], f'tile-{it["key"]}', alts['tile-' + it['key']]))
            else:
                pair.append(linked(it['url'], f'tile-{it["key"]}', alts['tile-' + it['key']], '50%'))
                if len(pair) == 2:
                    rows.append(''.join(pair))
                    pair = []
        if pair:
            rows.append(''.join(pair))
        out.append('\n'.join(rows))
        out.append('')
        out.append(r[sec + 'Intro'])
        out.append('')
        for it in items:
            proof = ' · '.join(f'[{label}]({url})' for label, url in it['proof'][lang])
            out.append(f'- **[{it["name"]}]({it["url"]})** — {it["about"][lang]} {proof}')
        if sec == 'school':
            out += ['', r['allProjects'].format(count=project_count())]
        out.append('')

    if has_oss:
        out.append(f'<a href="https://github.com/search?type=pullrequests&q=is%3Apr+is%3Apublic+author%3A{USER}+-user%3A{USER}">'
                   f'{picture("oss", alts["oss"])}</a>')
        out.append('')
    out.append(picture('stack', alts['stack']))
    out.append('')
    out.append(picture('footer', alts['footer']))
    out.append('')
    return '\n'.join(out)


# ---------------------------------------------------------------- main
def build(d, out_dir):
    alts, files = {}, {}

    def put(name, make):
        for theme in THEMES:
            svg = make(theme)
            body = svg.render()
            ET.fromstring(body)  # must parse
            if len(body.encode()) > MAX_BYTES:
                raise Stop(f'{name}-{theme}.svg is {len(body.encode())} bytes')
            files[f'{name}-{theme}.svg'] = body
            alts[name] = svg.label

    put('hero', hero)
    put('github', lambda th: github(th, d))
    for sec in ('work', 'school'):
        block = CONTENT[sec]
        put(f'section-{sec}', lambda th, b=block: section(th, b['title'], b['note']))
        halves = [it for it in block['items'] if not it.get('wide')]
        lines = max(len(wrap(it['desc'], SANS, 23, HALF - GAP // 2 - 56)) for it in halves)
        ih = round((HALF - GAP // 2 - 1.5) * 9 / 16)
        height = TOP + ih + 46 + 44 + 42 + lines * 33 + 44
        longest = max((MONO.width(l, 1) for it in halves for l in it.get('code', [])), default=1)
        code_size = min(20.0, (HALF - GAP // 2 - 56) / longest)
        side = 'left'
        for it in block['items']:
            if it.get('wide'):
                put(f'tile-{it["key"]}', lambda th, it=it: wide(th, it, it['key']))
                side = 'left'
            else:
                put(f'tile-{it["key"]}', lambda th, it=it, sd=side: tile(th, it, sd, height, it['key'], code_size))
                side = 'right' if side == 'left' else 'left'
    has_oss = bool(d['oss'])
    if has_oss:
        put('oss', lambda th: oss(th, d['oss'][:5]))
    put('stack', stack)
    put('footer', footer)

    for name, body in files.items():
        with open(os.path.join(out_dir, name), 'w', encoding='utf-8') as f:
            f.write(body)
    readmes = {'README.md': readme('en', alts, has_oss), 'README.ja.md': readme('ja', alts, has_oss)}
    return files, readmes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data')
    ap.add_argument('--save')
    a = ap.parse_args()
    try:
        d = json.load(open(a.data, encoding='utf-8')) if a.data else fetch()
        if a.save:
            with open(a.save, 'w', encoding='utf-8') as f:
                json.dump(d, f, ensure_ascii=False, indent=1)
        tmp = tempfile.mkdtemp()
        files, readmes = build(d, tmp)
    except Stop as e:
        print(f'stopped, nothing changed: {e}', file=sys.stderr)
        sys.exit(1)
    os.makedirs(ASSETS, exist_ok=True)
    for name in os.listdir(ASSETS):
        if name.endswith('.svg') and name not in files:
            os.remove(os.path.join(ASSETS, name))
    for name in files:
        shutil.move(os.path.join(tmp, name), os.path.join(ASSETS, name))
    shutil.rmtree(tmp, ignore_errors=True)
    for name, body in readmes.items():
        with open(os.path.join(ROOT, name), 'w', encoding='utf-8') as f:
            f.write(body)
    sizes = sorted((os.path.getsize(os.path.join(ASSETS, n)), n) for n in files)
    print(f'built {len(files)} images ({sum(s for s, _ in sizes) // 1024} KiB, largest {sizes[-1][1]} {sizes[-1][0] // 1024} KiB)')


if __name__ == '__main__':
    main()
