import sys,csv,os
# usage: _mk.py <relative path of instruction file>  (rows on stdin, fields split by ' @@ ')
rel=sys.argv[1]
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'rows',rel.replace('/','__')+'.rows'),encoding='utf-8').read()
out=os.path.join(os.path.dirname(os.path.abspath(__file__)),rel.replace('/','__')+'.csv')
rows=[]
for ln in src.splitlines():
    if not ln.strip(): continue
    p=[x.strip() for x in ln.split('@@')]
    while len(p)>6 and p[-1]=='': p.pop()
    if len(p)==5 and p[2]!='enforceable': p.insert(4,'')
    assert len(p)==6,(len(p),ln)
    assert p[2] in('restates','enforceable','judgment','obsolete','history'),ln
    rows.append([rel]+p)
with open(out,'w',newline='',encoding='utf-8') as f:
    w=csv.writer(f); w.writerow('file,lines,claim,class,evidence,enforcement,keep_note'.split(',')); w.writerows(rows)
from collections import Counter
print(out,len(rows),dict(Counter(r[3] for r in rows)))
