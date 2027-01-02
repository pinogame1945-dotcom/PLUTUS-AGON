'use strict';
const el=document.getElementById('content');
const state={tab:'ranking',house:'lower',search:'',party:'',position:'',metric:'score',page:0,eventFilter:'すべて',eventPage:0,profileView:'overview',analysisView:'compare'}, store={};
const fields={score:'活動ポイント',roleDelta:'役割平均との差',attendance:'委員出席',meetings:'発言会議',turns:'通常発言回数',questions:'質問主意書',bills:'議員立法',laws:'公布法案',cosponsors:'提出賛成',directorMeetings:'理事等の出席',chairMeetings:'議事運営会議',chairTurns:'議事運営発言',governmentAttendance:'政府側出席',governmentMeetings:'政府側発言会議',governmentTurns:'政府側発言回数',amendments:'修正動議提出発言',resolutions:'附帯決議提案発言',voted:'賛否投票数'};
const roles=['一般議員','理事等','委員長等','大臣政務官','副大臣・官房副長官','大臣・首相'];
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=n=>Number(n??0).toLocaleString('ja-JP',{maximumFractionDigits:1});
const metricVal=(m,k)=>k==='roleDelta'&&m[k]>0?'+'+fmt(m[k]):fmt(m[k]);
const link=url=>/^https:\/\//.test(url??'')?esc(url):'#';
const anchor=(u,t)=>'<a href="'+link(u)+'" target="_blank" rel="noopener noreferrer">'+esc(t)+' ↗</a>';
const num=(m,f)=>Number(m[f]??0);
// The source preview is at the root; the public activity page lives one level down.
const assetPrefix=document.documentElement?.dataset?.assetPrefix==='../'?'../':'./';
let meta,activeMember=null,sequence=0,government=null,dataBase=assetPrefix+'data/',portraits={},analysisUI=null;
let profileOrigin=null,returnScroll=null,returnFocus=null;
const announce=message=>{const node=document.getElementById("activity-status");if(node)node.textContent=message};
function focusContent(target){const node=target||el.querySelector("h2")||el;if(!node.matches("a,button,input,select,[tabindex]"))node.tabIndex=-1;node.focus({preventScroll:true})}
function renderFocused(target){const done=render(),seq=sequence;done.then(()=>{if(seq===sequence)focusContent(typeof target==="function"?target():null)});return done}
const revision=()=>encodeURIComponent(meta.revision||meta.asOf||meta.version);
// The snapshot is static and sharded. Avoid a burst of 40+ requests at once, and
// recover from transient CDN/network errors without presenting partial rankings.
const shardQueue=[], pendingLoads={};let shardActive=0;
function drainShardQueue(){while(shardActive<6&&shardQueue.length){const {task,resolve,reject}=shardQueue.shift();shardActive++;Promise.resolve().then(task).then(resolve,reject).finally(()=>{shardActive--;drainShardQueue()})}}
function queueShard(task){return new Promise((resolve,reject)=>{shardQueue.push({task,resolve,reject});drainShardQueue()})}
async function fetchShard(url,request=fetch,pause=ms=>new Promise(r=>setTimeout(r,ms))){
 for(let attempt=0;attempt<3;attempt++){
  let response;
  try{response=await request(url)}catch(error){if(attempt===2)throw error;await pause(400*2**attempt);continue}
  if(response.ok)return response.json();
  if(attempt===2||![408,429,500,502,503,504].includes(response.status))throw Error('Data request failed: '+response.status);
  const header=response.headers?.get('Retry-After');let retry=0;
  if(header){retry=/^\d+$/.test(header)?Number(header)*1000:Math.max(0,Date.parse(header)-Date.now());if(!Number.isFinite(retry))retry=0;if(retry>10000)throw Error('Data temporarily unavailable')}
  await pause(Math.max(retry,400*2**attempt));
 }
}
// The publication build also emits revision-bound bundles; all original shards
// remain available for old snapshots and recovery from CDN/deployment skew.
const bundledActivity=document.documentElement?.dataset?.activityBundles==='true';
const originalLoads={};
async function loadOriginal(h){
 if(originalLoads[h])return originalLoads[h];
 originalLoads[h]=(async()=>{
  const files=meta.files[h],rev=revision();
  const results=await Promise.allSettled(files.map(file=>queueShard(()=>fetchShard(dataBase+file+'?v='+rev))));
  const failure=results.find(r=>r.status==='rejected');if(failure)throw failure.reason;
  const parts=results.map(r=>r.value);return {members:parts.flatMap(p=>p.members),events:Object.assign({},...parts.map(p=>p.events))};
 })();
 try{return await originalLoads[h]}catch(error){delete originalLoads[h];throw error}
}
async function loadPart(h,kind){
 const d=store[h]||(store[h]={members:null,events:null});
 if(d[kind]!==null)return d[kind];
 const key=h+'-'+kind;if(pendingLoads[key])return pendingLoads[key];
 pendingLoads[key]=(async()=>{
  if(bundledActivity){
   try{
    const value=await fetchShard(dataBase+'activity-'+h+'-'+kind+'.json?v='+revision());
    if(value.revision!==String(meta.revision||meta.asOf||meta.version)||value.house!==h||value.kind!==kind||
      (kind==='members'?!Array.isArray(value.members)||value.members.length!==meta.counts.roster[h==='lower'?'衆議院':'参議院']:!value.events||typeof value.events!=='object'||Array.isArray(value.events)))throw Error('Bundle mismatch');
    return d[kind]=value[kind];
   }catch(error){console.warn('Activity bundle unavailable; restoring original shards:',error)}
  }
  const full=await loadOriginal(h);d.members=full.members;d.events=full.events;return d[kind];
 })();
 try{return await pendingLoads[key]}finally{delete pendingLoads[key]}
}
async function load(h,needEvents=false){
 await Promise.all([loadPart(h,'members'),...(needEvents?[loadPart(h,'events')]:[])]);
 const d=store[h];
 if(needEvents&&d.members.some(m=>m.events.some(id=>!Object.hasOwn(d.events,id)))){
  const full=await loadOriginal(h);d.members=full.members;d.events=full.events;
  if(d.members.some(m=>m.events.some(id=>!Object.hasOwn(d.events,id))))throw Error('Incomplete activity records');
 }
 return d;
}
function buttons(){return '<div class="seg" role="group" aria-label="院"><button data-house="lower" aria-pressed="'+(state.house==='lower')+'" class="'+(state.house==='lower'?'active':'')+'">衆議院</button><button data-house="upper" aria-pressed="'+(state.house==='upper')+'" class="'+(state.house==='upper'?'active':'')+'">参議院</button></div>'}
function memberHref(id){return '#member='+encodeURIComponent(id)}
function openMember(id){if(!location.hash.startsWith('#member='))profileOrigin={tab:state.tab,view:state.analysisView,top:window.scrollY,id};state.eventFilter='すべて';state.eventPage=0;state.profileView='overview';const hash=memberHref(id);if(location.hash===hash)renderFocused();else location.hash=hash}
function analyzer(){return analysisUI||(analysisUI=AGONAnalysis.createUI({el,esc,fmt,options,buttons,portrait,memberHref,fields,roles,anchor}))}
function openAnalysis(view){
 state.tab='analysis';state.analysisView=view;
 const hash='#analysis='+view;if(location.hash===hash)renderFocused();else location.hash=hash;
}
function shortName(m){return String(m.name??'').split(/[\[［]/)[0].trim()}
function heading(m){return esc(shortName(m))}
function alternateName(m){const match=String(m.name??'').match(/[\[［]([^\]］]+)[\]］]/);return match?match[1].trim():''}
const normalizedName=s=>String(s??'').normalize('NFKC').replace(/[\s_]/g,'');
const normalizedKana=s=>normalizedName(s).replace(/[ァ-ヶ]/g,c=>String.fromCharCode(c.charCodeAt(0)-0x60));
function photoFor(m){
  const p=portraits[m.id];
  return p&&p.review_status==='auto_verified'&&p.member_id===m.id&&p.identity?.house===m.house&&p.identity?.name===normalizedName(m.name)&&p.identity?.kana===normalizedKana(m.kana)&&/^images\/[a-f0-9]{64}\.webp$/.test(p.local_path)?p:null;
}
function portrait(m,kind='small'){
  const p=photoFor(m);
  return '<span class="portrait portrait-'+kind+(p?'':' portrait-empty')+'" data-portrait-member="'+esc(m.id)+'" '+(p?'':'role="img" aria-label="写真なし"')+'>'+(p?'<img src="'+assetPrefix+'photos/'+esc(p.local_path)+'" alt="'+esc(m.name)+'" loading="lazy" decoding="async">':'')+'</span>';
}
function hydratePortraits(){
 const members=new Map(Object.values(store).flatMap(d=>d.members||[]).map(m=>[m.id,m]));
 for(const slot of el.querySelectorAll('.portrait-empty[data-portrait-member]')){
  const m=members.get(slot.dataset.portraitMember),p=m&&photoFor(m);if(!p)continue;
  const img=document.createElement('img');img.src=assetPrefix+'photos/'+p.local_path;img.alt=m.name;img.loading='lazy';img.decoding='async';
  slot.classList.remove('portrait-empty');slot.removeAttribute('role');slot.removeAttribute('aria-label');slot.append(img);
 }
}
function creditDetails(m){
 const p=photoFor(m);if(!p)return '';
 const by=p.attribution||p.author||'著作者表示なし';
 const mod=String(p.modifications||'').replace(/[（(]トリミングなし[）)]/g,'').replace(/WebP変換/g,'形式変換');
 const credit=p.credit&&p.credit!==by&&p.credit!=='Own work'?p.credit:'';
 return '<li class="credit-line"><span class="credit-member">'+heading(m)+'</span><span class="credit-links">'+anchor(p.source_url,by)+' · '+anchor(p.license_url,p.license)+' · '+anchor(p.source_url,p.title||p.source_file||'原典')+(credit?' · '+esc(credit):'')+(mod?' · '+esc(mod):'')+'</span></li>';
}
let creditsKey='';
function renderPhotoCredits(){
 const foot=document.getElementById('page-photo-credits');if(!foot)return;
 const ids=[...new Set([...el.querySelectorAll('[data-portrait-member] img')].map(img=>img.parentElement.dataset.portraitMember))];
 const single=!!el.querySelector('.profile-card');const key=JSON.stringify([single,ids]);if(key===creditsKey)return;creditsKey=key;
 const members=new Map(Object.values(store).flatMap(d=>d.members||[]).map(m=>[m.id,m]));
 const lines=ids.map(id=>members.get(id)).filter(Boolean).map(creditDetails).filter(Boolean);
 foot.hidden=!lines.length;
 if(!lines.length){foot.innerHTML='';return}
 const list='<ul class="credit-list">'+lines.join('')+'</ul>';
 foot.innerHTML=single?'<h2>写真の出典</h2>'+list:'<details><summary>写真の出典（'+fmt(lines.length)+'件）</summary>'+list+'</details>';
}
// Refresh page-end attribution whenever a screen, filter, page or selected analysis member changes.
if(typeof MutationObserver!=='undefined')new MutationObserver(renderPhotoCredits).observe(el,{childList:true,subtree:true});

function rankList(list,metric){const s=[...list].sort((a,b)=>num(b,metric)-num(a,metric)||a.name.localeCompare(b.name,'ja'));let rank=1;return s.map((m,i)=>{if(i&&num(m,metric)!==num(s[i-1],metric))rank=i+1;return {...m,rank}})}
function options(list,selected){return list.map(([k,v])=>'<option value="'+esc(k)+'" '+(k===selected?'selected':'')+'>'+esc(v)+'</option>').join('')}
function stat(k,v,accent=false){return '<div class="stat'+(accent?' key-stat':'')+'"><span>'+esc(k)+'</span><strong>'+esc(v)+'</strong></div>'}
// Controls stay mounted while filtering so Japanese IME composition and focus are not interrupted.
function memberList(d){
  const parties=[...new Set(d.members.map(m=>m.party))].sort((a,b)=>a.localeCompare(b,'ja'));
  const metricOptions=options(Object.entries(fields).filter(([k])=>k!=='voted'||state.house==='upper'),state.metric);
  const isRanking=state.tab==='ranking';
  el.innerHTML='<div class="section-head"><h2>'+(isRanking?'活動ランキング':'議員名鑑')+'</h2>'+buttons()+'</div>'+
    '<div class="controls list-controls"><input id="search" type="search" placeholder="議員名・読み・選挙区で検索" aria-label="議員検索" value="'+esc(state.search)+'">'+
    '<select id="party" aria-label="会派で絞る"><option value="">すべての会派</option>'+options(parties.map(p=>[p,p]),state.party)+'</select>'+
    '<select id="position" aria-label="役割で絞る"><option value="">すべての役割</option>'+options(roles.map(p=>[p,p]),state.position)+'</select></div>'+
    '<div class="list-toolbar"><div class="list-count"><span id="result-count" role="status"></span><button id="clear-filters" type="button" hidden>絞り込み解除</button></div><label class="sort-control"><span>並び順</span><select id="metric" aria-label="並び替え">'+metricOptions+'</select></label></div><div id="member-results"></div>';
  const search=document.getElementById('search');
  const changeSearch=()=>{state.search=search.value;state.page=0;renderMemberResults(d)};
  search.addEventListener('input',e=>{if(!e.isComposing)changeSearch()});
  search.addEventListener('compositionend',changeSearch);
  for(const k of ['party','position','metric'])document.getElementById(k).onchange=e=>{state[k]=e.target.value;state.page=0;renderMemberResults(d)};
  document.getElementById('clear-filters').onclick=()=>{
    state.search=state.party=state.position='';state.page=0;
    for(const k of ['search','party','position'])document.getElementById(k).value='';
    renderMemberResults(d);search.focus({preventScroll:true});
  };
  renderMemberResults(d);
}
function renderMemberResults(d){
  const pool=d.members.filter(m=>!state.position||m.position===state.position);
  const ranked=rankList(pool,state.metric),q=state.search.replace(/\s/g,'').toLowerCase();
  const filtered=ranked.filter(m=>(!state.party||m.party===state.party)&&(!q||[m.name,m.kana,m.district,m.party].some(v=>String(v??'').replace(/\s/g,'').toLowerCase().includes(q))));
  const colKeys=['attendance','meetings','governmentMeetings','questions','bills'].filter(k=>k!==state.metric);
  const isRanking=state.tab==='ranking';
  const rows=filtered.slice(state.page*40,(state.page+1)*40).map(m=>'<tr data-member-row="'+esc(m.id)+'"'+(isRanking&&m.rank<=3?' class="top-rank"':'')+'>'+
    (isRanking?'<td class="rank">'+fmt(m.rank)+'</td>':'')+
    '<td class="member"><a class="member-flex member-link" data-member="'+esc(m.id)+'" href="'+memberHref(m.id)+'">'+portrait(m)+'<span class="member-text"><span class="name">'+heading(m)+'</span><span class="row-sub">'+esc(m.party)+' · '+esc(m.district)+' · '+esc(m.position)+'</span></span></a></td><td class="num">'+metricVal(m,state.metric)+'</td>'+colKeys.map(k=>'<td class="hide-mobile">'+fmt(m[k])+'</td>').join('')+'</tr>').join('');
  document.getElementById('result-count').textContent=fmt(filtered.length)+'人';
  document.getElementById('clear-filters').hidden=!(state.search||state.party||state.position);
  const pages=Math.max(1,Math.ceil(filtered.length/40));
  document.getElementById('member-results').innerHTML='<div class="table-shell"><table class="member-table'+(isRanking?'':' directory-table')+'"><thead><tr>'+
    (isRanking?'<th scope="col" title="選択した院・役割内の順位。会派や検索による絞り込み前の順位を表示します。" aria-label="選択した院・役割内の順位">順位</th>':'')+
    '<th scope="col" class="member">議員</th><th scope="col">'+esc(fields[state.metric])+'</th>'+colKeys.map(k=>'<th scope="col" class="hide-mobile">'+esc(fields[k])+'</th>').join('')+'</tr></thead><tbody>'+
    (rows||'<tr><td colspan="'+(colKeys.length+(isRanking?3:2))+'" class="empty-result">一致する議員がいません</td></tr>')+'</tbody></table></div>'+
    (pages>1?'<div class="pager"><button data-page="-1" '+(state.page===0?'disabled':'')+'>前へ</button><span>'+fmt(state.page+1)+' / '+fmt(pages)+'</span><button data-page="1" '+((state.page+1)*40>=filtered.length?'disabled':'')+'>次へ</button></div>':'');
}
function bars(title,topics,empty){const max=Math.max(1,...topics.map(x=>x[1]));return '<section class="panel"><h3>'+esc(title)+'</h3>'+(topics.length?topics.map(([k,v])=>'<div class="bar-row"><span>'+esc(k)+'</span><div class="bar"><i style="width:'+(100*v/max)+'%"></i></div><strong>'+fmt(v)+'</strong></div>').join(''):'<p class="notice">'+esc(empty)+'</p>')+'</section>'}
function statset(title,entries){return '<section class="stats-group"><h3 class="stats-heading">'+esc(title)+'</h3><div class="stats compact-stats">'+entries.map(([k,v])=>stat(k,fmt(v))).join('')+'</div></section>'}
function profile(d,id){
  const m=d.members.find(x=>x.id===id);if(!m){el.innerHTML='<p class="notice error">該当する議員が見つかりません。</p><button class="back" data-back>一覧に戻る</button>';return}
  activeMember=id;const rank=rankList(d.members,'score').find(x=>x.id===id).rank;
  const roleRank=rankList(d.members.filter(x=>x.position===m.position),'score').find(x=>x.id===id).rank;
  const events=d.events?m.events.map(x=>d.events[x]).filter(Boolean):[], eventCount=d.events?events.length:m.events.length, types=['すべて',...new Set(events.map(x=>x.kind))];
  const filtered=state.eventFilter==='すべて'?events:events.filter(x=>x.kind===state.eventFilter);
  const general=[['委員出席',m.attendance],['通常発言会議',m.meetings],['通常発言回数',m.turns],['質問主意書',m.questions],['議員立法提出',m.bills],['提出賛成',m.cosponsors],['公布法案',m.laws],['修正動議・修正案提出発言',m.amendments],['附帯決議提案発言',m.resolutions]];
  const official=[['理事・幹事出席',m.directorMeetings],['議事運営会議',m.chairMeetings],['議事運営発言',m.chairTurns],['政府側出席',m.governmentAttendance],['政府側発言会議',m.governmentMeetings],['政府側発言回数',m.governmentTurns]];
  const committees=m.committee??[];
  const tabs=[['overview','成績'],['activity','活動記録'],['committees','所属委員会']];
  const alias=alternateName(m);
  const person='<div class="profilehead"><div class="profile-person"><div class="profile-photo">'+portrait(m,'profile')+'</div><div class="profile-person-text"><div class="profile-meta">'+esc(m.house)+' · '+esc(m.party)+' · '+esc(m.position)+'</div><h2>'+heading(m)+'</h2>'+(alias?'<p class="alias">'+esc(alias)+'</p>':'')+'<p class="reading">'+esc(m.kana)+'</p><p class="district">'+esc(m.district)+'</p><p class="term">'+(m.house==='衆議院'?'当選 '+esc(m.term)+'回':'任期満了 '+esc(m.term))+'</p><a class="official" href="'+link(m.profile)+'" target="_blank" rel="noopener noreferrer">公式プロフィール ↗</a></div></div></div>';
  const actions='<div class="profile-actions"><button class="analysis-action primary-action" data-member-compare="'+esc(m.id)+'">比較に追加</button><button class="analysis-action" data-member-trend="'+esc(m.id)+'">活動推移</button></div>';
  const headline='<div class="stats profile-stats">'+stat('活動ポイント',fmt(m.score),true)+stat('院内順位',fmt(rank)+'位')+stat('同役割内順位',fmt(roleRank)+'位 / '+fmt(m.rolePeers)+'人')+stat('役割平均との差',metricVal(m,'roleDelta'))+'</div>';
  const tabHtml='<nav class="profile-nav" aria-label="議員詳細">'+tabs.map(([key,label])=>'<button data-profile-view="'+key+'" class="'+(state.profileView===key?'active':'')+'" '+(state.profileView===key?'aria-current="page"':'')+'>'+label+(key==='activity'?' <span>'+fmt(eventCount)+'</span>':'')+'</button>').join('')+'</nav>';
  const overview='<div class="profile-overview">'+statset('議員活動',general)+statset('委員会運営・政務',official)+(m.governmentRoles?.length?'<p class="notice role-note">会議録上の政府側肩書：'+m.governmentRoles.map(esc).join(' / ')+'</p>':'')+(m.house==='参議院'?statset('本会議・記名採決',[['賛否投票',m.voted],['投票なし（記録）',m.notVoted],['投票記録数',m.recordedVotes]]):'')+'<div class="profile-charts">'+bars('委員会等への出席',m.attendanceTopics??[],'対象の出席記録なし')+bars('通常発言した会議',m.topics??[],'対象の発言記録なし')+'</div></div>';
  const committeesHtml='<section class="panel"><h3>委員会名簿</h3>'+(committees.length?'<ul class="committee-list">'+committees.map(c=>'<li><span>'+anchor(c.url,c.name)+'</span><b>'+esc(c.role)+'</b><small>'+esc(c.asOf)+'</small></li>').join('')+'</ul>':'<p class="notice">公開名簿に掲載された所属委員会はありません。</p>')+'<p class="notice">取得日時点の所属を表示しています。</p></section>';
  const pageSize=25, pages=Math.max(1,Math.ceil(filtered.length/pageSize));state.eventPage=Math.min(state.eventPage,pages-1);
  const recordHtml='<section class="panel"><div class="section-head"><h3>活動記録</h3><span class="muted">'+fmt(filtered.length)+'件</span></div><label class="event-filter"><span>活動の種類</span><select id="event-type">'+options(types.map(t=>[t,t]),state.eventFilter)+'</select></label><ul class="events">'+(filtered.slice(state.eventPage*pageSize,(state.eventPage+1)*pageSize).map(e=>'<li class="event"><span class="event-meta"><time>'+esc(e.date||'日付不明')+'</time><span>'+esc(e.kind)+'</span></span><div>'+anchor(e.url,e.title||e.kind)+(e.status?'<small>'+esc(e.status)+'</small>':'')+'</div></li>').join('')||'<li class="notice">対象の公開記録なし</li>')+'</ul>'+(pages>1?'<div class="pager"><button data-event-page="-1" '+(state.eventPage===0?'disabled':'')+'>前へ</button><span>'+fmt(state.eventPage+1)+' / '+fmt(pages)+'</span><button data-event-page="1" '+(state.eventPage+1>=pages?'disabled':'')+'>次へ</button></div>':'')+'</section>';
  el.innerHTML='<button class="back" data-back>‹ '+(state.tab==='analysis'?'分析に戻る':'一覧に戻る')+'</button><section class="profile-card">'+person+headline+'<p class="profile-caption">同じ役割の平均 '+fmt(m.roleAverage)+'点 <button class="text-link" data-tab="rules">集計ルール ↗</button></p>'+actions+'</section>'+tabHtml+(state.profileView==='activity'?recordHtml:state.profileView==='committees'?committeesHtml:overview);
  const filter=document.getElementById('event-type');if(filter)filter.onchange=e=>{state.eventFilter=e.target.value;state.eventPage=0;profile(d,id);document.getElementById('event-type')?.focus()};
}
function parties(d){
 const groups=new Map();for(const m of d.members){if(state.position&&m.position!==state.position)continue;const g=groups.get(m.party)||[];g.push(m);groups.set(m.party,g)}
 const rows=[...groups].map(([party,g])=>{const total=g.reduce((v,m)=>v+num(m,state.metric),0);return {party,n:g.length,total,avg:total/g.length,attendance:g.reduce((v,m)=>v+m.attendance,0)/g.length}}).sort((a,b)=>b.avg-a.avg);
 const metrics=Object.entries(fields).filter(([k])=>k!=='voted'||state.house==='upper');
 el.innerHTML='<div class="section-head"><h2>会派成績</h2>'+buttons()+'</div><div class="controls"><select id="position" aria-label="役割で絞る"><option value="">すべての役割</option>'+options(roles.map(x=>[x,x]),state.position)+'</select><select id="metric" aria-label="成績指標">'+options(metrics,state.metric)+'</select></div><div class="table-shell"><table class="party-table"><thead><tr><th scope="col">会派</th><th scope="col">人数</th><th scope="col" aria-label="'+esc(fields[state.metric])+'の1人平均（降順）">1人平均</th><th scope="col">合計</th></tr></thead><tbody>'+rows.map(g=>'<tr><td class="member"><button class="name" data-party="'+esc(g.party)+'" aria-label="'+esc(g.party)+'の議員一覧">'+esc(g.party)+' <span aria-hidden="true">›</span></button><button class="party-analysis-link" data-party-analysis="'+esc(g.party)+'">詳細分析 ›</button></td><td>'+fmt(g.n)+'</td><td class="num">'+fmt(g.avg)+'</td><td>'+fmt(g.total)+'</td></tr>').join('')+'</tbody></table></div>';
 for(const k of ['position','metric'])document.getElementById(k).onchange=e=>{state[k]=e.target.value;parties(d)};
}
async function governmentPage(seq){
 if(!government){const r=await fetch(dataBase+'government.json?v='+revision());if(!r.ok)throw Error('government');government=await r.json()}
 if(seq!==sequence)return;
 const bills=government.bills,groups=new Map();for(const b of bills){const a=groups.get(b.ministry||'主管省庁不明')||{n:0,passed:0};a.n++;a.passed+=b.status==='成立';groups.set(b.ministry||'主管省庁不明',a)}
 const maxSubmitted=Math.max(1,...[...groups.values()].map(x=>x.n));
 el.innerHTML='<div class="section-head"><h2>内閣法案</h2></div><div class="stats">'+stat('提出法案',fmt(bills.length),true)+stat('成立',fmt(bills.filter(b=>b.status==='成立').length))+stat('成立以外',fmt(bills.filter(b=>b.status!=='成立').length))+stat('主管省庁',fmt(groups.size))+'</div><section class="panel government-ministries"><div class="section-head"><h3>主管省庁別</h3><span class="muted">成立 / 提出</span></div>'+[...groups].sort((a,b)=>b[1].n-a[1].n).map(([k,v])=>'<div class="bar-row"><span>'+esc(k)+'</span><div class="bar ministry-track" aria-hidden="true"><span class="ministry-total" style="width:'+100*v.n/maxSubmitted+'%"><i style="width:'+100*v.passed/v.n+'%"></i></span></div><strong>'+fmt(v.passed)+'/'+fmt(v.n)+'</strong></div>').join('')+'</section><section class="panel"><h3>法案一覧</h3><ul class="events">'+bills.map(b=>'<li class="event"><span>閣法 '+fmt(b.number)+'<br>'+esc(b.ministry||'主管省庁不明')+'</span><div>'+anchor(b.url,b.title)+' <small>'+esc(b.status)+'</small></div></li>').join('')+'</ul><p class="notice">'+anchor(government.source,'内閣法制局')+' · '+anchor(government.lawIndex,'衆議院法案一覧')+'</p></section>';
}
function rules(){
 const c=meta.counts,x=c.extended;el.innerHTML='<section class="panel rules"><h2>集計ルール</h2><p>第'+meta.session+'回国会（'+esc(meta.from)+'〜'+esc(meta.until)+'）の公開資料。データ取得日 '+esc(meta.asOf)+'。</p><h3>活動ポイント</h3><dl><dt>委員出席・通常発言会議・理事等の出席・議事運営会議・政府側出席・政府側発言会議　各1点</dt><dd>議員名が確認できた同一会議で、各活動種別を1回。委員長の進行と政府答弁は通常発言から分けます。発言回数の多さは直接加点しません。</dd><dt>質問主意書3点 / 議員立法提出5点 / 公布追加10点 / 提出賛成1点</dt><dd>公式の提出者・賛成者一覧を氏名照合。政府提出法案は個人の得点外。</dd><dt>修正動議・修正案提出発言3点 / 附帯決議案提案発言1点</dt><dd>会議録で実際の提出を明言した代表発言のみ。全提案者や成立を網羅する指標ではありません。</dd></dl><h3>役割別評価</h3><p>会期中の政府側発言・出席や議事運営、理事としての出席から役割を分類。複数の役割の場合は政務、委員長等、理事等を優先。役割平均との差は、同じ院・同じ役割の平均ポイントとの差。</p><p>採決は参議院のみ。投票なしは欠席とは限りません。会議録から実際の出席を確認できますが、委員の異動により出席義務のある会議数が確定できないため、出席率・欠席数は未算出。委員名簿の取得時点の所属は会期中全期間に遡及しません。点は公開された活動量であり、政策や能力の評価ではありません。</p><h3>集計対象</h3><ul><li>議員名簿：衆議院 '+fmt(c.roster['衆議院'])+'人／参議院 '+fmt(c.roster['参議院'])+'人</li><li>会議録：'+fmt(c.meetings.meetings)+'会議、'+fmt(c.meetings.records)+'発言記録</li><li>委員出席：'+fmt(x.attendanceHeaders)+'会議、延べ'+fmt(x.attendanceRecords)+'人回</li><li>委員名簿：衆院 '+fmt(x.committeeRosters['衆議院'])+'種類／参院 '+fmt(x.committeeRosters['参議院'])+'種類、延べ'+fmt(x.committeeMemberships)+'人枠</li><li>政府側発言：'+fmt(x.governmentTurns)+'件／議事運営発言 '+fmt(x.chairTurns)+'件</li><li>質問主意書：'+fmt(c.questions.rows)+'件／議員立法 '+fmt(c.bills.pages)+'件</li><li>修正動議・修正案提出発言：'+fmt(x.amendments)+'件／附帯決議提案発言 '+fmt(x.resolutions)+'件</li><li>参院記名採決：'+fmt(c.votes.parsed)+'件／閣法 '+fmt(x.governmentBills)+'件</li></ul><p>質問主意書・法案は公式一覧の掲載範囲。共同名義の省略表記は推定で補いません。未取得のデータを活動なしとはみなしません。</p><h3>公式出典</h3><ul>'+Object.entries(meta.sources).map(([k,v])=>'<li>'+anchor(v,k)+'</li>').join('')+'</ul><p>'+anchor('https://github.com/pinogame1945-dotcom/PLUTUS-AGON','公開データ・ソースコード')+'</p>'+((meta.warnings||[]).length?'<p>一部の共同提出者・委員会名簿など、公開資料で確認できない項目は集計対象外です。</p>':'')+'</section>';
}
async function loadCommitteeData(){if(store.both)return store.both;const [lower,upper]=await Promise.all([load('lower',true),load('upper',true)]);return store.both={members:[...lower.members,...upper.members],events:{...lower.events,...upper.events}}}
async function render(){
 const seq=++sequence;
 const hash=location.hash, match=hash.match(/^#analysis=(compare|trend|committee|party)$/);
 if(match){state.tab='analysis';state.analysisView=match[1]}
 if(analysisUI)analysisUI.cleanChart();
 document.querySelectorAll('.nav [data-tab]').forEach(b=>{const active=b.dataset.tab===state.tab;b.classList.toggle('active',active);if(active)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});
 let id=null;
 if(hash.startsWith('#member=')){
  try{id=decodeURIComponent(hash.slice(8))}catch{el.innerHTML='<p class="notice error">議員のURLが正しくありません。</p><button class="back" data-back>一覧に戻る</button>';return}
 }
 activeMember=null;
 if(!id&&state.tab==='rules'){rules();announce('集計ルールを表示しました');return}
 el.innerHTML='<p class="notice">データを読み込んでいます…</p>';announce('データを読み込んでいます');
 try{
  if(!id&&state.tab==='government'){await governmentPage(seq);if(seq===sequence)announce('内閣法案を表示しました');return}
  const h=id?(id.startsWith('参議院-')?'upper':'lower'):state.house;
  const needEvents=id?state.profileView==='activity':state.tab==='analysis'&&state.analysisView==='trend';
  const d=await (!id&&state.tab==='analysis'&&state.analysisView==='committee'?loadCommitteeData():load(h,needEvents));if(seq!==sequence)return;
  if(id)profile(d,id);
  else if(state.tab==='parties')parties(d);
  else if(state.tab==='analysis')analyzer().render(state.analysisView,d,h,meta);
  else memberList(d);
  announce((el.querySelector('h2')?.textContent||'データ')+'を表示しました');
 }catch(e){if(seq===sequence){announce('データの読み込みに失敗しました');el.innerHTML='<div class="load-error panel"><p class="notice error">データを読み込めませんでした。</p><button class="analysis-action primary-action" data-retry>再試行</button></div>'}console.error(e)}
}
document.addEventListener('click',e=>{
 const memberLink=e.target.closest('a[data-member]');
 if(memberLink){if(e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;e.preventDefault();openMember(memberLink.dataset.member);return}
 const row=e.target.closest('[data-member-row]');
 if(row&&!e.target.closest('a,button,input,select,summary')&&e.button===0&&!e.metaKey&&!e.ctrlKey&&!e.shiftKey&&!e.altKey){openMember(row.dataset.memberRow);return}
 const b=e.target.closest('button');if(!b)return;
 if(b.hasAttribute('data-init-retry')){init()}
 else if(b.hasAttribute('data-retry')){renderFocused()}

 else if(b.dataset.profileView&&activeMember){state.profileView=b.dataset.profileView;state.eventPage=0;const view=state.profileView,d=store[activeMember.startsWith('参議院-')?'upper':'lower'];if(view==='activity'&&!d.events){const done=render(),seq=sequence;done.then(()=>{if(seq===sequence)document.querySelector('[data-profile-view="'+view+'"]')?.focus({preventScroll:true})})}else{profile(d,activeMember);document.querySelector('[data-profile-view="'+view+'"]')?.focus({preventScroll:true})}}
 else if(b.dataset.eventPage&&activeMember){state.eventPage+=Number(b.dataset.eventPage);profile(store[activeMember.startsWith('参議院-')?'upper':'lower'],activeMember);focusContent(el.querySelector('#event-type'));document.querySelector('.profile-nav')?.scrollIntoView({block:'start'})}
 else if(b.dataset.tab){state.tab=b.dataset.tab;state.page=0;state.eventFilter='すべて';state.eventPage=0;state.profileView='overview';if(state.tab==='analysis'){openAnalysis(state.analysisView)}else if(location.hash)location.hash='';else{renderFocused();if(b.closest('footer'))window.scrollTo({top:Math.max(0,document.querySelector('main').offsetTop-12),behavior:'instant'})}}
 else if(b.dataset.analysisView){openAnalysis(b.dataset.analysisView)}
 else if(b.dataset.house){state.house=b.dataset.house;state.page=0;state.party='';if(state.house==='lower'&&state.metric==='voted')state.metric='score';renderFocused(()=>el.querySelector('[data-house="'+state.house+'"]'))}
 else if(b.dataset.partyAnalysis){analyzer().chooseParty(b.dataset.partyAnalysis,state.house,state.position,state.metric);openAnalysis('party')}
 else if(b.dataset.party){state.tab='ranking';state.party=b.dataset.party;state.page=0;state.search='';renderFocused()}
 else if(b.dataset.memberCompare||b.dataset.memberTrend){
  const mid=b.dataset.memberCompare||b.dataset.memberTrend,h=mid.startsWith('参議院-')?'upper':'lower';state.house=h;
  if(b.dataset.memberCompare){analyzer().addCompare(mid,h);openAnalysis('compare')}else{analyzer().chooseTrend(mid,h);openAnalysis('trend')}
 }
 else if(b.dataset.member){openMember(b.dataset.member)}
 else if(b.hasAttribute('data-back')){returnScroll=profileOrigin?.tab===state.tab&&(state.tab!=='analysis'||profileOrigin.view===state.analysisView)?profileOrigin.top:null;returnFocus=returnScroll!==null?profileOrigin.id:null;profileOrigin=null;if(state.tab==='analysis')openAnalysis(state.analysisView);else location.hash=''}
 else if(b.dataset.page){state.page+=Number(b.dataset.page);renderFocused(()=>el.querySelector('.member-table [data-member]'));window.scrollTo({top:Math.max(0,document.querySelector('main').offsetTop-12),behavior:'instant'})}
 
});
document.addEventListener('error',e=>{if(e.target?.matches?.('.portrait img')){e.target.parentElement.classList.add('portrait-empty');e.target.remove()}},true);
window.addEventListener('hashchange',e=>{if(!location.hash&&state.tab==='analysis'&&e.oldURL&&new URL(e.oldURL).hash.startsWith('#analysis='))state.tab='ranking';const restore=returnScroll,id=returnFocus;returnScroll=returnFocus=null;const next=sequence+1;const done=render();window.scrollTo({top:Math.max(0,document.querySelector('main').offsetTop-12),behavior:'instant'});done.then(()=>{if(sequence===next){const link=id?[...el.querySelectorAll('[data-member]')].find(a=>a.dataset.member===id):null;focusContent(link);if(restore!==null)window.scrollTo({top:restore,behavior:'instant'})}})});
async function init(){
 el.innerHTML='<p class="notice">公開記録を読み込んでいます…</p>';
 try{
  const requested=new URLSearchParams(location.search).get('session');
  fetch(assetPrefix+'photos/manifest.json',{cache:'no-cache',...(typeof AbortSignal!=='undefined'&&AbortSignal.timeout?{signal:AbortSignal.timeout(6000)}:{})}).then(async p=>{if(p.ok){const value=await p.json();if(value.version===1&&value.photos&&typeof value.photos==='object'){portraits=value.photos;hydratePortraits()}}}).catch(e=>console.warn('Portraits unavailable:',e));
  // On the unqualified current-session URL, metadata is independent of the session list.
  const currentMeta=!requested?fetch(assetPrefix+'data/meta.json',{cache:'no-cache'}).catch(()=>null):null;
  // Old snapshots without a session index remain compatible.
  const response=await fetch(assetPrefix+'data/sessions.json',{cache:'no-cache'});
  if(response.ok){
   const index=await response.json(), entries=index.sessions.filter(e=>Number.isInteger(e.session)&&e.session>0);
   const selected=entries.find(e=>String(e.session)===requested)||entries.find(e=>e.session===index.latest);
   if(selected?.archived)dataBase=assetPrefix+'data/archive/'+selected.session+'/';
   if(entries.length>1&&selected){
    const select=document.getElementById('session-select');
    select.innerHTML=entries.map(e=>'<option value="'+e.session+'" '+(e.session===selected.session?'selected':'')+'>第'+e.session+'回国会'+(e.archived?'（過去）':'')+'</option>').join('');
    select.hidden=false;
    document.getElementById('season').hidden=true;
    select.onchange=()=>{const url=new URL(location.href);url.searchParams.set('session',select.value);url.hash='';location.href=url.toString()};
   }
  }
  const r=(dataBase===assetPrefix+'data/'&&currentMeta?await currentMeta:null)||await fetch(dataBase+'meta.json',{cache:'no-cache'});if(!r.ok)throw Error('meta');
  meta=await r.json();
  document.getElementById('season').textContent='第'+meta.session+'回国会';
  document.getElementById('total').textContent=fmt(Object.values(meta.counts.roster).reduce((a,b)=>a+b,0));
  document.getElementById('range').textContent=meta.from.replace(/-/g,'/')+' – '+meta.until.slice(5).replace('-','/');
  render();
 }catch(e){el.innerHTML='<div class="load-error panel"><p class="notice error">集計データを読み込めません。</p><button class="analysis-action primary-action" data-init-retry>再試行</button></div>';console.error(e)}
}
init();
