import openpyxl
import sys

files = [
    r'C:\Users\ZAD MAHMOUD\Downloads\Training Catalog 2025 - All Staff.xlsx',
    r'C:\Users\ZAD MAHMOUD\Downloads\Skill Matrix.xlsx',
    r'C:\Users\ZAD MAHMOUD\Downloads\Training Management 2025 - Managers Only.xlsx'
]

for filepath in files:
    try:
        wb = openpyxl.load_workbook(filepath)
        fname = filepath.split('\\')[-1]
        print(f'\n📄 FILE: {fname}')
        print('=' * 70)
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows = ws.max_row
            cols = ws.max_column
            print(f'  Sheet: "{sheet_name}" | Rows: {rows} | Columns: {cols}')
            if rows > 0:
                headers = []
                for cell in ws[1]:
                    if cell.value:
                        headers.append(str(cell.value))
                if headers:
                    print(f'    Columns: {headers[:8]}')
                    if len(headers) > 8:
                        print(f'             ... and {len(headers)-8} more')
                    print(f'    Sample row 2: {[ws.cell(2, i).value for i in range(1, min(5, cols+1))]}')
    except Exception as e:
        print(f'Error reading {filepath.split(chr(92))[-1]}: {str(e)[:60]}')
