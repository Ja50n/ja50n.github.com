"""Validate files exactly as they will be served before a workflow commit."""
from datetime import date
import re

from covers import load, valid_isbn
from update import DATA, LABELS, STATES


def check(target=DATA):
    covers = load(target / 'covers.json')
    for kind, labels in LABELS.items():
        data = load(target / f'{kind}s.json')
        if set(data) != set(STATES) or kind not in covers:
            raise ValueError(f'{kind}: missing list or cover metadata')
        for state, label in zip(STATES, labels):
            group = data[state]
            date.fromisoformat(group['updated'])
            rows = group['items']
            ids = {i['id'] for i in rows}
            if (group['label'] != label or len(ids) != len(rows) or len(rows) > group['total']
                    or group['complete'] != (len(rows) == group['total'])):
                raise ValueError(f'{kind} {state}: invalid totals')
            for item in rows:
                if (not re.fullmatch(r'\d+', item['id']) or not item['title']
                        or item['rating'] not in range(6) or not isinstance(item['comment'], str)):
                    raise ValueError(f'{kind} {state}: invalid item')
                if item['date']:
                    date.fromisoformat(item['date'])
            print(f'{kind} {state}: {len(ids)}/{group["total"]}')
        for key, info in covers[kind].items():
            if (not re.fullmatch(r'\d+', key) or set(info) - {'poster', 'tmdb', 'isbn', 'local'}
                    or ('isbn' in info and not valid_isbn(info['isbn']))
                    or ('local' in info and info['local'] not in ('webp', 'jpg', 'png'))
                    or ('tmdb' in info and not re.fullmatch(r'(movie|tv)/\d+', info['tmdb']))
                    or ('poster' in info and not re.fullmatch(r'/[\w-]+\.(jpg|png)', info['poster']))):
                raise ValueError(f'{kind} {key}: invalid cover metadata')


if __name__ == '__main__':
    check()
