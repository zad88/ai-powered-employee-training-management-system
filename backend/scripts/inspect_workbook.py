import pandas as pd
from pathlib import Path

file_path = Path(r"C:\Users\ZAD MAHMOUD\Downloads\Skill Matrix.xlsx")
xls = pd.ExcelFile(file_path)

print("SHEET NAMES AND SAMPLE DATA")
print("=" * 80)

for sheet_name in xls.sheet_names:
    print(f"\n{sheet_name}:")
    print("-" * 80)
    df = pd.read_excel(file_path, sheet_name=sheet_name, nrows=5)
    print(f"Columns: {df.columns.tolist()}")
    print(f"Shape: {df.shape}")
    print("\nFirst few rows:")
    print(df.head(3).to_string())
    print()
