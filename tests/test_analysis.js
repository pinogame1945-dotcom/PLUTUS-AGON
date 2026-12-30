'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const A=require('../analysis.js');
const members=[{id:'a',name:'架空A',party:'P',score:11,laws:0,events:['x','y','z','u','x']},{id:'b',name:'架空B',party:'P',score:1,laws:1,events:['x','w']},{id:'c',name:'架空C',party:'Q',score:-5,events:[]}];
const events={
 x:{id:'x',kind:'委員会出席',title:'委員会',url:'https://kokkai.ndl.go.jp/txt/meeting',date:'2026-11-01'},
 y:{id:'y',kind:'質疑・討論',title:'委員会',url:'https://kokkai.ndl.go.jp/txt/meeting',date:'2026-11-01'},
 z:{id:'z',kind:'議員立法',title:'法案',url:'https://example.org/bill',date:'2026-11-08'},
 u:{id:'u',kind:'質問主意書',title:'質問',date:null},
 w:{id:'w',kind:'採決',status:'投票なし',date:'2026-11-08'}
};
assert.equal(A.summary(members,'score').median,1);
assert.equal(A.summary(members,'score').q1,-2);
assert.deepEqual(A.summary([],'score').mean,null);
const bins=A.histogram(members.slice(0,2),members,'score');
assert.equal(bins.reduce((s,x)=>s+x.count,0),2);
assert.equal(bins.reduce((s,x)=>s+x.reference,0),3);
assert(bins[0].from<=-5);
assert.equal(A.rankFor(members,members[1],'score'),2);
let t=A.trend(members.slice(0,2),events,'2026-11-01','2026-11-08','score','weekly');
assert.deepEqual(t.points.map(x=>x.value),[3,5]);
assert.equal(t.total,8);
assert.equal(t.undated,3);
assert.equal(t.publicationBonus,10);
assert.deepEqual(A.trend(members.slice(0,2),events,'2026-11-01','2026-11-08','score','cumulative',true).points.map(x=>x.value),[1.5,4]);
assert.equal(A.trend(members,events,'2026-11-01','2026-11-08','採決').total,0);
assert.equal(A.trend(members,events,'2026-11-02','2026-11-08','score').outside,3);
let group=A.committeeIndex(members,events)[0];
assert.equal(group.meetings.size,1);
assert.equal(group.counts['委員会出席'],2);
assert.equal(group.counts['質疑・討論'],1);
assert.equal(group.members.get('a').counts['委員会出席'],1);
// Separate identically named committees by the actual hosting chamber.
const crossPeople=[{id:'L',house:'衆議院',events:['l','g']},{id:'U',house:'参議院',events:['u']}];
const crossEvents={
 l:{kind:'委員会出席',title:'経済産業委員会',url:'https://kokkai.ndl.go.jp/txt/l',date:'2026-11-01'},
 u:{kind:'委員会出席',title:'経済産業委員会',url:'https://kokkai.ndl.go.jp/txt/u',date:'2026-11-01'},
 g:{kind:'政府側発言',title:'経済産業委員会',url:'https://kokkai.ndl.go.jp/txt/u',date:'2026-11-01'}
};
const cg=A.committeeIndex(crossPeople,crossEvents);
assert.equal(cg.length,2);
assert.equal(cg.find(x=>x.house==='参議院').members.get('L').counts['政府側発言'],1);
assert.equal(cg.find(x=>x.house==='衆議院').counts['政府側発言'],0);
assert.equal(A.meetingHouses([crossPeople[0]],{g:{...crossEvents.g,meetingHouse:'参議院'}}).get('https://kokkai.ndl.go.jp/txt/u'),'参議院');
assert.equal(A.meetingHouses([crossPeople[0]],{g:crossEvents.g}).get('https://kokkai.ndl.go.jp/txt/u'),'開催院不明');
// Audit actual public snapshot. All current scores must reconcile with
// dated activity plus undated, out-of-period and promulgation bonus points.
const meta=JSON.parse(fs.readFileSync('data/meta.json', 'utf8'));
const bothPeople=[],bothEvents={};
for(const [house,files] of Object.entries(meta.files)){
 const people=[],ev={};
 for(const file of files){const x=JSON.parse(fs.readFileSync('data/'+file,'utf8'));people.push(...x.members);Object.assign(ev,x.events)}
 bothPeople.push(...people);Object.assign(bothEvents,ev);
 const full=A.trend(people,ev,meta.from,meta.until,'score','weekly');
 const total=people.reduce((s,m)=>s+m.score,0);
 assert.equal(full.total+full.undated+full.outside+full.publicationBonus,total,house+' score reconciliation');
 for(const m of people){
  const x=A.trend([m],ev,meta.from,meta.until,'score','cumulative');
  assert.equal(x.total+x.undated+x.outside+x.publicationBonus,m.score,m.id+' score reconciliation');
  assert.equal(x.points.at(-1).value,x.total);
 }
 for(const kind of A.MEETING_KINDS){const expected=people.reduce((s,m)=>s+new Set(m.events.filter(id=>ev[id]?.kind===kind)).size,0);assert.equal(A.committeeIndex(people,ev).reduce((s,g)=>s+g.counts[kind],0),expected,house+' '+kind)}
 const ref=A.histogram(people,people,'roleDelta');
 assert.equal(ref.reduce((s,x)=>s+x.count,0),people.length);
 console.log(house+': '+people.length+' members, '+total+' points reconciled');
}
const meetingMap=A.meetingHouses(bothPeople,bothEvents);
const groupings=A.committeeIndex(bothPeople,bothEvents);
assert.equal(groupings.reduce((s,g)=>s+g.meetings.size,0),meetingMap.size);
console.log('Meeting chamber evidence: '+meetingMap.size+' meetings, '+[...meetingMap.values()].filter(v=>v==='開催院不明').length+' unresolved');
console.log('Analysis tests: comparison, quantiles, histogram, event/date weights, deduplication, both houses passed.');
