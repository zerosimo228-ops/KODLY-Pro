import os, json, sqlite3, hashlib, hmac, secrets, time, re, zipfile, io
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DB = Path(os.getenv("KODLY_DB", BASE / "kodly.db"))
SECRET = os.getenv("KODLY_SECRET", "CHANGE-ME-IN-PRODUCTION-" + secrets.token_hex(8)).encode()
PORT = int(os.getenv("PORT", "8000"))
FRONT = BASE / "frontend"

def db():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c

def init():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'student', created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS tracks(id INTEGER PRIMARY KEY, slug TEXT UNIQUE, title TEXT, level TEXT, description TEXT);
        CREATE TABLE IF NOT EXISTS lessons(id INTEGER PRIMARY KEY, track_id INTEGER REFERENCES tracks(id), title TEXT, body TEXT, code TEXT, position INTEGER);
        CREATE TABLE IF NOT EXISTS progress(user_id INTEGER REFERENCES users(id), lesson_id INTEGER REFERENCES lessons(id), completed INTEGER DEFAULT 0, updated INTEGER, PRIMARY KEY(user_id,lesson_id));
        CREATE TABLE IF NOT EXISTS quizzes(id INTEGER PRIMARY KEY, lesson_id INTEGER REFERENCES lessons(id), question TEXT, options TEXT, answer INTEGER, explanation TEXT);
        CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), quiz_id INTEGER REFERENCES quizzes(id), choice INTEGER, correct INTEGER, created INTEGER);
        CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), name TEXT, files TEXT, visibility TEXT DEFAULT 'private', updated INTEGER);
        CREATE TABLE IF NOT EXISTS posts(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), body TEXT, created INTEGER);
        """)
        if c.execute("SELECT COUNT(*) FROM tracks").fetchone()[0] == 0:
            tracks=[
             ("html-css","HTML وCSS","مبتدئ","بناء صفحات ويب دلالية وتنسيقها."),
             ("javascript","JavaScript","مبتدئ","أساسيات البرمجة والتفاعل في المتصفح."),
             ("python","Python","مبتدئ","المتغيرات والشروط والحلقات والدوال."),
             ("git","Git وGitHub","متوسط","إدارة الإصدارات والعمل التعاوني."),
             ("react","React","متوسط","بناء واجهات تفاعلية بالمكونات.")
            ]
            for slug,title,level,desc in tracks:
                tid=c.execute("INSERT INTO tracks(slug,title,level,description) VALUES(?,?,?,?)",(slug,title,level,desc)).lastrowid
                lessons=[
                 ("مقدمة وأهداف التعلم",f"في هذا الدرس ستتعرف على {title}، ولماذا نستخدمه، وما الذي ستبنيه بعد إتمام المسار.", "// اكتب ملاحظاتك هنا"),
                 ("تطبيق عملي",f"طبّق المفهوم الأساسي في {title}. جرّب المثال ثم عدّله بنفسك.", "console.log('Hello KODLY PRO');")
                ]
                for i,(lt,body,code) in enumerate(lessons,1):
                    lid=c.execute("INSERT INTO lessons(track_id,title,body,code,position) VALUES(?,?,?,?,?)",(tid,lt,body,code,i)).lastrowid
                    if i==2:
                        c.execute("INSERT INTO quizzes(lesson_id,question,options,answer,explanation) VALUES(?,?,?,?,?)",(lid,"ما أفضل طريقة للتعلم؟",json.dumps(["قراءة دون تطبيق","التطبيق والتجربة","حفظ الأكواد فقط"],ensure_ascii=False),1,"التطبيق العملي مع التجربة والتصحيح يثبت المفاهيم."))

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send(self, status, data, typ="application/json; charset=utf-8", headers=None):
        self.send_response(status); self.send_header("Content-Type",typ); self.send_header("X-Content-Type-Options","nosniff"); self.send_header("Referrer-Policy","same-origin")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com data:; frame-src 'self' blob: data:; img-src 'self' data:; base-uri 'self'; form-action 'self';")
        for k,v in (headers or {}).items(): self.send_header(k,v)
        self.end_headers()
        if isinstance(data,(dict,list)): data=json.dumps(data,ensure_ascii=False).encode()
        elif isinstance(data,str): data=data.encode()
        self.wfile.write(data)
    def body(self):
        n=int(self.headers.get("Content-Length",0))
        if n>2_000_000: raise ValueError("حجم الطلب أكبر من المسموح")
        return json.loads(self.rfile.read(n) or b"{}")
    def user(self):
        cookie=SimpleCookie(self.headers.get("Cookie",""))
        if "kodly_session" not in cookie: return None
        token=cookie["kodly_session"].value
        try:
            uid,exp,sig=token.split(".")
            msg=f"{uid}.{exp}".encode()
            if int(exp)<time.time() or not hmac.compare_digest(sig,hmac.new(SECRET,msg,hashlib.sha256).hexdigest()): return None
            with db() as c: return dict(c.execute("SELECT id,email,name,role FROM users WHERE id=?",(uid,)).fetchone() or {})
        except: return None
    def require(self):
        u=self.user()
        if not u: self.send(401,{"error":"يلزم تسجيل الدخول"}); return None
        return u
    def do_GET(self):
        path=urlparse(self.path).path
        if path=="/api/health": return self.send(200,{"status":"ok","database":"sqlite"})
        if path=="/api/tracks":
            with db() as c:
                rows=[dict(x) for x in c.execute("SELECT t.*,COUNT(l.id) lessons FROM tracks t LEFT JOIN lessons l ON l.track_id=t.id GROUP BY t.id ORDER BY t.id")]
            return self.send(200,rows)
        if path.startswith("/api/tracks/"):
            slug=path.split("/")[-1]
            with db() as c:
                t=c.execute("SELECT * FROM tracks WHERE slug=?",(slug,)).fetchone()
                if not t:return self.send(404,{"error":"المسار غير موجود"})
                lessons=[dict(x) for x in c.execute("SELECT id,title,body,code,position FROM lessons WHERE track_id=? ORDER BY position",(t["id"],))]
            return self.send(200,{"track":dict(t),"lessons":lessons})
        if path=="/api/me":
            u=self.user()
            if not u:return self.send(401,{"error":"غير مسجل"})
            with db() as c:
                p=[dict(x) for x in c.execute("SELECT p.lesson_id,p.completed,l.title FROM progress p JOIN lessons l ON l.id=p.lesson_id WHERE p.user_id=?",(u["id"],))]
                projects=c.execute("SELECT COUNT(*) FROM projects WHERE user_id=?",(u["id"],)).fetchone()[0]
            return self.send(200,{"user":u,"progress":p,"projects":projects})
        if path=="/api/projects":
            u=self.require()
            if not u:return
            with db() as c: rows=[dict(x) for x in c.execute("SELECT id,name,files,visibility,updated FROM projects WHERE user_id=? ORDER BY updated DESC",(u["id"],))]
            return self.send(200,rows)
        if path=="/api/posts":
            with db() as c: rows=[dict(x) for x in c.execute("SELECT posts.id,body,created,users.name FROM posts JOIN users ON users.id=posts.user_id ORDER BY posts.id DESC LIMIT 50")]
            return self.send(200,rows)
        if path=="/": path="/index.html"
        target=(FRONT/path.lstrip("/")).resolve()
        if not str(target).startswith(str(FRONT.resolve())) or not target.is_file(): return self.send(404,"Not found","text/plain")
        typ="text/html; charset=utf-8" if target.suffix==".html" else "text/css; charset=utf-8" if target.suffix==".css" else "text/javascript; charset=utf-8"
        return self.send(200,target.read_bytes(),typ)
    def do_POST(self):
        path=urlparse(self.path).path
        try: d=self.body()
        except Exception as e:return self.send(400,{"error":str(e)})
        if path=="/api/register":
            email=str(d.get("email","")).lower().strip(); name=str(d.get("name","")).strip(); pw=str(d.get("password",""))
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email) or len(name)<2 or len(pw)<10:return self.send(400,{"error":"أدخل بريدًا صحيحًا واسمًا وكلمة مرور من 10 أحرف على الأقل"})
            salt=secrets.token_bytes(16); hashed=hashlib.pbkdf2_hmac("sha256",pw.encode(),salt,310000)
            try:
                with db() as c: uid=c.execute("INSERT INTO users(email,name,password,created) VALUES(?,?,?,?)",(email,name,salt.hex()+":"+hashed.hex(),int(time.time()))).lastrowid
            except sqlite3.IntegrityError:return self.send(409,{"error":"البريد مستخدم بالفعل"})
            return self.login(uid)
        if path=="/api/login":
            email=str(d.get("email","")).lower().strip()
            with db() as c: row=c.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
            if not row:return self.send(401,{"error":"بيانات الدخول غير صحيحة"})
            salt,old=row["password"].split(":")
            if not hmac.compare_digest(hashlib.pbkdf2_hmac("sha256",str(d.get("password","")).encode(),bytes.fromhex(salt),310000).hex(),old):return self.send(401,{"error":"بيانات الدخول غير صحيحة"})
            return self.login(row["id"])
        if path=="/api/logout": return self.send(200,{"ok":True},headers={"Set-Cookie":"kodly_session=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/"})
        u=self.require()
        if not u:return
        if path.startswith("/api/progress/"):
            lid=path.split("/")[-1]
            with db() as c:
                if not c.execute("SELECT id FROM lessons WHERE id=?",(lid,)).fetchone():return self.send(404,{"error":"الدرس غير موجود"})
                c.execute("INSERT INTO progress(user_id,lesson_id,completed,updated) VALUES(?,?,1,?) ON CONFLICT(user_id,lesson_id) DO UPDATE SET completed=1,updated=excluded.updated",(u["id"],lid,int(time.time())))
            return self.send(200,{"ok":True})
        if path=="/api/projects":
            name=str(d.get("name","مشروعي"))[:100]; files=d.get("files",{})
            if not isinstance(files,dict) or len(files)>100:return self.send(400,{"error":"بنية الملفات غير صالحة"})
            if sum(len(str(v)) for v in files.values())>500000:return self.send(413,{"error":"حجم المشروع كبير"})
            with db() as c: pid=c.execute("INSERT INTO projects(user_id,name,files,updated) VALUES(?,?,?,?)",(u["id"],name,json.dumps(files),int(time.time()))).lastrowid
            return self.send(201,{"id":pid})
        if path=="/api/posts":
            body=str(d.get("body","")).strip()
            if not body or len(body)>3000:return self.send(400,{"error":"اكتب منشورًا حتى 3000 حرف"})
            with db() as c: pid=c.execute("INSERT INTO posts(user_id,body,created) VALUES(?,?,?)",(u["id"],body,int(time.time()))).lastrowid
            return self.send(201,{"id":pid})
        if path.startswith("/api/quiz/"):
            qid=path.split("/")[-1]
            with db() as c:
                q=c.execute("SELECT * FROM quizzes WHERE id=?",(qid,)).fetchone()
                if not q:return self.send(404,{"error":"الاختبار غير موجود"})
                correct=int(d.get("choice",-1))==q["answer"]
                c.execute("INSERT INTO attempts(user_id,quiz_id,choice,correct,created) VALUES(?,?,?,?,?)",(u["id"],qid,int(d.get("choice",-1)),int(correct),int(time.time())))
            return self.send(200,{"correct":correct,"explanation":q["explanation"]})
        return self.send(404,{"error":"المسار غير موجود"})
    def login(self,uid):
        exp=int(time.time())+7*86400; msg=f"{uid}.{exp}".encode(); sig=hmac.new(SECRET,msg,hashlib.sha256).hexdigest()
        return self.send(200,{"ok":True},headers={"Set-Cookie":f"kodly_session={uid}.{exp}.{sig}; HttpOnly; SameSite=Strict; Path=/; Max-Age=604800"})
    def do_DELETE(self):
        path=urlparse(self.path).path; u=self.require()
        if not u:return
        m=re.fullmatch(r"/api/projects/(\d+)",path)
        if m:
            with db() as c: c.execute("DELETE FROM projects WHERE id=? AND user_id=?",(m.group(1),u["id"]))
            return self.send(200,{"ok":True})
        self.send(404,{"error":"المسار غير موجود"})

if __name__=="__main__":
    init()
    print(f"KODLY PRO running at http://localhost:{PORT}")
    ThreadingHTTPServer(("0.0.0.0",PORT),Handler).serve_forever()
