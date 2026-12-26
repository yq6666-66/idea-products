import base64, http.client, json, tempfile, threading, unittest
from pathlib import Path
from test_contract import sample
from demo_proof.local_ui import server

class Editor(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.s=server(self.root)
        t=threading.Thread(target=self.s.serve_forever,daemon=True);t.start()
        self.addCleanup(self.s.server_close);self.addCleanup(self.s.shutdown)
    def request(self,m,path,data=None,origin=None,token=True,host=None):
        c=http.client.HTTPConnection('127.0.0.1',self.s.server_port)
        headers={}
        if data is not None:
            headers.update({'Content-Type':'application/json','Origin':origin or self.s.origin})
        if token:headers['X-Demo-Proof']=self.s.token
        if host:headers["Host"]=host
        c.request(m,path,json.dumps(data) if data is not None else None,headers)
        r=c.getresponse();out=r.status,r.read()
        c.close();return out
    def test_workflow(self):
        self.assertIn(b'lang="en"',self.request('GET','/?lang=en')[1])
        status,b=self.request('POST','/api/media',{"name":"source.txt","kind":"log","content":base64.b64encode(b'hello').decode()})
        self.assertEqual(status,200)
        d=sample();d['evidence'][0]['file']=json.loads(b)['file']
        self.assertEqual(self.request('POST','/api/save',d)[0],200)
        self.assertEqual(json.loads(self.request('GET','/api/draft')[1])['name'],d['name'])
        d=json.loads(self.request('POST','/api/seal',d)[1])
        self.assertEqual(len(d['evidence'][0]['sha256']),64)
        self.assertIn(b'Passed', self.request('POST','/api/preview?lang=en',d)[1])
        status,b=self.request('POST','/api/export',d); self.assertEqual(status,200)
        result=json.loads(b);self.assertEqual(self.request('GET',result['download'])[0],200)
        archived=json.loads(next((self.root/'exports').glob('*/report.json')).read_text())
        self.assertEqual(self.request('POST','/api/compare?lang=en',{"old":json.dumps(archived),"new":json.dumps(archived)})[0],200)
    def test_origin_host_and_token(self):
        for kw in [{"origin":"https://example.org"},{"token":False},{"host":"example.org"}]:
            self.assertEqual(self.request('POST','/api/save',sample(),**kw)[0],403)
        self.assertFalse((self.root/'manifest.json').exists())
