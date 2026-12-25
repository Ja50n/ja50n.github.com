import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from covers import build, match, search, valid_isbn
from update import merge, read_list, snapshot


class ListTests(unittest.TestCase):
    def setUp(self):
        self.items = [dict(id=n, title=n, date='2020-01-02', rating=5, comment='保留') for n in '123']
        self.old = snapshot(None, '读过', 3, self.items)

    def test_profile_adds_verified_prefix_without_losing_ratings(self):
        new = dict(id='4', title='新书', date='', rating=0, comment='')
        preview = [new, dict(self.items[0], rating=0)]
        result, source = merge(self.old, '读过', None, (4, preview))
        self.assertEqual('preview', source)
        self.assertEqual(result['items'], [new] + self.items)
        full = [dict(new, rating=4, date='2025-01-02')] + self.items
        result, source = merge(result, '读过', (4, full), (4, preview))
        self.assertEqual(result['items'], full)

    def test_rejects_stale_count_or_unrelated_preview(self):
        for listing, profile in [(None, (4, [dict(id='8'), dict(id='9')])),
                                 ((4, self.items), (4, [])),
                                 ((0, []), (None, [])), ((2, self.items[:2]), (3, []))]:
            self.assertEqual(merge(self.old, '读过', listing, profile), (self.old, 'kept'))

    def test_known_gap_can_refresh_without_loss(self):
        group = snapshot(None, '看过', 4, self.items)
        rows = [dict(id='4')] + self.items
        result, source = merge(group, '看过', (5, rows), (5, []))
        self.assertEqual(source, 'list')
        self.assertFalse(result['complete'])
        self.assertEqual(len(result['items']), 4)
        self.assertEqual(merge(group, '看过', (5, self.items), (5, [])), (group, 'kept'))

    def test_full_pagination_and_release_not_marking_year(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            row = ('<title>Ja50n看过的影视(2)</title><div class="grid-view"><div class="item">'
                   '<a href="https://movie.douban.com/subject/101/"><img alt="电影"></a>'
                   '<li class="intro">1992-07-18(日本)</li><span class="date">2025-01-01</span>'
                   '</div></div>')
            (folder/'movie-collect-0.html').write_text(row+'<span class="next"><a>后页</a></span>', 'utf8')
            self.assertIsNone(read_list(folder, 'movie', 'collect', '看过'))
            (folder/'movie-collect-1.html').write_text(row.replace('101/', '102/'), 'utf8')
            count, records = read_list(folder, 'movie', 'collect', '看过')
            self.assertEqual(count, 2)
            self.assertEqual(records[0]['year'], '1992')


class CoverTests(unittest.TestCase):
    item = dict(id='2031438', title='白夜行', year='2006')
    show = dict(media_type='tv', id=123, name='白夜行', first_air_date='2006-01-12', poster_path='/sample.jpg')
    movie = dict(media_type='movie', id=456, title='白夜行', release_date='2011-01-29', poster_path='/other.jpg')

    def test_ambiguous_titles_and_remakes(self):
        self.assertEqual(match(self.item, [self.show, self.movie])['tmdb'], 'tv/123')
        self.assertIsNone(match(self.item, [self.movie]))
        self.assertIsNone(match(self.item, [self.show, dict(self.show, id=789)]))
        self.assertIsNone(match(dict(self.item, year=''), [self.movie]))
        self.assertIsNone(match(self.item, [dict(self.show, poster_path='https://invalid/')]))

    def test_api_token_only_in_authorization_header(self):
        response = Mock()
        response.read.return_value = json.dumps({'results': [self.show]}).encode()
        with patch('covers.urlopen') as fetch:
            fetch.return_value.__enter__.return_value = response
            self.assertEqual(search(self.item, 'dummy')['poster'], '/sample.jpg')
            request = fetch.call_args.args[0]
            self.assertEqual(request.get_header('Authorization'), 'Bearer dummy')
            self.assertNotIn('dummy', request.full_url)

    def test_isbn_checksum(self):
        self.assertTrue(valid_isbn('9787020090006'))
        self.assertTrue(valid_isbn('754424251X'))
        self.assertFalse(valid_isbn('9787020090007'))

    def test_cached_covers_survive_missing_credentials_and_outage(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, TMDB_READ_TOKEN='dummy'):
            root = Path(tmp)
            title = root / 'movies.json'
            title.write_text(json.dumps({'collect': {'items': [self.item]}}), 'utf8')
            with patch('covers.search', return_value=match(self.item, [self.show])):
                build(root, root, root)
            catalog = root / 'covers.json'
            before = catalog.read_bytes()
            self.assertNotIn(b'dummy', before)
            title.write_text(json.dumps({'collect': {'items': [self.item, dict(self.item, id='222')]}}), 'utf8')
            with patch('covers.search', side_effect=TimeoutError):
                build(root, root, root)
            self.assertEqual(before, catalog.read_bytes())
            os.environ['TMDB_READ_TOKEN'] = ''
            build(root, root, root)
            self.assertEqual(before, catalog.read_bytes())
            (root / 'movie').mkdir()
            (root / 'movie' / '222.webp').touch()
            build(root, root, root)
            self.assertEqual(json.loads(catalog.read_bytes())['movie']['222']['local'], 'webp')
