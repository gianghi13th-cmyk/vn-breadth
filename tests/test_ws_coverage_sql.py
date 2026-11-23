"""End-to-end SQLite aggregation agrees with persisted-minute analytics and PDF."""
from datetime import datetime, timedelta
from sqlite3 import connect
from unittest import TestCase

from src.analytics.ws_coverage_sql import DAILY_COVERAGE_SQL, PER_INDEX_COVERAGE_SQL
from src.analytics.ws_deep_analysis import quality_by_index
from src.analytics.ws_breadth_analysis import session_is_well_covered
from src.analytics.ws_product_features import market_minutes


class CoverageSQLTests(TestCase):
    def test_source_minute_coverage_matches_python_and_not_lunch_counts(self):
        db=connect(":memory:")
        self.addCleanup(db.close)
        db.execute("""CREATE TABLE ws_index_snapshots (
            trading_date TEXT, index_code TEXT, minute_bucket TEXT, received_at TEXT
        )""")
        date="2026-11-23"
        source=[]
        for index in ("VNINDEX","VN30"):
            morning=datetime.fromisoformat(date+"T09:00+07:00")
            for i in range(150):
                ts=(morning+timedelta(minutes=i)).isoformat(timespec="minutes")
                source.append((date,index,ts,ts))
            for minute in range(31,60):
                ts=f"{date}T11:{minute:02d}+07:00"
                source.append((date,index,ts,ts))
            for hour in (12,):
                for minute in range(60):
                    ts=f"{date}T{hour:02d}:{minute:02d}+07:00"
                    source.append((date,index,ts,ts))
            close=f"{date}T15:05+07:00"
            source.append((date,index,close,close))
        db.executemany("INSERT INTO ws_index_snapshots VALUES (?,?,?,?)",source)
        daily=[dict(zip([x[0] for x in db.execute(DAILY_COVERAGE_SQL).description], row))
               for row in db.execute(DAILY_COVERAGE_SQL).fetchall()]
        self.assertEqual(daily[0]["indices"],2)
        self.assertEqual(daily[0]["covered_indices"],2)
        self.assertEqual(daily[0]["stored_rows"],2*(151+89))
        found=db.execute(PER_INDEX_COVERAGE_SQL).fetchall()
        self.assertEqual(len(found),2)
        for record in found:
            _,index,stored,eligible,first,last,_=record
            self.assertEqual(stored,240)
            self.assertEqual(eligible,151)
            self.assertTrue(session_is_well_covered({
                "snapshot_count":eligible,"first_minute":first,"last_minute":last
            }))
            rows=[{"trading_date":d,"index_code":c,"minute_bucket":minute,"received_at":received}
                  for d,c,minute,received in source if c==index]
            self.assertEqual(len(market_minutes(rows)), eligible)
            quality=quality_by_index(rows,date)[0 if index=="VNINDEX" else 1]
            self.assertEqual(quality["snapshots"],eligible)
            self.assertEqual(quality["excluded_rows"],89)

    def test_lunch_only_observations_do_not_qualify(self):
        db=connect(":memory:")
        self.addCleanup(db.close)
        db.execute("""CREATE TABLE ws_index_snapshots (
            trading_date TEXT,index_code TEXT,minute_bucket TEXT,received_at TEXT
        )""")
        for code in ("VNINDEX","VN30"):
            for minute in range(60):
                stamp=f"2026-11-23T12:{minute:02d}+07:00"
                db.execute("INSERT INTO ws_index_snapshots VALUES (?,?,?,?)",
                           ("2026-11-23",code,stamp,stamp))
        per=db.execute(PER_INDEX_COVERAGE_SQL).fetchall()
        self.assertTrue(all(r[3]==0 for r in per))
        day=db.execute(DAILY_COVERAGE_SQL).fetchone()
        self.assertEqual(day[3],0)
