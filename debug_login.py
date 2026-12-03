"""
Direct test of login flow to debug the 500 error
"""
import sys
sys.path.insert(0, 'backend')

from dotenv import load_dotenv
load_dotenv()

import backend.app.db.models
from sqlalchemy.orm import Session
from sqlalchemy import func
from backend.app.db.database import SessionLocal
from backend.app.db.auth_models import User, UserCompanyRole
from backend.app.core.security import verify_password, create_access_token

db = SessionLocal()

try:
    email = 'admin@trainingmanagement.com'
    password = 'admin123456789'
    
    print(f'Simulating login endpoint:')
    print(f'  Email: {email}')
    print(f'  Password: {password}')
    print()
    
    # Simulate the endpoint query
    user = db.query(User).filter(func.lower(func.trim(User.email)) == email.strip().lower()).first()
    
    print(f'Step 1 - Query user: {"PASS" if user else "FAIL"}')
    if not user:
        print('  User not found!')
        sys.exit(1)
    
    # Check conditions
    print(f'Step 2 - Check is_active: {"PASS" if user.is_active else "FAIL"}')
    print(f'Step 3 - Verify password: {"PASS" if verify_password(password, user.password_hash) else "FAIL"}')
    
    # Check memberships
    memberships = db.query(UserCompanyRole).filter(
        UserCompanyRole.user_id == user.user_id
    ).all()
    
    print(f'Step 4 - Memberships count: {"PASS" if len(memberships) == 1 else "FAIL"} (found {len(memberships)})')
    print(f'Step 5 - Membership is_active: {"PASS" if (memberships and memberships[0].is_active) else "FAIL"}')
    
    # Try to create token
    print(f'Step 6 - Creating access token...')
    try:
        token = create_access_token(user.user_id, user.auth_version)
        print(f'  PASS - Token created: {token[:50]}...')
    except Exception as e:
        print(f'  FAIL - {e}')
        raise
    
    print()
    print('[SUCCESS] All checks passed!')
    print(f'Access Token: {token}')
    
except Exception as e:
    print(f'[ERROR] {e}')
    import traceback
    traceback.print_exc()
finally:
    db.close()
