"""Parse fictional local HTML examples using the original coursework selectors."""
from pathlib import Path
from contextlib import closing
from urllib.parse import urljoin
import json
import re
import sqlite3
import tempfile

import pandas as pd
from bs4 import BeautifulSoup

BASE = Path(__file__).resolve().parent
FIXTURE_URL = 'https://example.invalid/'
COLUMNS = {
    'games': ['title', 'year', 'genre', 'platform', 'user_rating', 'critic_rating', 'img', 'played'],
    'movies': ['name', 'year', 'rating', 'img', 'watched', 'watched_date'],
    'apartments': ['rooms', 'area_m2', 'floor', 'address', 'price_usd', 'price_kgs']
}


def text(element, selector):
    node = element.select_one(selector)
    if node is None:
        return None
    return ' '.join(node.get_text(' ', strip=True).split()) or None


def image_url(element, selector):
    node = element.select_one(selector)
    src = node.get('src') if node is not None else None
    return urljoin(FIXTURE_URL, src) if src else None


def rating(value, maximum):
    if value is None:
        return None
    try:
        result = float(value.replace(',', '.'))
    except ValueError:
        return None
    return result if 0 <= result <= maximum else None


def parse_games(html):
    soup = BeautifulSoup(html, 'html.parser')
    games = soup.select('div.content_list_item.games_list_item')
    if not games:
        raise ValueError('No game cards found with the historical selector.')
    rows = []
    issues = []
    for i, game in enumerate(games, start=1):
        caption = text(game, '.field.ft_caption.f_title') or ''
        match = re.fullmatch(r'(.+?)\s*\((\d{4})\)', caption)
        if not match or not match.group(1).strip():
            issues.append(f'Game card {i}: missing title or year')
            continue
        genre = text(game, '.field.ft_listbitmask.f_genre')
        platform = text(game, '.field.ft_listbitmask.f_platform')
        row = {
            'title': match.group(1).strip(),
            'year': int(match.group(2)),
            'genre': ' '.join(genre.replace('/', ' ').replace('(RPG)', '').lower().split()) if genre else None,
            'platform': platform.lower() if platform else None,
            'user_rating': rating(text(game, '.rating_info_score'), 10),
            'critic_rating': rating(text(game, '.critics_info_score'), 100),
            'img': image_url(game, '.photo img'),
            'played': 0
        }
        rows.append(row)
    return rows, issues


def parse_movies(html):
    soup = BeautifulSoup(html, 'html.parser')
    movies = soup.select('tbody.lister-list tr')
    if not movies:
        raise ValueError('No movie rows found with the historical selector.')
    rows = []
    issues = []
    for i, movie in enumerate(movies, start=1):
        title = text(movie, 'td.titleColumn a')
        year = re.fullmatch(r'\((\d{4})\)', text(movie, 'td.titleColumn span') or '')
        if not title or not year:
            issues.append(f'Movie row {i}: missing title or year')
            continue
        rows.append({'name': title, 'year': int(year.group(1)),
                     'rating': rating(text(movie, 'td.ratingColumn strong'), 10),
                     'img': image_url(movie, 'td.posterColumn img'),
                     'watched': 0, 'watched_date': None})
    return rows, issues


def parse_price(value):
    if not value:
        return None
    value = re.sub(r'\$|USD|KGS|сом', '', value, flags=re.IGNORECASE)
    value = re.sub(r'\s+', '', value)
    if not re.fullmatch(r'(?:\d+|\d{1,3}(?:[,.]\d{3})+)', value):
        return None
    result = int(value.replace(',', '').replace('.', ''))
    return result if result > 0 else None


def parse_apartments(html):
    soup = BeautifulSoup(html, 'html.parser')
    apartments = soup.select('div.right-info')
    if not apartments:
        raise ValueError('No apartment cards found with the historical selector.')
    rows = []
    issues = []
    for i, apartment in enumerate(apartments, start=1):
        title = text(apartment, 'p.title') or ''
        rooms = re.search(r'(\d+)\s*[-–]?\s*комн', title, re.IGNORECASE)
        area = re.search(r'(\d+(?:[,.]\d+)?)\s*м(?:2|²)', title, re.IGNORECASE)
        floor = re.search(r'(\d+)\s*(?:/\s*\d+\s*)?этаж', title, re.IGNORECASE)
        address = text(apartment, 'div.address')
        usd = parse_price(text(apartment, 'div.price'))
        kgs = parse_price(text(apartment, 'div.price-addition'))
        if not all([rooms, area, floor, address, usd, kgs]):
            issues.append(f'Apartment card {i}: missing or invalid required field')
            continue
        number_of_rooms = int(rooms.group(1))
        area_m2 = float(area.group(1).replace(',', '.'))
        if number_of_rooms <= 0 or area_m2 <= 0:
            issues.append(f'Apartment card {i}: rooms and area must be positive')
            continue
        rows.append({'rooms': number_of_rooms, 'area_m2': area_m2, 'floor': int(floor.group(1)),
                     'address': address, 'price_usd': usd, 'price_kgs': kgs})
    return rows, issues


def deduplicate(rows, columns):
    seen = set()
    result = []
    for row in rows:
        key = tuple(row[col].casefold() if isinstance(row[col], str) else row[col] for col in columns)
        if key not in seen:
            seen.add(key)
            result.append(row)
    return result


def collect_data(fixtures):
    fixtures = Path(fixtures)
    sources = [
        ('games', sorted(fixtures.glob('games_page_*.html')), parse_games, ['title', 'year', 'platform']),
        ('movies', [fixtures / 'movies.html'], parse_movies, ['name', 'year']),
        ('apartments', [fixtures / 'apartments.html'], parse_apartments, COLUMNS['apartments'])
    ]
    tables = {}
    report = {'source': 'fictional local HTML fixtures', 'live_requests': False, 'datasets': {}}
    for name, files, parser, key in sources:
        if not files:
            raise ValueError(f'No input pages for {name}.')
        rows = []
        issues = []
        for file in files:
            page_rows, page_issues = parser(file.read_text(encoding='utf-8-sig'))
            rows.extend(page_rows)
            issues.extend(f'{file.name}: {issue}' for issue in page_issues)
        unique_rows = deduplicate(rows, key)
        if not unique_rows:
            raise ValueError(f'No valid records for {name}; existing outputs are preserved.')
        df = pd.DataFrame(unique_rows, columns=COLUMNS[name])
        df.insert(0, 'id', range(1, len(df) + 1))
        # Missing optional fields stay missing, rather than producing shifted columns.
        tables[name] = df
        report['datasets'][name] = {'pages': len(files), 'cards': len(rows) + len(issues),
                                    'rejected': len(issues), 'duplicates_removed': len(rows) - len(unique_rows),
                                    'exported': len(df), 'issues': issues}
    return tables, report


def write_outputs(tables, report, out):
    out = Path(out)
    out.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        tmp = Path(tmp)
        with closing(sqlite3.connect(tmp / 'catalog.db')) as conn:
            with conn:
                conn.executescript('''
                    CREATE TABLE games(id INTEGER PRIMARY KEY, title TEXT NOT NULL, year INTEGER NOT NULL,
                        genre TEXT, platform TEXT, user_rating REAL, critic_rating REAL, img TEXT, played INTEGER NOT NULL);
                    CREATE TABLE movies(id INTEGER PRIMARY KEY, name TEXT NOT NULL, year INTEGER NOT NULL,
                        rating REAL, img TEXT, watched INTEGER NOT NULL, watched_date TEXT);
                    CREATE TABLE apartments(id INTEGER PRIMARY KEY, rooms INTEGER NOT NULL, area_m2 REAL NOT NULL,
                        floor INTEGER NOT NULL, address TEXT NOT NULL, price_usd INTEGER NOT NULL, price_kgs INTEGER NOT NULL);
                ''')
                for name, df in tables.items():
                    df.to_csv(tmp / f'{name}.csv', index=False, na_rep='')
                    columns = ['id'] + COLUMNS[name]
                    sql = f"INSERT INTO {name}({', '.join(columns)}) VALUES({', '.join(['?'] * len(columns))})"
                    values = df[columns].astype(object).where(pd.notna(df[columns]), None)
                    conn.executemany(sql, values.itertuples(index=False, name=None))
                    count = conn.execute(f'SELECT COUNT(*) FROM {name}').fetchone()[0]
                    if count != len(df):
                        raise ValueError(f'Unexpected database count for {name}.')
            if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('Database integrity check failed.')
        report['database_integrity'] = 'ok'
        (tmp / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
        for file in tmp.iterdir():
            file.replace(out / file.name)


def main():
    tables, report = collect_data(BASE / 'fixtures')
    write_outputs(tables, report, BASE / 'outputs')
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
