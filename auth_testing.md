# Auth Testing Playbook (Emergent Google Auth)

## Step 1: Create Test User & Session
```
mongosh --eval "
use('test_database');
var userId = 'test-user-' + Date.now();
var sessionToken = 'test_session_' + Date.now();
db.users.insertOne({user_id: userId, email: 'vigneron.test@example.com', name: 'Vigneron Test', picture: 'https://via.placeholder.com/150', created_at: new Date()});
db.user_sessions.insertOne({user_id: userId, session_token: sessionToken, expires_at: new Date(Date.now()+7*24*60*60*1000), created_at: new Date()});
print('Session token: ' + sessionToken); print('User ID: ' + userId);
"
```

## Step 2: Backend API
```
curl -X GET "$URL/api/auth/me" -H "Authorization: Bearer $TOKEN"
curl -X GET "$URL/api/cuves" -H "Authorization: Bearer $TOKEN"
curl -X POST "$URL/api/cuves" -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" -d '{"nom":"Cuve 1","capacite_hl":50,"materiau":"inox"}'
```

## Step 3: Browser Testing
```python
await page.context.add_cookies([{ "name": "session_token", "value": "TOKEN",
  "domain": "wine-production-2.preview.emergentagent.com", "path": "/",
  "httpOnly": True, "secure": True, "sameSite": "None"}])
await page.goto(URL + "/cuves")
```

Checklist: users have `user_id`; sessions `user_id` matches; all queries use `{"_id": 0}`; callback uses `useLocation().hash`.
