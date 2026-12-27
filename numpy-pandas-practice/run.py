"""Descriptive credit data analysis on a small fictional dataset."""
from pathlib import Path
import json

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
NUMERIC = ['Age', 'Job', 'Credit amount', 'Duration']
CATEGORICAL = ['Gender', 'Housing', 'Saving accounts', 'Checking account', 'Purpose', 'Risk']
AGE_GROUPS = ['Young', 'Young Adults', 'Senior', 'Elder']


def prepare_data(df):
    df = df[NUMERIC + CATEGORICAL].copy()
    if df.empty:
        raise ValueError('The credit table is empty.')
    # Проверяем численные данные перед подсчётом средних и сумм.
    df[NUMERIC] = df[NUMERIC].apply(pd.to_numeric, errors='raise')
    if not np.isfinite(df[NUMERIC].to_numpy(dtype=float)).all():
        raise ValueError('Numeric values must be finite and present.')
    if (df['Age'] % 1 != 0).any() or not df['Age'].between(19, 120).all():
        raise ValueError('Age must be a whole number between 19 and 120.')
    if not df['Job'].isin([0, 1, 2, 3]).all():
        raise ValueError('Job must be one of the recorded codes 0 to 3.')
    if (df['Credit amount'] <= 0).any() or (df['Duration'] <= 0).any() or (df['Duration'] % 1 != 0).any():
        raise ValueError('Credit amounts and whole-month durations must be positive.')
    for column in CATEGORICAL:
        df[column] = df[column].astype('string').str.strip().replace('', pd.NA)
    df['Risk'] = df['Risk'].str.lower()
    if not df['Risk'].dropna().isin(['good', 'bad']).all():
        raise ValueError('Risk must be good, bad or missing.')
    df['Age group'] = pd.cut(df['Age'], bins=[18, 29, 40, 55, 120], labels=AGE_GROUPS)
    return df


def risk_by_group(df, column):
    # Доля bad рассчитывается среди известных Risk внутри каждой группы.
    group = df[column].astype('string').fillna('Unknown')
    table = pd.crosstab(group, df['Risk']).reindex(columns=['good', 'bad'], fill_value=0)
    total = group.value_counts().sort_index()
    table = table.reindex(total.index, fill_value=0)
    table['known_risk'] = table['good'] + table['bad']
    table['unknown_risk'] = total - table['known_risk']
    table['bad_risk_pct'] = (100 * table['bad'] / table['known_risk'].replace(0, np.nan)).round(2)
    return table


def analyse(df):
    df = prepare_data(df)
    summary = {
        'synthetic_data': True,
        'rows': len(df),
        'numeric_columns': len(NUMERIC),
        'categorical_columns': len(CATEGORICAL),
        'mean_age': round(float(df['Age'].mean()), 2),
        'mean_credit_amount': round(float(df['Credit amount'].mean()), 2),
        'total_credit_amount': round(float(df['Credit amount'].sum()), 2),
        'missing_saving_accounts': int(df['Saving accounts'].isna().sum()),
        'known_risk': int(df['Risk'].notna().sum())
    }

    gender = df['Gender'].fillna('Unknown')
    purpose = df['Purpose'].fillna('Unknown')
    gender_summary = df.groupby(gender).agg(customers=('Age', 'size'), average_age=('Age', 'mean')).round(2)
    # Сравниваем доли целей внутри каждого пола, а не размеры выборок.
    purpose_by_gender = pd.crosstab(purpose, gender, normalize='columns').mul(100).round(2)
    groups = df.groupby('Age group', observed=True)
    age_summary = groups.agg(customers=('Age', 'size'), total_credit=('Credit amount', 'sum'))
    age_summary['job_code_0'] = groups['Job'].apply(lambda x: (x == 0).sum())
    age_risk = risk_by_group(df, 'Age group')
    age_summary = age_summary.join(age_risk[['known_risk', 'unknown_risk', 'bad_risk_pct']])
    tables = {
        'gender_summary': gender_summary,
        'purpose_by_gender_pct': purpose_by_gender,
        'age_summary': age_summary,
        'purpose_by_age': pd.crosstab(df['Age group'], purpose),
        'risk_by_savings': risk_by_group(df, 'Saving accounts'),
        'risk_by_purpose': risk_by_group(df, 'Purpose')
    }
    return df, summary, tables


def main():
    df = pd.read_csv(BASE / 'data' / 'credit_data_demo.csv')
    df, summary, tables = analyse(df)
    out = BASE / 'outputs'
    out.mkdir(exist_ok=True)
    (out / 'metrics.json').write_text(json.dumps(summary, indent=2, allow_nan=False), encoding='utf-8')
    for name, table in tables.items():
        table.to_csv(out / f'{name}.csv', na_rep='')
    # Две гистограммы с одинаковыми интервалами для сравнения.
    fig, axes = plt.subplots(1, 2, figsize=(9, 4), sharey=True)
    bins = np.arange(15, 126, 10)
    for gender, ax in zip(['female', 'male'], axes):
        ax.hist(df[df['Gender'] == gender]['Age'], bins=bins, color='#397f99', edgecolor='white')
        ax.set(title=gender.capitalize(), xlabel='Age', ylabel='Customers')
    fig.suptitle('Age distribution (fictional credit data)')
    fig.tight_layout()
    fig.savefig(out / 'age_histograms.png', dpi=140)
    plt.close(fig)
    print(json.dumps(summary, indent=2))
    print(tables['age_summary'].to_string())


if __name__ == '__main__':
    main()
