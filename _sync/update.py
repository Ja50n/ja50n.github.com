"""Validate public lists independently, keeping the last usable snapshot on errors."""
import argparse
import json
import os
from pathlib import Path
import re
from datetime import datetime, timezone, timedelta

from bs4 import BeautifulSoup

DATA = Path(__file__).resolve().parents[1] / 'data' / 'douban'
LABELS = {'movie': ['看过', '在看', '想看'], 'book': ['读过', '在读', '想读']}
STATES = ('collect', 'do', 'wish')


def today():
    return datetime.now(timezone(timedelta(hours=8))).date().isoformat()


def save(path, value):
    text = json.dumps(value, ensure_ascii=False, indent=2) + '\n'
    if path.exists() and path.read_text('utf8') == text:
        return
    temp = path.with_suffix('.tmp')
    temp.write_text(text, encoding='utf8', newline='\n')
    temp.replace(path)


def parse(path):
    return BeautifulSoup(path.read_text(encoding='utf-8-sig'), 'html.parser')


def record(node, kind):
    link = node.select_one('a[href*="/subject/"]')
    if not link:
        return
    match = re.fullmatch(r'https://'+kind+r'\.douban\.com/subject/(\d+)/?', link['href'])
    title = node.select_one('.title em, h2 a')
    img = node.select_one('img')
    name = (title.get('title') or title.get_text(strip=True)) if title else (img and img.get('alt'))
    if not match or not name:
        return
    rating = node.find(class_=re.compile(r'^rating[1-5]-t$'))
    stamp = node.select_one('.date')
    date = re.search(r'\d{4}-\d\d-\d\d', stamp.get_text()) if stamp else None
    comment = node.select_one('.comment')
    item = dict(id=match[1], title=name,
                rating=int(re.search(r'rating(\d)', ' '.join(rating['class']))[1]) if rating else 0,
                date=date[0] if date else '', comment=comment.get_text(strip=True) if comment else '')
    intro = node.select_one('.intro')
    if kind == 'movie' and intro:
        release = re.match(r'(?:18|19|20)\d{2}\b', intro.get_text(strip=True))
        if release:
            item['year'] = release[0]
    return item


def profile_list(profile, kind, state):
    if not profile or not profile.title or not profile.title.get_text(strip=True).startswith('Ja50n'):
        return None, []
    anchor = profile.select_one(f'h2 a[href="/people/Ja50nQiu/{state}"]')
    count = re.search(r'\d+', anchor.get_text()) if anchor else None
    if not count:
        return None, []
    section = anchor.find_parent('h2').find_next_sibling('div')
    rows = section.select('li') if section else []
    return int(count[0]), [item for node in rows if (item := record(node, kind))]


def read_list(folder, kind, state, label):
    entries = {}
    total = None
    for index in range(150):
        path = folder / f'{kind}-{state}-{index}.html'
        if not path.exists():
            return None
        doc = parse(path)
        title = doc.title.get_text(strip=True) if doc.title else ''
        count = re.search(r'[(（](\d+)[)）]', title)
        number = doc.select_one('.thispage')
        if (not title.startswith('Ja50n') or label not in title or not count or
                (number and number.get_text(strip=True) != str(index+1))):
            return None
        if total is not None and total != int(count[1]):
            return None
        total = int(count[1])
        rows = doc.select('.grid-view .item, .subject-item')
        if total and not rows:
            return None
        for node in rows:
            item = record(node, kind)
            if not item or item['id'] in entries or not item['date']:
                return None
            entries[item['id']] = item
        if not doc.select_one('.next a'):
            if len(entries) <= total:
                return total, list(entries.values())
            return None
    return None


def snapshot(previous, label, total, items):
    result = dict(label=label, total=total, complete=len(items) == total, items=items)
    if previous and all(previous.get(k) == v for k, v in result.items()):
        return previous
    return dict(**result, updated=today())


def merge(previous, label, listing, profile):
    expected, preview = profile
    if listing:
        total, items = listing
        gap = total - len(items)
        # Douban counts some invisible entries. Only tolerate an already known gap.
        old_gap = previous['total'] - len(previous['items']) if previous else 0
        if (expected is None or expected == total) and 0 <= gap <= old_gap:
            if total or (expected == 0 and not preview):
                return snapshot(previous, label, total, items), 'list'
    # When the detail list is unavailable, accept only a verifiable new prefix.
    # Never infer deletions, a marking date, a score or a comment from the profile.
    if previous and expected and preview:
        delta = expected - previous['total']
        old = previous['items']
        ids = [i['id'] for i in preview]
        known = [i['id'] for i in old]
        if (0 < delta < len(ids) and len(set(ids)) == len(ids) and
                not set(ids[:delta]).intersection(known) and ids[delta:] == known[:len(ids)-delta]):
            return snapshot(previous, label, expected, preview[:delta]+old), 'preview'
    if not previous and preview and expected and len(preview) <= expected:
        return snapshot(None, label, expected, preview), 'preview'
    return previous, 'kept'


def update(folder, target=DATA, browser=False, channel=None):
    target.mkdir(parents=True, exist_ok=True)
    lists = {}
    for kind, labels in LABELS.items():
        for state, label in zip(STATES, labels):
            lists[kind, state] = read_list(folder, kind, state, label)
    missing = [f'{k}-{s}' for (k, s), v in lists.items() if v is None]
    if browser and missing:
        fallback = folder / 'browser'
        try:
            from browser import run
            from playwright.sync_api import Error
        except ImportError:
            print('::warning::Browser support unavailable. Using saved snapshots.')
        else:
            try:
                run(fallback, missing, channel)
            except Error:
                print('::warning::Could not start Chromium. Using available responses.')
        for (kind, state), result in lists.items():
            if result is None:
                label = LABELS[kind][STATES.index(state)]
                lists[kind, state] = read_list(fallback, kind, state, label)
    refreshed = 0
    summary = ['### Douban public lists', '', '| List | Source | Saved / total | Last change |',
               '| --- | --- | --- | --- |']
    for kind, labels in LABELS.items():
        path = target / (kind + 's.json')
        data = json.loads(path.read_text('utf8')) if path.exists() else {}
        home = folder / f'{kind}-profile-0.html'
        profile = parse(home) if home.exists() else None
        for state, label in zip(STATES, labels):
            group, source = merge(data.get(state), label, lists[kind, state], profile_list(profile, kind, state))
            if group:
                data[state] = group
                if source != 'kept':
                    refreshed += 1
                status = '::warning::' if source != 'list' else ''
                print(f"{status}{kind} {state}: {source} {len(group['items'])}/{group['total']}")
                summary.append(f"| {label} | {source} | {len(group['items'])} / {group['total']} | {group['updated']} |")
        if data:
            save(path, data)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf8') as report:
            print(*summary, sep='\n', file=report)
    return refreshed


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--browser', action='store_true')
    parser.add_argument('--channel', choices=['msedge', 'chrome'])
    args = parser.parse_args()
    if not update(args.folder, browser=args.browser, channel=args.channel):
        print('::warning::No usable list response. Existing snapshots unchanged.')
