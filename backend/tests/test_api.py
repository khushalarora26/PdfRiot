import time
from fastapi.testclient import TestClient
from app.main import app, jobs

def test_api_workflow():
    with TestClient(app) as client:
        assert client.get('/health').json()['status']=='ok'
        assert client.post('/jobs',data={'tool':'invalid'},files={'files':('a.txt',b'hello')}).status_code==400
        assert client.post('/jobs',data={'tool':'text-pdf'},files={'files':('a.exe',b'bad')}).status_code==400
        assert client.post('/jobs',data={'tool':'text-pdf'},files={'files':('a.txt',b'hello')},headers={'Origin':'https://untrusted.invalid'}).status_code==403
        r=client.post('/jobs',data={'tool':'text-pdf','options':'{}'},files={'files':('notes.txt',b'Hello PdfRiot API')})
        assert r.status_code==202,r.text
        jid=r.json()['id']
        for _ in range(80):
            s=client.get(f'/jobs/{jid}').json()
            if s['state'] in ('done','error'):break
            time.sleep(.25)
        assert s['state']=='done',s
        assert not (jobs[jid].directory/'input').exists()
        r=client.get(f'/jobs/{jid}/download');assert r.status_code==200 and r.content.startswith(b'%PDF-')
        assert client.delete(f'/jobs/{jid}').status_code==200
        assert client.get(f'/jobs/{jid}').status_code==404
