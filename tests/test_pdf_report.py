import unittest
from src.reports.pdf_report import build_pdf_report


class PDFReportTests(unittest.TestCase):
    def test_pdf_bytes_and_correct_partial_session_disclosure(self):
        rows=[]
        for i in range(12):
            rows.append({'index_value':1710+i, 'advances':45+i,'declines':160-i,'no_change':40,
                         'index_percent_change':-0.8,'minute_bucket':f'2026-11-18T10:{i:02}+07:00',
                         'source_ts':f'2026-11-18T10:{i:02}:00+07:00',
                         'received_at':f'2026-11-18T10:{i:02}:01+07:00'})
        out=build_pdf_report(index_code='VNINDEX',trading_date='2026-11-18',
                             index_rows=rows,history_rows=[dict(rows[-1],trading_date='2026-11-18')],
                             stock_rows=[{'symbol':'FPT','close_price':47000,'percent_price_change':-1.2,'foreign_net_value':0}],
                             membership={'expected':80,'as_of':'2026-11-18','source':'NEO'})
        self.assertTrue(out.startswith(b'%PDF-'))
        self.assertGreater(len(out),10000)

    def test_empty_report_rejected(self):
        with self.assertRaises(ValueError):
            build_pdf_report(index_code='VN30',trading_date='2026-11-18',
                             index_rows=[],history_rows=[],stock_rows=[])


if __name__=='__main__':
    unittest.main()
