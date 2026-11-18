import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from src.data.ws_collector import (
    TZ, Storage, as_count, as_number, index_row, in_collecting_window,
    stock_row,
)


def sample_index(clock='09:32:00', index_value='1712.76'):
    return dict(dateString='2026-11-18', indexTime=clock,
                indexCode='VNINDEX', indexValue=index_value,
                indexChange=-13.96, indexPercentChange=-0.81,
                advances=61, declines=176, noChange=42,
                totalVolume=38723808, totalValue=918310605264,
                marketStatus='LO')


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.clock = datetime(2026, 11, 18, 9, 32, 13, tzinfo=TZ)
        self.temp = tempfile.TemporaryDirectory()
        self.storage = Storage(Path(self.temp.name) / 'db.sqlite3')

    def tearDown(self):
        self.storage.close()
        self.temp.cleanup()

    def test_market_date_from_source(self):
        row = index_row(sample_index(), self.clock)
        self.assertEqual(row[1], '2026-11-18')
        self.assertEqual(row[2], '2026-11-18T09:32+07:00')
        self.assertEqual(row[3], '2026-11-18T09:32:00+07:00')
        self.assertEqual((row[8], row[9]), (61,176))
        self.assertIsNone(index_row(sample_index(), datetime(2026,11,19,9,32,tzinfo=TZ)))

    def test_stock_observation_has_no_fabricated_source_time(self):
        row = stock_row(dict(symbol='FPT', closePrice=47250.0), self.clock)
        self.assertEqual(row[1], '2026-11-18')
        self.assertEqual(row[3], '2026-11-18T09:32:13+07:00')

    def test_upsert_keeps_latest_source_time(self):
        with patch('src.data.ws_collector.now_vn',return_value=self.clock):
            self.assertTrue(self.storage.accept(2, sample_index('09:32:10', '1710')))
            self.assertTrue(self.storage.accept(2, sample_index('09:32:20', '1715')))
            self.storage.flush()
            self.assertEqual(self.storage.conn.execute('SELECT COUNT(*) FROM ws_index_snapshots').fetchone()[0],1)
            self.assertEqual(self.storage.conn.execute('SELECT index_value FROM ws_index_snapshots').fetchone()[0],1715.0)
            self.assertTrue(self.storage.accept(2, sample_index('09:32:05', '1701')))
            self.storage.flush()
            self.assertEqual(self.storage.conn.execute('SELECT index_value FROM ws_index_snapshots').fetchone()[0],1715.0)

    def test_duplicate_sessions(self):
        with patch('src.data.ws_collector.now_vn',return_value=self.clock):
            session = {'marketCode':'HOSE','marketStatus':'LO','time':'2026-11-18T09:15:00'}
            for _ in range(3):
                self.storage.accept(26, session)
                self.storage.flush()
            self.assertEqual(self.storage.conn.execute('SELECT COUNT(*) FROM ws_market_sessions').fetchone()[0],1)

    def test_invalid_numbers_and_market_hours(self):
        self.assertIsNone(as_number('NaN'))
        self.assertIsNone(as_count(-1))
        self.assertTrue(in_collecting_window(datetime(2026,11,18,9,30,tzinfo=TZ)))
        self.assertFalse(in_collecting_window(datetime(2026,11,18,16,tzinfo=TZ)))
        self.assertFalse(in_collecting_window(datetime(2026,11,21,9,30,tzinfo=TZ)))


if __name__ == '__main__':
    unittest.main()
