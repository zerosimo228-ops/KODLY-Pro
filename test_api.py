import os, sys, tempfile, threading, unittest, urllib.request, urllib.error, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__),"..","backend"))
import server
class APITest(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.NamedTemporaryFile(delete=False); cls.tmp.close()
  server.DB=server.Path(cls.tmp.name); server.init()
  cls.http=server.ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
  cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True); cls.thread.start()
  cls.base=f"http://127.0.0.1:{cls.http.server_port}"
 @classmethod
 def tearDownClass(cls):
  cls.http.shutdown(); cls.http.server_close(); os.unlink(cls.tmp.name)
 def req(self,path,data=None,method=None,cookie=None):
  raw=json.dumps(data).encode() if data is not None else None
  r=urllib.request.Request(self.base+path,data=raw,method=method,headers={"Content-Type":"application/json",**({"Cookie":cookie} if cookie else {})})
  try:
   with urllib.request.urlopen(r) as x:return x.status,json.loads(x.read()),x.headers
  except urllib.error.HTTPError as e:return e.code,json.loads(e.read()),e.headers
 def test_health_tracks_register_progress_project(self):
  self.assertEqual(self.req("/api/health")[1]["status"],"ok")
  self.assertGreaterEqual(len(self.req("/api/tracks")[1]),5)
  code,data,h=self.req("/api/register",{"name":"Tester","email":"test@example.com","password":"verysecure123"})
  self.assertEqual(code,200); cookie=h.get("Set-Cookie").split(";")[0]
  self.assertEqual(self.req("/api/me",cookie=cookie)[0],200)
  track=self.req("/api/tracks/html-css")[1]
  lid=track["lessons"][0]["id"]
  self.assertEqual(self.req(f"/api/progress/{lid}",{}, "POST",cookie)[0],200)
  self.assertEqual(self.req("/api/projects",{"name":"test","files":{"index.html":"hi"}}, "POST",cookie)[0],201)
 def test_duplicate_email(self):
  self.req("/api/register",{"name":"Tester","email":"dup@example.com","password":"verysecure123"})
  self.assertEqual(self.req("/api/register",{"name":"Tester","email":"dup@example.com","password":"verysecure123"})[0],409)
if __name__=="__main__": unittest.main()
