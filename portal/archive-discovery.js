"use strict";
// Progressive enhancement: every article and its permanent anchor stays in the HTML.
(() => {
  const list=document.getElementById("found-list"),search=document.getElementById("found-search"),
    year=document.getElementById("found-year"),sort=document.getElementById("found-sort"),
    status=document.getElementById("found-status"),empty=document.getElementById("found-empty"),
    random=document.getElementById("found-random"),controls=document.querySelector(".found-controls");
  if(!list||!search||!year||!sort||!status||!empty||!random||!controls)return;
  const items=[...list.querySelectorAll(".found-item")],filters=[...document.querySelectorAll(".tag-filter")];
  const normalize=s=>s.normalize("NFKC").toLocaleLowerCase("ja").trim(),pageSize=12;
  const searchable=new Map(items.map(item=>[item,normalize(item.textContent)]));
  const ids=new Map(items.map(item=>[item.id,item]));
  const pager=document.createElement("nav");pager.className="found-pager";pager.setAttribute("aria-label","発掘録のページ");
  pager.innerHTML='<button type="button" data-found-page="-1">前へ</button><span aria-live="polite"></span><button type="button" data-found-page="1">次へ</button>';
  list.after(pager);
  const prev=pager.querySelector('[data-found-page="-1"]'),next=pager.querySelector('[data-found-page="1"]'),pageLabel=pager.querySelector("span");
  let tag="",page=0,ordered=items,matched=[],lastSort="";
  function hashItem(){try{return ids.get(decodeURIComponent(location.hash.slice(1)))}catch{return undefined}}
  function clearArticleHash(){if(hashItem())history.replaceState(null,"",location.pathname+location.search)}
  function filter(){
    const terms=normalize(search.value).split(/\s+/).filter(Boolean);
    if(lastSort!==sort.value){ordered=sort.value==="desc"?[...items].reverse():items;list.append(...ordered);lastSort=sort.value}
    matched=ordered.filter(item=>(!tag||(item.dataset.tags||"").split("|").includes(tag))&&(!year.value||item.dataset.year===year.value)&&terms.every(t=>searchable.get(item).includes(t)));
  }
  function render(){
    const pages=Math.max(1,Math.ceil(matched.length/pageSize));page=Math.max(0,Math.min(page,pages-1));
    const from=page*pageSize,to=Math.min(from+pageSize,matched.length),visible=new Set(matched.slice(from,to));
    for(const item of items)item.hidden=!visible.has(item);
    status.textContent=matched.length?(from+1)+"–"+to+" / "+matched.length+"件":"0件";
    empty.hidden=matched.length!==0;random.disabled=matched.length===0;pager.hidden=pages<=1;
    prev.disabled=page===0;next.disabled=page===pages-1;pageLabel.textContent=(page+1)+" / "+pages;
    filters.forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.tag===tag)));
  }
  function update(){clearArticleHash();page=0;filter();render()}
  function reveal(item,focus=false){
    if(!matched.includes(item)){tag="";search.value="";year.value="";filter()}
    const i=matched.indexOf(item);if(i<0)return;
    page=Math.floor(i/pageSize);render();
    requestAnimationFrame(()=>{item.scrollIntoView({block:"start",behavior:"instant"});if(focus){item.tabIndex=-1;item.focus({preventScroll:true})}});
  }
  filters.forEach(b=>b.addEventListener("click",()=>{tag=b.dataset.tag;update()}));
  search.addEventListener("input",e=>{if(!e.isComposing)update()});
  search.addEventListener("compositionend",update);year.addEventListener("change",update);sort.addEventListener("change",update);
  pager.addEventListener("click",e=>{
    const b=e.target.closest("[data-found-page]");if(!b||b.disabled)return;
    clearArticleHash();page+=Number(b.dataset.foundPage);render();
    controls.scrollIntoView({block:"start",behavior:"instant"});
  });
  random.addEventListener("click",()=>{
    if(!matched.length)return;
    const current=hashItem(),pool=matched.length>1?matched.filter(x=>x!==current):matched;
    const item=pool[Math.floor(Math.random()*pool.length)];
    history.replaceState(null,"","#"+encodeURIComponent(item.id));reveal(item,true);
  });
  addEventListener("hashchange",()=>{const item=hashItem();if(item)reveal(item)});
  filter();const initial=hashItem();if(initial)reveal(initial);else render();
})();
