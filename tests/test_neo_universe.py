import json
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from src.data.neo_universe import (parse_page, validate_universe,
                                   refresh_memberships, read_cache, UniverseError)
from src.data.ws_collector import TZ, stock_row


class UniverseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / '.env').write_text('VPBANKS_USERNAME=demo\nVPBANKS_PASSWORD=fake\n',encoding='utf-8')
        self.conn = sqlite3.connect(self.root / 'temp.db')
        self.vi = [f'S{i:03}' for i in range(90)]
        self.vn30 = self.vi[:30]

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def fake_request(self, url, **kwargs):
        if url.endswith('/auth/token'):
            return {'access_token':'FAKE'}
        qs = parse_qs(urlparse(url).query)
        code = qs['indexCode'][0]
        page = int(qs['pageNo'][0]); size = int(qs['pageSize'][0])
        src = self.vi if code == 'VNINDEX' else self.vn30
        return {'content':[{'symbol':s,'marketCode':'HOSE','stockType':'ST'} for s in src[(page-1)*size:page*size]],
                'totalPages':(len(src)+size-1)//size,'totalElements':len(src)}

    def test_complete_membership_is_cached_and_saved(self):
        with patch('src.data.neo_universe.time.sleep'):
            doc=refresh_memberships(self.root, self.conn, requester=self.fake_request,
                                    now=datetime(2026,11,18,10,50,tzinfo=TZ))
        self.assertEqual(len(doc['vnindex']),90)
        self.assertEqual(len(doc['vn30']),30)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM ws_universe_membership').fetchone()[0],90)
        self.assertEqual(self.conn.execute('SELECT SUM(in_vn30) FROM ws_universe_membership').fetchone()[0],30)
        self.assertEqual(read_cache(self.root / 'data/ws_universe_cache.json')['as_of'],'2026-11-18')

    def test_failed_rest_uses_cached_list_without_overwriting(self):
        with patch('src.data.neo_universe.time.sleep'):
            refresh_memberships(self.root,self.conn,requester=self.fake_request,
                                now=datetime(2026,11,18,10,50,tzinfo=TZ))
        def fail(*args, **kwargs):
            raise UniverseError('network unavailable')
        data=refresh_memberships(self.root,self.conn,requester=fail,
                                 now=datetime(2026,11,19,10,50,tzinfo=TZ))
        self.assertEqual(len(data['vnindex']),90)
        self.assertEqual(data['as_of'],'2026-11-18')
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM ws_universe_membership').fetchone()[0],90)

    def test_filter_non_st_and_reject_incomplete(self):
        found,pages,total=parse_page({'content':[
            {'symbol':'ABC','stockType':'ST','marketCode':'HOSE'},
            {'symbol':'AAA','stockType':'EF','marketCode':'HOSE'},
            {'symbol':'ZZZ','stockType':'ST','marketCode':'HNX'}],
            'totalPages':1, 'totalElements':3},'VNINDEX')
        self.assertEqual(found,{'ABC'})
        with self.assertRaises(UniverseError):
            validate_universe({'ABC'}, {'ABC'})

    def test_stock_bucket_captures_any_minute_in_five_min_window(self):
        # Default pilot list includes FPT even before authenticated universe refresh.
        obs=datetime(2026,11,18,10,37,32,tzinfo=TZ)
        row=stock_row({'symbol':'FPT','closePrice':47000},obs)
        self.assertEqual(row[2],'2026-11-18T10:35+07:00')


if __name__=='__main__':
    unittest.main()
