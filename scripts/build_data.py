#!/usr/bin/env python3
"""Build a static, evidence-linked snapshot of a single Diet session.
Install lxml. Raw source HTML and transcript cache are not published.
"""
import collections, concurrent.futures, datetime, hashlib, json, pathlib, re, time, unicodedata, urllib.parse, urllib.request
from lxml import html
from sources import CACHE, DATA, ROOT, get, load_scope, check_session, japanese_date

SCOPE=load_scope()
SESSION=SCOPE['session']; FROM=SCOPE['from']; UNTIL=SCOPE['until']; AS_OF=SCOPE['asOf']
LOWER='https://www.shugiin.go.jp/Internet/itdb_annai.nsf/html/statics/syu/'; UPPER=f'https://www.sangiin.go.jp/japanese/joho1/kousei/giin/{SESSION}/giin.htm'
QS='https://www.shugiin.go.jp/Internet/itdb_shitsumon.nsf/html/shitsumon/menu_m.htm'; QT=f'https://www.sangiin.go.jp/japanese/joho1/kousei/syuisyo/{SESSION}/syuisyo.htm'; BILLS=f'https://www.shugiin.go.jp/Internet/itdb_gian.nsf/html/gian/kaiji{SESSION}.htm'; VOTES=f'https://www.sangiin.go.jp/japanese/touhyoulist/{SESSION}/vote_ind.htm'
NDL='https://kokkai.ndl.go.jp/api.html'
def norm(s): return re.sub(r'\s+','',unicodedata.normalize('NFKC',s or '')).removesuffix('君')
def clean(s): return ' '.join(s.split()).removesuffix('君').strip()
def txt(e): return ' '.join(e.text_content().split())
def links(e): return e.xpath('.//a[@href]')
def absolute(base,a): return urllib.parse.urljoin(base,a.get('href'))
def cells(row): return row.xpath('./td|./th')
def parallel(urls,workers=2):
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(get,urls))
def event(eid,kind,title,url,date=None,status=None): return dict(id=eid,kind=kind,title=title,url=url,date=date,status=status)
def main():
    members={}; byname={}; warnings=[]; events={}; counts={}; aliases=collections.defaultdict(set)
    def add(house,name,kana,party,district,term,url):
        name=clean(name); key=norm(name); mid=house+'-'+hashlib.sha256(key.encode()).hexdigest()[:12]
        if mid in members:return
        m=dict(id=mid,name=name,kana=clean(kana),house=house,party=party,district=district,term=term,profile=url,meetings=0,turns=0,characters=0,questions=0,bills=0,cosponsors=0,laws=0,voted=0,notVoted=0,recordedVotes=0,events=[],topics={})
        members[mid]=m; byname[(house,key)]=mid
        # aliases supplied by official name field; never fuzzy-match uncertain individuals.
        for n in [key,re.sub(r'\[.*?\]|（.*?）|\(.*?\)','',key)]: aliases[(house,n)].add(mid)
    def lookup(h,n):
        k=norm(n); direct=byname.get((h,k)); a=aliases.get((h,k),set()); return direct or (next(iter(a)) if len(a)==1 else None)
    def assign(mid,e,field=None):
        if not mid:return False
        m=members[mid]
        if e['id'] in m['events']: return False
        events[e['id']]=e;m['events'].append(e['id']);
        if field:m[field]+=1
        return True
    lower_urls=[LOWER+str(i)+'giin.htm' for i in range(1,11)]
    for u,doc in zip(lower_urls,parallel(lower_urls)):
        for row in doc.xpath('//tr'):
            c=cells(row)
            if len(c)!=5:continue
            a=[a for a in links(c[0]) if '/profile/' in a.get('href','')]
            if not a:continue
            add('衆議院',txt(a[0]),txt(c[1]),txt(c[2]),txt(c[3]),txt(c[4]),absolute(u,a[0]))
    doc=get(UPPER)
    for row in doc.xpath('//tr'):
        c=cells(row)
        for i,cell in enumerate(c):
            aa=[a for a in links(cell) if '/profile/' in a.get('href','')]
            if not aa or i+4>=len(c):continue
            add('参議院',txt(aa[0]),txt(c[i+1]),txt(c[i+2]),txt(c[i+3]),txt(c[i+4]),absolute(UPPER,aa[0]));break
    counts['roster']={h:sum(m['house']==h for m in members.values()) for h in ['衆議院','参議院']};print('Roster',counts['roster'],flush=True)
    assert counts['roster']['衆議院']>400 and counts['roster']['参議院']>200
    # Questions: only unambiguously named submitters; do not equate unresolved aliases to zero work.
    doc=get(QS);check_session(doc,SESSION,QS);qrows=[]
    for row in doc.xpath('//tr'):
        c=cells(row)
        if len(c)<6 or not txt(c[0]).isdigit():continue
        a=links(c[4]); qrows.append(('衆議院',txt(c[0]),txt(c[1]),txt(c[2]),absolute(QS,a[0]) if a else QS,txt(c[3])))
    doc=get(QT);check_session(doc,SESSION,QT)
    for table in doc.xpath('//table'):
        rows=table.xpath('./tr|./tbody/tr')
        for i,row in enumerate(rows[:-1]):
            c=cells(row);nextc=cells(rows[i+1]);
            if len(c)<3 or txt(c[0])!='提出番号' or txt(c[1])!='件名' or len(nextc)<3 or not txt(nextc[0]).isdigit():continue
            a=links(c[2]) or (links(nextc[3]) if len(nextc)>3 else []);qrows.append(('参議院',txt(nextc[0]),txt(c[2]),txt(nextc[2]),absolute(QT,a[0]) if a else QT,None))
    qmatched=0; seen=set()
    for h,n,title,who,url,status in qrows:
        eid=f'q-{h}-{n}';
        if eid in seen:continue
        seen.add(eid);e=event(eid,'質問主意書',title,url,status=status)
        split=re.split('[;；、]',who); resolved=[]
        for name in split:
            # A lead followed by 外N名 is not the complete sponsor list.
            name=re.split(r'君\s*外|外[一二三四五六七八九十0-9０-９]+名',name)[0];mid=lookup(h,name)
            if mid:resolved.append(mid)
        for mid in set(resolved):assign(mid,e,'questions')
        qmatched+=bool(resolved)
        if '外' in who and re.search(r'外[一二三四五六七八九十0-9０-９]+名',who):warnings.append('質問主意書 '+h+' '+n+'：共同提出者の一部は一覧に記載なし')
    counts['questions']={'rows':len(seen),'matched':qmatched};print('Questions',counts['questions'],flush=True)
    # Bills: official lower-house index encodes bill type in its original-document filename.
    doc=get(BILLS);check_session(doc,SESSION,BILLS); billurls=[]
    for row in doc.xpath('//tr'):
        c=cells(row)
        if len(c)!=6 or txt(c[0])!=str(SESSION):continue
        aa=links(c[5]); bb=links(c[4]);
        if not aa or not bb or not re.search(rf'g{SESSION}0[56]\d+\.htm',aa[0].get('href',''),re.I):continue
        billurls.append(absolute(BILLS,bb[0]))
    billurls=list(dict.fromkeys(billurls)); bm=0
    for u,d in zip(billurls,parallel(billurls)):
        fields={txt(cells(row)[0]):txt(cells(row)[1]) for row in d.xpath('//tr') if len(cells(row))==2}
        typ=fields.get('議案種類'); h={'衆法':'衆議院','参法':'参議院'}.get(typ)
        if not h:continue
        title=fields.get('議案件名',''); num=fields.get('議案番号',''); names=fields.get('議案提出者一覧') or fields.get('議案提出者',''); cos=fields.get('議案提出の賛成者',''); pub=fields.get('公布年月日／法律番号',''); law=bool(re.search(r'令和|平成|昭和',pub)); status='公布済' if law else ('否決' if '否決' in fields.get('衆議院審議結果','')+fields.get('衆議院審議終了年月日／衆議院審議結果','')+fields.get('参議院審議終了年月日／参議院審議結果','') else '提出・審査記録')
        date=fields.get(h+'議案受理年月日')
        md=re.search(r'令和\s*(\d+)年\s*(\d+)月\s*(\d+)日', date or '')
        if md:date=f'{2018+int(md[1]):04}-{int(md[2]):02}-{int(md[3]):02}'
        e=event(f'b-{typ}-{num}','議員立法',title,u,date=date,status=status); e['law']=law
        mids=set()
        for name in re.split(r'[;；、]',names):
            name=re.split(r'君\s*外|外[一二三四五六七八九十0-9０-９]+名',name)[0];mid=lookup(h,name)
            if mid:mids.add(mid)
        for mid in mids:
            if assign(mid,e,'bills') and law:members[mid]['laws']+=1
        for name in re.split(r'[;；、]',cos):
            mid=lookup(h,name)
            if mid and mid not in mids:assign(mid,dict(e,id=e['id']+'-co',kind='提出賛成'),'cosponsors')
        bm+=bool(mids)
    counts['bills']={'pages':len(billurls),'withMatchedNamedSponsor':bm};print('Bills',counts['bills'],flush=True)
    # Recorded votes: only parliament website explicit yes/no/no vote. No inference of absence.
    doc=get(VOTES);check_session(doc,SESSION,VOTES)
    vote_dates={}; date=None
    for row in doc.xpath('//tr'):
        for cell in cells(row):
            parsed=japanese_date(txt(cell))
            if parsed and not links(cell):date=parsed.isoformat()
        for a in links(row):
            if re.search(rf'{SESSION}-\d+-v\d+\.htm$',a.get('href','')):
                vote_dates[absolute(VOTES,a)]=date
    voteurls=list(vote_dates); vm=0
    for u,d in zip(voteurls,parallel(voteurls)):
        title=d.xpath('string(//title)').split('：本会議投票結果')[0]; eid='v-'+u.rsplit('/',1)[1].split('.')[0]; date=vote_dates[u]
        statuscounts=collections.Counter();voted=set()
        for li in d.xpath('//li[contains(concat(" ",normalize-space(@class)," ")," giin ")]'):
            t=txt(li);mo=re.match(r'(投票なし|賛成|反対)\s*(.+)',t)
            if not mo:continue
            state,name=mo.groups();mid=lookup('参議院',name)
            if not mid or mid in voted:continue
            voted.add(mid);m=members[mid];m['recordedVotes']+=1;m['voted']+=state in ('賛成','反対');m['notVoted']+=state=='投票なし';statuscounts[state]+=1
            e=event(eid+'-'+state,'採決',title,u,date=date,status=state);assign(mid,e)
        if statuscounts:vm+=1
    counts['votes']={'pages':len(voteurls),'parsed':vm};print('Votes',counts['votes'],flush=True)
    raw=json.loads((CACHE/f'meetings-{SESSION}.json').read_text())
    if raw['scope']!={'session':SESSION,'from_date':FROM,'until_date':UNTIL}:raise ValueError('Meeting cache scope does not match current session')
    unmatched=collections.Counter();matched=0; rawturns=0
    for meet in raw['meetings']:
        h=meet['nameOfHouse'];topic=meet['nameOfMeeting'];midset=set();base=meet['issueID'];date=meet['date']; url=meet.get('meetingURL') or 'https://kokkai.ndl.go.jp/txt/'+base
        for sp in meet.get('speechRecord',[]):
            rawturns+=1;name=sp.get('speaker') or '';mid=lookup(h,name);role=(sp.get('speakerPosition') or '')+' '+(sp.get('speakerRole') or '');text=sp.get('speech') or ''
            # Speaker metadata identifies chair and government roles; ordinary question/debate only.
            if not mid:
                if sp.get('speechOrder',0)>0 and sp.get('speakerGroup'):unmatched[(h,name)]+=1
                continue
            # For many chair speeches the API position is blank; the transcript label contains the role.
            label=re.split(r'[\s　]',text.strip(),maxsplit=1)[0] if text.strip() else ''
            excluded=r'議長|委員長|会長|理事(?!者)|大臣|政府参考人|政府特別補佐人|参考人|公述人'
            if re.search(excluded,role) or (label.startswith('○') and re.search(excluded,label)):continue
            # Some NDL records contain the speaker label at start. Count text length excluding spaces.
            n=len(re.sub(r'\s+','',text));
            if sp.get('speechOrder',0)==0 or n<31:continue
            m=members[mid];m['turns']+=1;m['characters']+=n;matched+=1;midset.add(mid)
        for mid in midset:
            m=members[mid];m['topics'][topic]=m['topics'].get(topic,0)+1;assign(mid,dict(event('m-'+base,'質疑・討論',topic,url,date=date),meetingHouse=h),'meetings')
    counts['meetings']={'records':rawturns,'meetings':len(raw['meetings']),'matchedSubstantiveTurns':matched,'unmatchedNamedSpeakers':len(unmatched)}
    print('Meetings',counts['meetings'],'unmatched sample',unmatched.most_common(8),flush=True)
    for m in members.values():
        # Prototype single combined activity score deliberately excludes votes (not comparable across houses).
        m['score']=m['meetings']+3*m['questions']+5*m['bills']+10*m['laws'];m['events'].sort(key=lambda k:(events[k].get('date') or '',k),reverse=True)
        m['topics']=sorted(m['topics'].items(),key=lambda x:(-x[1],x[0]))
    meta={'session':SESSION,'from':FROM,'until':UNTIL,'asOf':AS_OF,'counts':counts,'sources':{'国会会期一覧':SCOPE.get('sessionSource','https://www.shugiin.go.jp/Internet/itdb_annai.nsf/html/statics/shiryo/kaiki.htm'),'会議録':NDL,'衆議院名簿':LOWER+'1giin.htm','参議院名簿':UPPER,'衆院質問':QS,'参院質問':QT,'法案':BILLS,'参院採決':VOTES},'warnings':warnings,'method':'出典の公開範囲に限定した試算。採点＝発言のある会議1点＋質問主意書3点＋議員立法提出5点＋公布10点。共同提出賛成者・採決は参考指標。データ未取得は実績なしを意味しない。'}
    d=DATA;d.mkdir(parents=True,exist_ok=True)
    def dump(p,x): p.write_text(json.dumps(x,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    meta['files']={}
    for h,code in [('衆議院','lower'),('参議院','upper')]:
        mm=[m for m in members.values() if m['house']==h]; ev={k:events[k] for m in mm for k in m['events']}
        # Partition members, events independently to avoid duplicate event payloads.
        files=[]
        for i in range(0,len(mm),30):
            f=f'{code}-members-{i//30:02}.json';dump(d/f,{'members':mm[i:i+30],'events':{}});files.append(f)
        evitems=list(ev.items())
        for i in range(0,len(evitems),45):
            f=f'{code}-events-{i//45:02}.json';dump(d/f,{'members':[],'events':dict(evitems[i:i+45])});files.append(f)
        meta['files'][code]=files
        (d/(code+'.json')).unlink(missing_ok=True)
    dump(d/'meta.json',meta)
    print('Final',len(members),len(events),counts,flush=True)
if __name__=='__main__':main()
