"use strict";
(() => {
  const list=document.querySelector("#found-list");
  const items=[...list.querySelectorAll(".found-item")], search=document.querySelector("#found-search"), year=document.querySelector("#found-year"), sort=document.querySelector("#found-sort");
  const filters=[...document.querySelectorAll(".tag-filter")], status=document.querySelector("#found-status"),empty=document.querySelector("#found-empty");
  let tag="";
  const normalize=s=>s.normalize("NFKC").toLocaleLowerCase("ja").trim();
  const update=()=>{
    const terms=normalize(search.value).split(/\s+/).filter(Boolean);
    const ordered=sort.value==="desc"?[...items].reverse():items;
    let n=0;
    for(const item of ordered){
      item.hidden=!( (!tag||item.dataset.tags.split("|").includes(tag))&&(!year.value||item.dataset.year===year.value)&&terms.every(t=>normalize(item.textContent).includes(t)) );
      if(!item.hidden)n++;
      list.append(item);
    }
    status.textContent=n+"件";empty.hidden=n!==0;
    filters.forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.tag===tag)));
  };
  for(const b of filters)b.addEventListener("click",()=>{tag=b.dataset.tag;update()});
  search.addEventListener("input",update);year.addEventListener("change",update);sort.addEventListener("change",update);
  document.querySelector("#found-random").addEventListener("click",()=>{
    const visible=items.filter(x=>!x.hidden);if(!visible.length)return;
    const current=decodeURIComponent(location.hash.slice(1)), pool=visible.length>1?visible.filter(x=>x.id!==current):visible;
    const item=pool[Math.floor(Math.random()*pool.length)];
    history.replaceState(null,"","#"+item.id);item.scrollIntoView({block:"start",behavior:"smooth"});item.tabIndex=-1;item.focus({preventScroll:true});
  });
  update();
})();
