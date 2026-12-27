import unittest
import pandas as pd
from run import BASE, analyse, prepare_data, risk_by_group


class CreditAnalysis(unittest.TestCase):
    def setUp(self):
        self.df = pd.read_csv(BASE / 'data' / 'credit_data_demo.csv')

    def test_demo_totals_and_age_boundaries(self):
        df, summary, tables = analyse(self.df)
        self.assertEqual(summary['rows'], 12)
        self.assertEqual(summary['total_credit_amount'], 78000)
        self.assertEqual(summary['mean_credit_amount'], 6500)
        self.assertEqual(summary['missing_saving_accounts'], 2)
        self.assertEqual(df['Age group'].astype(str).tolist(),
                         ['Young'] * 3 + ['Young Adults'] * 3 + ['Senior'] * 3 + ['Elder'] * 3)
        self.assertEqual(tables['age_summary']['total_credit'].tolist(), [6000, 15000, 24000, 33000])
        self.assertEqual(tables['age_summary']['bad_risk_pct'].tolist(), [33.33, 33.33, 66.67, 33.33])

    def test_percentages_and_unknown_risk(self):
        df, _, tables = analyse(self.df)
        self.assertTrue((tables['purpose_by_gender_pct'].sum().sub(100).abs() < 0.05).all())
        table = risk_by_group(df, 'Saving accounts')
        self.assertEqual(table.loc['Unknown', 'known_risk'], 2)
        self.assertEqual(table.loc['Unknown', 'bad_risk_pct'], 50)
        df.loc[df['Saving accounts'].isna(), 'Risk'] = pd.NA
        table = risk_by_group(df, 'Saving accounts')
        self.assertEqual(table.loc['Unknown', 'unknown_risk'], 2)
        self.assertTrue(pd.isna(table.loc['Unknown', 'bad_risk_pct']))

    def test_invalid_values(self):
        for column, value in [('Age', 18), ('Job', 4), ('Credit amount', -1), ('Duration', 1.5), ('Risk', 'other')]:
            with self.subTest(column=column):
                df = self.df.astype({column: 'object'})
                df.loc[0, column] = value
                with self.assertRaises(ValueError):
                    prepare_data(df)


if __name__ == '__main__':
    unittest.main()
