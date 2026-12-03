#!/usr/bin/env python
# -*- coding: utf-8 -*-
import sys
import os
import io

# Set UTF-8 encoding for output
if sys.platform == 'win32':
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
    sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')

import pandas as pd
import warnings
warnings.filterwarnings('ignore')

os.chdir(r'C:\Users\ZAD MAHMOUD\Downloads')

files = [
    'Training Catalog 2025 - All Staff.xlsx',
    'Skill Matrix.xlsx',
    'Training Management 2025 - Managers Only.xlsx'
]

for fname in files:
    try:
        print(f'\n--- {fname} ---')
        xl_file = pd.ExcelFile(fname)
        for sheet in xl_file.sheet_names:
            df = pd.read_excel(fname, sheet_name=sheet)
            print(f'  Sheet: {sheet} | {len(df)} rows x {len(df.columns)} cols')
            cols = list(df.columns)
            print(f'    Columns: {cols[:6]}')
            if len(cols) > 6:
                print(f'    ... and {len(cols)-6} more')
            # Print first row sample
            if len(df) > 0:
                first_row = df.iloc[0].to_dict()
                sample = {k: str(v)[:30] for k, v in list(first_row.items())[:3]}
                print(f'    Sample: {sample}')
    except Exception as e:
        print(f'Error: {str(e)[:100]}')
