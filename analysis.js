'use strict';
/* AGON analysis: derived only from the selected session's published member/event shards. */
(function(root){
  const WEIGHTS=Object.freeze({'委員会出席':1,'質疑・討論':1,'理事・幹事出席':1,'議事運営':1,'政府側出席':1,'政府側発言':1,'質問主意書':3,'議員立法':5,'提出賛成':1,'修正動議提出':3,'附帯決議提案':1});
  const MEETING_KINDS=['委員会出席','質疑・討論','理事・幹事出席','議事運営','政府側出席','政府側発言'];
  const TREND_METRICS=[['score','日付付き活動ポイント'],['委員会出席','委員会出席'],['質疑・討論','質疑・討論'],['政府側発言','政府側発言会議'],['議事運営','議事運営会議'],['議員立法','議員立法提出'],['採決','賛否投票']];
  const COLORS=['#18548a','#b05c30','#447960','#865c92'];
  const VIEW_TITLES={compare:'議員間比較',trend:'活動推移',committee:'委員会別分析',party:'会派詳細分析'};
  const n=(m,k)=>Number.isFinite(Number(m[k]))?Number(m[k]):0;
  const eventList=(m,events)=>[...new Set(m.events??[])].map(id=>events[id]).filter(Boolean);
  const quantile=(sorted,p)=>{if(!sorted.length)return null;const at=(sorted.length-1)*p,i=Math.floor(at);return sorted[i]+(sorted[Math.ceil(at)]-sorted[i])*(at-i)};
  function summary(list,key){
    const values=list.map(m=>n(m,key)).sort((a,b)=>a-b), total=values.reduce((a,b)=>a+b,0);
    return {count:values.length,total,mean:values.length?total/values.length:null,median:quantile(values,.5),q1:quantile(values,.25),q3:quantile(values,.75),min:values[0]??null,max:values.at(-1)??null};
  }
  function histogram(list,reference,key){
    const all=reference.map(m=>n(m,key));if(!all.length)return [];
    const min=Math.min(...all),max=Math.max(...all);
    // Equal-width bins with readable integer boundaries, including negative metrics.
    const raw=Math.max(1,(max-min)/7), mag=10**Math.floor(Math.log10(raw));
    const width=[1,2,5,10].map(x=>x*mag).find(x=>x>=raw)??10*mag;
    const step=Math.max(1,width),start=Math.floor(min/step)*step;
    const len=Math.floor((max-start)/step)+1;
    const bins=Array.from({length:len},(_,i)=>({from:start+i*step,to:start+(i+1)*step,count:0,reference:0}));
    const index=v=>Math.max(0,Math.min(bins.length-1,Math.floor((v-start)/step)));
    for(const m of list)bins[index(n(m,key))].count++;
    for(const v of all)bins[index(v)].reference++;
    return bins;
  }
  const parseDay=s=>/^\d{4}-\d{2}-\d{2}$/.test(s??'')&&Number.isFinite(Date.parse(s+'T00:00:00Z'))?Date.parse(s+'T00:00:00Z'):null;
  const DAY=86400000, iso=t=>new Date(t).toISOString().slice(0,10);
  function trend(members,events,from,until,metric='score',mode='weekly',perPerson=false){
    const start=parseDay(from),end=parseDay(until);
    if(start===null||end===null||end<start||end-start>3*366*DAY)return {points:[],undated:0,outside:0,publicationBonus:0,total:0};
    const interval=mode==='daily'?1:7, size=interval*DAY;
    const points=Array.from({length:Math.floor((end-start)/size)+1},(_,i)=>({start:iso(start+i*size),end:iso(Math.min(end,start+(i+1)*size-DAY)),value:0}));
    let undated=0,outside=0,publicationBonus=0,total=0;
    for(const m of members){
      if(metric==='score')publicationBonus+=10*n(m,'laws');
      for(const e of eventList(m,events)){
        const weight=metric==='score'?(WEIGHTS[e.kind]??0):e.kind===metric&&(metric!=='採決'||['賛成','反対'].includes(e.status))?1:0;
        if(!weight)continue;
        const when=parseDay(e.date);
        if(when===null){undated+=weight;continue}
        if(when<start||when>end){outside+=weight;continue}
        points[Math.floor((when-start)/size)].value+=weight;total+=weight;
      }
    }
    const divisor=perPerson?Math.max(1,members.length):1;let sum=0;
    for(const p of points){sum+=p.value;p.value=(mode==='cumulative'?sum:p.value)/divisor}
    return {points,undated:undated/divisor,outside:outside/divisor,publicationBonus:publicationBonus/divisor,total:total/divisor};
  }
  const meetingURL=e=>e.url.replace(/#.*$/,'').replace(/\/\d+$/,'');
  function meetingHouses(members,events){
    const evidence=new Map();
    for(const m of members)for(const e of eventList(m,events)){
      if(!MEETING_KINDS.includes(e.kind)||!e.url)continue;
      const url=meetingURL(e),a=evidence.get(url)??{explicit:new Set(),sameHouse:new Set()};
      if(e.meetingHouse)a.explicit.add(e.meetingHouse);
      // The collector assigns non-government meeting activities only via an
      // exact name match in the meeting's own chamber. Existing archived
      // event shards predate meetingHouse; this is evidence, not ID guessing.
      if(!['政府側出席','政府側発言'].includes(e.kind)&&['衆議院','参議院'].includes(m.house))a.sameHouse.add(m.house);
      evidence.set(url,a);
    }
    const map=new Map();
    for(const [url,a] of evidence){
      const chosen=a.explicit.size?a.explicit:a.sameHouse;
      map.set(url,chosen.size===1?[...chosen][0]:'開催院不明');
    }
    return map;
  }
  function committeeIndex(members,events){
    const groups=new Map(),houses=meetingHouses(members,events);
    for(const m of members){
      for(const e of eventList(m,events)){
        if(!MEETING_KINDS.includes(e.kind)||!e.title||!e.url)continue;
        const url=meetingURL(e),house=houses.get(url)??'開催院不明',key=house+'|'+e.title;
        let g=groups.get(key);
        if(!g){g={key,name:e.title,house,meetings:new Map(),members:new Map(),counts:Object.fromEntries(MEETING_KINDS.map(k=>[k,0]))};groups.set(key,g)}
        if(!g.meetings.has(url))g.meetings.set(url,{date:e.date,url});
        if(!g.members.has(m.id))g.members.set(m.id,{member:m,counts:Object.fromEntries(MEETING_KINDS.map(k=>[k,0])),seen:new Set()});
        const row=g.members.get(m.id),token=e.kind+'|'+url;
        if(!row.seen.has(token)){row.seen.add(token);row.counts[e.kind]++;g.counts[e.kind]++}
      }
    }
    return [...groups.values()].sort((a,b)=>b.meetings.size-a.meetings.size||a.name.localeCompare(b.name,'ja'));
  }
  function rankFor(list,member,key){return 1+list.filter(x=>n(x,key)>n(member,key)).length}
  function createUI(ctx){
    const {el,esc,fmt,options,buttons,portrait,memberHref,fields,roles,anchor}=ctx;
    const ui={compare:{lower:null,upper:null,group:'general'},trend:{lower:null,upper:null,scope:'member',metric:'score',mode:'weekly',perPerson:true},committee:{lower:'',upper:'',metric:'質疑・討論',page:0},party:{lower:'',upper:'',metric:'score',position:''}};
    let last=null, observer=null, chartCleanup=null, compareMessage='';
    const keyname=s=>String(s??'').normalize('NFKC').replace(/[\s_]/g,'').toLowerCase();
    const displayName=m=>String(m.name??'').split(/[\[［]/)[0].trim();
    const named=m=>'<a class="name" data-member="'+esc(m.id)+'" href="'+memberHref(m.id)+'">'+esc(displayName(m))+'</a>';
    const memberSearch=(list,q,exclude=[])=>{const query=keyname(q);return list.filter(m=>!exclude.includes(m.id)&&(!query||[m.name,m.kana,m.district,m.party].some(v=>keyname(v).includes(query)))).sort((a,b)=>n(b,'score')-n(a,'score')||a.name.localeCompare(b.name,'ja')).slice(0,8)};
    const asNum=x=>x===null||x===undefined?'—':fmt(x);
    const optionList=values=>values.map(x=>[x,x]);
    const metrics=h=>Object.entries(fields).filter(([k])=>k!=='voted'||h==='upper');
    function cleanChart(){observer?.disconnect();observer=null;if(chartCleanup)chartCleanup();chartCleanup=null}
    function header(view){
      return '<div class="section-head analysis-heading"><h2>'+VIEW_TITLES[view]+'</h2>'+buttons()+'</div><nav class="analysis-nav" aria-label="分析メニュー">'+Object.entries(VIEW_TITLES).map(([k,v])=>'<button data-analysis-view="'+k+'" class="'+(k===view?'active':'')+'" '+(k===view?'aria-current="page"':'')+'>'+esc(v)+'</button>').join('')+'</nav>';
    }
    function tile(label,value){return '<div class="analysis-stat"><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong></div>'}
    function select(label,id,values,value){return '<label class="analysis-control"><span>'+esc(label)+'</span><select id="'+id+'">'+options(values,value)+'</select></label>'}
    function bind(id,fn){const node=document.getElementById(id);if(node)node.onchange=e=>{fn(e.target.value);document.getElementById(id)?.focus({preventScroll:true})}}
    function update(){if(!last)return;const active=document.activeElement;render(...last);if(!active||!el.contains(active)&&active===document.body)return;
      let target=active.id?document.getElementById(active.id):null;
      for(const key of ['aMode','aCompareGroup','aPage'])if(!target&&active.dataset?.[key])target=[...el.querySelectorAll('button')].find(b=>b.dataset[key]===active.dataset[key]&&!b.disabled);
      if(!target&&active.dataset?.aRemove)target=[...el.querySelectorAll('[data-a-remove]')].at(-1)||document.getElementById('a-search');
      if(!target&&active.dataset?.aPick)target=document.getElementById('a-search')||el.querySelector('[data-a-remove]');
      if(target&&!target.disabled)target.focus({preventScroll:true});else if(active.dataset?.aPage){const heading=el.querySelector('.analysis-heading h2');heading.tabIndex=-1;heading.focus({preventScroll:true})}
    }
    function memberSlots(d,h,ids){
      return ids.map((id,i)=>{const m=d.members.find(x=>x.id===id);if(!m)return '';
        return '<article class="compare-card" data-member-row="'+esc(m.id)+'" style="--series:'+COLORS[i]+'"><div class="compare-person">'+portrait(m,'small')+'<div class="compare-name">'+named(m)+'<small>'+esc(m.party)+' · '+esc(m.position)+'</small><small class="compare-rank">院内 '+fmt(rankFor(d.members,m,'score'))+'位 · 同役割 '+fmt(rankFor(d.members.filter(x=>x.position===m.position),m,'score'))+'位</small></div></div><div class="compare-points"><span>活動ポイント</span><strong>'+fmt(m.score)+'</strong></div><button data-a-remove="'+esc(id)+'" class="icon-button" type="button" aria-label="'+esc(m.name+'を比較から外す')+'">×</button></article>';
      }).join('');
    }
    function searchBox(d,h,exclude,choose,placeholder='議員名・読みで検索'){
      const results=document.getElementById('a-search-results'),input=document.getElementById('a-search');
      if(!input||!results)return;
      const show=()=>{
        const found=memberSearch(d.members,input.value,exclude);
        results.innerHTML=found.length?found.map(m=>'<button type="button" data-a-pick="'+esc(m.id)+'"><strong>'+esc(m.name)+'</strong><span>'+esc(m.party)+' · '+esc(m.position)+'</span></button>').join(''):'<p class="notice">一致する議員がいません</p>';
        results.hidden=false;
      };
      input.oninput=show;input.onfocus=show;
      input.onkeydown=e=>{if(e.isComposing||e.keyCode===229)return;if(e.key==='Escape'){results.hidden=true;return}if(e.key==='Enter'&&!results.hidden){e.preventDefault();const first=results.querySelector('button');if(first)choose(first.dataset.aPick)}};
      results.onclick=e=>{const b=e.target.closest('[data-a-pick]');if(b)choose(b.dataset.aPick)};
      results.onkeydown=e=>{if(e.key==='Escape'){input.focus();results.hidden=true}};
      results.onfocusout=e=>{if(!results.contains(e.relatedTarget)&&e.relatedTarget!==input)results.hidden=true};
      input.onblur=()=>{setTimeout(()=>{if(!results.contains(document.activeElement))results.hidden=true},150)};
      input.placeholder=placeholder;
    }
    function searchMarkup(){return '<div class="analysis-search"><input id="a-search" type="search" aria-controls="a-search-results" aria-label="議員を検索" placeholder="議員名・読みで検索" autocomplete="off"><div class="analysis-results" id="a-search-results" role="group" aria-label="検索候補" hidden></div></div>'}
    function compare(d,h){
      const s=ui.compare;
      if(s[h]===null)s[h]=d.members.filter(m=>m.position==='一般議員').sort((a,b)=>n(b,'score')-n(a,'score')).slice(0,2).map(m=>m.id);
      s[h]=s[h].filter(id=>d.members.some(m=>m.id===id)).slice(0,4);
      const selected=s[h].map(id=>d.members.find(m=>m.id===id)),general=['attendance','meetings','turns','questions','bills','cosponsors','laws','amendments','resolutions',...(h==='upper'?['voted']:[])],official=['directorMeetings','chairMeetings','chairTurns','governmentAttendance','governmentMeetings','governmentTurns'];
      const keys=s.group==='general'?general:official;
      // All values share a single matrix. Relative bars still use each row's own maximum.
      const matrix=selected.length>=2?'<div class="table-shell comparison-shell" role="region" aria-label="議員活動指標の比較表" tabindex="0"><table class="compare-matrix"><thead><tr><th scope="col">指標</th>'+selected.map((m,i)=>'<th scope="col" style="--series:'+COLORS[i]+'">'+esc(displayName(m))+'</th>').join('')+'</tr></thead><tbody>'+keys.map(key=>{
        const max=Math.max(1,...selected.map(m=>n(m,key)));
        return '<tr data-metric="'+esc(key)+'"><th scope="row">'+esc(fields[key])+'</th>'+selected.map((m,i)=>'<td data-compare-member="'+esc(m.id)+'"><strong>'+fmt(n(m,key))+'</strong><div class="matrix-track" aria-hidden="true"><i style="width:'+100*n(m,key)/max+'%;background:'+COLORS[i]+'"></i></div></td>').join('')+'</tr>';
      }).join('')+'</tbody></table></div>':'';
      el.innerHTML=header('compare')+'<section class="analysis-block"><div class="analysis-row"><h3>比較する議員 <span class="muted">('+selected.length+'/4)</span></h3>'+(selected.length<4?searchMarkup():'<span class="muted">最大4人</span>')+'</div><div class="compare-cards">'+memberSlots(d,h,s[h])+(selected.length===0?'<p class="notice">検索して比較する議員を追加してください。</p>':'')+'</div>'+(compareMessage?'<p class="notice">'+esc(compareMessage)+'</p>':'')+(selected.length<2?'<p class="notice">2人以上を選ぶと指標を比較できます。</p>':'')+'</section>'+(selected.length>=2?'<section class="analysis-block"><div class="analysis-row"><h3>活動指標</h3><div class="seg analysis-seg"><button data-a-compare-group="general" aria-pressed="'+(s.group==='general')+'" class="'+(s.group==='general'?'active':'')+'">議員活動</button><button data-a-compare-group="official" aria-pressed="'+(s.group==='official')+'" class="'+(s.group==='official'?'active':'')+'">政務・運営</button></div></div>'+matrix+'<p class="analysis-note">棒の長さは指標ごとに、比較対象の最大値を100%として表示。</p></section>':'');
      searchBox(d,h,s[h],id=>{if(s[h].length<4&&!s[h].includes(id)){s[h].push(id);compareMessage='';update()}});
      el.querySelectorAll('[data-a-remove]').forEach(b=>b.onclick=()=>{s[h]=s[h].filter(id=>id!==b.dataset.aRemove);compareMessage='';update()});
      el.querySelectorAll('[data-a-compare-group]').forEach(b=>b.onclick=()=>{s.group=b.dataset.aCompareGroup;update();el.querySelector('[data-a-compare-group="'+s.group+'"]')?.focus({preventScroll:true})});
    }
    function trendPage(d,h,metadata){
      const s=ui.trend;
      if(!s[h]||!d.members.some(m=>m.id===s[h]))s[h]=[...d.members].sort((a,b)=>n(b,'score')-n(a,'score'))[0]?.id;
      if(h==='lower'&&s.metric==='採決')s.metric='score';
      const parties=[...new Set(d.members.map(m=>m.party))].sort((a,b)=>a.localeCompare(b,'ja'));
      if(!parties.includes(s[h+'Party']))s[h+'Party']=parties[0];
      const chosen=d.members.find(m=>m.id===s[h]);
      const group=s.scope==='member'?(chosen?[chosen]:[]):s.scope==='party'?d.members.filter(m=>m.party===s[h+'Party']):d.members;
      const per=s.scope!=='member'&&s.perPerson;
      const t=trend(group,d.events,metadata.from,metadata.until,s.metric,s.mode,per);
      const peak=t.points.reduce((best,p)=>!best||p.value>best.value?p:best,null);
      const title=s.scope==='member'?(chosen?displayName(chosen):'議員'):s.scope==='party'?s[h+'Party']:(h==='lower'?'衆議院':'参議院');
      const unit=s.metric==='score'?'点':'件';
      const format=per?(x=>Number(x).toLocaleString('ja-JP',{maximumFractionDigits:3})):fmt;
      const label=TREND_METRICS.find(([k])=>k===s.metric)?.[1]??s.metric;
      const rows=t.points.map(p=>'<tr><td>'+esc(p.start)+(p.start!==p.end?' 〜 '+esc(p.end):'')+'</td><td>'+format(p.value)+'</td></tr>').join('');
      el.innerHTML=header('trend')+'<section class="analysis-block"><div class="analysis-controls">'+select('対象','a-scope',[['member','議員'],['party','会派'],['house','院全体']],s.scope)+(s.scope==='party'?select('会派','a-trend-party',optionList(parties),s[h+'Party']):'')+select('指標','a-trend-metric',TREND_METRICS.filter(([k])=>k!=='採決'||h==='upper').map(([k,v])=>[k,k==='score'?'活動ポイント':v]),s.metric)+(s.scope!=='member'?select('集計','a-trend-scale',[['avg','1人当たり'],['sum','延べ合計']],per?'avg':'sum'):'')+'</div>'+(s.scope==='member'?'<div class="analysis-row trend-person"><div class="compare-person"'+(chosen?' data-member-row="'+esc(chosen.id)+'"':'')+'> '+(chosen?portrait(chosen,'small')+'<div>'+named(chosen)+'<small class="muted">'+esc(chosen.party)+' · '+esc(chosen.position)+'</small>'+'</div>':'')+'</div>'+searchMarkup()+'</div>':'')+'</section><section class="analysis-block"><div class="analysis-row"><div><h3>'+esc(title)+' · '+esc(label)+'</h3><span class="muted">'+esc(metadata.from)+' 〜 '+esc(metadata.until)+(per?' · 1人当たり':'')+'</span></div><div class="seg analysis-seg"><button data-a-mode="daily" aria-pressed="'+(s.mode==='daily')+'" class="'+(s.mode==='daily'?'active':'')+'">日別</button><button data-a-mode="weekly" aria-pressed="'+(s.mode==='weekly')+'" class="'+(s.mode==='weekly'?'active':'')+'">週別</button><button data-a-mode="cumulative" aria-pressed="'+(s.mode==='cumulative')+'" class="'+(s.mode==='cumulative'?'active':'')+'">累積</button></div></div><div class="analysis-chart"><canvas id="a-chart" role="img" aria-label="'+esc(title+'の'+label+'の推移。数値は下のデータ表でも確認できます。')+'"></canvas><div id="a-chart-tip" class="chart-tip" hidden></div></div><div class="analysis-stats trend-stats">'+tile('日付付き合計',format(t.total)+' '+unit)+tile(s.scope==='member'?(s.metric==='score'?'グラフ対象外':'グラフ対象外'):'対象議員',s.scope==='member'?fmt(t.undated+t.publicationBonus+t.outside)+' '+unit:fmt(group.length)+' 人')+(s.mode!=='cumulative'&&peak?tile('最多'+(s.mode==='daily'?'日':'週'),peak.start.slice(5)+' · '+format(peak.value)+' '+unit):'')+'</div><p class="analysis-note">'+(s.metric==='score'?'日付なし '+format(t.undated)+'点・公布追加 '+format(t.publicationBonus)+'点'+(t.outside?'・期間外 '+format(t.outside)+'点':'')+'はグラフの対象外。':'記録日で集計。日付なし・期間外の記録は除外。'+(s.metric==='採決'?'賛成・反対のみを計上。':'')+(t.undated+t.outside?' 対象外 '+format(t.undated+t.outside)+'件。':''))+'</p><details class="analysis-details"><summary>グラフの数値</summary><div class="table-shell"><table class="analysis-table"><thead><tr><th scope="col">期間</th><th scope="col">'+esc(label)+'</th></tr></thead><tbody>'+rows+'</tbody></table></div></details></section>';
      bind('a-scope',v=>{s.scope=v;update()});bind('a-trend-party',v=>{s[h+'Party']=v;update()});bind('a-trend-metric',v=>{s.metric=v;update()});bind('a-trend-scale',v=>{s.perPerson=v==='avg';update()});
      searchBox(d,h,chosen?[chosen.id]:[],id=>{s[h]=id;update()},'別の議員を検索');
      el.querySelectorAll('[data-a-mode]').forEach(b=>b.onclick=()=>{s.mode=b.dataset.aMode;update()});
      drawChart(t.points,s.mode,unit,format);
    }
    function drawChart(points,mode,unit,format){
      const canvas=document.getElementById('a-chart'),tip=document.getElementById('a-chart-tip');if(!canvas||!points.length)return;
      const ctx2=canvas.getContext('2d');if(!ctx2)return;
      let active=-1,hit=[],height=0;
      function draw(){
        const width=Math.max(240,canvas.clientWidth),h=width<520?230:300,dpr=Math.min(window.devicePixelRatio||1,2);
        canvas.width=Math.round(width*dpr);canvas.height=Math.round(h*dpr);canvas.style.height=h+'px';ctx2.setTransform(dpr,0,0,dpr,0,0);height=h;
        const left=width<440?40:54,right=14,top=15,bottom=38,pw=width-left-right,ph=h-top-bottom;
        const max=Math.max(.004,...points.map(x=>x.value)),raw=max/4,mag=10**Math.floor(Math.log10(raw)),step=Math.max(points.some(p=>!Number.isInteger(p.value))?0.001:1,([1,2,5,10].map(x=>x*mag).find(x=>x>=raw)??10*mag)),axis=step*4;
        ctx2.clearRect(0,0,width,h);ctx2.font='11px system-ui, sans-serif';ctx2.textBaseline='middle';ctx2.textAlign='right';
        for(let i=0;i<=4;i++){const v=axis*i/4,y=top+ph*(1-i/4);ctx2.strokeStyle='#dbe2e8';ctx2.lineWidth=1;ctx2.beginPath();ctx2.moveTo(left,y);ctx2.lineTo(width-right,y);ctx2.stroke();ctx2.fillStyle='#53616d';ctx2.fillText(format(v),left-7,y)}
        const dx=pw/Math.max(1,points.length),line=mode==='cumulative';hit=points.map((p,i)=>({x:left+dx*(i+.5),y:top+ph*(1-p.value/axis)}));
        if(line){
          ctx2.beginPath();hit.forEach((p,i)=>i?ctx2.lineTo(p.x,p.y):ctx2.moveTo(p.x,p.y));ctx2.strokeStyle=COLORS[0];ctx2.lineWidth=2.5;ctx2.stroke();
          ctx2.fillStyle=COLORS[0];for(const p of hit){ctx2.beginPath();ctx2.arc(p.x,p.y,3,0,2*Math.PI);ctx2.fill()}
        }else{for(let i=0;i<hit.length;i++){ctx2.fillStyle=i===active?'#123b65':COLORS[0];const w=Math.max(1,Math.min(33,dx*.68));ctx2.fillRect(hit[i].x-w/2,hit[i].y,w,top+ph-hit[i].y)}}
        const every=Math.max(1,Math.ceil(points.length/(width<480?4:8)));ctx2.textAlign='center';ctx2.fillStyle='#53616d';
        for(let i=0;i<points.length;i++){if(i%every!==0&&i!==points.length-1)continue;if(i===points.length-1&&i%every!==0&&i%every<every/2)continue;ctx2.fillText(points[i].start.slice(5).replace('-','/'),hit[i].x,h-18)}
        if(active>=0&&hit[active]){const p=hit[active];ctx2.strokeStyle='#53616d';ctx2.setLineDash([3,3]);ctx2.beginPath();ctx2.moveTo(p.x,top);ctx2.lineTo(p.x,top+ph);ctx2.stroke();ctx2.setLineDash([]);if(line){ctx2.fillStyle=COLORS[0];ctx2.beginPath();ctx2.arc(p.x,p.y,5,0,2*Math.PI);ctx2.fill()}}
      }
      const move=e=>{const rect=canvas.getBoundingClientRect(),x=e.clientX-rect.left;if(!hit.length)return;let best=0;for(let i=1;i<hit.length;i++)if(Math.abs(hit[i].x-x)<Math.abs(hit[best].x-x))best=i;active=best;draw();const p=points[best];tip.textContent=p.start+(p.start!==p.end?'〜'+p.end:'')+' / '+format(p.value)+' '+unit;tip.hidden=false;tip.style.left=Math.max(0,Math.min(canvas.clientWidth-tip.offsetWidth,hit[best].x-tip.offsetWidth/2))+'px';tip.style.top=Math.min(height-35,Math.max(0,hit[best].y-34))+'px'};
      const leave=()=>{active=-1;tip.hidden=true;draw()};
      canvas.addEventListener('pointermove',move);canvas.addEventListener('pointerdown',move);canvas.addEventListener('pointerleave',leave);
      chartCleanup=()=>{canvas.removeEventListener('pointermove',move);canvas.removeEventListener('pointerdown',move);canvas.removeEventListener('pointerleave',leave)};
      draw();if(typeof ResizeObserver!=='undefined'){observer=new ResizeObserver(()=>{if(canvas.isConnected)draw()});observer.observe(canvas.parentElement)}
    }
    function committeePage(d,h){
      const s=ui.committee,target=h==='lower'?'衆議院':'参議院',groups=committeeIndex(d.members,d.events).filter(g=>g.house===target||!['衆議院','参議院'].includes(g.house));
      if(!groups.length){el.innerHTML=header('committee')+'<p class="notice">この会期の委員会活動記録はありません。</p>';return}
      if(!groups.some(g=>g.key===s[h]))s[h]=groups[0].key;
      const g=groups.find(g=>g.key===s[h]);const records=[...g.members.values()].filter(row=>row.counts[s.metric]>0).sort((a,b)=>b.counts[s.metric]-a.counts[s.metric]||a.member.name.localeCompare(b.member.name,'ja'));
      s.page=Math.min(s.page,Math.max(0,Math.ceil(records.length/20)-1));
      const cols=[s.metric,...['委員会出席','質疑・討論','政府側発言','理事・幹事出席','議事運営'].filter(k=>k!==s.metric).slice(0,3)];
      const pageRows=records.slice(s.page*20,s.page*20+20).map(row=>'<tr data-member-row="'+esc(row.member.id)+'"><td class="rank">'+fmt(1+records.filter(x=>x.counts[s.metric]>row.counts[s.metric]).length)+'</td><td class="member"><div class="member-flex">'+portrait(row.member)+'<div class="member-text">'+named(row.member)+'<small class="row-sub">'+esc(row.member.house)+' · '+esc(row.member.party)+' · '+esc(row.member.position)+'</small>'+'</div></div></td>'+cols.map((k,i)=>'<td class="'+(i?'hide-mobile':'num')+'">'+fmt(row.counts[k])+'</td>').join('')+'</tr>').join('');
      const meetings=[...g.meetings.values()].sort((a,b)=>String(b.date??'').localeCompare(String(a.date??'')));
      el.innerHTML=header('committee')+'<section class="analysis-block"><div class="analysis-controls committee-controls">'+select('委員会・会議','a-committee',groups.map(x=>[x.key,(x.house===target?'':x.house+' · ')+x.name+'（'+x.meetings.size+'会議）']),g.key)+select('ランキング指標','a-committee-metric',optionList(MEETING_KINDS),s.metric)+'</div><h3 class="committee-title">'+esc(g.house)+' · '+esc(g.name)+'</h3><div class="analysis-stats">'+tile('記録会議',fmt(g.meetings.size)+' 件')+tile('委員出席',fmt(g.counts['委員会出席'])+' 人回')+tile('質疑・討論',fmt(g.counts['質疑・討論'])+' 人回')+tile('政府側発言',fmt(g.counts['政府側発言'])+' 人回')+'</div></section><section class="analysis-block"><div class="analysis-row"><h3>'+esc(s.metric)+'ランキング</h3><span class="muted">'+fmt(records.length)+'人</span></div><div class="table-shell"><table class="analysis-table ranked-table"><thead><tr><th>順位</th><th class="member">議員</th>'+cols.map((k,i)=>'<th class="'+(i?'hide-mobile':'')+'">'+esc(k)+'</th>').join('')+'</tr></thead><tbody>'+(pageRows||'<tr><td colspan="'+(cols.length+2)+'">対象記録なし</td></tr>')+'</tbody></table></div><div class="pager"><button data-a-page="-1" '+(!s.page?'disabled':'')+'>前へ</button><span>'+fmt(s.page+1)+' / '+fmt(Math.max(1,Math.ceil(records.length/20)))+'</span><button data-a-page="1" '+((s.page+1)*20>=records.length?'disabled':'')+'>次へ</button></div><p class="analysis-note">開催院別に集計。他院所属の政府側答弁・出席も含みます。</p><details class="analysis-details"><summary>会議の原典（'+fmt(meetings.length)+'件）</summary><ul class="events">'+meetings.map(m=>'<li class="event"><span>'+esc(m.date??'日付未取得')+'</span><div>'+anchor(m.url,g.name+' 会議録')+'</div></li>').join('')+'</ul></details></section>';
      bind('a-committee',v=>{s[h]=v;s.page=0;update()});bind('a-committee-metric',v=>{s.metric=v;s.page=0;update()});
      el.querySelectorAll('[data-a-page]').forEach(b=>b.onclick=()=>{s.page+=Number(b.dataset.aPage);update()});
    }
    function partyPage(d,h){
      const s=ui.party;if(h==='lower'&&s.metric==='voted')s.metric='score';
      const pool=d.members.filter(m=>!s.position||m.position===s.position);
      const parties=[...new Set(pool.map(m=>m.party))].sort((a,b)=>pool.filter(m=>m.party===b).length-pool.filter(m=>m.party===a).length||a.localeCompare(b,'ja'));
      if(!parties.includes(s[h]))s[h]=parties[0]??'';
      const list=pool.filter(m=>m.party===s[h]),v=summary(list,s.metric),ref=summary(pool,s.metric);
      const bins=histogram(list,pool,s.metric),maxPct=Math.max(1,...bins.flatMap(b=>[100*b.count/Math.max(1,list.length),100*b.reference/Math.max(1,pool.length)]));
      const ranks=[...list].sort((a,b)=>n(b,s.metric)-n(a,s.metric)||a.name.localeCompare(b.name,'ja')).slice(0,10);
      const fmtBound=x=>Number.isInteger(x)?fmt(x):fmt(x);
      const hrows=bins.map(b=>{const pct=100*b.count/Math.max(1,list.length),rp=100*b.reference/Math.max(1,pool.length);
        return '<div class="distribution-row"><span>'+fmtBound(b.from)+' – &lt;'+fmtBound(b.to)+'</span><div class="distribution-bars"><div class="distribution-line"><div class="analysis-track"><i style="width:'+100*pct/maxPct+'%;background:'+COLORS[0]+'"></i></div><strong>'+fmt(b.count)+'人 / '+fmt(pct)+'%</strong></div><div class="distribution-line"><div class="analysis-track"><i style="width:'+100*rp/maxPct+'%;background:#757575"></i></div><strong>'+fmt(rp)+'%</strong></div></div></div>';
      }).join('');
      el.innerHTML=header('party')+'<section class="analysis-block"><div class="analysis-controls">'+select('会派','a-party',optionList(parties),s[h])+select('役割','a-party-role',[['','すべての役割'],...optionList(roles)],s.position)+select('指標','a-party-metric',metrics(h),s.metric)+'</div><h3 class="committee-title">'+esc(s[h]||'対象なし')+' · '+esc(fields[s.metric])+'</h3><div class="analysis-stats">'+tile('対象議員',fmt(v.count)+' 人')+tile('平均',asNum(v.mean))+tile('中央値',asNum(v.median))+tile('合計',asNum(v.total))+'</div></section><section class="analysis-block"><div class="analysis-row"><h3>議員の成績分布</h3><span class="muted">院内の比較対象 '+fmt(ref.count)+'人</span></div><div class="chart-legend"><span><i style="background:'+COLORS[0]+'"></i>'+esc(s[h])+'</span><span><i style="background:#757575"></i>院内'+(s.position?'（同役割）':'全体')+'</span></div><div class="distribution">'+(hrows||'<p class="notice">対象なし</p>')+'</div><div class="quartile-note">25%点 '+asNum(v.q1)+' ／ 中央値 '+asNum(v.median)+' ／ 75%点 '+asNum(v.q3)+'</div><p class="analysis-note">会派内と院内の人数割合で比較。</p></section><section class="analysis-block"><div class="analysis-row"><h3>会派内上位議員</h3><span class="muted">'+esc(fields[s.metric])+'</span></div><div class="table-shell"><table class="analysis-table ranked-table"><thead><tr><th>順位</th><th class="member">議員</th><th>'+esc(fields[s.metric])+'</th></tr></thead><tbody>'+ranks.map(m=>'<tr data-member-row="'+esc(m.id)+'"><td class="rank">'+fmt(rankFor(list,m,s.metric))+'</td><td class="member"><div class="member-flex">'+portrait(m)+'<div class="member-text">'+named(m)+'<small class="row-sub">'+esc(m.position)+'</small>'+'</div></div></td><td class="num">'+fmt(n(m,s.metric))+'</td></tr>').join('')+'</tbody></table></div></section>';
      bind('a-party',v=>{s[h]=v;update()});bind('a-party-role',v=>{s.position=v;update()});bind('a-party-metric',v=>{s.metric=v;update()});
    }
    function render(view,d,h,metadata){
      cleanChart();last=[view,d,h,metadata];
      if(view==='compare')compare(d,h);
      else if(view==='trend')trendPage(d,h,metadata);
      else if(view==='committee')committeePage(d,h);
      else partyPage(d,h);
    }
    function addCompare(id,h){const list=ui.compare[h]??[];if(!list.includes(id)){if(list.length>=4){compareMessage='比較は最大4人です。現在の議員を外してから追加してください。';return}ui.compare[h]=[...list,id]}compareMessage=''}
    function chooseTrend(id,h){ui.trend.scope='member';ui.trend[h]=id}
    function chooseParty(party,h,position='',metric='score'){ui.party[h]=party;ui.party.position=position;ui.party.metric=metric}
    return {render,cleanChart,addCompare,chooseTrend,chooseParty};
  }
  const api={WEIGHTS,MEETING_KINDS,VIEW_TITLES,summary,histogram,trend,meetingHouses,committeeIndex,rankFor,createUI};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.AGONAnalysis=api;
})(globalThis);
