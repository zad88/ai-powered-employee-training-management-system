# Excel Import System - Quick Start Guide

## 🚀 Get Started in 2 Minutes

### Option 1: Command Line (Fastest)

```bash
# Navigate to project
cd backend

# Run import
python scripts/import_excel_data.py

# Check the output summary and log file
```

**Expected Output:**
```
======================================================================
EXCEL IMPORT SUMMARY
======================================================================

Duration: 12.34 seconds
Log file: logs/excel_import_20261203_211752.log

IMPORT STATISTICS:
  Courses:        45 imported |  932 skipped
  Skills:         26 imported |    0 skipped
  Employees:     115 imported |    0 skipped
  Assessments:    50 imported |    0 failed

======================================================================
```

### Option 2: REST API

```bash
# Health check
curl -X GET "http://localhost:8000/api/import/health" \
  -H "Authorization: Bearer YOUR_TOKEN"

# Import files
curl -X POST "http://localhost:8000/api/import/excel" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -F "files=@Training Catalog 2025 - All Staff.xlsx" \
  -F "files=@Skill Matrix.xlsx" \
  -F "files=@Training Management 2025 - Managers Only.xlsx"
```

---

## 📁 File Requirements

Place these files in `C:\Users\<USERNAME>\Downloads\`:

1. **Training Catalog 2025 - All Staff.xlsx**
   - Sheet: "Catalog"
   - Columns: Name, Content, Provider, Category, Certificate, Duration, etc.

2. **Skill Matrix.xlsx**
   - Sheet: "Skill Matrix Definition"
   - Columns: Levels summary, Skill categories, etc.

3. **Training Management 2025 - Managers Only.xlsx**
   - Sheet: "Reporting"
   - Identified employee columns: HR Code, Name, and Manager.

The root `import_data.py` script generates placeholder employee email addresses
at `example.com`; these are not real contact addresses and must be replaced
with verified employee emails. Job title, department, employment status,
hire date, job level, and employment type are defaults, not verified employee
details. The older `import_client_data_v2.py` employee parser refuses an
ambiguous first sheet rather than treating course names as employees. Use the
Employee Imports staging workflow to select and review a source sheet.
The root importer stores manager names from the Reporting sheet as informational
names only; it does not create reporting links or grant manager access from names.
The root importer does not create assessments by default;
`--sample-assessments` explicitly generates synthetic assessments for testing.
Those samples are not real evaluations and remain pending review.

---

## ✅ What Gets Imported

| Item | Source Sheet | Destination Table | Count |
|------|--------------|-------------------|-------|
| Courses | Training Catalog | courses | 50-100 |
| Skills | Skill Matrix | skills | 20-30 |
| Employees | Training Mgmt (Reporting) | employees | 100-200 |
| Course-Skill Links | (Generated) | course_skills | Sample |
| Assessments | (Generated) | skill_assessments | Sample |

---

## 🔍 Verify Success

### Check database directly:
```bash
psql -d training_db -c "SELECT COUNT(*) FROM courses;"
psql -d training_db -c "SELECT COUNT(*) FROM skills;"
psql -d training_db -c "SELECT COUNT(*) FROM employees;"
```

### Check logs:
```bash
# View latest import log
tail -50 backend/logs/excel_import_*.log

# View all imports
ls -la backend/logs/
```

### Check API:
```bash
curl http://localhost:8000/api/import/health
# Should return: {"status": "healthy", "database_connected": true, ...}
```

---

## 🆘 Common Issues & Fixes

### "Files not found"
✅ **Fix:** Copy Excel files to Downloads folder
- Exact path: `C:\Users\<YOUR_USERNAME>\Downloads\`
- File names must match exactly (case-sensitive)

### "Database connection failed"
✅ **Fix:** Check .env file
```bash
# Verify DATABASE_URL is set correctly
cat .env | grep DATABASE_URL

# Test connection:
python -c "from backend.app.db.database import engine; engine.connect()"
```

### "No data imported, only skipped"
✅ **Fix:** Check if data already exists
```bash
# Reset if needed
curl -X POST http://localhost:8000/api/import/excel/reset \
  -H "Authorization: Bearer TOKEN"
```

### "Authentication failed" (API)
✅ **Fix:** Get valid token
```bash
# Login first
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"password"}'

# Use returned token
curl ... -H "Authorization: Bearer <YOUR_TOKEN>"
```

---

## 📊 Import Statistics Explained

```
Courses:        45 imported | 932 skipped | 0 failed | 933 total
                 ↑          |     ↑       |   ↑     |   ↑
            New courses  Duplicates  Errors   Sum
```

- **Imported:** New records added to database
- **Skipped:** Duplicates that already exist (not an error!)
- **Failed:** Records with validation errors
- **Total:** Sum of all three

**Expected:**
- Skipped count will be high if running import multiple times
- Failed count should be < 5% of total
- Some skips are normal (duplicate prevention)

---

## 🎯 Typical Workflow

### 1️⃣ Prepare Files
- Gather 3 Excel files
- Place in Downloads folder
- Verify sheet names (see File Requirements above)

### 2️⃣ Validate (Optional but Recommended)
```bash
curl -X POST http://localhost:8000/api/import/excel/validate \
  -F "files=@Training Catalog 2025 - All Staff.xlsx" \
  -H "Authorization: Bearer TOKEN"

# Review any warnings before proceeding
```

### 3️⃣ Run Import
```bash
python backend/scripts/import_excel_data.py
# or
curl -X POST http://localhost:8000/api/import/excel \
  -F "files=@..." \
  -H "Authorization: Bearer TOKEN"
```

### 4️⃣ Verify Results
```bash
# Check summary output
# Check log file: backend/logs/excel_import_*.log
# Query database to verify counts
# Review any errors reported
```

### 5️⃣ Troubleshoot if Needed
- Check error messages in report
- Review log file for details
- Validate Excel file format
- Try reset + re-import if issues persist

---

## 🔧 Configuration

### CLI Script Config (backend/scripts/import_excel_data.py)
```python
# Default settings (modify if needed):
- Downloads folder auto-detected: C:\Users\{USERNAME}\Downloads\
- Log directory: backend/logs/
- Database: Reads from .env DATABASE_URL
- Company: Creates "Default Company" if missing
- Error tolerance: High (continues on non-critical errors)
```

### API Config (backend/app/api/excel_import.py)
```python
# Default settings:
- Authentication: Required (bearer token)
- Max file size: Unlimited (adjust if needed)
- Supported formats: .xlsx, .xls
- Background tasks: Optional
```

### Service Config (backend/app/services/excel_import_service.py)
```python
# Default settings:
- Sample mappings: First 5 courses × first 3 skills
- Sample assessments: First 10 employees × first 5 skills
- Transaction mode: Atomic (all-or-nothing)
- Error tolerance: High (logs but continues)
```

---

## 📚 More Information

For detailed documentation, see:
- `EXCEL_IMPORT_SYSTEM_DOCUMENTATION.md` - Full reference
- `backend/scripts/import_excel_data.py` - CLI implementation
- `backend/app/api/excel_import.py` - API endpoints
- `backend/app/services/excel_import_service.py` - Service layer
- `backend/logs/` - Import logs and details

---

## ⚡ Advanced Usage

### Python Script Integration
```python
from backend.app.services.excel_import_service import ExcelImportService

service = ExcelImportService(company_id=1)
report = service.import_excel_files({
    'Training Catalog 2025 - All Staff.xlsx': open(...).read(),
    'Skill Matrix.xlsx': open(...).read(),
    'Training Management 2025 - Managers Only.xlsx': open(...).read()
})

print(f"Imported: {report.stats.courses_imported} courses")
print(f"Status: {report.status}")
```

### Reset All Imported Data
```bash
# Delete all imports for company (admin only)
curl -X POST http://localhost:8000/api/import/excel/reset \
  -H "Authorization: Bearer ADMIN_TOKEN"
```

### View Import Status (Long-running)
```bash
# Check import progress
curl http://localhost:8000/api/import/excel/status/import-id-here \
  -H "Authorization: Bearer TOKEN"

# Get final results
curl http://localhost:8000/api/import/excel/results/import-id-here \
  -H "Authorization: Bearer TOKEN"
```

---

## 📞 Support

If you encounter issues:

1. **Check the log file** - Most issues are detailed there
   ```bash
   cat backend/logs/excel_import_*.log | tail -100
   ```

2. **Verify requirements** - Ensure files exist and have correct names
   ```bash
   ls -la ~/Downloads/ | grep -i "training\|skill"
   ```

3. **Test database connection** - Make sure DB is accessible
   ```bash
   psql -U postgres -d training_db -c "SELECT 1"
   ```

4. **Review documentation** - See full docs for more details
   ```
   cat EXCEL_IMPORT_SYSTEM_DOCUMENTATION.md
   ```

---

## ✅ Verification Checklist

After importing, verify:

- [ ] No "failed" count exceeds 5% of total
- [ ] Database has records in courses table
- [ ] Database has records in skills table
- [ ] Database has records in employees table
- [ ] Log file exists and is readable
- [ ] API endpoint `/health` returns "healthy"
- [ ] No duplicate records in database
- [ ] Foreign key relationships intact

---

**You're ready to go! Run the import and check the output.** 🎉

For detailed reference, see the full documentation file.

*Last Updated: December 3, 2026*
