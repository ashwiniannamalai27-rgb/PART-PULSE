import os,json,sqlite3
from flask import Flask,request,session,jsonify
from werkzeug.security import generate_password_hash,check_password_hash
from engine import plans
app=Flask(__name__); app.secret_key=os.environ.get('SECRET_KEY','local-demo-only-change-me')
DB=os.path.join(os.path.dirname(__file__),'demo.db')
def db():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c

def init():
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY,password TEXT,approved INTEGER DEFAULT 0); CREATE TABLE IF NOT EXISTS stock(id INTEGER PRIMARY KEY,data TEXT); CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY,buyer TEXT,seller TEXT,source INTEGER,replacement INTEGER,status TEXT,part TEXT); CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY,order_id INTEGER,sender TEXT,body TEXT); CREATE TABLE IF NOT EXISTS ratings(buyer TEXT,seller TEXT,PRIMARY KEY(buyer,seller));''')
        for n in ['Factory A','Factory B','Factory C','Repair Shop','admin']:
            c.execute('INSERT OR IGNORE INTO users VALUES(?,?,1)',(n,generate_password_hash('demo1234')))
        if not c.execute('SELECT 1 FROM stock').fetchone():
            for i,(company,part,qty,reserve,hours,status) in enumerate([('Factory B','BR6205',1,1,1,'verified'),('Factory C','BR6205',5,1,8,'verified'),('Repair Shop','PUMP-X',1,0,3,'potential'),('Factory C','BELT-A',4,1,4,'verified')],1):
                r=dict(id=i,company=company,part=part,qty=qty,reserve=reserve,hours=hours,status=status,price=850,delivery=100,consent=True,safe_hours=12,specs={'model':part},condition='used' if status=='potential' else 'new',manufactured='unknown',usage='unknown',evidence='sample record',machine='retired pump' if status=='potential' else None)
                c.execute('INSERT INTO stock VALUES(?,?)',(i,json.dumps(r)))
def stocks(c):return [json.loads(r['data']) for r in c.execute('SELECT data FROM stock')]
def save(c,r):c.execute('UPDATE stock SET data=? WHERE id=?',(json.dumps(r),r['id']))
@app.before_request
def auth():
    if request.path.startswith('/api/') and request.path not in ['/api/login','/api/register'] and not session.get('user'):return jsonify(error='Login required'),401
@app.post('/api/login')
def login():
    d=request.json
    with db() as c:r=c.execute('SELECT * FROM users WHERE name=?',(d['name'],)).fetchone()
    if not r or not check_password_hash(r['password'],d['password']) or not r['approved']:return jsonify(error='Invalid login or pending approval'),403
    session['user']=r['name'];return jsonify(user=r['name'])
@app.post('/api/register')
def register():
    d=request.json
    if len(d.get('password',''))<8:return jsonify(error='Minimum 8 characters'),400
    try:
        with db() as c:c.execute('INSERT INTO users VALUES(?,?,0)',(d['name'],generate_password_hash(d['password'])))
    except sqlite3.IntegrityError:return jsonify(error='Already registered'),409
    return jsonify(message='Pending demo admin approval')
@app.post('/api/logout')
def logout():session.clear();return jsonify(ok=True)
@app.get('/api/dashboard')
def dashboard():
    u=session['user']
    with db() as c:return jsonify(user=u,inventory=[r for r in stocks(c) if r['company']==u],orders=[dict(r) for r in c.execute('SELECT * FROM orders WHERE buyer=? OR seller=?',(u,u))],ranking=[dict(r) for r in c.execute('SELECT seller,count(*) AS votes FROM ratings GROUP BY seller ORDER BY votes DESC')],pending=[r['name'] for r in c.execute('SELECT name FROM users WHERE approved=0')] if u=='admin' else [])
@app.post('/api/approve')
def approve():
    if session['user']!='admin':return jsonify(error='Forbidden'),403
    with db() as c:c.execute('UPDATE users SET approved=1 WHERE name=?',(request.json['name'],))
    return jsonify(ok=True)
@app.post('/api/search')
def search():
    d=request.json
    with db() as c:return jsonify(plans(stocks(c),d['part'],session['user'],max(0,float(d.get('rate',1000))),d.get('excluded',[])))
@app.post('/api/confirm')
def confirm():
    d=request.json
    with db() as c:
        r=next((r for r in stocks(c) if r['id']==d['id'] and r['company']==session['user']),None)
        if not r or not d.get('evidence'):return jsonify(error='Owner and inspection evidence required'),400
        r.update(status='verified',evidence=d['evidence']);save(c,r)
    return jsonify(ok=True)
@app.post('/api/order')
def order():
    d=request.json;u=session['user']
    if not d.get('engineer_approved'):return jsonify(error='Engineer approval required'),400
    with db() as c:
        c.execute('BEGIN IMMEDIATE'); rows=stocks(c); options=plans(rows,d['part'],u,1000)['plans']; p=next((p for p in options if p['source']==d['source'] and p['replacement']==d.get('replacement')),None)
        if not p:return jsonify(error='Plan no longer available'),409
        r=next(r for r in rows if r['id']==p['source']);r['qty']-=1;save(c,r)
        if p['replacement']:
            s=next(s for s in rows if s['id']==p['replacement']);s['qty']-=1;save(c,s)
        cur=c.execute('INSERT INTO orders(buyer,seller,source,replacement,status,part) VALUES(?,?,?,?,?,?)',(u,r['company'],r['id'],p['replacement'],'reserved / demo paid',d['part']))
        return jsonify(id=cur.lastrowid)
@app.post('/api/order/<int:i>/status')
def status(i):
    u=session['user']; target=request.json['status']
    with db() as c:
        r=c.execute('SELECT * FROM orders WHERE id=?',(i,)).fetchone()
        if not r:return jsonify(error='Not found'),404
        allowed=(u==r['seller'] and (r['status'],target) in [('reserved / demo paid','dispatched'),('dispatched','delivered')]) or (u==r['buyer'] and r['status']=='delivered' and target in ['accepted','return requested'])
        if not allowed:return jsonify(error='Invalid transition'),403
        c.execute('UPDATE orders SET status=? WHERE id=?',(target,i))
        if target=='accepted':c.execute('INSERT OR IGNORE INTO ratings VALUES(?,?)',(u,r['seller']))
        if target=='return requested':return jsonify(recovery=plans(stocks(c),r['part'],u,1000,[r['source']]),refund='demo review pending')
    return jsonify(ok=True)
@app.route('/api/order/<int:i>/chat',methods=['GET','POST'])
def chat(i):
    with db() as c:
        r=c.execute('SELECT * FROM orders WHERE id=?',(i,)).fetchone();u=session['user']
        if not r or u not in [r['buyer'],r['seller']]:return jsonify(error='Forbidden'),403
        if request.method=='POST':
            if r['status'] in ['delivered','accepted','return requested']:return jsonify(error='Chat closed'),409
            c.execute('INSERT INTO messages(order_id,sender,body) VALUES(?,?,?)',(i,u,str(request.json['body'])[:1000]))
        return jsonify([dict(r) for r in c.execute('SELECT * FROM messages WHERE order_id=?',(i,))])
init()
if __name__=='__main__':app.run(port=5000)
