import requests

email = 'admin@trainingmanagement.com'
password = 'admin123456789'

print('Testing login...')
try:
    response = requests.post(
        'http://127.0.0.1:8000/auth/login',
        data={'username': email, 'password': password},
        timeout=30
    )
    
    print(f'Status: {response.status_code}')
    
    if response.status_code == 200:
        data = response.json()
        print('[SUCCESS] Login successful!')
        token = data.get('access_token', '')
        print(f'Token: {token[:50]}...')
    else:
        print(f'[ERROR] Status {response.status_code}')
        print(response.text[:500])
        
except Exception as e:
    print(f'[EXCEPTION] {e}')
