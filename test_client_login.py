"""
Test login using FastAPI test client for better error messages
"""
import sys
sys.path.insert(0, 'backend')

from dotenv import load_dotenv
load_dotenv()

from fastapi.testclient import TestClient
import backend.app.db.models
from backend.app.main import app

client = TestClient(app)

email = 'admin@trainingmanagement.com'
password = 'admin123456789'

print(f'Testing /auth/login endpoint')
print(f'  Email: {email}')
print(f'  Password: {password}')
print()

try:
    response = client.post(
        '/auth/login',
        data={'username': email, 'password': password}
    )
    
    print(f'Status Code: {response.status_code}')
    
    if response.status_code == 200:
        data = response.json()
        print(f'[SUCCESS] Login successful!')
        print(f'  Token: {data.get("access_token", "")[:50]}...')
    else:
        print(f'[ERROR] Response status {response.status_code}')
        print(f'Response:')
        print(response.text)
        
except Exception as e:
    print(f'[EXCEPTION] {type(e).__name__}: {e}')
    import traceback
    traceback.print_exc()
