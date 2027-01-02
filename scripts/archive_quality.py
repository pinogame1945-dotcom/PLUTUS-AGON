"""Publication-only fixes for the verified postwar and Imperial archive apps."""
from pathlib import Path
import re

# These paragraphs are boilerplate, not narrative or evidence. Preserve all
# numerical coverage metadata in the source snapshots and data views.
COVERAGE_NOTE = re.compile(
    r'<p class="imperial-meta">(?:収録期間は\d{4}-\d{2}-\d{2}〜\d{4}-\d{2}-\d{2}。|'
    r'収録発言は\d{4}-\d{2}〜\d{4}-\d{2}に限られる。)?'
    r'収録発言の約\d+%は\d+月に集中している。\s*会期の偏りを踏まえて読みたい。</p>\s*'
)


def remove_coverage_note(html: str) -> tuple[str, int]:
    return COVERAGE_NOTE.subn('', html)


def exact(source: str, before: str, after: str, label: str) -> str:
    if source.count(before) != 1:
        raise ValueError(f'{label}: expected one occurrence of {before[:100]!r}')
    return source.replace(before, after, 1)


def ranking(source: str) -> str:
    e = lambda a, b: exact(source, a, b, 'archive ranking')
    # Save the exact ranking mode and use it when reopening a shared URL.
    source = e('u.searchParams.set("year",y);if(w)',
               'u.searchParams.set("year",y);if(kind==="distinctive")u.searchParams.delete("kind");else u.searchParams.set("kind",kind);if(w)')
    source = e('kind=btn.dataset.kind;document.querySelectorAll',
               'kind=btn.dataset.kind;setURL(year,selected?.word);document.querySelectorAll')
    source = e('const initial=Number(params.get("year"));',
               'const initial=Number(params.get("year"));\n    const initialKind=params.get("kind");if(Object.hasOwn(modes,initialKind))kind=initialKind;\n    document.querySelectorAll("[data-kind]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.kind===kind)));')
    # A new year must not leave evidence from the old year in the open detail.
    source = e('setURL(year,selected?.word);\n  const id=',
               'setURL(year,selected?.word);if(selected)focusYear(year);\n  const id=')
    # The index and editorial titles are independent; do not serialize the fetches.
    source = e('index=await json("index.json");try{stories=new Map((await json("explanations/index.json")).map(s=>[s.year,s]));}catch{}',
               'const [loaded,explanations]=await Promise.all([json("index.json"),json("explanations/index.json").catch(()=>[])]);index=loaded;stories=new Map(explanations.map(s=>[s.year,s]));')
    source = e('const params=new URLSearchParams(location.search);const [loaded,explanations]=',
               'const params=new URLSearchParams(location.search);const first=Number(document.documentElement.dataset.archiveFirstYear),last=Number(document.documentElement.dataset.archiveLastYear),requested=Number(params.get("year"));if(first>0&&last>=first){const initialYear=Number.isInteger(requested)&&requested>=first&&requested<=last?requested:last;json("years/"+initialYear+".json").catch(()=>{})}const [loaded,explanations]=')
    # Drop old suggestion results immediately, including during the debounce.
    source = e('clearTimeout(suggestionsTimer);suggestionsTimer=setTimeout(()=>findSuggestions(clean(e.target.value)),150)',
               'clearTimeout(suggestionsTimer);++suggestionRequest;hideSuggestions();if(!e.isComposing)suggestionsTimer=setTimeout(()=>findSuggestions(clean(e.target.value)),150)')
    source = e('$("word-form").addEventListener("submit"',
               '$("word-input").addEventListener("compositionend",e=>{clearTimeout(suggestionsTimer);++suggestionRequest;hideSuggestions();suggestionsTimer=setTimeout(()=>findSuggestions(clean(e.target.value)),150)});\n    $("word-form").addEventListener("submit"')
    source = e('}catch(e){hideSuggestions()}', '}catch(e){if(id===suggestionRequest)hideSuggestions()}')
    source = e('word=clean(word);$("word-input").value=word;',
               'word=clean(word);$("word-input").value=word;if(!word)return;')
    source = e('async function selectWord(word,y,scroll){',
               'let detailOrigin=null;\nasync function selectWord(word,y,scroll){if(scroll)detailOrigin=document.activeElement;')
    source = e('if(scroll)$("word-detail").scrollIntoView({behavior:"smooth",block:"start"});',
               'if(scroll){$("word-title").focus({preventScroll:true});$("word-detail").scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"instant":"smooth",block:"start"})}')
    source = e('if(!selected)return;detailYear=y;draw();',
               'if(!selected)return;detailYear=y;$("detail-year").value=String(y);draw();')
    source = e('$("year").append(opt)}',
               '$("year").append(opt);$("detail-year").append(opt.cloneNode(true))}\n    $("detail-year").addEventListener("change",e=>focusYear(Number(e.target.value)));')
    source = e('setURL(year,null);$("word-detail").hidden=true});',
               'setURL(year,null);$("word-detail").hidden=true;const target=detailOrigin?.isConnected&&detailOrigin.getClientRects().length?detailOrigin:$("word-input");target.focus();detailOrigin=null});')
    source = e('$("word-form").addEventListener("submit",',
               '$("word-form").addEventListener("keydown",e=>{if(e.key==="Escape"&&!e.isComposing){clearTimeout(suggestionsTimer);++suggestionRequest;hideSuggestions();$("word-input").focus()}});\n    $("word-form").addEventListener("submit",')
    source = e('append(tr,item("td",String(a.year)),',
               'const yearCell=item("th",String(a.year));yearCell.scope="row";append(tr,yearCell,')
    return source.replace('名詞1万語あたり', '名詞1万語当たり')


def explorer(source: str) -> str:
    e = lambda a, b: exact(source, a, b, 'archive explorer')
    source = e('const data=await get("timeline.json"), stories=new Map((await get("explanations/index.json").catch(()=>[])).map(s=>[s.year,s]))',
               'const [data,explanations]=await Promise.all([get("timeline.json"),get("explanations/index.json").catch(()=>[])]), stories=new Map(explanations.map(s=>[s.year,s]))')
    # Keep the selected decade (including the partial first decade) on reload.
    source = e('function render(){select.value=current;',
               'function render(){const url=new URL(location.href);url.searchParams.set("year",Math.max(current,Number(data[0].year)));history.replaceState(null,"",url);select.value=current;')
    source = e('if(id!==seq||!index.catalog_shards.includes(key))return;',
               'if(id!==seq)return;if(!index.catalog_shards.includes(key)){hideMatches();return}')
    source = e('clearTimeout(timer);timer=setTimeout(()=>suggestions(clean(e.target.value)),150)',
               'clearTimeout(timer);++seq;hideMatches();if(!e.isComposing)timer=setTimeout(()=>suggestions(clean(e.target.value)),150)')
    source = e('new ResizeObserver(chart).observe',
               '$("compare-input").addEventListener("compositionend",e=>{clearTimeout(timer);++seq;hideMatches();timer=setTimeout(()=>suggestions(clean(e.target.value)),150)});\n new ResizeObserver(chart).observe')
    source = e('else url.searchParams.delete("words");history.replaceState(null,"",url)',
               'else url.searchParams.delete("words");if(start===index.first_year)url.searchParams.delete("from");else url.searchParams.set("from",start);if(end===index.last_year)url.searchParams.delete("until");else url.searchParams.set("until",end);if(metric==="count")url.searchParams.set("metric","count");else url.searchParams.delete("metric");history.replaceState(null,"",url)')
    source = e('start=index.first_year;end=index.last_year;',
               'const params=new URLSearchParams(location.search),from=Number(params.get("from")),until=Number(params.get("until"));start=annual.has(from)?from:index.first_year;end=annual.has(until)?until:index.last_year;if(start>end)end=start;metric=params.get("metric")==="count"?"count":"rate";')
    # Shared links with four words previously fetched up to four series in
    # sequence and rendered four times; coalesce duplicate shards and draw once.
    source = e('const initial=(new URLSearchParams(location.search).get("words")||"").split(",").filter(Boolean).slice(0,4);\n say("");for(const w of initial)await insert(w);if(!selected.length)renderComparison();',
               'const initial=[...new Set((params.get("words")||"").split(",").map(clean).filter(Boolean))].slice(0,4);\n $("compare-input").disabled=true;$("compare-form").querySelector("button[type=submit]").disabled=true;\n const results=await Promise.allSettled(initial.map(lookup));\n selected=results.filter(r=>r.status==="fulfilled"&&r.value).map((r,i)=>({...r.value,color:palette[i]}));\n say(results.some(r=>r.status==="rejected")?"一部の語を読み込めませんでした。":selected.length!==initial.length?"一部の語は収録されていません。":"");renderComparison();')
    source = e('selected=selected.filter(v=>v!==w);renderComparison()',
               'selected=selected.filter(v=>v!==w);renderComparison();$("compare-input").focus()')
    source = e('$("compare-input").value="";say("");renderComparison()',
               '$("compare-input").value="";say("");renderComparison();($("compare-input").disabled?$("chips").querySelector("button:last-child"):$("compare-input"))?.focus()')
    source = e('$("compare-form").addEventListener("submit",',
               '$("compare-form").addEventListener("keydown",e=>{if(e.key==="Escape"&&!e.isComposing){clearTimeout(timer);++seq;hideMatches();$("compare-input").focus()}});\n $("compare-form").addEventListener("submit",')
    source = e('r.append(node("td",String(y)));',
               'const yearCell=node("th",String(y));yearCell.scope="row";r.append(yearCell);')
    return source


def patch_archive_apps(dest: Path) -> None:
    # Minimal unit fixtures contain no runtime scripts.
    for name, transform in (('history.js', ranking), ('explorer.js', explorer)):
        script = dest / name
        if not script.exists():
            continue
        script.write_text(transform(script.read_text(encoding='utf-8')), encoding='utf-8')
        for page in dest.glob('*.html'):
            content = page.read_text(encoding='utf-8')
            updated, n = re.subn(r'src="' + re.escape(name) + r'\?v=[^"]+"', f'src="{name}?v=quality6"', content)
            if n:
                page.write_text(updated, encoding='utf-8')
