"use strict";
const $=id=>document.getElementById(id), number=new Intl.NumberFormat("ja-JP"), dec=new Intl.NumberFormat("ja-JP",{maximumFractionDigits:3});
const cached=new Map(), palette=["#a02c27","#12618a","#477239","#7d5796"];
const node=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e};
const add=(parent,...children)=>{parent.append(...children);return parent};
const link=(text,href,cls)=>{const a=node("a",text,cls);a.href=href;return a};
const clean=s=>s.trim().normalize("NFKC").replace(/[a-z]/g,c=>c.toUpperCase());
const detail=(y,w)=>"./?year="+y+(w?"&word="+encodeURIComponent(w):"");
const compareURL=words=>"compare.html?words="+words.map(encodeURIComponent).join(",");
function say(s){$("explore-status").textContent=s;$("explore-status").hidden=!s}
async function get(path){if(!cached.has(path))cached.set(path,fetch("data/"+path+"?v=id100").then(r=>{if(!r.ok)throw Error("データを読み込めませんでした");return r.json()}).catch(e=>{cached.delete(path);throw e}));return cached.get(path)}
async function hash(v){const d=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(v));return new Uint8Array(d)[0].toString(16).padStart(2,"0")}
let index,annual=new Map(),selected=[],metric="rate",start=1890,end=1947,seq=0,timer,addBusy=false;
function rate(count,year){return count==null?null:count/annual.get(year).tokens*10000}
function val(word,year){const n=word.counts.get(year);return n==null?null:metric==="rate"?rate(n,year):n}
function fmt(v){return v==null?"—":metric==="rate"?dec.format(v):number.format(v)}
async function timeline(){
 const [data,explanations]=await Promise.all([get("timeline.json"),get("explanations/index.json").catch(()=>[])]), stories=new Map(explanations.map(s=>[s.year,s])),decades=[1890,1900,1910,1920,1930,1940];const select=$("decade");
 for(const d of decades){const opt=node("option",d+"年代");opt.value=d;select.append(opt)}
 let current=1890;const p=Number(new URLSearchParams(location.search).get("year"));if(p>=1890&&p<=1947)current=Math.floor(p/10)*10;
 function render(){const url=new URL(location.href);url.searchParams.set("year",Math.max(current,Number(data[0].year)));history.replaceState(null,"",url);select.value=current;$("prev-decade").disabled=current===1890;$("next-decade").disabled=current===1940;const root=$("timeline");root.replaceChildren();
 for(const row of data.filter(r=>Math.floor(r.year/10)*10===current)){
  const a=node("article",undefined,"timeline-entry"),right=node("div"),terms=node("div",undefined,"timeline-terms");
  for(const w of row.distinctive)terms.append(link(w.word,detail(row.year,w.word)));
  if(!row.distinctive.length)terms.append(node("span","特徴語なし"));
  add(right,terms,node("div",number.format(row.speech_records)+"発言"+" · 収録"+row.coverage.active_months+"か月","timeline-meta"),link("この年のランキング ›",detail(row.year),"timeline-link"));
  if(stories.has(row.year))right.append(link(stories.get(row.year).title+" ›","stories/"+row.year+".html","timeline-story"));
  add(a,link(row.year+"",detail(row.year),"timeline-year"),right);root.append(a);
 }say("")}
 select.addEventListener("change",()=>{current=Number(select.value);render()});$("prev-decade").addEventListener("click",()=>{current-=10;render()});$("next-decade").addEventListener("click",()=>{current+=10;render()});render()
}
async function themes(){
 const rows=await get("themes.json"),root=$("themes");for(const t of rows){const a=link(undefined,compareURL(t.words),"theme-row"),h=node("h2",t.title);h.append(node("span","›"));add(a,h,node("p",t.words.join("　/　")));root.append(a)}say("")
}
async function lookup(w){
 const key=await hash(w);if(!index.series_shards.includes(key))return null;
 const shard=await get("series/"+key+".json");const hit=shard.find(r=>r[0]===w);return hit?{word:w,counts:new Map(hit[1])}:null
}
function hideMatches(){$("match-list").hidden=true;$("match-list").replaceChildren()}
async function suggestions(q){
 let id=++seq;if(!q||selected.length>=4){hideMatches();return}
 try{const key=await hash(Array.from(q)[0]);if(id!==seq)return;if(!index.catalog_shards.includes(key)){hideMatches();return}
 const shard=await get("catalog/"+key+".json");if(id!==seq)return;
 const root=$("match-list");root.replaceChildren();
 for(const w of shard.filter(v=>v.startsWith(q)&&!selected.some(a=>a.word===v)).sort((a,b)=>Number(b===q)-Number(a===q)||a.length-b.length||a.localeCompare(b,"ja")).slice(0,8)){
 const li=node("li"),b=node("button",w);b.type="button";b.addEventListener("click",()=>insert(w));li.append(b);root.append(li)}
 root.hidden=!root.children.length
 }catch(e){if(id===seq)hideMatches()}
}
async function insert(word){
 word=clean(word);++seq;hideMatches();if(!word)return;
 if(selected.some(w=>w.word===word)){say("既に比較中の語です。");return}
 if(selected.length>=4){say("比較できるのは4語までです。");return}
 if(addBusy)return;addBusy=true;
 try{const w=await lookup(word);if(!w){say("収録済みワードが見つかりませんでした。");return}
 const free=palette.find(c=>!selected.some(s=>s.color===c));selected.push({...w,color:free});
 $("compare-input").value="";say("");renderComparison();($("compare-input").disabled?$("chips").querySelector("button:last-child"):$("compare-input"))?.focus()
 }catch(e){say(e.message)}finally{addBusy=false}
}
function chart(){
 const el=$("compare-chart");if(!selected.length||$("comparison").hidden)return;
 const {width,height}=el.getBoundingClientRect();if(!width||!height)return;
 const d=window.devicePixelRatio||1;el.width=Math.round(width*d);el.height=Math.round(height*d);
 const c=el.getContext("2d");c.scale(d,d);c.font="11px sans-serif";
 let years=Array.from({length:end-start+1},(_,i)=>start+i),vals=selected.map(w=>years.map(y=>val(w,y)));
 let max=Math.max(0,...vals.flat().filter(v=>v!=null));if(max===0)max=1;
 let step=10**Math.floor(Math.log10(max));const high=Math.ceil(max/step)*step;
 let left=Math.max(43,c.measureText(fmt(high)).width+11),right=13,top=15,bottom=27;
 const xx=i=>years.length===1?(left+width-right)/2:left+i/(years.length-1)*(width-left-right);
 const yy=v=>height-bottom-v/high*(height-top-bottom);
 c.strokeStyle="#ddd";c.fillStyle="#666";c.textAlign="right";
 for(let i=0;i<=4;i++){let v=high*i/4,p=yy(v);c.beginPath();c.moveTo(left,p);c.lineTo(width-right,p);c.stroke();c.fillText(metric==="rate"?dec.format(v):number.format(Math.round(v)),left-5,p+4)}
 c.textAlign="center";const tickIndexes=[...new Set([0,Math.round((years.length-1)/3),Math.round(2*(years.length-1)/3),years.length-1])];for(const i of tickIndexes)c.fillText(years[i],xx(i),height-7);
 vals.forEach((series,s)=>{
 c.strokeStyle=selected[s].color;c.fillStyle=selected[s].color;c.lineWidth=2.1;c.beginPath();let prev=false;
 series.forEach((v,i)=>{if(v==null){prev=false;return}if(prev)c.lineTo(xx(i),yy(v));else c.moveTo(xx(i),yy(v));prev=true});c.stroke();
 series.forEach((v,i)=>{if(v!=null&&(series[i-1]==null||series[i+1]==null)){c.beginPath();c.arc(xx(i),yy(v),2.7,0,Math.PI*2);c.fill()}})
 })
}
function renderComparison(){
 const chips=$("chips");chips.replaceChildren();
 selected.forEach(w=>{let chip=node("div",undefined,"chip"),s=node("span",undefined,"swatch"),button=node("button","×");s.style.backgroundColor=w.color;button.type="button";button.setAttribute("aria-label",w.word+"を削除");button.addEventListener("click",()=>{selected=selected.filter(v=>v!==w);renderComparison();$("compare-input").focus()});add(chip,s,node("strong",w.word),button);chips.append(chip)});
 $("compare-input").disabled=selected.length>=4;$("compare-form").querySelector("button[type=submit]").disabled=selected.length>=4;$("comparison").hidden=!selected.length;
 const url=new URL(location.href);if(selected.length)url.searchParams.set("words",selected.map(w=>w.word).join(","));else url.searchParams.delete("words");if(start===index.first_year)url.searchParams.delete("from");else url.searchParams.set("from",start);if(end===index.last_year)url.searchParams.delete("until");else url.searchParams.set("until",end);if(metric==="count")url.searchParams.set("metric","count");else url.searchParams.delete("metric");history.replaceState(null,"",url)
 if(!selected.length){if(!$("explore-status").textContent)say("比較する語を追加してください。");return}
 const tbody=$("compare-table-body"),thead=$("compare-table-head"),summary=$("compare-summary");tbody.replaceChildren();thead.replaceChildren();summary.replaceChildren();
 const tr=node("tr");tr.append(node("th","年"));selected.forEach(w=>tr.append(add(node("th"),link(w.word,detail(end,w.word)))));thead.append(tr);
 for(let y=start;y<=end;y++){const r=node("tr");const yearCell=node("th",String(y));yearCell.scope="row";r.append(yearCell);for(const w of selected){const n=val(w,y);r.append(node("td",fmt(n)))}tbody.append(r)}
 for(const w of selected){
   const observed=[];for(let y=start;y<=end;y++){const v=val(w,y);if(v!=null)observed.push([y,v])}observed.sort((a,b)=>b[1]-a[1]||a[0]-b[0]);
   const row=node("div",undefined,"summary-row"),head=node("strong",w.word);head.style.color=w.color;
   const peak=observed[0];add(row,head,peak?link("最高 "+peak[0]+"年 · "+fmt(peak[1]),detail(peak[0],w.word),"summary-peak"):node("span","未収録"),node("span",observed.length+" / "+(end-start+1)+"年","summary-observed"));summary.append(row)
 }
 $("unit-label").textContent=metric==="rate"?"名詞1万語当たり":"出現回数";$("compare-rate").setAttribute("aria-pressed",String(metric==="rate"));$("compare-count").setAttribute("aria-pressed",String(metric==="count"));chart()
}
async function compare(){
 index=await get("index.json");annual=new Map(index.annual.map(a=>[a.year,a]));const params=new URLSearchParams(location.search),from=Number(params.get("from")),until=Number(params.get("until"));start=annual.has(from)?from:index.first_year;end=annual.has(until)?until:index.last_year;if(start>end)end=start;metric=params.get("metric")==="count"?"count":"rate";
 for(const {year} of index.annual){for(const id of ["from-year","until-year"]){const o=node("option",year+"年");o.value=year;$(id).append(o)}}
 $("from-year").value=start;$("until-year").value=end;
 $("from-year").addEventListener("change",()=>{start=Number($("from-year").value);if(end<start)end=start;$("until-year").value=end;renderComparison()});
 $("until-year").addEventListener("change",()=>{end=Number($("until-year").value);if(start>end)start=end;$("from-year").value=start;renderComparison()});
 $("compare-rate").addEventListener("click",()=>{metric="rate";renderComparison()});$("compare-count").addEventListener("click",()=>{metric="count";renderComparison()});
 $("compare-form").addEventListener("keydown",e=>{if(e.key==="Escape"&&!e.isComposing){clearTimeout(timer);++seq;hideMatches();$("compare-input").focus()}});
 $("compare-form").addEventListener("submit",e=>{e.preventDefault();clearTimeout(timer);insert($("compare-input").value)});
 $("compare-input").addEventListener("input",e=>{clearTimeout(timer);++seq;hideMatches();if(!e.isComposing)timer=setTimeout(()=>suggestions(clean(e.target.value)),150)});
 $("compare-input").addEventListener("compositionend",e=>{clearTimeout(timer);++seq;hideMatches();timer=setTimeout(()=>suggestions(clean(e.target.value)),150)});
 new ResizeObserver(chart).observe($("compare-chart"));
 const initial=[...new Set((params.get("words")||"").split(",").map(clean).filter(Boolean))].slice(0,4);
 $("compare-input").disabled=true;$("compare-form").querySelector("button[type=submit]").disabled=true;
 const results=await Promise.allSettled(initial.map(lookup));
 selected=results.filter(r=>r.status==="fulfilled"&&r.value).map((r,i)=>({...r.value,color:palette[i]}));
 say(results.some(r=>r.status==="rejected")?"一部の語を読み込めませんでした。":selected.length!==initial.length?"一部の語は収録されていません。":"");renderComparison();
}
(async()=>{try{const page=document.body.dataset.page;await ({timeline,themes,compare}[page])()}catch(e){say("読み込みエラー："+e.message)}})();
