'use strict';
const el=document.getElementById('content');
const state={tab:'ranking',house:'lower',search:'',party:'',position:'',metric:'score',page:0,eventFilter:'すべて',analysisView:'compare'}, store={};
const fields={score:'活動ポイント',roleDelta:'役割平均との差',attendance:'委員出席',meetings:'発言会議',turns:'通常発言回数',questions:'質問主意書',bills:'議員立法',laws:'公布法案',cosponsors:'提出賛成',directorMeetings:'理事等の出席',chairMeetings:'議事運営会議',chairTurns:'議事運営発言',governmentAttendance:'政府側出席',governmentMeetings:'政府側発言会議',governmentTurns:'政府側発言回数',amendments:'修正動議提出発言',resolutions:'附帯決議提案発言',voted:'賛否投票数'};
const roles=['一般議員','理事等','委員長等','大臣政務官','副大臣・官房副長官','大臣・首相'];
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=n=>Number(n??0).toLocaleString('ja-JP',{maximumFractionDigits:1});
const metricVal=(m,k)=>k==='roleDelta'&&m[k]>0?'+'+fmt(m[k]):fmt(m[k]);
const link=url=>/^https:\/\//.test(url??'')?esc(url):'#';
const anchor=(u,t)=>'<a href="'+link(u)+'" target="_blank" rel="noopener noreferrer">'+esc(t)+' ↗</a>';
const num=(m,f)=>Number(m[f]??0);
let meta,activeMember=null,sequence=0,government=null,dataBase='./data/',portraits={},analysisUI=null;
const revision=()=>encodeURIComponent(meta.revision||meta.asOf||meta.version);
async function load(h){if(store[h])return store[h];const files=meta.files[h];const parts=await Promise.all(files.map(x=>fetch(dataBase+x+'?v='+revision()).then(r=>{if(!r.ok)throw Error(x);return r.json()})));return store[h]={members:parts.flatMap(p=>p.members),events:Object.assign({},...parts.map(p=>p.events))}}
function buttons(){return '<div class="seg" aria-label="院"><button data-house="lower" class="'+(state.house==='lower'?'active':'')+'">衆議院</button><button data-house="upper" class="'+(state.house==='upper'?'active':'')+'">参議院</button></div>'}
function openMember(id){location.hash='member='+encodeURIComponent(id)}
function analyzer(){return analysisUI||(analysisUI=AGONAnalysis.createUI({el,esc,fmt,options,buttons,portrait,photoCredit,fields,roles,anchor}))}
function openAnalysis(view){
 state.tab='analysis';state.analysisView=view;
 const hash='#analysis='+view;if(location.hash===hash)render();else location.hash=hash;
}
function heading(m){return esc(m.name)}
const normalizedName=s=>String(s??'').normalize('NFKC').replace(/[\s_]/g,'');
const normalizedKana=s=>normalizedName(s).replace(/[ァ-ヶ]/g,c=>String.fromCharCode(c.charCodeAt(0)-0x60));
function photoFor(m){
  const p=portraits[m.id];
  return p&&p.review_status==='auto_verified'&&p.member_id===m.id&&p.identity?.house===m.house&&p.identity?.name===normalizedName(m.name)&&p.identity?.kana===normalizedKana(m.kana)&&/^images\/[a-f0-9]{64}\.webp$/.test(p.local_path)?p:null;
}
function portrait(m,kind='small'){
  const p=photoFor(m);
  return '<span class="portrait portrait-'+kind+(p?'':' portrait-empty')+'" '+(p?'':'role="img" aria-label="写真未取得"')+'>'+(p?'<img src="./photos/'+esc(p.local_path)+'" alt="'+esc(m.name)+'" loading="lazy" decoding="async">':'')+'</span>';
}
function photoCredit(m,full=false){
 const p=photoFor(m);if(!p)return '';
 const by=p.attribution||p.author;
 const officialMark=p.source_kind==='kantei_official'&&!full?' · PLUTUS-AGON加工':'';
 return '<span class="photo-credit'+(full?' photo-credit-full':'')+'" title="'+esc(by+' / '+p.license)+'"><a href="'+link(p.source_url)+'" target="_blank" rel="noopener noreferrer">'+esc(by)+'</a> · <a href="'+link(p.license_url)+'" target="_blank" rel="noopener noreferrer">'+esc(p.license)+'</a>'+officialMark+(full?'<span class="photo-details">'+esc(p.title||p.source_file)+'<br>'+esc(p.credit&&p.credit!==by?p.credit+' · ':'')+esc(p.modifications)+'</span>':'')+'</span>';
}

function rankList(list,metric){const s=[...list].sort((a,b)=>num(b,metric)-num(a,metric)||a.name.localeCompare(b.name,'ja'));let rank=1;return s.map((m,i)=>{if(i&&num(m,metric)!==num(s[i-1],metric))rank=i+1;return {...m,rank}})}
function options(list,selected){return list.map(([k,v])=>'<option value="'+esc(k)+'" '+(k===selected?'selected':'')+'>'+esc(v)+'</option>').join('')}
function stat(k,v,accent=false){return '<div class="stat'+(accent?' key-stat':'')+'"><span>'+esc(k)+'</span><strong>'+esc(v)+'</strong></div>'}
function memberList(d){
  const pool=d.members.filter(m=>!state.position||m.position===state.position);
  const ranked=rankList(pool,state.metric), q=state.search.replace(/\s/g,'').toLowerCase();
  const filtered=ranked.filter(m=>(!state.party||m.party===state.party)&&(!q||[m.name,m.kana,m.district,m.party].some(v=>String(v??'').replace(/\s/g,'').toLowerCase().includes(q))));
  const parties=[...new Set(d.members.map(m=>m.party))].sort((a,b)=>a.localeCompare(b,'ja'));
  const metricOptions=options(Object.entries(fields).filter(([k])=>k!=='voted'||state.house==='upper'),state.metric);
  const colKeys=['attendance','meetings','governmentMeetings','questions','bills'].filter(k=>k!==state.metric);
  const rows=filtered.slice(state.page*40,(state.page+1)*40).map(m=>'<tr><td class="rank">'+(state.tab==='ranking'?fmt(m.rank):'—')+'</td><td class="member"><div class="member-flex">'+portrait(m)+'<div class="member-text"><button class="name" data-member="'+esc(m.id)+'">'+heading(m)+'</button><span class="row-sub">'+esc(m.party)+' · '+esc(m.district)+' · '+esc(m.position)+'</span><span class="row-sub mobile-only">出席 '+fmt(m.attendance)+' / 質疑 '+fmt(m.meetings)+' / 政務 '+fmt(m.governmentMeetings)+' / 法案 '+fmt(m.bills)+'</span>'+photoCredit(m)+'</div></div></td><td class="num">'+metricVal(m,state.metric)+'</td>'+colKeys.map(k=>'<td class="hide-mobile">'+fmt(m[k])+'</td>').join('')+'</tr>').join('');
  const leaders=state.tab==='ranking'&&!q&&!state.party?'<div class="leaders">'+ranked.slice(0,3).map(m=>'<div class="leader"><button class="leader-main" data-member="'+esc(m.id)+'"><span class="lead-rank">#'+fmt(m.rank)+'</span>'+portrait(m,'leader')+'<span class="lead-name">'+heading(m)+'</span><span class="party">'+esc(m.party)+' · '+esc(m.position)+'</span><span class="lead-score">'+metricVal(m,state.metric)+'<small>'+esc(fields[state.metric])+'</small></span></button>'+photoCredit(m)+'</div>').join('')+'</div>':'';
  el.innerHTML='<div class="section-head"><h2>'+(state.tab==='ranking'?'活動ランキング':'議員名鑑')+'</h2>'+buttons()+'</div>'+leaders+'<div class="controls"><input id="search" type="search" placeholder="議員名・選挙区で検索" aria-label="議員検索" value="'+esc(state.search)+'"><select id="party" aria-label="会派で絞る"><option value="">すべての会派</option>'+options(parties.map(p=>[p,p]),state.party)+'</select><select id="position" aria-label="役割で絞る"><option value="">すべての役割</option>'+options(roles.map(p=>[p,p]),state.position)+'</select><select id="metric" aria-label="並び替え">'+metricOptions+'</select></div><p class="notice">'+fmt(filtered.length)+'人 · 第'+meta.session+'回国会。活動ポイントは公開されている活動量の試算。役割選択で同じ役割の議員と比較できます。</p><div class="table-shell"><table><thead><tr><th>順位</th><th class="member">議員</th><th>'+esc(fields[state.metric])+'</th>'+colKeys.map(k=>'<th class="hide-mobile">'+esc(fields[k])+'</th>').join('')+'</tr></thead><tbody>'+(rows||'<tr><td colspan="8" style="text-align:center">一致する議員がいません</td></tr>')+'</tbody></table></div><div class="pager"><button data-page="-1" '+(state.page===0?'disabled':'')+'>前へ</button><span>'+fmt(state.page+1)+' / '+fmt(Math.max(1,Math.ceil(filtered.length/40)))+'</span><button data-page="1" '+((state.page+1)*40>=filtered.length?'disabled':'')+'>次へ</button></div>';
  document.getElementById('search').addEventListener('input',e=>{const pos=e.target.selectionStart;state.search=e.target.value;state.page=0;memberList(d);const n=document.getElementById('search');n.focus();try{n.setSelectionRange(pos,pos)}catch{}});
  for(const k of ['party','position','metric'])document.getElementById(k).onchange=e=>{state[k]=e.target.value;state.page=0;memberList(d)};
}
function bars(title,topics,empty){const max=Math.max(1,...topics.map(x=>x[1]));return '<section class="panel"><h3>'+esc(title)+'</h3>'+(topics.length?topics.map(([k,v])=>'<div class="bar-row"><span>'+esc(k)+'</span><div class="bar"><i style="width:'+(100*v/max)+'%"></i></div><strong>'+fmt(v)+'</strong></div>').join(''):'<p class="notice">'+esc(empty)+'</p>')+'</section>'}
function statset(title,entries){return '<h3 class="stats-heading">'+esc(title)+'</h3><div class="stats compact-stats">'+entries.map(([k,v])=>stat(k,fmt(v))).join('')+'</div>'}
function profile(d,id){
  const m=d.members.find(x=>x.id===id);if(!m){el.innerHTML='<p class="notice error">該当する議員が見つかりません。</p><button class="back" data-back>一覧に戻る</button>';return}
  activeMember=id;const rank=rankList(d.members,'score').find(x=>x.id===id).rank;
  const roleRank=rankList(d.members.filter(x=>x.position===m.position),'score').find(x=>x.id===id).rank;
  const events=m.events.map(x=>d.events[x]).filter(Boolean), types=['すべて',...new Set(events.map(x=>x.kind))];
  const filtered=state.eventFilter==='すべて'?events:events.filter(x=>x.kind===state.eventFilter);
  const general=[['委員出席',m.attendance],['通常発言会議',m.meetings],['通常発言回数',m.turns],['質問主意書',m.questions],['議員立法提出',m.bills],['提出賛成',m.cosponsors],['公布法案',m.laws],['修正動議・修正案提出発言',m.amendments],['附帯決議提案発言',m.resolutions]];
  const official=[['理事・幹事出席',m.directorMeetings],['議事運営会議',m.chairMeetings],['議事運営発言',m.chairTurns],['政府側出席',m.governmentAttendance],['政府側発言会議',m.governmentMeetings],['政府側発言回数',m.governmentTurns]];
  const committees=m.committee??[];
  el.innerHTML='<button class="back" data-back>← 一覧に戻る</button><div class="profilehead"><div class="profile-person">'+portrait(m,'profile')+'<div class="profile-person-text"><span class="party">'+esc(m.house)+' / '+esc(m.party)+' / '+esc(m.position)+'</span><h2>'+heading(m)+'</h2><p>'+esc(m.kana)+'</p><p>'+esc(m.district)+' · '+esc(m.term)+'</p>'+photoCredit(m,true)+'</div></div><div class="profile-actions"><div class="official">'+anchor(m.profile,'公式プロフィール')+'</div><button class="analysis-action" data-member-compare="'+esc(m.id)+'">比較に追加</button><button class="analysis-action" data-member-trend="'+esc(m.id)+'">活動推移</button></div></div><div class="stats">'+stat('活動ポイント',fmt(m.score),true)+stat('院内順位','#'+fmt(rank))+stat('同じ役割内順位','#'+fmt(roleRank)+' / '+fmt(m.rolePeers))+stat('役割平均との差',metricVal(m,'roleDelta'))+'</div><p class="notice">同じ院・確認できた役割の平均 '+fmt(m.roleAverage)+'点。役職による活動機会の違いを考慮する参考値。</p>'+statset('議員活動',general)+statset('委員会運営・政務',official)+(m.governmentRoles?.length?'<p class="notice role-note">会議録上の政府側肩書：'+m.governmentRoles.map(esc).join(' / ')+'</p>':'')+(m.house==='参議院'?statset('本会議・記名採決',[['賛否投票',m.voted],['投票なし（記録）',m.notVoted],['投票記録数',m.recordedVotes]]):'<p class="notice">衆院個人別本会議採決・本会議出席は未集計。</p>')+bars('出席した委員会等',m.attendanceTopics??[],'対象の出席記録なし')+bars('通常発言した会議',m.topics??[],'対象となる発言記録なし')+'<section class="panel"><h3>委員名簿の掲載状況</h3>'+(committees.length?'<ul class="committee-list">'+committees.map(c=>'<li><span>'+anchor(c.url,c.name)+'</span><b>'+esc(c.role)+'</b><small>'+esc(c.asOf)+'</small></li>').join('')+'</ul>':'<p class="notice">取得した名簿に掲載なし。</p>')+'<p class="notice">取得時点の名簿であり、会期中全期間の所属・出席義務を示すものではありません。</p></section><section class="panel"><h3>活動記録 <span class="party">'+fmt(events.length)+'件</span></h3><div class="filters">'+types.map(t=>'<button class="filter-btn '+(t===state.eventFilter?'active':'')+'" data-event="'+esc(t)+'">'+esc(t)+'</button>').join('')+'</div><ul class="events">'+(filtered.map(e=>'<li class="event"><span>'+esc(e.date||'日付未取得')+'<br>'+esc(e.kind)+'</span><div>'+anchor(e.url,e.title||e.kind)+(e.status?'<small>'+esc(e.status)+'</small>':'')+'</div></li>').join('')||'<li class="notice">対象の公開記録なし</li>')+'</ul></section>';
}
function parties(d){
 const groups=new Map();for(const m of d.members){if(state.position&&m.position!==state.position)continue;const g=groups.get(m.party)||[];g.push(m);groups.set(m.party,g)}
 const rows=[...groups].map(([party,g])=>{const total=g.reduce((v,m)=>v+num(m,state.metric),0);return {party,n:g.length,total,avg:total/g.length,attendance:g.reduce((v,m)=>v+m.attendance,0)/g.length}}).sort((a,b)=>b.avg-a.avg);
 const metrics=Object.entries(fields).filter(([k])=>k!=='voted'||state.house==='upper');
 el.innerHTML='<div class="section-head"><h2>会派成績</h2>'+buttons()+'</div><div class="controls"><select id="position" aria-label="役割で絞る"><option value="">すべての役割</option>'+options(roles.map(x=>[x,x]),state.position)+'</select><select id="metric" aria-label="成績指標">'+options(metrics,state.metric)+'</select></div><p class="notice">議員一人当たりの平均で比較。同じ役割に絞ることもできます。</p><div class="table-shell"><table><thead><tr><th>会派</th><th>人数</th><th>'+esc(fields[state.metric])+' 平均</th><th>合計</th></tr></thead><tbody>'+rows.map(g=>'<tr><td class="member"><button class="name" data-party="'+esc(g.party)+'">'+esc(g.party)+'</button><button class="party-analysis-link" data-party-analysis="'+esc(g.party)+'">詳細分析 ›</button></td><td>'+fmt(g.n)+'</td><td class="num">'+fmt(g.avg)+'</td><td>'+fmt(g.total)+'</td></tr>').join('')+'</tbody></table></div>';
 for(const k of ['position','metric'])document.getElementById(k).onchange=e=>{state[k]=e.target.value;parties(d)};
}
async function governmentPage(seq){
 if(!government){const r=await fetch(dataBase+'government.json?v='+revision());if(!r.ok)throw Error('government');government=await r.json()}
 if(seq!==sequence)return;
 const bills=government.bills,groups=new Map();for(const b of bills){const a=groups.get(b.ministry||'主管省庁未照合')||{n:0,passed:0};a.n++;a.passed+=b.status==='成立';groups.set(b.ministry||'主管省庁未照合',a)}
 el.innerHTML='<div class="section-head"><h2>内閣法案</h2></div><div class="stats">'+stat('提出法案',fmt(bills.length),true)+stat('成立',fmt(bills.filter(b=>b.status==='成立').length))+stat('主管省庁',fmt(groups.size))+stat('2資料一致',fmt(bills.filter(b=>b.confirmed).length))+'</div><p class="notice">内閣の立法実績。主管省庁は内閣法制局一覧で照合。個々の大臣の活動ポイントには加えていません。</p><section class="panel"><h3>主管省庁別</h3>'+[...groups].sort((a,b)=>b[1].n-a[1].n).map(([k,v])=>'<div class="bar-row"><span>'+esc(k)+'</span><div class="bar"><i style="width:'+100*v.passed/Math.max(...[...groups.values()].map(x=>x.n))+'%"></i></div><strong>'+fmt(v.passed)+'/'+fmt(v.n)+'</strong></div>').join('')+'</section><section class="panel"><h3>法案一覧</h3><ul class="events">'+bills.map(b=>'<li class="event"><span>閣法 '+fmt(b.number)+'<br>'+esc(b.ministry||'主管省庁未照合')+'</span><div>'+anchor(b.url,b.title)+' <small>'+esc(b.status)+'</small></div></li>').join('')+'</ul><p class="notice">'+anchor(government.source,'内閣法制局')+' · '+anchor(government.lawIndex,'衆議院法案一覧')+'</p></section>';
}
function rules(){
 const c=meta.counts,x=c.extended;el.innerHTML='<section class="panel rules"><h2>集計ルール</h2><p>第'+meta.session+'回国会（'+esc(meta.from)+'〜'+esc(meta.until)+'）の公開資料。データ取得日 '+esc(meta.asOf)+'。</p><h3>活動ポイント（試作）</h3><dl><dt>委員出席・通常発言会議・理事等の出席・議事運営会議・政府側出席・政府側発言会議　各1点</dt><dd>議員名が確認できた同一会議で、各活動種別を1回。委員長の進行と政府答弁は通常発言から分けます。発言回数の多さは直接加点しません。</dd><dt>質問主意書3点 / 議員立法提出5点 / 公布追加10点 / 提出賛成1点</dt><dd>公式の提出者・賛成者一覧を氏名照合。政府提出法案は個人の得点外。</dd><dt>修正動議・修正案提出発言3点 / 附帯決議案提案発言1点</dt><dd>会議録で実際の提出を明言した代表発言のみ。全提案者や成立を網羅する指標ではありません。</dd></dl><h3>役割別評価</h3><p>会期中の政府側発言・出席や議事運営、理事としての出席から役割を分類。複数の役割の場合は政務、委員長等、理事等を優先。役割平均との差は、同じ院・同じ役割の平均ポイントとの差。野球のWARと同一の指標ではありません。</p><p>採決は参議院のみ。投票なしは欠席とは限りません。会議録から実際の出席を確認できますが、委員の異動により出席義務のある会議数が確定できないため、出席率・欠席数は未算出。委員名簿の取得時点の所属は会期中全期間に遡及しません。点は公開された活動量であり、政策や能力の評価ではありません。</p><h3>取得したデータ</h3><ul><li>議員名簿：衆議院 '+fmt(c.roster['衆議院'])+'人／参議院 '+fmt(c.roster['参議院'])+'人</li><li>会議録：'+fmt(c.meetings.meetings)+'会議、'+fmt(c.meetings.records)+'発言レコード</li><li>委員出席：'+fmt(x.attendanceHeaders)+'会議、延べ'+fmt(x.attendanceRecords)+'人回（氏名照合未完 '+fmt(x.unmatchedAttendanceNames)+'件）</li><li>委員名簿：衆院 '+fmt(x.committeeRosters['衆議院'])+'種類／参院 '+fmt(x.committeeRosters['参議院'])+'種類、延べ'+fmt(x.committeeMemberships)+'人枠</li><li>政府側発言：'+fmt(x.governmentTurns)+'件／議事運営発言 '+fmt(x.chairTurns)+'件</li><li>質問主意書：'+fmt(c.questions.rows)+'件／議員立法 '+fmt(c.bills.pages)+'件</li><li>修正動議・修正案提出発言：'+fmt(x.amendments)+'件／附帯決議提案発言 '+fmt(x.resolutions)+'件</li><li>参院記名採決：'+fmt(c.votes.parsed)+'件／閣法 '+fmt(x.governmentBills)+'件</li></ul><p>質問主意書・法案は公式一覧の掲載範囲。共同名義の省略表記は推定で補いません。未取得のデータを活動なしとはみなしません。</p><h3>公式出典</h3><ul>'+Object.entries(meta.sources).map(([k,v])=>'<li>'+anchor(v,k)+'</li>').join('')+'</ul>'+((meta.warnings||[]).length?'<h3>取得上の注意</h3><ul>'+meta.warnings.map(w=>'<li>'+esc(w)+'</li>').join('')+'</ul>':'')+'</section>';
}
async function loadCommitteeData(){if(store.both)return store.both;const [lower,upper]=await Promise.all([load('lower'),load('upper')]);return store.both={members:[...lower.members,...upper.members],events:{...lower.events,...upper.events}}}
async function render(){
 const seq=++sequence;
 const hash=location.hash, match=hash.match(/^#analysis=(compare|trend|committee|party)$/);
 if(match){state.tab='analysis';state.analysisView=match[1]}
 if(analysisUI)analysisUI.cleanChart();
 document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('active',b.dataset.tab===state.tab));
 const id=hash.startsWith('#member=')?decodeURIComponent(hash.slice(8)):null;
 activeMember=null;
 if(!id&&state.tab==='rules'){rules();return}
 el.innerHTML='<p class="notice">データを読み込んでいます…</p>';
 try{
  if(!id&&state.tab==='government'){await governmentPage(seq);return}
  const h=id?(id.startsWith('参議院-')?'upper':'lower'):state.house;
  const d=await (!id&&state.tab==='analysis'&&state.analysisView==='committee'?loadCommitteeData():load(h));if(seq!==sequence)return;
  if(id)profile(d,id);
  else if(state.tab==='parties')parties(d);
  else if(state.tab==='analysis')analyzer().render(state.analysisView,d,h,meta);
  else memberList(d);
 }catch(e){if(seq===sequence)el.innerHTML='<p class="notice error">データを読み込めません。再読み込みしてください。</p>';console.error(e)}
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b)return;
 if(b.dataset.tab){state.tab=b.dataset.tab;state.page=0;state.eventFilter='すべて';if(state.tab==='analysis'){openAnalysis(state.analysisView)}else if(location.hash)location.hash='';else render()}
 else if(b.dataset.analysisView){openAnalysis(b.dataset.analysisView)}
 else if(b.dataset.house){state.house=b.dataset.house;state.page=0;state.party='';if(state.house==='lower'&&state.metric==='voted')state.metric='score';render()}
 else if(b.dataset.partyAnalysis){analyzer().chooseParty(b.dataset.partyAnalysis,state.house,state.position,state.metric);openAnalysis('party')}
 else if(b.dataset.party){state.tab='ranking';state.party=b.dataset.party;state.page=0;state.search='';render()}
 else if(b.dataset.memberCompare||b.dataset.memberTrend){
  const mid=b.dataset.memberCompare||b.dataset.memberTrend,h=mid.startsWith('参議院-')?'upper':'lower';state.house=h;
  if(b.dataset.memberCompare){analyzer().addCompare(mid,h);openAnalysis('compare')}else{analyzer().chooseTrend(mid,h);openAnalysis('trend')}
 }
 else if(b.dataset.member){state.eventFilter='すべて';openMember(b.dataset.member)}
 else if(b.hasAttribute('data-back')){if(state.tab==='analysis')openAnalysis(state.analysisView);else location.hash=''}
 else if(b.dataset.page){state.page+=Number(b.dataset.page);render();window.scrollTo({top:document.querySelector('main').offsetTop,behavior:'instant'})}
 else if(b.dataset.event&&activeMember){state.eventFilter=b.dataset.event;profile(store[activeMember.startsWith('参議院-')?'upper':'lower'],activeMember)}
});
document.addEventListener('error',e=>{if(e.target?.matches?.('.portrait img')){e.target.parentElement.classList.add('portrait-empty');e.target.remove()}},true);
window.addEventListener('hashchange',e=>{if(!location.hash&&state.tab==='analysis'&&e.oldURL&&new URL(e.oldURL).hash.startsWith('#analysis='))state.tab='ranking';render();window.scrollTo({top:document.querySelector('main').offsetTop,behavior:'instant'})});
async function init(){
 try{
  const requested=new URLSearchParams(location.search).get('session');
  const portraitRequest=fetch('./photos/manifest.json',{cache:'no-cache',...(typeof AbortSignal!=='undefined'&&AbortSignal.timeout?{signal:AbortSignal.timeout(6000)}:{})}).catch(()=>null);
  // Old snapshots without a session index remain compatible.
  const response=await fetch('./data/sessions.json',{cache:'no-cache'});
  if(response.ok){
   const index=await response.json(), entries=index.sessions.filter(e=>Number.isInteger(e.session)&&e.session>0);
   const selected=entries.find(e=>String(e.session)===requested)||entries.find(e=>e.session===index.latest);
   if(selected?.archived)dataBase='./data/archive/'+selected.session+'/';
   if(entries.length>1&&selected){
    const select=document.getElementById('session-select');
    select.innerHTML=entries.map(e=>'<option value="'+e.session+'" '+(e.session===selected.session?'selected':'')+'>第'+e.session+'回国会'+(e.archived?'（過去）':'')+'</option>').join('');
    select.hidden=false;
    document.getElementById('season').hidden=true;
    select.onchange=()=>{const url=new URL(location.href);url.searchParams.set('session',select.value);url.hash='';location.href=url.toString()};
   }
  }
  const r=await fetch(dataBase+'meta.json',{cache:'no-cache'});if(!r.ok)throw Error('meta');
  meta=await r.json();
  try{const p=await portraitRequest;if(p?.ok){const value=await p.json();if(value.version===1&&value.photos&&typeof value.photos==='object')portraits=value.photos}}catch(e){console.warn('Portraits unavailable:',e)}
  document.getElementById('season').textContent='第'+meta.session+'回国会';
  document.getElementById('total').textContent=fmt(Object.values(meta.counts.roster).reduce((a,b)=>a+b,0));
  document.getElementById('range').textContent=meta.from.slice(5).replace('-','/')+'–'+meta.until.slice(5).replace('-','/');
  render();
 }catch(e){el.innerHTML='<p class="notice error">集計データを読み込めません。</p>';console.error(e)}
}
init();
