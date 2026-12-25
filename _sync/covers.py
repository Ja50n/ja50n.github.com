"""Build public cover references only. Credentials never go into the static site."""
import json
import os
import re
import time
import unicodedata
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from update import DATA, save, today

HERE = Path(__file__).resolve().parent
LOCAL = HERE.parent / 'img' / 'shelf'


def load(path):
    return json.loads(path.read_text('utf8')) if path.exists() else {}


def normalized(text):
    return ''.join(ch for ch in unicodedata.normalize('NFKC', text).casefold() if ch.isalnum())


def match(item, results):
    # A marking date is not the release year. Do not guess remakes or seasons.
    if not item.get('year'):
        return None
    titles = {normalized(part) for part in item['title'].split(' / ')} - {''}
    found = {}
    for row in results:
        kind = row.get('media_type')
        if kind not in ('movie', 'tv') or not isinstance(row.get('id'), int):
            continue
        release = row.get('release_date' if kind == 'movie' else 'first_air_date') or ''
        if release[:4] != item['year']:
            continue
        names = {normalized(row.get(k) or '') for k in ('name', 'title', 'original_title', 'original_name')}
        if not titles.intersection(names):
            continue
        found[kind, row['id']] = row.get('poster_path')
    if len(found) == 1:
        (kind, key), poster = next(iter(found.items()))
        if poster and re.fullmatch(r'/[a-zA-Z0-9_-]+\.(?:jpg|png)', poster):
            return {'tmdb': f'{kind}/{key}', 'poster': poster}


def search(item, token):
    args = urlencode(dict(query=item['title'].split(' / ')[0], language='zh-CN', include_adult='false'))
    request = Request('https://api.themoviedb.org/3/search/multi?' + args,
                      headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/json'})
    with urlopen(request, timeout=12) as response:
        return match(item, json.load(response)['results'])


def valid_isbn(code):
    if re.fullmatch(r'97[89]\d{10}', code):
        return sum(int(v) * (1 if i % 2 == 0 else 3) for i, v in enumerate(code)) % 10 == 0
    if re.fullmatch(r'\d{9}[\dX]', code):
        return sum((10 if v == 'X' else int(v)) * (10-i) for i, v in enumerate(code)) % 11 == 0
    return False


def build(data=DATA, cache=HERE, local=LOCAL):
    covers = data / 'covers.json'
    old = load(covers)
    index = load(cache / 'isbn.json')
    retry_path = cache / 'unmatched.json'
    retry = load(retry_path)
    token = os.environ.get('TMDB_READ_TOKEN', '').strip()
    if not token:
        print('::notice::No TMDB_READ_TOKEN. Keeping existing posters.')
    catalog = {'book': {}, 'movie': {}}
    # Bound run duration even on a slow connection. Subsequent runs resume the backlog.
    deadline = time.monotonic() + 480
    current = date.fromisoformat(today())
    for kind in catalog:
        groups = load(data / f'{kind}s.json')
        for group in groups.values():
            for item in group['items']:
                key = item['id']
                if not re.fullmatch(r'\d+', key):
                    raise ValueError('Invalid subject')
                info = dict(old.get(kind, {}).get(key, {}))
                info.pop('local', None)
                for ext in ('webp', 'jpg', 'png'):
                    if (local / kind / f'{key}.{ext}').is_file():
                        info['local'] = ext
                        break
                if kind == 'book':
                    if valid_isbn(index.get(key, '')):
                        info['isbn'] = index[key]
                elif (token and not info.get('poster') and not info.get('local') and
                      item.get('year') and retry.get(key, '') <= current.isoformat()
                      and time.monotonic() < deadline):
                    time.sleep(0.32)
                    try:
                        result = search(item, token)
                        if result:
                            info.update(result)
                            retry.pop(key, None)
                        else:
                            retry[key] = (current + timedelta(days=30)).isoformat()
                    except (OSError, ValueError, KeyError, TypeError) as exc:
                        reason = exc.code if isinstance(exc, HTTPError) else type(exc).__name__
                        print(f'::warning::TMDB unavailable ({reason}). Retaining existing posters.')
                        token = ''
                if info:
                    catalog[kind][key] = info
    print('ISBN:', sum('isbn' in v for v in catalog['book'].values()),
          'TMDB:', sum('poster' in v for v in catalog['movie'].values()))
    if retry or retry_path.exists():
        save(retry_path, retry)
    save(covers, catalog)


if __name__ == '__main__':
    build()
