import json
import unittest
from unittest.mock import Mock, patch
import requests
from run import BASE, API_BASE, CitiesWeatherData, expected_dates, summarize_city


def response_data(temperatures):
    return {'daily_units': {'temperature_2m_mean': '°C'},
            'daily': {'time': expected_dates('2026-04-22', '2026-04-24'),
                      'temperature_2m_mean': temperatures}}


class WeatherData(unittest.TestCase):
    def setUp(self):
        self.cwd = CitiesWeatherData()
        self.cwd.add_city('Bishkek', 42.8746, 74.5698)
        self.cwd.add_city('Deggendorf', 48.8412, 12.9575)
        self.cwd.add_city('Potsdam', 52.3906, 13.0645)
        self.fixture = BASE / 'data' / 'weather_data.json'

    def test_saved_data_recalculated_and_repeatable(self):
        results = self.cwd.load_from_file(self.fixture)
        self.assertEqual([row['city'] for row in results], ['Bishkek', 'Deggendorf', 'Potsdam'])
        self.assertEqual([row['average_temp'] for row in results], [16.0, 12.0, 10.0])
        self.assertEqual([row['valid_days'] for row in results], [15, 15, 15])
        self.assertEqual(results, self.cwd.load_from_file(self.fixture))

    def test_missing_and_invalid_values(self):
        start, end = '2026-04-22', '2026-04-24'
        result = summarize_city('Example', response_data([5, None, 9]), start, end)
        self.assertEqual((result['average_temp'], result['missing_days'], result['change_temp']), (7, 1, 4))
        for values in ([None, None, None], [5, 6], [5, 'unknown', 9], [5, float('inf'), 9]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                summarize_city('Example', response_data(values), start, end)
        data = response_data([5, 6, 7])
        data['daily']['time'][1] = '2026-04-22'
        with self.assertRaises(ValueError):
            summarize_city('Example', data, start, end)
        self.assertEqual(expected_dates('2026-12-31', '2027-01-02'),
                         ['2026-12-31', '2027-01-01', '2027-01-02'])

    def test_threaded_requests_and_http_error(self):
        records = json.loads(self.fixture.read_text(encoding='utf-8'))
        data_by_city = {row['city']: row['data'] for row in records}
        city_by_lat = {row['lat']: row['name'] for row in self.cwd.city_info()}

        def get(url, params, timeout):
            self.assertEqual(url, API_BASE)
            self.assertEqual(timeout, 10)
            self.assertEqual(params['daily'], 'temperature_2m_mean')
            response = Mock()
            response.json.return_value = data_by_city[city_by_lat[params['latitude']]]
            return response

        with patch('run.requests.get', side_effect=get) as mocked:
            result = self.cwd.fetch_all_weather_threaded()
            self.assertEqual(mocked.call_count, 3)
            self.assertEqual([row['average_temp'] for row in result], [16.0, 12.0, 10.0])
        error_response = Mock()
        error_response.raise_for_status.side_effect = requests.HTTPError('503')
        with patch('run.requests.get', return_value=error_response):
            with self.assertRaisesRegex(RuntimeError, '503'):
                self.cwd.fetch_all_weather_threaded()
        self.assertEqual(self.cwd.results, [])


if __name__ == '__main__':
    unittest.main()
