import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from src.analytics.ws_breadth_analysis import (
    ad_difference, breadth_ratio, intraday_alignment, multi_session_divergence,
)
from src.data.ws_collector import load_stocks, index_row, stock_row, TZ


class FinancialLogicTests(unittest.TestCase):
    def test_breadth_ratio(self):
        self.assertAlmostEqual(breadth_ratio(61, 176), 61 / 237 * 100)
        self.assertIsNone(breadth_ratio(0, 0))
        self.assertIsNone(breadth_ratio(-2, 10))
        self.assertIsNone(breadth_ratio('nan', 2))

    def test_ad(self):
        self.assertEqual(ad_difference(61, 176), -115)
        self.assertIsNone(ad_difference(None, 3))

    def test_intraday_mismatch(self):
        self.assertEqual(intraday_alignment(0.1, 2, 4)[0], 'lech_pha')
        self.assertEqual(intraday_alignment(-0.2, 4, 2)[0], 'lech_pha')
        self.assertEqual(intraday_alignment(-0.2, 2, 4)[0], 'dong_thuan')
        self.assertEqual(intraday_alignment(0, 2, 4)[0], 'trung_tinh')

    def test_multiday_requires_unique_dates(self):
        points = [dict(trading_date='2026-11-18', index_value=100, breadth_ratio=40)] * 5
        self.assertEqual(multi_session_divergence(points)['status'], 'chua_du_phien')

    def test_multiday_divergence(self):
        data = [dict(trading_date=f'2026-11-{i:02d}', index_value=100+i, breadth_ratio=65-2*i)
                for i in range(16, 21)]
        result = multi_session_divergence(data)
        self.assertEqual(result['status'], 'phan_ky_diem_dau_cuoi')
        self.assertEqual(result['sessions'], 5)

    def test_multiday_agreement(self):
        data = [dict(trading_date=f'2026-11-{i:02d}', index_value=100+i, breadth_ratio=40+i)
                for i in range(16, 21)]
        self.assertEqual(multi_session_divergence(data)['status'], 'chua_thay_phan_ky_diem_dau_cuoi')

    def test_watchlist_from_official_30(self):
        path = Path('config/vn30_symbols.txt')
        if not path.exists():
            self.skipTest('Only run against upgrade payload root')
        stocks = load_stocks(path)
        self.assertEqual(len(stocks), 30)
        self.assertTrue({'FPT', 'HPG', 'VPB', 'MCH', 'TCX', 'VPL'}.issubset(set(stocks)))
        self.assertNotIn('PLX', stocks)
        self.assertNotIn('TPB', stocks)

    def test_watchlist_deduplicates(self):
        with TemporaryDirectory() as d:
            p = Path(d) / 'stocks.txt'
            p.write_text('FPT\nHPG\nFPT # repeat\nVPB\n', encoding='utf-8')
            self.assertEqual(load_stocks(p), ('FPT', 'HPG', 'VPB'))

    def test_source_date_not_fabricated(self):
        now = datetime(2026, 11, 18, 9, 50, tzinfo=TZ)
        row = index_row(dict(dateString='2026-11-18', indexTime='09:32:00',
                             indexCode='VNINDEX', indexValue='1712.76', advances=61, declines=176), now)
        self.assertEqual(row[1], '2026-11-18')
        self.assertIsNone(index_row(dict(dateString='2026-11-17', indexTime='09:32:00',
                         indexCode='VNINDEX', indexValue='1712.76', advances=61, declines=176), now))
        stock = stock_row(dict(symbol='FPT', closePrice=47000), now)
        self.assertEqual(stock[3], '2026-11-18T09:50:00+07:00')


if __name__ == '__main__':
    unittest.main()
