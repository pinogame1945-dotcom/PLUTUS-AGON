'use strict';
// Run on the actual assembled Pages output at a GitHub Pages-like subpath.
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
const http=require('node:http');
const root=path.resolve(process.env.AGON_SITE_ROOT||'_site');
const prefix='/PLUTUS-AGON/';
const mime={'.html':'text/html; charset=utf-8','.css':'text/css','.js':'text/javascript','.json':'application/json','.webp':'image/webp'};
const server=http.createServer((req,res)=>{
  const url=new URL(req.url,'http://localhost');
  if(!url.pathname.startsWith(prefix)){res.writeHead(404);res.end();return}
  let file=path.resolve(root,decodeURIComponent(url.pathname.slice(prefix.length)));
  if(fs.existsSync(file)&&fs.statSync(file).isDirectory())file=path.join(file,'index.html');
  if(!file.startsWith(root+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404);res.end();return}
  res.writeHead(200,{'Content-Type':mime[path.extname(file)]||'application/octet-stream'});fs.createReadStream(file).pipe(res);
});
async function checkTargets(page,selector,label){
  const sizes=await page.locator(selector).evaluateAll(els=>els.filter(e=>e.getClientRects().length).map(e=>({name:e.id||e.textContent.trim(),height:e.getBoundingClientRect().height})));
  assert.ok(sizes.length>0,label+': controls missing');
  for(const item of sizes)assert.ok(item.height>=44,label+': touch target '+item.name+' '+item.height);
}
async function checkSingleLineLabels(page,selector,label){
  const wrapped=await page.locator(selector).evaluateAll(els=>els.filter(e=>{
    const range=document.createRange();range.selectNodeContents(e);return range.getClientRects().length>1;
  }).map(e=>e.textContent.trim()));
  assert.deepEqual(wrapped,[],label+': wrapped navigation text');
}
async function globalPosition(page){
  return page.locator('.agon-global-brand,.agon-global-nav,.agon-global-parent').evaluateAll(els=>els.map(e=>{const b=e.getBoundingClientRect();return [b.x,b.y,b.width,b.height].map(Math.round)}));
}
async function checkNav(page,label,width,expected,archive=false,reference=null){
  assert.equal(await page.locator('.agon-global-nav a').count(),3,`${label}: regional navigation`);
  assert.equal(await page.locator('.agon-global-nav a[aria-current]').count(),expected?1:0);
  if(expected)assert.equal(await page.locator('.agon-global-nav a[aria-current]').innerText(),expected);
  if(archive){
    assert.equal(await page.locator('.agon-subnav a').count(),7);
    assert.equal(await page.locator('.agon-subnav a[aria-current]').count(),1);
    assert.equal(await page.locator('.agon-subnav').getByRole('link',{name:'政策論争史'}).count(),1);
    assert.equal(await page.locator('meta[name=robots]').getAttribute('content'),'noindex,nofollow');
  }
  const url=new URL(page.url());
  const canonical=await page.locator('link[rel=canonical]').getAttribute('href');
  assert.equal(canonical,'https://pinogame1945-dotcom.github.io'+url.pathname.replace(/index\.html$/,''));
  assert.equal(await page.locator('meta[name=description]').count(),1);
  assert.equal(await page.locator('meta[property="og:url"]').getAttribute('content'),canonical);
  const geometry=await page.evaluate(()=>({width:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth,menu:[...document.querySelectorAll('.agon-global-nav a,.agon-subnav a')].map(e=>({name:e.textContent,box:e.getBoundingClientRect().toJSON()}))}));
  assert.ok(geometry.scroll<=geometry.width+1,`${label} ${width}px horizontal overflow: ${geometry.scroll}`);
  for(const item of geometry.menu){assert.ok(item.box.left>=-1&&item.box.right<=geometry.width+1&&item.box.height>=44,`${label} ${width}px navigation out of bounds: ${item.name}`)}
  if(width>=390)await checkSingleLineLabels(page,'.agon-global-nav a,.agon-subnav a',label);
  const position=await globalPosition(page);
  if(reference)assert.deepEqual(position,reference,label+': common header alignment changed');
  console.log(`PASS ${width}px ${label} navigation`);
  return position;
}
async function archiveSnap(page,width,label){
  if(process.env.UI_SCREENSHOT_DIR&&[320,390,1440].includes(width)){
    await page.evaluate(()=>window.scrollTo(0,0));
    await page.screenshot({path:path.join(process.env.UI_SCREENSHOT_DIR,`${width}-archive-${label}.png`),animations:'disabled',fullPage:false});
  }
}
async function checkRanking(page,width,region){
  const year=Number(await page.locator('#year').inputValue());
  const data=JSON.parse(fs.readFileSync(path.join(root,region,'data','years',year+'.json'),'utf8'));
  assert.equal(await page.locator('.rank-row .term').first().evaluate(e=>e.firstChild.nodeValue),data.distinctive[0].word);
  assert.equal(await page.locator('.rank-row .stat').first().evaluate(e=>e.firstChild.nodeValue),new Intl.NumberFormat('ja-JP',{minimumFractionDigits:1,maximumFractionDigits:1}).format(data.distinctive[0].lift)+'倍');
  await checkTargets(page,'.year-picker button,.year-picker select,.tabs button,.rank-row,.search>button',region+' ranking');
  await checkSingleLineLabels(page,'.tabs button',region+' ranking types');
  assert.equal(await page.locator('.tabs button').count(),6,region+' six ranking modes');
  await page.locator('[data-kind="frequent"]').click();
  if(width===390){
    assert.equal(new URL(page.url()).searchParams.get('kind'),'frequent');
    await page.reload();
    await page.locator('.rank-row').first().waitFor();
    assert.equal(await page.locator('[data-kind="frequent"]').getAttribute('aria-pressed'),'true');
  }
  const frequent=data.frequent;
  assert.equal(frequent.length,200,region+' frequency coverage');
  assert.equal(await page.locator('.rank-row .term').first().evaluate(e=>e.firstChild.nodeValue),frequent[0].word);
  assert.ok((await page.locator('.rank-row .term small').first().innerText()).includes(frequent[0].count.toLocaleString('ja-JP')+'回'));
  assert.ok((await page.locator('.rank-row .term small').first().innerText()).includes(frequent[0].meeting_count.toLocaleString('ja-JP')+'会議'));
  await archiveSnap(page,width,region+'-frequent');
  if(width===390){
    for(let i=0;i<7;i++)await page.locator('#more').click();
    assert.equal(await page.locator('.rank-row').count(),200);
    assert.ok(await page.locator('#more').isHidden());
    await page.locator('.rank-row').first().click();
    await page.locator('#word-detail').waitFor();
    assert.equal(await page.locator('#word-title').innerText(),frequent[0].word);
    await page.locator('#year-focus .evidence a').first().waitFor();
    assert.equal(await page.locator('#year-focus .evidence a').first().getAttribute('href'),data.evidence[String(frequent[0].word_id)][0].url);
    const targetYear=String(year-1);
    const detail=page.locator('#detail-year');
    assert.equal(await detail.getAttribute('id'),'detail-year');
    await detail.focus();await page.keyboard.press('ArrowUp');
    await page.waitForFunction(y=>document.getElementById('detail-year').value===y&&document.getElementById('year-focus').textContent.includes(y+'年'),targetYear);
    await page.locator('#close-detail').focus();await page.keyboard.press('Enter');
    assert.equal(await page.locator('#word-detail').isHidden(),true);
    assert.ok(await page.evaluate(()=>document.activeElement.matches('.rank-row,#word-input')));
  }
  await page.locator('[data-kind="distinctive"]').click();
  assert.equal(await page.locator('.rank-row .term').first().evaluate(e=>e.firstChild.nodeValue),data.distinctive[0].word);
  await archiveSnap(page,width,region+'-ranking');
  await page.locator('#prev-year').click();
  await page.waitForFunction(y=>document.getElementById('year').value===String(y-1)&&!document.getElementById('ranking').hidden,year);
  const previous=JSON.parse(fs.readFileSync(path.join(root,region,'data','years',(year-1)+'.json'),'utf8'));
  assert.equal(await page.locator('.rank-row .term').first().evaluate(e=>e.firstChild.nodeValue),previous.distinctive[0].word);
  await page.locator('#next-year').click();
  await page.waitForFunction(y=>document.getElementById('year').value===String(y)&&!document.getElementById('ranking').hidden,year);
}
async function checkComparison(page,width,base,region,words,expected,reference){
  await page.goto(base+region+'/compare.html?words='+encodeURIComponent(words.join(',')));
  await page.locator('.chip').nth(3).waitFor();
  await checkNav(page,region+' comparison',width,expected,true,reference);
  await checkTargets(page,'#from-year,#until-year,.metric-toggle button,.chip button',region+' comparison controls');
  const first=await page.locator('#from-year').inputValue();
  const last=await page.locator('#until-year').inputValue();
  assert.equal(await page.locator('#compare-table-head th').count(),5);
  assert.equal(await page.locator('#compare-table-body tr').count(),Number(last)-Number(first)+1);
  await archiveSnap(page,width,region+'-compare');
  await page.locator('#compare-count').click();
  assert.equal(await page.locator('#unit-label').innerText(),'出現回数');
  await page.locator('#from-year').selectOption(last);
  assert.equal(await page.locator('#compare-table-body tr').count(),1);
  if(width===390){
    const url=new URL(page.url());
    assert.equal(url.searchParams.get('from'),last);
    assert.equal(url.searchParams.get('metric'),'count');
    await page.reload();
    await page.locator('.chip').nth(3).waitFor();
    assert.equal(await page.locator('#compare-table-body tr').count(),1);
    assert.equal(await page.locator('#from-year').inputValue(),last);
    assert.equal(await page.locator('#until-year').inputValue(),last);
    assert.equal(await page.locator('#unit-label').innerText(),'出現回数');
  }
  await page.locator('.chip button').last().click();
  assert.equal(await page.locator('.chip').count(),3);
  assert.equal(await page.locator('#compare-table-head th').count(),4);
}
async function checkDiscovery(page,width,base,reference){
  await checkNav(page,'discovery',width,'戦後国会',true,reference);
  await checkTargets(page,'#found-search,#found-year,#found-sort,#found-random,.tag-filter,.found-pager button','discovery controls');
  const all=page.locator('.found-item'),visible=page.locator('.found-item:not([hidden])');
  assert.equal(await all.count(),589);
  assert.equal(await visible.count(),12);
  assert.equal(await page.locator('#found-status').innerText(),'1–12 / 589件');
  const originalFirst=await visible.first().getAttribute('id');
  const last=await all.last().getAttribute('id');
  await archiveSnap(page,width,'discovery');
  await page.locator('[data-found-page="1"]').click();
  assert.equal(await visible.count(),12);
  assert.equal(await page.locator('#found-status').innerText(),'13–24 / 589件');
  assert.notEqual(await visible.first().getAttribute('id'),originalFirst);
  await page.locator('[data-found-page="-1"]').click();
  assert.equal(await visible.first().getAttribute('id'),originalFirst);
  await page.locator('#found-sort').selectOption('desc');
  assert.equal(await visible.first().getAttribute('id'),last);
  await page.locator('#found-sort').selectOption('asc');
  await page.locator('#found-search').fill('エノケン');
  assert.ok(await visible.count()>0&&await visible.count()<12);
  assert.ok((await visible.allTextContents()).every(v=>v.includes('エノケン')));
  await page.locator('#found-random').click();
  assert.ok(await page.evaluate(()=>{const x=document.getElementById(decodeURIComponent(location.hash.slice(1)));return x&&!x.hidden}));
  await page.locator('#found-search').fill('__agon_empty_8279__');
  assert.equal(await visible.count(),0);
  assert.equal(await page.locator('#found-status').innerText(),'0件');
  assert.ok(await page.locator('#found-random').isDisabled());
  await page.locator('#found-search').fill('');
  await page.locator('.tag-filter[data-tag="スポーツ"]').click();
  assert.ok(await visible.count()>0);
  assert.ok((await visible.evaluateAll(es=>es.map(e=>e.dataset.tags))).every(v=>v.split('|').includes('スポーツ')));
  await page.goto(base+'history/discovery/#'+encodeURIComponent(last));
  await page.reload();
  await page.waitForFunction(id=>!document.getElementById(id).hidden,last);
  assert.equal(await page.locator('#found-status').innerText(),'589–589 / 589件');
  assert.equal(await visible.count(),1);
  console.log(`PASS ${width}px discovery pagination, filters, random and deep links`);
}
async function checkStory(page,width,label){
  const marks=await page.locator('.story-body strong').allTextContents();
  assert.ok(marks.length>0);
  assert.equal(new Set(marks).size,marks.length,'first occurrence only');
  assert.ok(await page.locator('.story-words a').count()>0);
  const method=page.locator('.story-method');
  assert.equal(await method.count(),1);
  assert.equal(await method.getAttribute('open'),null);
  await checkTargets(page,'.story-method summary,.story-source summary,.story-contents summary',label+' disclosure');
  await method.locator('summary').click();
  assert.notEqual(await method.getAttribute('open'),null);
  assert.ok(await method.innerText().then(x=>x.includes('発言の賛否を示さない')&&x.includes('特徴語の初出')));
  const source=page.locator('.story-source').first();
  await source.locator('summary').click();
  assert.ok(await source.locator('a[href^="https://"]').first().isVisible());
  if(process.env.UI_SCREENSHOT_DIR&&[390,1440].includes(width))await page.screenshot({path:path.join(process.env.UI_SCREENSHOT_DIR,`${width}-${label}-story.png`),fullPage:false});
  console.log(`PASS ${width}px ${label} reading edition and evidence`);
}
(async()=>{
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const base=`http://127.0.0.1:${server.address().port}${prefix}`;
  let browser;
  try{
    browser=await chromium.launch({executablePath:process.env.CHROME_PATH||undefined,headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
    const meta=JSON.parse(fs.readFileSync(path.join(root,'data/meta.json'),'utf8'));
    const member=JSON.parse(fs.readFileSync(path.join(root,'data',meta.files.lower[0]),'utf8')).members[0];
    for(const width of [320,390,411,768,1440]){
      const context=await browser.newContext({viewport:{width,height:width<=411?844:960},deviceScaleFactor:1,isMobile:width<=411,hasTouch:width<=411});
      const page=await context.newPage(),errors=[],failed=[];
      page.on('pageerror',e=>errors.push(e.message));
      page.on('response',r=>{if(r.url().startsWith(base)&&r.status()>=400)failed.push(r.status()+' '+r.url())});
      await page.goto(base);
      assert.equal(await page.locator('h1').innerText(),'国会の記録');
      const reference=await checkNav(page,'portal',width,null);
      await checkTargets(page,'.agon-section h2 a,.agon-portal-links a','portal');
      await page.keyboard.press('Tab');
      assert.equal(await page.evaluate(()=>document.activeElement.className),'agon-skip');
      await page.keyboard.press('Tab');
      assert.equal(await page.evaluate(()=>getComputedStyle(document.activeElement).outlineStyle),'solid');
      await page.evaluate(()=>document.activeElement.blur());
      if(process.env.UI_SCREENSHOT_DIR&&[320,390,1440].includes(width)){fs.mkdirSync(process.env.UI_SCREENSHOT_DIR,{recursive:true});await page.screenshot({path:path.join(process.env.UI_SCREENSHOT_DIR,`${width}-portal.png`),fullPage:false})}
      await page.locator('.agon-global-nav').getByRole('link',{name:'議員活動',exact:true}).click();
      await page.locator('.member-table tbody [data-member-row]').first().waitFor();
      assert.equal(await page.locator('#total').innerText(),Object.values(meta.counts.roster).reduce((a,b)=>a+b,0).toLocaleString('ja-JP'));
      await checkNav(page,'activity',width,'議員活動',false,reference);
      assert.equal(await page.locator('.agon-activity-mast .top').count(),0);
      assert.equal(await page.getByRole('heading',{level:1,name:'国会議員活動'}).count(),1);
      assert.equal(await page.locator('.agon-visually-hidden').evaluate(e=>e.getBoundingClientRect().height),1);
      await checkTargets(page,'.site-nav .nav button','activity tabs');
      if(width>=390)await checkSingleLineLabels(page,'.site-nav .nav button','activity tabs');
      if(process.env.UI_SCREENSHOT_DIR&&[320,390,1440].includes(width))await page.screenshot({path:path.join(process.env.UI_SCREENSHOT_DIR,`${width}-activity-shell.png`),fullPage:false});
      const archiveNetwork=[];
      page.on('request',r=>archiveNetwork.push({type:'request',url:new URL(r.url()).pathname}));
      page.on('response',r=>archiveNetwork.push({type:'response',url:new URL(r.url()).pathname}));
      // Hold each metadata response briefly: the selected year must be
      // requested before the metadata completes, exactly once.
      if(width===390)for(const region of ['history','imperial']){
        await page.route(url=>url.pathname===prefix+region+'/data/index.json',async route=>{
          await new Promise(resolve=>setTimeout(resolve,300));await route.continue()
        });
      }
      await page.locator('.agon-global-nav').getByRole('link',{name:'戦後国会',exact:true}).click();
      await page.locator('.rank-row').first().waitFor();
      await checkNav(page,'history ranking',width,'戦後国会',true,reference);
      await checkTargets(page,'.year-picker button,.year-picker select,.tabs button','history ranking');
      if(width===390){
        const y=await page.locator('#year').inputValue(),yearPath=prefix+'history/data/years/'+y+'.json',indexPath=prefix+'history/data/index.json';
        assert.equal(archiveNetwork.filter(x=>x.type==='request'&&x.url===yearPath).length,1);
        assert.ok(archiveNetwork.findIndex(x=>x.type==='request'&&x.url===yearPath)<archiveNetwork.findIndex(x=>x.type==='response'&&x.url===indexPath),'history: selected year fetched in parallel with metadata');
      }
      await checkRanking(page,width,'history');
      await page.locator('.agon-subnav').getByRole('link',{name:'年別解説',exact:true}).click();
      assert.equal(await page.locator('.story-list>a').count(),80);
      await checkTargets(page,'.decade-jumps a','postwar decade links');
      await archiveSnap(page,width,'history-story-index');
      await page.locator('main a[href="1959.html"]').click();
      await checkNav(page,'history article',width,'戦後国会',true,reference);
      assert.equal(await page.locator('.agon-subnav a[aria-current]').innerText(),'年別解説');
      await archiveSnap(page,width,'history-story');
      await checkStory(page,width,'history');
      await page.locator('.agon-subnav').getByRole('link',{name:'政策論争史',exact:true}).click();
      assert.equal(await page.locator('h1').innerText(),'政策論争史');
      await archiveSnap(page,width,'history-debates');
      await page.locator('.agon-subnav').getByRole('link',{name:'テーマ別',exact:true}).click();
      await checkNav(page,'history themes',width,'戦後国会',true,reference);
      await archiveSnap(page,width,'history-themes');
      await page.locator('.agon-subnav').getByRole('link',{name:'歴史年表',exact:true}).click();
      await page.locator('.timeline-entry').first().waitFor();
      await checkNav(page,'timeline',width,'戦後国会',true,reference);
      await checkTargets(page,'#decade,#prev-decade,#next-decade','timeline decade');
      await page.locator('#decade').selectOption('1980');
      assert.equal(await page.locator('.timeline-year').first().innerText(),'1980');
      if(width===390){
        await page.reload();
        await page.locator('.timeline-entry').first().waitFor();
        assert.equal(await page.locator('#decade').inputValue(),'1980');
      }
      await archiveSnap(page,width,'history-timeline');
      await checkComparison(page,width,base,'history',['消費税','所得税','法人税','税制改革'],'戦後国会',reference);
      await page.locator('.agon-subnav').getByRole('link',{name:'国会発掘録',exact:true}).click();
      await checkDiscovery(page,width,base,reference);
      await page.locator('.agon-global-nav').getByRole('link',{name:'帝国議会',exact:true}).click();
      await page.locator('.rank-row').first().waitFor();
      await checkNav(page,'imperial ranking',width,'帝国議会',true,reference);
      if(width===390){
        const y=await page.locator('#year').inputValue(),yearPath=prefix+'imperial/data/years/'+y+'.json',indexPath=prefix+'imperial/data/index.json';
        assert.equal(archiveNetwork.filter(x=>x.type==='request'&&x.url===yearPath).length,1);
        assert.ok(archiveNetwork.findIndex(x=>x.type==='request'&&x.url===yearPath)<archiveNetwork.findIndex(x=>x.type==='response'&&x.url===indexPath),'imperial: selected year fetched in parallel with metadata');
      }
      await checkRanking(page,width,'imperial');
      await page.locator('.agon-subnav').getByRole('link',{name:'年別解説',exact:true}).click();
      assert.equal(await page.locator('.story-list>a').count(),58);
      assert.equal(await page.locator('.decade-jumps a').count(),6);
      await checkTargets(page,'.decade-jumps a','imperial decade links');
      await archiveSnap(page,width,'imperial-story-index');
      await page.locator('main a[href="1944.html"]').click();
      await checkNav(page,'imperial article',width,'帝国議会',true,reference);
      await archiveSnap(page,width,'imperial-story');
      await checkStory(page,width,'imperial');
      if(width===390){
        await page.goto(base+'imperial/stories/1947.html');
        assert.ok(!(await page.locator('main').innerText()).includes('会期の偏りを踏まえて読みたい。'));
        assert.equal(await page.locator('.story-topic').count()>0,true);
        assert.equal(await page.locator('.story-source a[href^="https://teikokugikai-i.ndl.go.jp/"]').count()>0,true);
        await archiveSnap(page,width,'imperial-1947');
      }
      await page.locator('.agon-subnav').getByRole('link',{name:'歴史年表',exact:true}).click();
      await page.locator('.timeline-entry').first().waitFor();
      await checkNav(page,'imperial timeline',width,'帝国議会',true,reference);
      await archiveSnap(page,width,'imperial-timeline');
      await page.locator('.agon-subnav').getByRole('link',{name:'テーマ別',exact:true}).click();
      await checkNav(page,'imperial themes',width,'帝国議会',true,reference);
      await archiveSnap(page,width,'imperial-themes');
      await page.locator('.agon-subnav').getByRole('link',{name:'政策論争史',exact:true}).click();
      await checkNav(page,'imperial debates',width,'帝国議会',true,reference);
      await archiveSnap(page,width,'imperial-debates');
      await page.locator('.agon-subnav').getByRole('link',{name:'国会発掘録',exact:true}).click();
      await checkNav(page,'imperial discovery',width,'帝国議会',true,reference);
      await archiveSnap(page,width,'imperial-discovery');
      await checkComparison(page,width,base,'imperial',['選挙','普通選挙','政党','議会'],'帝国議会',reference);
      await page.locator('.agon-global-brand').click();
      assert.equal(await page.url(),base);
      // A previously shared root URL retains both its session and profile hash.
      const legacy=base+'?session='+meta.session+'#member='+encodeURIComponent(member.id);
      await page.goto(legacy);await page.locator('.profile-stats').waitFor();
      assert.equal(new URL(page.url()).pathname,prefix+'activity/');
      assert.equal(new URL(page.url()).searchParams.get('session'),String(meta.session));
      assert.equal(decodeURIComponent(new URL(page.url()).hash.slice(8)),member.id);
      assert.deepEqual(errors,[],`Runtime errors at ${width}px: ${errors.join('; ')}`);
      assert.deepEqual(failed,[],`Failed internal requests at ${width}px: ${failed.join('; ')}`);
      if(width===390){
        await page.goto(base+'history/discovery/review-1947-1956.html');
        assert.equal(await page.locator('meta[name=robots]').getAttribute('content'),'noindex,nofollow');
        assert.equal(await page.locator('link[rel=canonical]').count(),0);
        await page.goto(base+'imperial/debates/3.html');
        assert.equal(await page.locator('link[rel=canonical]').getAttribute('href'),'https://pinogame1945-dotcom.github.io/PLUTUS-AGON/imperial/themes/5.html');
        await page.goto(base+'history/stories/1947.html');
        assert.ok((await page.title()).startsWith('1947年の戦後国会'));
        const meta=JSON.parse(await page.locator('script[type="application/ld+json"]').textContent());
        assert.equal(meta['@type'],'Article');
        assert.equal(meta.headline,'憲法と復興、戦後国家の出発');
        await page.goto(base+'activity/#member=%E0%A4%A');
        await page.getByText('議員のURLが正しくありません。').waitFor();
        await page.getByRole('button',{name:'一覧に戻る'}).click();
        await page.locator('.member-table tbody [data-member-row]').first().waitFor();
      }
      await context.close();
    }
    console.log('PASS all five widths, section transitions, legacy profile links and search-publication policy');
  }finally{await browser?.close();server.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
