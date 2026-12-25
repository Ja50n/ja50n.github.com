import json
import tempfile
from unittest.mock import patch
import unittest
from pathlib import Path

from update import update


class SnapshotTest(unittest.TestCase):
    @patch.dict('os.environ', {'GITHUB_STEP_SUMMARY': ''})
    def test_missing_duplicate_or_failed_page_keeps_previous(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            output = folder / 'out'
            listing = folder / 'book-collect-0.html'
            header = '<title>Ja50n读过的书(2)</title>'
            entry = ('<li class="subject-item"><a href="https://book.douban.com/subject/123/">'
                     '<img alt="山"></a><span class="rating4-t"></span>'
                     '<span class="date">2025-01-02</span><p class="comment">好看</p></li>')
            listing.write_text(header + entry + entry.replace('123', '456'), 'utf8')
            update(folder, output)
            result = output / 'books.json'
            snapshot = result.read_bytes()
            group = json.loads(snapshot)['collect']
            self.assertTrue(group['complete'])
            self.assertEqual(group['items'][0]['rating'], 4)
            self.assertEqual(group['items'][0]['comment'], '好看')
            for html in [header + entry, header + entry * 2, '<title>403</title>', '']:
                listing.write_text(html, 'utf8')
                update(folder, output)
                self.assertEqual(snapshot, result.read_bytes())


if __name__ == '__main__':
    unittest.main()
