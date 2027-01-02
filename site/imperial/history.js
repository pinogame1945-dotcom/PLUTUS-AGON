"use strict";
const $=id=>document.getElementById(id), integer=new Intl.NumberFormat("ja-JP"), decimal=new Intl.NumberFormat("ja-JP",{maximumFractionDigits:3});
const modes={
  frequent:["頻出語","収録・ランキング対象語を出現回数順に表示。","出現回数"],
  distinctive:["特徴語","他の収録年より出現率が高いワード。","特徴度"],
  rising_yoy:["前年比","前年にも収録された語のうち、出現率が急上昇したワード。","前年比"],
  rising_5y:["過去5年比","直前5年すべてに収録された語と比較。","過去5年比"],
  newly_retained:["新規収録","前年は未収録、当年は収録条件を満たした語。初出とは限らない。","出現率"],
  concentrated:["収録集中","全期間で収録年が3年以下の語。収録された年のみに基づく。","出現率"]
};
let stories=new Map();
const multiplier=new Intl.NumberFormat("ja-JP",{minimumFractionDigits:1,maximumFractionDigits:1});
let index, annual=new Map(), year=1947, kind="distinctive", data=null, selected=null, detailYear=null, metric="rate", shown=25, rankRequest=0, wordRequest=0, suggestionRequest=0, detailRequest=0, suggestionsTimer;
const cache=new Map();
function item(tag,text,cls){const node=document.createElement(tag);if(text!==undefined)node.textContent=text;if(cls)node.className=cls;return node}
function append(parent,...children){parent.append(...children);return parent}
function format(n){return n==null?"—":integer.format(n)}
function rate(n,y){return n==null?null:n/annual.get(y).tokens*10000}
async function json(path){
  if(!cache.has(path)){
    cache.set(path,fetch("data/"+path+"?v=id100").then(r=>{if(!r.ok)throw Error("データを読み込めませんでした");return r.json()}).catch(e=>{cache.delete(path);throw e}));
  }return cache.get(path)
}
async function hash(s){const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(s));return new Uint8Array(digest)[0].toString(16).padStart(2,"0")}
function clean(q){return q.trim().normalize("NFKC").replace(/[a-z]/g,c=>c.toUpperCase())}
function message(text){$("status").textContent=text;$("status").hidden=false}
function renderRank(){
  if(!data)return;
  $("mode-note").textContent=modes[kind][1];
  const rows=data[kind], root=$("ranking");root.replaceChildren();
  $("ranking").hidden=!rows.length;
  $("status").hidden=rows.length>0;
  if(!rows.length)message("この年は比較条件を満たすワードがありません。");
  rows.slice(0,shown).forEach((r,i)=>{
    const btn=item("button",undefined,"rank-row");btn.type="button";btn.setAttribute("aria-label",r.word+"の推移");
    const word=item("span",r.word,"term");append(word,item("small",format(r.count)+"回 · "+format(r.meeting_count)+"会議"));
    const compared=kind==="distinctive"||kind==="rising_yoy"||kind==="rising_5y";
    const stat=item("span",compared?multiplier.format(r.lift)+"倍":decimal.format(r.per_10000),"stat"+(compared?" gain":""));
    append(stat,item("small",compared?"名詞1万語当たり "+decimal.format(r.per_10000):"名詞1万語当たり"));
    append(btn,item("span",String(i+1),"num"),word,stat);btn.addEventListener("click",()=>selectWord(r.word,year,true));root.append(btn);
  });
  $("more").hidden=shown>=rows.length;
}
async function changeYear(y){
  year=Number(y);$("year").value=String(year);$("prev-year").disabled=year===index.first_year;$("next-year").disabled=year===index.last_year;
  const a=annual.get(year);$("year-meta").textContent=format(a.speech_records)+"発言 · "+format(a.meetings)+"会議"+" · 収録"+a.coverage.active_months+"か月 · 最多月 "+a.coverage.peak_month+" "+Math.round(a.coverage.peak_share*100)+"%";
  const story=stories.get(year);$("year-story").hidden=!story;if(story){$("year-story").href="stories/"+year+".html";$("year-story-title").textContent=story.title;$("year-story-summary").textContent=story.summary;}
  setURL(year,selected?.word);if(selected)focusYear(year);
  const id=++rankRequest;data=null;shown=25;$("ranking").hidden=true;$("more").hidden=true;message("読み込み中…");
  try{const result=await json("years/"+year+".json");if(id!==rankRequest)return;data=result;renderRank()}catch(e){if(id===rankRequest)message(e.message)}
}
function setURL(y,w){const u=new URL(location.href);u.searchParams.set("year",y);if(kind==="distinctive")u.searchParams.delete("kind");else u.searchParams.set("kind",kind);if(w)u.searchParams.set("word",w);else u.searchParams.delete("word");history.replaceState(null,"",u);}
function hideSuggestions(){$("suggestions").hidden=true;$("suggestions").replaceChildren()}
async function findSuggestions(q){
  const id=++suggestionRequest;if(!q){hideSuggestions();return}
  try{const key=await hash(Array.from(q)[0]);if(id!==suggestionRequest)return;if(!index.catalog_shards.includes(key)){hideSuggestions();return}
    const words=await json("catalog/"+key+".json");if(id!==suggestionRequest)return;
    const found=words.filter(w=>w.startsWith(q)).sort((a,b)=>Number(b===q)-Number(a===q)||a.length-b.length||a.localeCompare(b,"ja")).slice(0,8);
    const root=$("suggestions");root.replaceChildren();root.hidden=!found.length;
    found.forEach(w=>{const li=item("li"),b=item("button",w);b.type="button";b.addEventListener("click",()=>{hideSuggestions();selectWord(w,year,true)});append(li,b);root.append(li)});
  }catch(e){if(id===suggestionRequest)hideSuggestions()}
}
let detailOrigin=null;
async function selectWord(word,y,scroll){if(scroll)detailOrigin=document.activeElement;
  hideSuggestions();suggestionRequest++;const id=++wordRequest;word=clean(word);$("word-input").value=word;if(!word)return;
  try{
    const key=await hash(word);if(!index.series_shards.includes(key))throw Error("収録済みワードが見つかりませんでした");
    const rows=await json("series/"+key+".json");if(id!==wordRequest)return;
    const found=rows.find(r=>r[0]===word);if(!found)throw Error("収録済みワードが見つかりませんでした");
    selected={word,counts:new Map(found[1])};setURL(year,word);detailYear=y;metric="rate";updateMetric();
    $("word-title").textContent=word;$("word-detail").hidden=false;
    $("series-note").textContent=selected.counts.size+"年に収録。空白は未収録（回数不明）。1890年・1947年は部分年。";
    $("series-rows").replaceChildren();
    for(const a of index.annual){const n=selected.counts.get(a.year)??null;const tr=item("tr");const yearCell=item("th",String(a.year));yearCell.scope="row";append(tr,yearCell,item("td",format(n)),item("td",n==null?"—":decimal.format(rate(n,a.year))));$("series-rows").append(tr)}
    draw();focusYear(y);renderPeaks();
    $("compare-link").href="compare.html?words="+encodeURIComponent(word);
    if(scroll){$("word-title").focus({preventScroll:true});$("word-detail").scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"instant":"smooth",block:"start"})}
  }catch(e){if(id===wordRequest){selected=null;detailRequest++;$("word-detail").hidden=true;message(e.message);}}
}
function renderPeaks(){
  const root=$("peak-years");root.replaceChildren();
  [...selected.counts].sort((a,b)=>rate(b[1],b[0])-rate(a[1],a[0])||a[0]-b[0]).slice(0,5).forEach(([y,n])=>{
    const btn=item("button",undefined,"peak");btn.type="button";
    append(btn,item("strong",y+"年"),item("span",decimal.format(rate(n,y))));
    btn.addEventListener("click",()=>focusYear(y));root.append(btn);
  });
}
function updateMetric(){$("rate-mode").setAttribute("aria-pressed",String(metric==="rate"));$("count-mode").setAttribute("aria-pressed",String(metric==="count"))}
function chartData(){
  if(!selected)return [];
  return index.annual.map(({year:y})=>{const n=selected.counts.get(y);return n==null?null:metric==="rate"?rate(n,y):n})
}
function draw(){
  if(!selected||$("word-detail").hidden)return;
  const el=$("chart"), rect=el.getBoundingClientRect(), width=rect.width, height=rect.height;if(!width||!height)return;
  const scale=window.devicePixelRatio||1;el.width=Math.round(width*scale);el.height=Math.round(height*scale);
  const ctx=el.getContext("2d");ctx.scale(scale,scale);ctx.clearRect(0,0,width,height);
  const vals=chartData(), max=Math.max(1,...vals.filter(v=>v!=null));const step=10**Math.floor(Math.log10(max)/1);
  const high=Math.ceil(max/step)*step;const pad={left:Math.max(43,ctx.measureText(decimal.format(high)).width+10),right:12,top:14,bottom:25};
  const x=i=>pad.left+i/(vals.length-1)*(width-pad.left-pad.right), yy=v=>height-pad.bottom-v/high*(height-pad.top-pad.bottom);
  ctx.font="11px sans-serif";ctx.strokeStyle="#e1e1e1";ctx.fillStyle="#666";ctx.textAlign="right";
  for(let i=0;i<=4;i++){const v=high*i/4;const Y=yy(v);ctx.beginPath();ctx.moveTo(pad.left,Y);ctx.lineTo(width-pad.right,Y);ctx.stroke();ctx.fillText(decimal.format(v),pad.left-5,Y+4)}
  ctx.textAlign="center";for(const y of [1890,1900,1910,1920,1930,1940,1947]){ctx.fillText(String(y),x(y-index.first_year),height-7)}
  ctx.strokeStyle="#a02c27";ctx.lineWidth=2;ctx.beginPath();let prev=false;
  vals.forEach((v,i)=>{if(v==null){prev=false;return}if(prev)ctx.lineTo(x(i),yy(v));else ctx.moveTo(x(i),yy(v));prev=true});ctx.stroke();
  ctx.fillStyle="#a02c27";vals.forEach((v,i)=>{if(v!=null&&(vals[i-1]==null||vals[i+1]==null)){ctx.beginPath();ctx.arc(x(i),yy(v),2.8,0,2*Math.PI);ctx.fill()}});
  if(detailYear!=null){const i=detailYear-index.first_year, v=vals[i];ctx.strokeStyle="#888";ctx.lineWidth=1;ctx.setLineDash([4,3]);ctx.beginPath();ctx.moveTo(x(i),pad.top);ctx.lineTo(x(i),height-pad.bottom);ctx.stroke();ctx.setLineDash([]);if(v!=null){ctx.fillStyle="#a02c27";ctx.beginPath();ctx.arc(x(i),yy(v),4,0,2*Math.PI);ctx.fill()}}
  el.dataset.left=pad.left;el.dataset.right=pad.right;
}
async function focusYear(y){
  if(!selected)return;detailYear=y;$("detail-year").value=String(y);draw();const id=++detailRequest,current=selected.word,n=selected.counts.get(y),root=$("year-focus");root.replaceChildren();
  append(root,item("div",y+"年 · "+(n==null?"未収録":format(n)+"回 / "+decimal.format(rate(n,y))+"（名詞1万語当たり）"),"focus-year"));
  if(n==null)return;
  try{
    const r=await json("years/"+y+".json");if(id!==detailRequest||!selected||selected.word!==current)return;
    const row=Object.keys(modes).flatMap(k=>r[k]).find(x=>x.word===current);
    const sources=row?r.evidence[String(row.word_id)]:null;
    if(!sources||!sources.length){append(root,item("p","この年の代表発言リンクはランキング収録語のみ表示します。","small"));return;}
    const ul=item("ul",undefined,"evidence");sources.forEach(s=>{const li=item("li"),a=item("a",s.date+"　"+s.speaker);a.href=s.url;a.target="_blank";a.rel="noopener";append(li,a,item("span","発言内 "+format(s.count)+"回"));ul.append(li)});append(root,item("strong","帝国議会会議録の原典"),ul);
  }catch(e){if(id===detailRequest)append(root,item("p","原典情報を読み込めませんでした。","small"))}
}
async function init(){
  try{const params=new URLSearchParams(location.search);const first=Number(document.documentElement.dataset.archiveFirstYear),last=Number(document.documentElement.dataset.archiveLastYear),requested=Number(params.get("year"));if(first>0&&last>=first){const initialYear=Number.isInteger(requested)&&requested>=first&&requested<=last?requested:last;json("years/"+initialYear+".json").catch(()=>{})}const [loaded,explanations]=await Promise.all([json("index.json"),json("explanations/index.json").catch(()=>[])]);index=loaded;stories=new Map(explanations.map(s=>[s.year,s]));annual=new Map(index.annual.map(a=>[a.year,a]));
    $("coverage").textContent=index.first_year+"–"+index.last_year+"年 · "+format(index.total_speech_records)+"発言 · "+format(index.unique_retained_words)+"語 · ID-1.0.0";
    for(const a of index.annual){const opt=item("option",a.year+"年");opt.value=String(a.year);$("year").append(opt);$("detail-year").append(opt.cloneNode(true))}
    $("detail-year").addEventListener("change",e=>focusYear(Number(e.target.value)));
    $("year").addEventListener("change",e=>changeYear(e.target.value));$("prev-year").addEventListener("click",()=>changeYear(year-1));$("next-year").addEventListener("click",()=>changeYear(year+1));
    document.querySelectorAll("[data-kind]").forEach(btn=>btn.addEventListener("click",()=>{kind=btn.dataset.kind;setURL(year,selected?.word);document.querySelectorAll("[data-kind]").forEach(b=>b.setAttribute("aria-pressed",String(b===btn)));shown=25;renderRank()}));
    $("more").addEventListener("click",()=>{shown+=25;renderRank()});
    $("word-input").addEventListener("input",e=>{clearTimeout(suggestionsTimer);++suggestionRequest;hideSuggestions();if(!e.isComposing)suggestionsTimer=setTimeout(()=>findSuggestions(clean(e.target.value)),150)});
    $("word-input").addEventListener("compositionend",e=>{clearTimeout(suggestionsTimer);++suggestionRequest;hideSuggestions();suggestionsTimer=setTimeout(()=>findSuggestions(clean(e.target.value)),150)});
    $("word-form").addEventListener("keydown",e=>{if(e.key==="Escape"&&!e.isComposing){clearTimeout(suggestionsTimer);++suggestionRequest;hideSuggestions();$("word-input").focus()}});
    $("word-form").addEventListener("submit",e=>{e.preventDefault();clearTimeout(suggestionsTimer);selectWord($("word-input").value,year,true)});
    $("close-detail").addEventListener("click",()=>{++wordRequest;++detailRequest;selected=null;setURL(year,null);$("word-detail").hidden=true;const target=detailOrigin?.isConnected&&detailOrigin.getClientRects().length?detailOrigin:$("word-input");target.focus();detailOrigin=null});
    $("rate-mode").addEventListener("click",()=>{metric="rate";updateMetric();draw()});$("count-mode").addEventListener("click",()=>{metric="count";updateMetric();draw()});
    $("chart").addEventListener("click",e=>{const rect=e.currentTarget.getBoundingClientRect(),left=Number(e.currentTarget.dataset.left),right=Number(e.currentTarget.dataset.right);const f=(e.clientX-rect.left-left)/(rect.width-left-right);focusYear(Math.max(index.first_year,Math.min(index.last_year,Math.round(index.first_year+f*(index.last_year-index.first_year)))))});
    new ResizeObserver(()=>draw()).observe($("chart"));
    const initial=Number(params.get("year"));
    const initialKind=params.get("kind");if(Object.hasOwn(modes,initialKind))kind=initialKind;
    document.querySelectorAll("[data-kind]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.kind===kind)));
    await changeYear(annual.has(initial)?initial:index.last_year);
    if(params.get("word"))await selectWord(params.get("word"),year,false);
  }catch(e){message("データ読み込みエラー："+e.message)}
}
init();
