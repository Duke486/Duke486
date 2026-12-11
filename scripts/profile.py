"""Static profile assets. Standard-library-only; publish only validated modules."""
from __future__ import annotations
import argparse, base64, datetime as dt, hashlib, html, json, os, pathlib, re
import sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / 'profile.json').read_text(encoding='utf-8'))
ASSETS = ROOT / 'assets'
NS = '{http://www.w3.org/2000/svg}'


class SourceError(Exception):
    pass


def today():
    return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d')


def request(url, payload=None):
    """Bounded retry; errors never contain URLs or credentials."""
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, data=json.dumps(payload).encode() if payload else None,
                headers={'User-Agent': 'Duke486-profile/1.0 (https://github.com/Duke486/Duke486)',
                         'Content-Type': 'application/json'} if payload else
                        {'User-Agent': 'Duke486-profile/1.0 (https://github.com/Duke486/Duke486)'})
            with urllib.request.urlopen(req, timeout=25) as response:
                data = response.read(5_000_001)
                if len(data) > 5_000_000:
                    raise SourceError('Response exceeds size limit')
                return data, response.headers.get_content_type()
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise SourceError(f'HTTP {error.code}') from None
            retry = error.headers.get('Retry-After', '3')
            time.sleep(min(15, int(retry) if retry.isdigit() else 3))
        except (urllib.error.URLError, TimeoutError, OSError):
            if attempt == 2:
                raise SourceError('Network unavailable or timed out') from None
            time.sleep(2 * (attempt + 1))
    raise SourceError('Request failed')


def json_request(url, payload=None):
    raw, _ = request(url, payload)
    try:
        return json.loads(raw)
    except (ValueError, UnicodeError):
        raise SourceError('Invalid JSON response') from None


def image_uri(url):
    if not url or not url.startswith('https://'):
        raise SourceError('Missing HTTPS image')
    cache = ROOT / '.cache' / 'images'
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / (hashlib.sha256(url.encode()).hexdigest() + '.json')
    if path.exists():
        data = json.loads(path.read_text())
    else:
        raw, mime = request(url)
        if mime not in ('image/png', 'image/jpeg', 'image/webp', 'image/gif') or len(raw) < 100:
            raise SourceError('Invalid cover image')
        data = {'mime': mime, 'base64': base64.b64encode(raw).decode()}
        path.write_text(json.dumps(data))
    return f'data:{data["mime"]};base64,{data["base64"]}'


def esc(value):
    return html.escape(str(value), quote=True)


def text(x, y, value, size=18, fill='ink', weight=400, theme='light', anchor='start'):
    color = '#' + CONFIG['themes'][theme].get(fill, fill)
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{anchor}">{esc(value)}</text>'


def wrap(value, max_units, lines=2):
    """CJK-aware wrapping avoiding orphan punctuation, split brackets or broken tokens."""
    s = str(value).strip()
    def units_of(text):
        return sum(2 if unicodedata.east_asian_width(c) in ('W', 'F') else 1 for c in text)

    if units_of(s) <= max_units or lines <= 1:
        return [s]

    no_start = set('！!？?。、．，）)」』】〜～…：:；;')
    open_brackets = set('（(「『【')

    # Prefer natural break points (spaces or before opening brackets) that balance two lines cleanly.
    if lines == 2:
        candidates = []
        for idx, ch in enumerate(s):
            if ch == ' ' and idx > 0:
                left, right = s[:idx].strip(), s[idx+1:].strip()
                if left and right and units_of(left) <= max_units:
                    candidates.append((left, right))
            elif ch in open_brackets and idx > 0:
                left, right = s[:idx].strip(), s[idx:].strip()
                if left and right and units_of(left) <= max_units:
                    candidates.append((left, right))
        valid = [(l, r) for l, r in candidates if units_of(r) <= max_units]
        if valid:
            best = min(valid, key=lambda pair: abs(units_of(pair[0]) - units_of(pair[1])))
            return [best[0], best[1]]
        if candidates:
            # Pick the longest valid first line and truncate second line cleanly.
            left, right = max(candidates, key=lambda pair: units_of(pair[0]))
            out, acc = '', 0
            for ch in right:
                u = 2 if unicodedata.east_asian_width(ch) in ('W', 'F') else 1
                if acc + u > max_units - 2:
                    break
                out += ch; acc += u
            return [left, out.rstrip() + '…']

    # Fallback character wrap with kinsoku protection (no orphan punctuation or lone ASCII digit/letter).
    result, current, count = [], '', 0
    for ch in s:
        u = 2 if unicodedata.east_asian_width(ch) in ('W', 'F') else 1
        if count + u > max_units and current:
            if ch in no_start and count + u <= max_units + 2:
                current += ch; count += u
                continue
            result.append(current)
            current, count = '', 0
        current += ch
        count += u
    if current:
        result.append(current)
    if len(result) > lines:
        result = result[:lines]
        result[-1] = result[-1][:-1] + '…'
    return result


def card(width, height, title, body, theme='light'):
    t = CONFIG['themes'][theme]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">
<title>{esc(title)}</title><defs><linearGradient id="wash" x2="1" y2="1"><stop stop-color="#{t['background']}"/><stop offset="1" stop-color="#{t['end']}"/></linearGradient></defs>
<style>text{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','Microsoft YaHei','Noto Sans CJK JP',sans-serif}}</style>
<rect x=".5" y=".5" width="{width-1}" height="{height-1}" rx="6" fill="#{t['background']}" stroke="#{t['line']}"/>
{body}</svg>'''


def picture(uri, x, y, width, height, ident='cover', radius=12):
    return f'<defs><clipPath id="{ident}"><rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{radius}"/></clipPath></defs><image href="{uri}" x="{x}" y="{y}" width="{width}" height="{height}" preserveAspectRatio="xMidYMid slice" clip-path="url(#{ident})"/>'


# (light_top, light_bottom, strong_accent, icon_stroke, dark_top, dark_bottom)
PALETTES = [
    ('E3FAF5', 'D1F3EC', '9EE4DA', '087F8C', '1E3C40', '162E34'),
    ('FFF4DE', 'FFE8C2', 'FFD07A', 'A95D13', '3F3424', '32281C'),
    ('EFEAFF', 'E3DAFF', 'CBB9FF', '7152B5', '312D48', '26223A'),
    ('FFEAF0', 'FFDCE7', 'FFB5CC', 'B74475', '432B3A', '36212E'),
    ('E3F4FF', 'D3ECFF', 'A2DAFF', '1F79A8', '20384B', '182B3B'),
    ('EDF9DC', 'DFF3C4', 'BFE596', '54812C', '2D3E28', '22301F'),
]


def small_card(uri, title, theme, detail='', portrait=False, index=0, kind='cover'):
    """Small collectible tiles with layered pastel gradients and clean framing."""
    l_top, l_bot, strong, accent, d_top, d_bot = PALETTES[index % len(PALETTES)]
    top_c, bot_c = (l_top, l_bot) if theme == 'light' else (d_top, d_bot)
    stroke_c = strong if theme == 'light' else 'FFFFFF'
    stroke_op = '.42' if theme == 'light' else '.08'
    grad = f'<defs><linearGradient id="tile-bg" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#{top_c}"/><stop offset="1" stop-color="#{bot_c}"/></linearGradient></defs>'
    if portrait:
        body = grad
        body += f'<rect x="2.5" y="2.5" width="79" height="127" rx="12" fill="url(#tile-bg)" stroke="#{stroke_c}" stroke-opacity="{stroke_op}"/>'
        body += f'<path d="M62 3h8.5q10.5 0 10.5 10.5v8.5Q70 14 62 3Z" fill="#{strong}" opacity="{".55" if theme=="light" else ".22"}"/>'
        body += f'<rect x="11.5" y="9" width="64" height="92" rx="7" fill="#{accent}" opacity="{".14" if theme=="light" else ".25"}"/>'
        body += picture(uri, 10, 7.5, 64, 92, radius=7).replace('xMidYMid slice', 'xMidYMid meet')
        lines = wrap(title, 12, 2)
        base_y = 116 if len(lines) == 1 else 112
        for n, line in enumerate(lines):
            body += text(42, base_y+n*12, line, 10.5, 'ink', 600, theme, 'middle')
        return bare_svg(84, 132, title, body, theme)
    body = grad
    body += f'<rect x="3" y="3" width="122" height="142" rx="16" fill="url(#tile-bg)" stroke="#{stroke_c}" stroke-opacity="{stroke_op}"/>'
    body += f'<path d="M90 3.5h19q15.5 0 15.5 15.5v16Q107 21 90 3.5Z" fill="#{strong}" opacity="{".55" if theme=="light" else ".22"}"/>'
    body += f'<circle cx="15" cy="133" r="2.2" fill="#{accent}" opacity=".45"/>'
    body += f'<rect x="35" y="11" width="64" height="96" rx="6" fill="#{accent}" opacity="{".15" if theme=="light" else ".28"}"/>'
    body += picture(uri, 32, 8, 64, 96, radius=6).replace('xMidYMid slice', 'xMidYMid meet')
    lines = wrap(title, 18, 1 if detail else 2)
    base_y = 126 if len(lines) == 1 and not detail else 120
    for n, line in enumerate(lines):
        body += text(64, base_y+n*14, line, 11, 'ink', 600, theme, 'middle')
    if detail:
        body += text(64, 136, detail, 10, 'muted', 400, theme, 'middle')
    return bare_svg(128, 148, title+(' · '+detail if detail else ''), body, theme)


def bare_svg(width, height, title, body, theme='light'):
    svg = card(width, height, title, body, theme)
    return re.sub(r'<rect x="\.5"[^>]+/>', '', svg, count=1)


def validate_svg(content):
    if isinstance(content, bytes):
        content = content.decode('utf-8')
    root = ET.fromstring(content)
    if root.tag != NS + 'svg' or not root.get('viewBox'):
        raise ValueError('Not a self-contained SVG')
    visible = ' '.join(''.join(el.itertext()) for el in root.iter() if el.tag in (NS+'text', NS+'title'))
    if not visible.strip() or re.search(r'API error|Something went wrong|Invalid token|Bad credentials|DEPLOYMENT_PAUSED', visible, re.I):
        raise ValueError('Empty or error card')
    for element in root.iter():
        if element.tag in (NS+'script', NS+'foreignObject'):
            raise ValueError('Active or nonportable SVG content')
        for key, value in element.attrib.items():
            if key.lower().startswith('on'):
                raise ValueError('Event handler in SVG')
            if key.endswith('href') and element.tag == NS+'image' and not value.startswith('data:image/'):
                raise ValueError('Image is not embedded')
    return root


def promote(module, files, root=ROOT):
    """Validate the entire module before touching its last healthy generation."""
    if module not in ('design', 'github', 'anilist') or not files:
        raise ValueError('Invalid module')
    for name, content in files.items():
        if not re.fullmatch(r'[a-zA-Z0-9_.-]+\.(svg|json)', name):
            raise ValueError('Unsafe output name')
        if name.endswith('.svg'):
            validate_svg(content)
        else:
            json.loads(content)
    staging = root / '.staging' / ('publish-' + module)
    staging.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (staging / name).write_text(content, encoding='utf-8')
    dest = root / 'assets' / module
    dest.mkdir(parents=True, exist_ok=True)
    for name in files:
        os.replace(staging / name, dest / name)
    # Remove obsolete generated SVGs after the complete healthy replacement is written.
    if module == 'anilist' and 'data.json' in files:
        for path in dest.glob('*.svg'):
            if re.fullmatch(r'(character|favorite|reading|watching)-\d+\.(light|dark)\.svg', path.name) and path.name not in files:
                path.unlink()
    elif (module == 'github' and 'data.json' in files) or module == 'design':
        for path in dest.glob('*.svg'):
            if path.name not in files:
                path.unlink()


QUERY = """query($id: Int!, $readingLimit: Int!, $watchingLimit: Int!) {
  User(id: $id) { id name favourites { characters(perPage: 10) {
    nodes { id name { full native } image { large } siteUrl }
  } } }
  reading: Page(page: 1, perPage: $readingLimit) {
    mediaList(userId: $id, type: MANGA, sort: UPDATED_TIME_DESC) {
      updatedAt media {
        id title { native romaji english } coverImage { large } siteUrl
      }
    }
  }
  watching: Page(page: 1, perPage: $watchingLimit) {
    mediaList(userId: $id, type: ANIME, sort: UPDATED_TIME_DESC) {
      updatedAt media {
        id title { native romaji english } coverImage { large } siteUrl
      }
    }
  }
}"""


def media_title(media):
    return media['title'].get('native') or media['title'].get('romaji') or media['title'].get('english') or 'Untitled'


def anilist():
    response = json_request('https://graphql.anilist.co', {'query': QUERY, 'variables': {
        'id': CONFIG['anilist_id'], 'readingLimit': CONFIG['reading_limit'],
        'watchingLimit': CONFIG['watching_limit']}})
    if response.get('errors') or not response.get('data', {}).get('User'):
        raise SourceError('AniList returned errors or no user')
    data = response['data']; user = data['User']
    if user['id'] != CONFIG['anilist_id']:
        raise SourceError('Unexpected AniList user')
    recent = {}
    for kind in ('reading', 'watching'):
        entries = data[kind]['mediaList']
        if not isinstance(entries, list):
            raise SourceError('AniList list unavailable')
        recent[kind] = [{'media': entry['media']} for entry in sorted(entries, key=lambda entry: entry['updatedAt'], reverse=True)[:CONFIG[kind+'_limit']]]
    characters = [c for c in user['favourites']['characters']['nodes'] if c['id'] not in CONFIG.get('excluded_character_ids', [])][:CONFIG['character_limit']]
    # Fetch all image bytes before committing any card or metadata.
    covers = {entry['media']['id']: image_uri(entry['media']['coverImage']['large'])
              for entries in recent.values() for entry in entries}
    portraits = {entry['id']: image_uri(entry['image']['large']) for entry in characters}
    files = {}
    for theme in CONFIG['themes']:
        for kind, entries in recent.items():
            offset = 0 if kind == 'watching' else 2
            for index, entry in enumerate(entries):
                media = entry['media']
                files[f'{kind}-{index}.{theme}.svg'] = small_card(covers[media['id']], media_title(media), theme, index=index+offset)
        for index, char in enumerate(characters):
            name = char['name'].get('native') or char['name']['full']
            files[f'character-{index}.{theme}.svg'] = small_card(portraits[char['id']], name, theme, portrait=True, index=index)
    files['data.json'] = json.dumps({'date': today(), 'id': user['id'], 'name': user['name'], **recent, 'characters': characters}, ensure_ascii=False, indent=2)
    promote('anilist', files)


def pill_badge(width, label, icon_path, theme, palette_index):
    l_top, l_bot, strong, accent, d_top, d_bot = PALETTES[palette_index]
    bg = l_top if theme == 'light' else d_top
    stroke = strong if theme == 'light' else 'FFFFFF'
    stroke_op = '.65' if theme == 'light' else '.14'
    icon_color = accent if theme == 'light' else CONFIG['themes'][theme]['mint']
    body = f'<rect x="1" y="1" width="{width-2}" height="28" rx="14" fill="#{bg}" stroke="#{stroke}" stroke-opacity="{stroke_op}"/>'
    body += f'<path d="{icon_path}" fill="none" stroke="#{icon_color}" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round"/>'
    body += text(28, 19, label, 11.2, 'ink', 600, theme)
    return bare_svg(width, 30, label, body, theme)


def approx_heading_width(label):
    w = 0.0
    for ch in label:
        if ch in 'mwMW': w += 15.5
        elif ch in 'iltfrjI': w += 6.5
        elif ch == ' ': w += 5.5
        elif ch.isupper(): w += 13.0
        else: w += 10.8
    return int(round(w))


def design():
    art = 'data:image/png;base64,' + base64.b64encode((ASSETS/'art/miku-tamako.png').read_bytes()).decode()
    files = {}
    sections = [
        ('projects', 'Projects', 0),
        ('community', 'Community', 4),
        ('watching', 'Anime updates', 3),
        ('reading', 'Bookshelf updates', 5),
        ('characters', 'Favorite characters', 2),
        ('github', 'GitHub', 0),
    ]
    stack_tags = [('Swift', 0), ('Kotlin', 2), ('Vue', 5), ('Python', 4)]
    for theme, colors in CONFIG['themes'].items():
        if theme == 'light':
            g0, g1, g2 = '#EBF9FE', '#DDF7F0', '#FFF3F8'
            frame_stroke, frame_op = '#A9E2DC', '.55'
            glow_color, glow_op = '#FFFFFF', '.72'
            bubble_stroke = '#5FC6D8'
        else:
            g0, g1, g2 = '#0E2430', '#123638', '#25243A'
            frame_stroke, frame_op = '#5AD0C4', '.22'
            glow_color, glow_op = '#5AD0C4', '.18'
            bubble_stroke = '#77E4CC'
        body = (
            f'<defs>'
            f'<linearGradient id="hero-bg" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0%" stop-color="{g0}"/><stop offset="58%" stop-color="{g1}"/><stop offset="100%" stop-color="{g2}"/>'
            f'</linearGradient>'
            f'<linearGradient id="rainbow" x1="0" y1="0" x2="1" y2="0">'
            f'<stop stop-color="#66CBEF"/><stop offset=".35" stop-color="#54D5B9"/><stop offset=".7" stop-color="#FFD474"/><stop offset="1" stop-color="#F5A6CA"/>'
            f'</linearGradient>'
            f'<radialGradient id="art-glow" cx="50%" cy="50%" r="50%">'
            f'<stop offset="0%" stop-color="{glow_color}" stop-opacity="{glow_op}"/><stop offset="100%" stop-color="{glow_color}" stop-opacity="0"/>'
            f'</radialGradient>'
            f'<clipPath id="hero-edge"><rect x="3" y="3" width="794" height="204" rx="26"/></clipPath>'
            f'</defs>'
            f'<rect x="3" y="3" width="794" height="204" rx="26" fill="url(#hero-bg)" stroke="{frame_stroke}" stroke-opacity="{frame_op}"/>'
            f'<g clip-path="url(#hero-edge)">'
            f'<path d="M370 207C450 58 625 60 797 108V207Z" fill="url(#rainbow)" opacity="{".36" if theme=="light" else ".24"}"/>'
            f'<circle cx="655" cy="108" r="118" fill="url(#art-glow)"/>'
            f'<circle cx="430" cy="52" r="11" fill="none" stroke="{bubble_stroke}" stroke-width="1.5" opacity=".45"/>'
            f'<circle cx="448" cy="34" r="5" fill="none" stroke="{bubble_stroke}" stroke-width="1.3" opacity=".4"/>'
            f'<circle cx="486" cy="170" r="8" fill="none" stroke="{bubble_stroke}" stroke-width="1.4" opacity=".38"/>'
            f'<path d="M402 42l2.5 6.5L409 51l-6.5 2.5L400 60l-2.5-6.5L391 51l6.5-2.5Z" fill="#E9A549" opacity=".82"/>'
            f'<path d="M510 42l2 5 5 2-5 2-2 5-2-5-5-2 5-2Z" fill="#66CBEF" opacity=".75"/>'
            f'<path d="M768 164l2 5 5 2-5 2-2 5-2-5-5-2 5-2Z" fill="#F5A6CA" opacity=".85"/>'
            f'</g>'
        )
        body += text(38, 86, 'Duke486', 58, 'ink', 700, theme)
        body += text(40, 124, 'CS · ACGN', 23, 'mint', 600, theme)
        tx = 40
        for label, p_idx in stack_tags:
            l_top, _, strong, accent, d_top, _ = PALETTES[p_idx]
            pill_w = len(label) * 9 + 26
            p_bg = '#FFFFFF' if theme == 'light' else f'#{d_top}'
            p_op = '.82' if theme == 'light' else '.88'
            p_stroke = f'#{strong}' if theme == 'light' else '#FFFFFF'
            p_sop = '.65' if theme == 'light' else '.14'
            body += f'<rect x="{tx}" y="144" width="{pill_w}" height="29" rx="14.5" fill="{p_bg}" fill-opacity="{p_op}" stroke="{p_stroke}" stroke-opacity="{p_sop}"/>'
            body += text(tx + pill_w / 2, 163, label, 13.5, 'ink', 600, theme, 'middle')
            tx += pill_w + 9
        body += f'<image href="{art}" x="534" y="6" width="246" height="198" preserveAspectRatio="xMidYMid meet"/>'
        files[f'hero.{theme}.svg'] = bare_svg(800, 210, 'Duke486 · Code and ACGN', body, theme)

        # Contact pill badges (166 + 4 + 90 = 260px fits one row inside GitHub's 263px inner width at 360px mobile).
        email_icon = 'M10 11h12v8H10zM10 11.6l6 4.2 6-4.2'
        anilist_icon = 'M12 11l8 4-8 4z'
        files[f'badge-email.{theme}.svg'] = pill_badge(166, CONFIG['email'], email_icon, theme, 0)
        files[f'badge-anilist.{theme}.svg'] = pill_badge(90, 'AniList ↗', anilist_icon, theme, 4)

        for key, label, i in sections:
            l_top, _, strong, accent, d_top, _ = PALETTES[i]
            badge_fill = strong if theme == 'light' else d_top
            icon_stroke = accent if theme == 'light' else strong
            body = f'<rect x="0" y="5" width="30" height="30" rx="10" fill="#{badge_fill}" stroke="#{strong}" stroke-opacity="{".4" if theme=="light" else ".3"}"/>'
            icons = {
                'projects': 'M11 14l-5 6 5 6m8-12 5 6-5 6m-3-14-3 16',
                'community': 'M8 20a5 5 0 0 1 5-5h4m-4 10h4a5 5 0 0 0 0-10m-6 5h8',
                'watching': 'M5 10h20v20H5zM12 15l8 5-8 5z',
                'reading': 'M15 15Q9 11 5 14v15q5-3 10 0 5-3 10 0V14q-5-3-10 1v14',
                'characters': 'M15 28C-1 18 8 8 15 16c7-8 16 2 0 12z',
                'github': 'M8 26v-12m0 1h12v10m-12-3h12',
            }
            body += f'<path d="{icons[key]}" fill="none" stroke="#{icon_stroke}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>'
            body += text(40, 27, label, 19.5, 'ink', 700, theme)
            dot_x = 40 + approx_heading_width(label) + 14
            if dot_x + 28 <= 278:
                body += f'<rect x="{dot_x}" y="19" width="20" height="4" rx="2" fill="#{strong}" opacity="{".8" if theme=="light" else ".45"}"/>'
                body += f'<circle cx="{dot_x + 26}" cy="21" r="2.2" fill="#{icon_stroke}" opacity=".55"/>'
            files[f'section-{key}.{theme}.svg'] = bare_svg(280, 40, label, body, theme)

        # Two alternating typewriter lines. Native SVG animation, no scripts or remote renderer.
        lines = ['Nyaa(=・ω・=)~ 这里是 Duke486！', 'Meow( · ω · )~ here is Duke486!']
        times, widths = [], []
        for offset in (0, .5):
            for n in range(33):
                times.append(offset+n*.22/32); widths.append(n*350/32)
            times.append(offset+.42); widths.append(350)
            for n in range(1, 17):
                times.append(offset+.42+n*.06/16); widths.append(350*(1-n/16))
        times.append(1); widths.append(0)
        key_times = ';'.join(f'{v:.6f}' for v in times)
        values = ';'.join(f'{v:.2f}' for v in widths)
        animation = f'values="{values}" keyTimes="{key_times}" calcMode="discrete" dur="10s" repeatCount="indefinite"'
        body = f'<defs><clipPath id="typing"><rect x="0" y="0" width="0" height="44"><animate attributeName="width" {animation}/></rect></clipPath></defs>'
        for i, line in enumerate(lines):
            opacity = '1;0;0' if i == 0 else '0;1;1'
            body += f'<g clip-path="url(#typing)" opacity="{1-i}"><animate attributeName="opacity" values="{opacity}" keyTimes="0;.5;1" calcMode="discrete" dur="10s" repeatCount="indefinite"/>'
            body += text(2, 29, line, 21, 'mint' if i == 0 else 'blue', 500, theme).replace('<text ', '<text textLength="348" lengthAdjust="spacingAndGlyphs" ')+'</g>'
        body += f'<rect y="9" width="2" height="24" fill="#45B9B0"><animate attributeName="x" {animation}/><animate attributeName="opacity" values="1;0;1" dur=".9s" repeatCount="indefinite"/></rect>'
        files[f'typing.{theme}.svg'] = bare_svg(440, 44, ' / '.join(lines), body, theme)
    promote('design', files)


def read_data(module):
    path = ASSETS / module / 'data.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def image_md(path, alt, width, link=None, height=None):
    def raw_url(theme):
        file = ASSETS / f'{path}.{theme}.svg'
        version = hashlib.sha256(file.read_bytes()).hexdigest()[:12]
        return f'https://raw.githubusercontent.com/{CONFIG["github"]}/{CONFIG["github"]}/main/assets/{path}.{theme}.svg?v={version}'
    # Wide images retain automatic height so GitHub mobile padding does not letterbox.
    # Fixed-size thumbnails and compact pill badges reserve an explicit height.
    if height is None:
        if width == 84:
            height = 132
        elif width == 128:
            height = 148
    size = f' height="{height}"' if height is not None else ''
    pic = f'<picture><source media="(prefers-color-scheme: dark)" srcset="{raw_url("dark")}"><img src="{raw_url("light")}" alt="{esc(alt)}" width="{width}"{size} align="top"></picture>'
    return f'<a href="{esc(link)}">{pic}</a>' if link else pic


def readme():
    a = read_data('anilist')
    lines = [
        image_md('design/hero', 'Duke486 的个人主页，Miku 与玉子的水蓝薄荷色插画', 800), '',
        image_md('design/typing', 'Nyaa(=・ω・=)~ 这里是 Duke486！ / Meow( · ω · )~ here is Duke486!', 440), '',
        '> ~~24601♪~~ 雾 · **CS 毕业生，喜欢 ACGN 文化。**', '',
        '<p>',
        image_md('design/badge-email', '欢迎来信：'+CONFIG['email'], 166, 'mailto:'+CONFIG['email'], height=30),
        image_md('design/badge-anilist', 'AniList · Duke486', 90, 'https://anilist.co/user/'+CONFIG['anilist_username']+'/', height=30),
        '</p>', '',
        image_md('design/section-projects', 'Projects', 280), '', '<p>',
    ]
    for p in CONFIG['projects']:
        url = f'https://github.com/{CONFIG["github"]}/{p["name"]}'
        lines += [image_md('github/'+p['name'], p['name']+'：'+p['description'], 392, url)]
    lines += [
        '</p>', '',
        image_md('design/section-community', 'Community', 280), '',
        image_md('github/hdu-cs-wiki', '社区贡献：camera-2018 / hdu-cs-wiki', 392, 'https://github.com/camera-2018/hdu-cs-wiki'), '',
    ]
    for kind, label in [('watching', 'Anime updates'), ('reading', 'Bookshelf updates')]:
        lines += [image_md('design/section-'+kind, label, 280), '', '<p>']
        for index, entry in enumerate(a.get(kind, [])):
            media = entry['media']
            lines += [image_md('anilist/'+kind+'-'+str(index), media_title(media), 128, media['siteUrl'])]
        lines += ['</p>', '']
        if not a.get(kind):
            lines += ['暂无公开记录。[前往 AniList](https://anilist.co/user/Duke486/)。', '']
    lines += [image_md('design/section-characters', 'Favorite characters', 280), '', '<p>']
    for index, char in enumerate(a.get('characters', [])):
        name = char['name'].get('native') or char['name']['full']
        lines += [image_md('anilist/character-'+str(index), name, 84, char['siteUrl'])]
    lines += [
        '</p>', '',
        image_md('design/section-github', 'GitHub', 280), '', '<p>',
        image_md('github/stats', 'Duke486 的 GitHub 统计', 392, 'https://github.com/Duke486'),
        image_md('github/languages', '公开仓库语言分布，隐藏 Python', 392, 'https://github.com/Duke486?tab=repositories'),
        '</p>', '', '',
    ]
    content = '\n'.join(lines)
    raw_prefix = f'https://raw.githubusercontent.com/{CONFIG["github"]}/{CONFIG["github"]}/main/'
    for url in re.findall(r'(?:src|srcset)="([^\"]+)"', content):
        if not url.startswith(raw_prefix):
            raise ValueError('README image is not hosted in this repository')
        rel = url[len(raw_prefix):].split('?', 1)[0]
        if not (ROOT / rel).is_file():
            raise ValueError('Missing README image: '+rel)
    (ROOT/'README.md').write_text(content, encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['design','interests','readme','publish-github','validate'])
    args = parser.parse_args()
    if args.command == 'design': design()
    elif args.command == 'readme': readme()
    elif args.command == 'publish-github':
        directory = ROOT / '.staging' / 'github'
        expected = {'stats','languages','hdu-cs-wiki'} | {p['name'] for p in CONFIG['projects']}
        names = {f'{name}.{theme}.svg' for name in expected for theme in CONFIG['themes']} | {'data.json'}
        promote('github', {name: (directory/name).read_text(encoding='utf-8') for name in names})
    elif args.command == 'validate':
        for path in ASSETS.glob('*/*.svg'): validate_svg(path.read_text(encoding='utf-8'))
        readme()
        print('All static SVGs and README references validated.')
    else:
        try:
            anilist(); print('anilist: healthy snapshot saved')
        except Exception as error:
            print(f'::error::anilist update failed ({type(error).__name__}); previous snapshot retained.')
            sys.exit(1)


if __name__ == '__main__': main()
