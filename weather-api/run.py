"""Collect and compare daily mean temperatures for three cities."""
from pathlib import Path
from datetime import date, timedelta
from threading import Thread, Lock
import argparse
import csv
import json
import math

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import requests

BASE = Path(__file__).resolve().parent
API_BASE = 'https://archive-api.open-meteo.com/v1/archive'
START_DATE = '2026-04-22'
END_DATE = '2026-05-06'


def expected_dates(start_date, end_date):
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    if start > end:
        raise ValueError('Start date must be before or equal to end date.')
    return [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]


def summarize_city(city, data, start_date, end_date):
    if data.get('error') or 'daily' not in data:
        raise ValueError(f'{city}: no daily data in response.')
    if data.get('daily_units', {}).get('temperature_2m_mean') != '°C':
        raise ValueError(f'{city}: expected temperature in Celsius.')
    dates = data['daily'].get('time')
    temperatures = data['daily'].get('temperature_2m_mean')
    if dates != expected_dates(start_date, end_date):
        raise ValueError(f'{city}: response dates do not match the requested period.')
    if not isinstance(temperatures, list) or len(temperatures) != len(dates):
        raise ValueError(f'{city}: temperatures and dates have different lengths.')
    values = []
    for value in temperatures:
        if value is not None:
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f'{city}: invalid temperature value.')
            values.append(value)
    if not values:
        raise ValueError(f'{city}: no valid temperatures.')
    return {
        'city': city,
        'average_temp': round(sum(values) / len(values), 2),
        'valid_days': len(values),
        'missing_days': len(dates) - len(values),
        'change_temp': round(values[-1] - values[0], 2) if len(values) > 1 else None,
        'data': data
    }


class CitiesWeatherData:
    def __init__(self, start_date=START_DATE, end_date=END_DATE):
        expected_dates(start_date, end_date)
        self.cities = []
        self.start_date = start_date
        self.end_date = end_date
        self.results = []
        self.lock = Lock()

    def add_city(self, city, lat, lon):
        if any(c['name'] == city for c in self.cities):
            raise ValueError(f'City already added: {city}')
        self.cities.append({'name': city, 'lat': lat, 'lon': lon})

    def city_info(self):
        return self.cities

    def fetch_weather_for_city(self, city, lat, lon):
        params = {
            'latitude': lat,
            'longitude': lon,
            'start_date': self.start_date,
            'end_date': self.end_date,
            'daily': 'temperature_2m_mean',
            'timezone': 'auto'
        }
        response = requests.get(API_BASE, params=params, timeout=10)
        response.raise_for_status()
        return summarize_city(city, response.json(), self.start_date, self.end_date)

    def fetch_all_weather_threaded(self):
        self.results = []
        results = []
        errors = []

        def fetch(city):
            # Requests run outside the lock. Only the shared lists are protected.
            try:
                result = self.fetch_weather_for_city(city['name'], city['lat'], city['lon'])
                with self.lock:
                    results.append(result)
            except Exception as error:
                with self.lock:
                    errors.append(f"{city['name']}: {error}")

        threads = []
        for city in self.cities:
            t = Thread(target=fetch, args=(city,))
            threads.append(t)
            t.start()
        for t in threads:
            t.join()
        if errors:
            raise RuntimeError('Weather requests failed:\n' + '\n'.join(errors))
        # Keep the original city order even if threads finish in a different order.
        by_city = {result['city']: result for result in results}
        self.results = [by_city[city['name']] for city in self.cities]
        return self.results

    def load_from_file(self, filename):
        self.results = []
        records = json.loads(Path(filename).read_text(encoding='utf-8-sig'))
        by_city = {}
        for row in records:
            city = row['city']
            if city in by_city:
                raise ValueError(f'Duplicate city in JSON: {city}')
            # Recalculate the mean from the daily values, including missing days.
            by_city[city] = summarize_city(city, row['data'], self.start_date, self.end_date)
        if set(by_city) != {city['name'] for city in self.cities}:
            raise ValueError('The fixture does not contain the requested cities.')
        self.results = [by_city[city['name']] for city in self.cities]
        return self.results

    def save_to_file(self, filename):
        if not self.results:
            raise ValueError('Collect weather data before saving it.')
        Path(filename).write_text(json.dumps(self.results, indent=2, allow_nan=False), encoding='utf-8')

    def plots_collected_data(self, filename):
        fig, ax = plt.subplots(figsize=(9, 4.5))
        for result in self.results:
            daily = result['data']['daily']
            dates = [date.fromisoformat(value) for value in daily['time']]
            # A missing day is shown as a gap in the line.
            values = [math.nan if value is None else value for value in daily['temperature_2m_mean']]
            ax.plot(dates, values, marker='o', label=result['city'])
        ax.set(xlabel='Date', ylabel='Mean temperature (°C)', title='Daily mean temperature by city')
        ax.legend()
        fig.autofmt_xdate()
        fig.tight_layout()
        fig.savefig(filename, dpi=140)
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Request the historical data from Open-Meteo.')
    parser.add_argument('--start', default=START_DATE, help='Start date (YYYY-MM-DD)')
    parser.add_argument('--end', default=END_DATE, help='End date (YYYY-MM-DD)')
    args = parser.parse_args()

    cwd = CitiesWeatherData(args.start, args.end)
    cwd.add_city('Bishkek', 42.8746, 74.5698)
    cwd.add_city('Deggendorf', 48.8412, 12.9575)
    cwd.add_city('Potsdam', 52.3906, 13.0645)
    if args.live:
        cwd.fetch_all_weather_threaded()
        out = BASE / 'outputs' / 'live'
    else:
        cwd.load_from_file(BASE / 'data' / 'weather_data.json')
        out = BASE / 'outputs'

    out.mkdir(exist_ok=True, parents=True)
    cwd.save_to_file(out / 'weather_data.json')
    cwd.plots_collected_data(out / 'daily_temperatures.png')
    columns = ['city', 'average_temp', 'valid_days', 'missing_days', 'change_temp']
    with (out / 'summary.csv').open('w', encoding='utf-8', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=columns, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(cwd.results)
    print(f"Source: {'Open-Meteo archive API' if args.live else 'synthetic offline example'}")
    for row in cwd.results:
        print(f"{row['city']}: {row['average_temp']:.2f} C ({row['valid_days']} days, {row['missing_days']} missing)")


if __name__ == '__main__':
    main()
