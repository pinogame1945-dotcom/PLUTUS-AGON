#!/usr/bin/env python3
"""Enrich the published session data with evidence from meeting headers and speeches.
Run after build_data.py. Counts are observed, not a full attendance-rate denominator.
"""
from build_data import *
from collections import defaultdict, Counter
from sources import CLB_INDEX, UPPER_INDEX
D=DATA
LCOM='https://www.shugiin.go.jp/internet/itdb_iinkai.nsf/html/iinkai/list.htm'
UCOM='https://www.sangiin.go.jp/japanese/joho1/kousei/konkokkai/current/list/'
# URLs confirmed through official pages; the Senate index was inaccessible.
UCODES='0063 0064 0065 0066 0067 0068 0069 0070 0071 0072 0073 0027 0028 0029 0031 0061 0062 0435 0805 0804 0821 0440 0439 0415 0438 0437 0442 0421 0436'.split()
CLB=SCOPE.get('clb')
EXTRA={'a':'委員会出席','g':'政府側発言','p':'議事運営','d':'理事・幹事出席','ga':'政府側出席','r':'修正動議提出','f':'附帯決議提案'}
COUNTERS=dict(a='attendance',g='governmentMeetings',p='chairMeetings',d='directorMeetings',ga='governmentAttendance',r='amendments',f='resolutions')
def dump(path,val):path.write_text(json.dumps(val,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
def rolekey(s):
    x=norm(s)
    if re.match(r'^(小?委員長|会長|議長|副議長|会長代理|委員長代理)',x):return '委員長等'
    if re.match(r'^(理事|幹事)',x):return '理事等'
    return '委員'
def member_header(lines):
    # Role is explicit per name in House; Senate role persists across a block.
    idx=next((i for i,l in enumerate(lines) if re.match(r'^(出席(?:小)?委員|出席者は左のとおり。)$',l.strip())),None)
    if idx is None:return None,[]
    role='委員'; found=[]
    for l in lines[idx+1:]:
        a=l.strip()
        if not a:continue
        if re.fullmatch(r'[…─―ー－・○]+',a) or re.search(r'国務大臣|出席委員外|委員外|委員以外|参考人|政府委員|副大臣|大臣政務官|政府参考人|事務局|専門員|本日の会議|議事日程|委員の異動|委員異動|欠席|衆議院議員|参議院議員',a):break
        # Normalize spaces before role/name parsing. Honor role headings across rows.
        z=norm(a)
        if '君' not in a:
            if re.fullmatch(r'(?:小?委員(?:長)?|理事|会長|幹事|会長代理|委員長代理|議長|副議長)',z):
                role=rolekey(z);continue
            break
        for chunk in re.split(r'君(?=\s|$)',a)[:-1]:
            chunk=norm(chunk)
            mo=re.match(r'^(小?委員長|会長代理|委員長代理|会長|理事|幹事|副議長|議長|委員)(.+)$',chunk)
            rr=role
            if mo:rr=rolekey(mo[1]);chunk=mo[2]
            found.append((chunk,rr))
    return idx,found
def main():
    meta=json.loads((D/'meta.json').read_text());members={};events={}
    for files in meta['files'].values():
        for file in files:
            p=json.loads((D/file).read_text())
            for m in p['members']:members[m['id']]=m
            events.update(p['events'])
    by=defaultdict(set);byboth=defaultdict(set)
    for m in members.values():
        for n in {norm(m['name']),re.sub(r'\[.*?\]|\(.*?\)','',norm(m['name']))}:
            by[(m['house'],n)].add(m['id']);byboth[n].add(m['id'])
        # Re-running from the enriched data is idempotent.
        m['events']=[e for e in m['events'] if events[e]['kind'] not in EXTRA.values()]
        for k in COUNTERS.values():m[k]=0
        m.update(governmentTurns=0,chairTurns=0,committee=[],
                 governmentRoles=[],attendanceTopics=[],observedRoles=[],governmentKinds=[])
        m['_att']=Counter();m['_role']=set();m['_gov']=set();m['_gkind']=set();m['_headerkind']=set()
    events={k:v for k,v in events.items() if v['kind'] not in EXTRA.values()}
    def look(h,n,any_house=False):
        k=norm(n);a=by[(h,k)]
        if len(a)==1:return next(iter(a))
        if any_house and len(byboth[k])==1:return next(iter(byboth[k]))
        return None
    def add(mid,key,meet,role=None,unique=None,title=None,url=None):
        if not mid:return False
        eid=key+'-'+meet['issueID']+('-'+str(unique) if unique is not None else '')
        m=members[mid]
        if eid in m['events']:return False
        m['events'].append(eid);m[COUNTERS[key]]+=1
        events[eid]=dict(event(eid,EXTRA[key],title or meet['nameOfMeeting'],url or meet.get('meetingURL') or 'https://kokkai.ndl.go.jp/txt/'+meet['issueID'],meet['date'],None),meetingHouse=meet['nameOfHouse'])
        return True
    def govt_kind(s):
        if re.search('大臣政務官',s):return '大臣政務官'
        if re.search('副大臣|内閣官房副長官',s):return '副大臣・官房副長官'
        return '大臣・首相'
    raw=json.loads((CACHE/f'meetings-{SESSION}.json').read_text())['meetings']
    coverage=Counter();unmatched=Counter();gov_unmatched=Counter();header_counts=[];declared=defaultdict(set)
    # exact official names, suffix match for formatted cabinet participant lines.
    suffix=sorted(byboth,key=len,reverse=True)
    for meet in raw:
        h=meet['nameOfHouse'];topic=meet['nameOfMeeting'];speeches=meet.get('speechRecord') or []; sp0=(speeches[0].get('speech') or '') if speeches else ''; lines=sp0.splitlines()
        idx,roster=member_header(lines)
        if idx is not None:
            coverage['headers']+=1
            if h in counts_house:coverage[h]+=1
            good=set()
            for name,role in roster:
                mid=look(h,name)
                if not mid:unmatched[(h,name)]+=1;continue
                good.add(mid)
                m=members[mid];m['_role'].add(role);declared[(mid,topic)].add(role)
                if add(mid,'a',meet):
                    m['_att'][topic]+=1;coverage['attendanceRecords']+=1
                if role=='理事等':add(mid,'d',meet)
            header_counts.append([topic,len(roster),len(good)])
            # Cabinet participant list only: inspect from end of attendance list to government reference/staff sections.
            mode=None; seen_gov=set()
            for l in lines[idx+1:]:
                z=re.sub(r'\s+','',unicodedata.normalize('NFKC',l.strip()))
                if mode and re.fullmatch(r'[…─―ー－・○]+',z):break
                if re.search(r'^(政府参考人|事務局側|事務局|参考人|専門員|衆議院調査局|参議院事務局|本日の会議|出席委員外|委員以外の議員|委員の異動)',z):
                    if mode:break
                    continue
                # Explicit government-role text, not anonymous members or officers.
                explicit=bool(re.search(r'^(内閣総理大臣|国務大臣|[^君]{1,30}大臣(?:政務官)?|副大臣|大臣政務官|内閣官房(?:副)?長官)(?:[^君]*|[^君]+君)$',z))
                if explicit:
                    # Names are extracted by exact normalized suffix; reject civil-service titles.
                    if '大臣官房' in z or '政府参考人' in z:continue
                    mode=govt_kind(z)
                if not mode or not z.endswith('君'):continue
                zn=z[:-1]
                name=next((n for n in suffix if zn.endswith(n) and len(byboth[n])==1),None)
                if not name:continue
                mid=look(h,name,True)
                if mid and mid not in seen_gov and mid not in good:
                    seen_gov.add(mid);m=members[mid];m['_headerkind'].add(mode)
                    add(mid,'ga',meet)
        elif topic!='本会議':coverage['missingHeaders']+=1
        for sp in speeches:
            if sp.get('speechOrder',0)==0:continue
            s=sp.get('speech') or '';name=sp.get('speaker') or ''
            role=(sp.get('speakerPosition') or '')+' '+(sp.get('speakerRole') or '')
            label=re.split(r'[\s　]',s.strip(),maxsplit=1)[0] if s.strip() else ''
            # Order government roles first: e.g., 国家公安委員長 is a minister.
            gov=(re.search(r'大臣|内閣官房(?:副)?長官',role) or (label.startswith('○') and re.search(r'大臣|内閣官房(?:副)?長官',label))) and not re.search(r'大臣官房|政府参考人|参考人|大臣秘書官',role)
            chair=(re.search(r'議長|委員長|会長',role) or (label.startswith('○') and re.search(r'議長|委員長|会長',label))) and not gov
            if gov:
                mid=look(h,name,True)
                if not mid:gov_unmatched[name]+=1;continue
                m=members[mid];m['governmentTurns']+=1
                if role.strip():m['_gov'].add(role.strip())
                m['_gkind'].add(govt_kind(role+' '+label));add(mid,'g',meet)
            elif chair:
                mid=look(h,name)
                if not mid:continue
                m=members[mid];m['chairTurns']+=1;m['_role'].add('委員長等');add(mid,'p',meet)
            else:
                mid=look(h,name)
                if not mid:continue
                # A statement of actual submission by its speaking representative, not all co-sponsors.
                if re.search(r'(?:修正(?:の)?動議|修正案)を提出(?:いたし|致し|し)ます|修正の動議を提出いたし',s):
                    add(mid,'r',meet,unique=sp['speechOrder'],url=sp.get('speechURL'),title=topic+'：修正動議・修正案')
                if re.search(r'附帯決議案を提出(?:いたし|致し|し)ます',s):
                    add(mid,'f',meet,unique=sp['speechOrder'],url=sp.get('speechURL'),title=topic+'：附帯決議案')
    # Snapshot committee appointments. Do not treat snapshot as historical attendance denominator.
    lists=[]
    doc=get(LCOM)
    for a in doc.xpath('//a[@href]'):
        if re.search(r'\biin_[jts]\d+\.htm',a.get('href','')):lists.append(('衆議院',absolute(LCOM,a),txt(a)))
    # Prefer the official current-session index; retain known committee codes as a
    # fallback when that index cannot be fetched or no longer exposes direct links.
    candidates=[]
    try:
        index=get(UPPER_INDEX)
        candidates=[absolute(UPPER_INDEX,a) for a in links(index) if re.search(r'/list/l\d+\.htm$',absolute(UPPER_INDEX,a))]
    except Exception as e:
        print('Senate committee index unavailable:', str(e), flush=True)
    if not candidates:
        meta['warnings'].append('参院委員名簿：一覧を取得できず既知の委員会コードを使用')
        candidates=[UCOM+'l'+code+'.htm' for code in UCODES]
    else:
        candidates+= [UCOM+'l'+code+'.htm' for code in UCODES]
    lists+=[('参議院',u,'') for u in dict.fromkeys(candidates)]
    roster_coverage=Counter();memberships=0
    for house,u,title in lists:
        try:d=get(u)
        except Exception as e:print('committee roster skipped',u,str(e),flush=True);meta['warnings'].append('委員名簿取得不可：'+u);continue
        body=txt(d.xpath('//body')[0]);date=re.search(r'令和\s*\d+年\s*\d+月\s*\d+日現在',body)
        if house=='参議院':
            if not re.search(rf'第\s*{SESSION}\s*回国会',body):continue
            title=d.xpath('string(//title)').strip().split('委員名簿')[0]
        rows=0
        for row in d.xpath('//tr'):
            c=cells(row)
            if len(c)<3:continue
            role=txt(c[0]) or '委員';name=txt(c[1])
            mid=look(house,name)
            if not mid:continue
            m=members[mid]
            if any(x['name']==title for x in m['committee']):continue
            m['committee'].append({'name':title,'role':role,'asOf':date.group(0) if date else '取得時点','url':u});rows+=1
        if rows:roster_coverage[house]+=1;memberships+=rows
    gov_bills=[]
    # Crosscheck official bill list with bill number / title from House index.
    clb={}
    if CLB:
        d=get(CLB);check_session(d,SESSION,CLB)
    else:
        d=html.fromstring('<html></html>')
        meta['warnings'].append('内閣法制局：当会期の法案一覧リンク未掲載')
    for row in d.xpath('//tr'):
        c=cells(row)
        if len(c)==4 and txt(c[0]).isdigit():clb[txt(c[0])]=(txt(c[1]),txt(c[2]),txt(c[3]))
    for row in get(BILLS).xpath('//tr'):
        c=cells(row)
        if len(c)!=6 or txt(c[0])!=str(SESSION):continue
        aa=links(c[5]);bb=links(c[4])
        if not aa or not bb or not re.search(rf'g{SESSION}09\d+\.htm',aa[0].get('href','')):continue
        number=txt(c[1]);title=txt(c[2]);status=txt(c[3]);cross=clb.get(number)
        gov_bills.append({'number':int(number),'title':title,'status':status,'ministry':cross[2] if cross and cross[1]==title else None,'confirmed':bool(cross and cross[0]==status and cross[1]==title),'url':absolute(BILLS,bb[0])})
    dump(D/'government.json',{'bills':gov_bills,'source':CLB or CLB_INDEX,'lawIndex':BILLS})
    for m in members.values():
        m['attendanceTopics']=sorted(m.pop('_att').items(),key=lambda x:(-x[1],x[0]))
        m['observedRoles']=sorted(m.pop('_role'));m['governmentRoles']=sorted(m.pop('_gov'));m['governmentKinds']=sorted(m.pop('_gkind') or m['_headerkind']);m.pop('_headerkind')
        m['position']=next((k for k in ['大臣・首相','副大臣・官房副長官','大臣政務官'] if k in m['governmentKinds']),None) or ('委員長等' if m['chairMeetings'] else '理事等' if m['directorMeetings'] else '一般議員')
        # 1 point per observed attendance or participation category; avoid awarding status alone.
        m['legacyScore']=m['meetings']+3*m['questions']+5*m['bills']+10*m['laws']
        m['score']=m['legacyScore']+m['attendance']+m['governmentMeetings']+m['governmentAttendance']+m['chairMeetings']+m['directorMeetings']+m['cosponsors']+3*m['amendments']+m['resolutions']
        m['events'].sort(key=lambda k:(events[k].get('date') or '',k),reverse=True)
    cohorts=defaultdict(list)
    for m in members.values():cohorts[(m['house'],m['position'])].append(m)
    for g in cohorts.values():
        avg=sum(m['score'] for m in g)/len(g)
        for m in g:
            m['roleAverage']=round(avg,1)
            m['roleDelta']=round(m['score']-avg,1)
            m['rolePeers']=len(g)
    meta['counts']['extended']={'attendanceHeaders':coverage['headers'],'attendanceHouse':{h:coverage[h] for h in counts_house},'attendanceRecords':coverage['attendanceRecords'],'unmatchedAttendanceNames':sum(unmatched.values()),'unmatchedGovernmentTurns':sum(gov_unmatched.values()),'headerMissing':coverage['missingHeaders'],'committeeRosters':dict(roster_coverage),'committeeMemberships':memberships,'governmentBills':len(gov_bills),'governmentBillsPassed':sum(x['status']=='成立' for x in gov_bills),'governmentBillsChecked':sum(x['confirmed'] for x in gov_bills),**{k:sum(m[k] for m in members.values()) for k in ['governmentMeetings','governmentTurns','governmentAttendance','chairMeetings','chairTurns','directorMeetings','amendments','resolutions']}}
    meta['sources'].update({'衆院委員名簿':LCOM,'参院委員名簿（例）':UCOM+'l0064.htm','閣法一覧':CLB or CLB_INDEX})
    meta['method']='観測した委員出席・理事出席・議事運営・政府側出席／発言会議を各1点、通常発言会議1点、質問主意書3点、議員立法提出5点、公布10点、提出賛成1点、修正動議3点、附帯決議の提案1点。会期中に確認できた役割別の平均ポイントとの差を参考表示する。閣法は個人得点に含まない。'
    meta['version']=2
    for h,code in [('衆議院','lower'),('参議院','upper')]:
        mm=[m for m in members.values() if m['house']==h];ev={k:events[k] for m in mm for k in m['events']}
        fs=[]
        for i in range(0,len(mm),20):
            f=f'{code}-members-{i//20:02}.json';dump(D/f,{'members':mm[i:i+20],'events':{}});fs.append(f)
        evitems=list(ev.items())
        for i in range(0,len(evitems),40):
            f=f'{code}-events-{i//40:02}.json';dump(D/f,{'members':[],'events':dict(evitems[i:i+40])});fs.append(f)
        for f in D.glob(code+'-*.json'):
            if f.name not in fs:f.unlink()
        meta['files'][code]=fs
    dump(D/'meta.json',meta)
    print('Extended:',meta['counts']['extended'],flush=True)
    print('Unmatched attendance:',unmatched.most_common(15),'government:',gov_unmatched.most_common(10),flush=True)
    print('Header sample:',header_counts[:8],flush=True)
counts_house=['衆議院','参議院']
if __name__=='__main__':main()
