from pathlib import Path
from contextlib import closing
import sqlite3
import tempfile
import unittest
import pandas as pd
from run import BASE, collect_data, write_outputs, parse_games, parse_movies, parse_apartments, parse_price


class ScrapingChecks(unittest.TestCase):
    def test_games_pages_and_optional_ratings(self):
        tables, report = collect_data(BASE / 'fixtures')
        games = tables['games']
        self.assertEqual(games['title'].tolist(), ['Star Harbor', 'Clockwork Vale', 'Moon Archive'])
        self.assertEqual(games['year'].tolist(), [2018, 2020, 2022])
        self.assertTrue(pd.isna(games.loc[1, 'user_rating']))
        self.assertTrue(pd.isna(games.loc[2, 'critic_rating']))
        self.assertEqual(games.loc[2, 'user_rating'], 8.5)
        self.assertEqual(games.loc[0, 'img'], 'https://example.invalid/images/fake-star.jpg')
        self.assertEqual(report['datasets']['games']['duplicates_removed'], 1)
        self.assertEqual(report['datasets']['games']['rejected'], 2)

    def test_movies(self):
        tables, report = collect_data(BASE / 'fixtures')
        movies = tables['movies']
        self.assertEqual(movies['name'].tolist(), ['Northern Lantern', 'River Atlas'])
        self.assertTrue(pd.isna(movies.loc[1, 'rating']))
        self.assertEqual(report['datasets']['movies']['rejected'], 1)

    def test_apartment_fields(self):
        tables, report = collect_data(BASE / 'fixtures')
        a = tables['apartments']
        self.assertEqual(len(a), 10)
        self.assertEqual((a.loc[1, 'rooms'], a.loc[1, 'area_m2'], a.loc[1, 'floor']), (2, 56, 2))
        self.assertEqual(a.loc[2, 'area_m2'], 62.5)
        self.assertEqual(a.loc[3, 'floor'], 5)
        self.assertEqual(a.loc[6, 'floor'], 0)
        self.assertEqual((a.loc[1, 'price_usd'], a.loc[1, 'price_kgs']), (42000, 3738000))
        self.assertEqual(report['datasets']['apartments']['duplicates_removed'], 1)
        self.assertEqual(report['datasets']['apartments']['rejected'], 1)

    def test_broken_layout_and_invalid_prices(self):
        for parser in [parse_games, parse_movies, parse_apartments]:
            with self.subTest(parser=parser), self.assertRaises(ValueError):
                parser('<html><body>No cards</body></html>')
        self.assertEqual(parse_price('82\u202f000 $'), 82000)
        self.assertEqual(parse_price('3,561,432 сом'), 3561432)
        self.assertIsNone(parse_price('On request'))
        self.assertIsNone(parse_price('-100 $'))

    def test_database_and_rerun(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            tables, report = collect_data(BASE / 'fixtures')
            write_outputs(tables, report, out)
            csvs = {name: (out / f'{name}.csv').read_bytes() for name in tables}
            write_outputs(*collect_data(BASE / 'fixtures'), out)
            for name in tables:
                self.assertEqual((out / f'{name}.csv').read_bytes(), csvs[name])
            with closing(sqlite3.connect(out / 'catalog.db')) as conn:
                self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
                for name, df in tables.items():
                    self.assertEqual(conn.execute(f'SELECT COUNT(*) FROM {name}').fetchone()[0], len(df))
                self.assertIsNone(conn.execute("SELECT user_rating FROM games WHERE title = 'Clockwork Vale'").fetchone()[0])
                self.assertEqual(conn.execute('SELECT SUM(played) FROM games').fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
