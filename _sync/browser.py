"""Read anonymous public lists in Chromium. Never load a user's browser profile."""
import argparse
from pathlib import Path
import re
import time
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
from playwright.sync_api import Error, sync_playwright


def public_page(page, url):
    time.sleep(3)
    response = page.goto(url, wait_until='domcontentloaded', timeout=35000)
    if not response or not response.ok or urlsplit(page.url).hostname != urlsplit(url).hostname:
        raise ValueError(f'HTTP {response.status if response else "unknown"} or redirected')
    return page.content()


def listing(page, folder, kind, state):
    host = f'{kind}.douban.com'
    url = f'https://{host}/people/Ja50nQiu/{state}'
    visited = set()
    for index in range(150):
        html = public_page(page, url)
        doc = BeautifulSoup(html, 'html.parser')
        if not doc.title or not doc.title.get_text(strip=True).startswith('Ja50n'):
            raise ValueError('unrecognized list')
        (folder / f'{kind}-{state}-{index}.html').write_text(html, encoding='utf8')
        print(kind, state, index, doc.title.get_text(strip=True), flush=True)
        visited.add(url)
        link = doc.select_one('.next a[href]')
        if not link:
            return
        url = urljoin(url, link['href'])
        parts = urlsplit(url)
        if (parts.scheme != 'https' or parts.netloc != host or url in visited or
                not re.fullmatch(r'/people/(Ja50nQiu|143593978)/'+state, parts.path)):
            raise ValueError('unexpected pagination link')
    raise ValueError('pagination limit reached')


def run(folder, lists, channel=None):
    folder.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as api:
        browser = api.chromium.launch(channel=channel)
        page = browser.new_page()
        # Only the document is needed, no images, analytics or other subresources.
        page.route('**/*', lambda r: r.continue_() if r.request.resource_type == 'document' else r.abort())
        for name in lists:
            kind, state = name.split('-')
            try:
                listing(page, folder, kind, state)
            except (Error, ValueError) as exc:
                print(f'::warning::{name} browser fetch failed: {str(exc).splitlines()[0]}')
        browser.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('lists', nargs='+', choices=[k+'-'+s for k in ('book', 'movie')
                                                    for s in ('collect', 'do', 'wish')])
    parser.add_argument('--channel', choices=['msedge', 'chrome'])
    args = parser.parse_args()
    run(args.folder, args.lists, args.channel)
