'use strict';
// Render the real, cached public site in Chromium. No live scraping or network-dependent data.
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const http=require('node:http');
const assembled=!!process.env.AGON_SITE_ROOT;
const root=path.resolve(process.env.AGON_SITE_ROOT||path.join(__dirname,'..'));
const prefix=assembled?'/PLUTUS-AGON/':'/';
const output=process.env.UI_SCREENSHOT_DIR||path.join(root,'ui-screenshots');
fs.mkdirSync(output,{recursive:true});
const types={'.html':'text/html; charset=utf-8','.js':'text/javascript','.css':'text/css','.json':'application/json','.webp':'image/webp','.png':'image/png','.jpg':'image/jpeg'};
const server=http.createServer((req,res)=>{
  const url=new URL(req.url,'http://localhost');
  if(!url.pathname.startsWith(prefix)){res.writeHead(404);res.end();return}
  let file=path.resolve(root,decodeURIComponent(url.pathname.slice(prefix.length)));
  if(fs.existsSync(file)&&fs.statSync(file).isDirectory())file=path.join(file,'index.html');
  if(!file.startsWith(root+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404);res.end();return}
  res.writeHead(200,{'Content-Type':types[path.extname(file)]||'application/octet-stream'});fs.createReadStream(file).pipe(res)
});
async function check(page,label,width){
  const geom=await page.evaluate(()=>({width:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth,main:document.querySelector('main').getBoundingClientRect().width,table:[...document.querySelectorAll('.table-shell')].filter(x=>x.getBoundingClientRect().width>0).map(x=>({w:x.clientWidth,s:x.scrollWidth})),bad:[...document.querySelectorAll('main button, main select, main input, .nav button, .mast h1, .mast .parent, .footer-inner a, .footer-inner button')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&(r.left< -1||r.right>window.innerWidth+1)}).map(e=>e.textContent.trim().slice(0,40))}));
  assert.ok(geom.scroll<=geom.width+1,`${label} at ${width}px document overflow: ${JSON.stringify(geom)}`);
  assert.equal(geom.bad.length,0,`${label} at ${width}px overflowing controls: ${JSON.stringify(geom.bad)}`);
  if(width<=411){const rankWidth=await page.locator('.ranked-table th:first-child').count()?await page.locator('.ranked-table th:first-child').first().evaluate(e=>e.getBoundingClientRect().width):0;assert.ok(!rankWidth||rankWidth<=40,`${label} oversized ranking column: ${rankWidth}`)}
  if(width<=411)assert.ok(geom.table.every(t=>t.s<=t.w+2),`${label} at ${width}px horizontal table scroll: ${JSON.stringify(geom.table)}`);
  assert.equal(await page.locator('.error').count(),0,`${label} error`);
  const targets=await page.locator('main select,main input[type="search"],main .seg button,main .profile-nav button,main .analysis-nav button,main .pager button,main .analysis-action,main .icon-button').evaluateAll(es=>es.filter(e=>e.getClientRects().length).map(e=>({name:e.id||e.textContent.trim(),height:e.getBoundingClientRect().height})));
  for(const t of targets)assert.ok(t.height>=44,`${label} ${width}px target too short: ${t.name} ${t.height}`);
  const body=await page.locator('body').innerText();
  assert.doesNotMatch(await page.locator('#content').innerText(),/写真出典|写真の出典/,`${label}: no photo credits around portraits`);
  const attribution=await page.evaluate(()=>({images:new Set([...document.querySelectorAll('#content [data-portrait-member] img')].map(img=>img.parentElement.dataset.portraitMember)).size,credits:document.querySelectorAll('#page-photo-credits .credit-line').length,footerAfterMain:!!(document.querySelector('main').compareDocumentPosition(document.querySelector('#page-photo-credits'))&Node.DOCUMENT_POSITION_FOLLOWING)}));
  assert.equal(attribution.credits,attribution.images,`${label}: one credit per visible portrait identity`);assert.ok(attribution.footerAfterMain);
  assert.doesNotMatch(body,/トリミングなし|WebP変換|試作版|2資料一致|主管省庁未照合/);
  console.log(`PASS ${width}px ${label}`);
}
async function snap(page,width,label){if(width===320||width===390||width===411||width===1440){await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:path.join(output,`${width}-${label}.png`),animations:'disabled',fullPage:false})}}
async function tapMember(page,target,isMobile){
  const id=await target.evaluate(e=>e.closest('[data-member-row]')?.dataset.memberRow||e.closest('a[data-member]')?.dataset.member);
  assert.ok(id,'Tapped member has a destination');
  if(isMobile)await target.tap();else await target.click();
  await page.locator('.profile-stats').waitFor();
  assert.equal(decodeURIComponent(new URL(page.url()).hash.slice(8)),id);
}
async function clickNav(page,name){await page.getByRole('navigation',{name:'メインメニュー'}).getByRole('button',{name,exact:true}).click()}
(async()=>{
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const base=`http://127.0.0.1:${server.address().port}${prefix}${assembled?'activity/':''}`;
  let browser;
  try{
    browser=await chromium.launch({executablePath:process.env.CHROME_PATH||undefined,headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
    for(const width of [320,390,411,768,1440]){
      const context=await browser.newContext({viewport:{width,height:width<=411?844:960},deviceScaleFactor:1,isMobile:width<=411,hasTouch:width<=411});
      const page=await context.newPage(),errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      const meta=JSON.parse(fs.readFileSync(path.join(root,'data/meta.json'),'utf8'));
      const forced={lower:0,upper:0},dataRequests=[];
      let releasePortrait,portraitHeld=false;
      if(assembled&&width===390)await page.route('**/photos/manifest.json',async route=>{portraitHeld=true;await new Promise(resolve=>releasePortrait=resolve);await route.continue()});
      page.on('request',r=>{const u=new URL(r.url());if(u.pathname.includes('/data/'))dataRequests.push(u.pathname.split('/').pop())});
      if(width===390)for(const house of ['lower','upper'])await page.route('**/data/'+(assembled?'activity-'+house+'-members.json':meta.files[house][0])+'?*',route=>++forced[house]===1?route.fulfill({status:503,body:'Temporary test outage'}):route.continue());
      await page.goto(base);await page.locator('.member-table tbody [data-member-row]').first().waitFor();
      if(width===390)assert.ok(forced.lower>=2,'A transient lower-house 503 should be retried automatically');
      if(assembled&&width===390){assert.ok(portraitHeld,'Portrait manifest is intentionally blocked until the ranking renders');const photoResponse=page.waitForResponse(r=>r.url().endsWith('/photos/manifest.json'));releasePortrait();await photoResponse;}
      if(assembled){assert.equal(dataRequests.filter(f=>f==='activity-lower-members.json').length,width===390?2:1);assert.ok(!dataRequests.some(f=>/events|^(lower|upper)-members-/.test(f)),'No event or original shard request on cold ranking')}
      assert.equal(Number((await page.locator('#total').innerText()).replace(/,/g,'')),Object.values(meta.counts.roster).reduce((a,b)=>a+b,0));
      assert.equal(await page.title(),assembled?'国会議員の活動ランキング・議員名鑑 | PLUTUS 国会':'国会議員活動ランキング | PLUTUS');
      const palette=await page.evaluate(()=>({header:getComputedStyle(document.querySelector('.mast')).backgroundColor,headerText:getComputedStyle(document.querySelector('.mast')).color,session:getComputedStyle(document.querySelector('.session-band')).backgroundColor,footer:getComputedStyle(document.querySelector('.site-footer')).backgroundColor,score:getComputedStyle(document.querySelector('.num')).color,theme:document.querySelector('meta[name="theme-color"]').content}));
      assert.deepEqual(palette,{header:assembled?'rgb(255, 255, 255)':'rgb(24, 84, 138)',headerText:assembled?'rgb(32, 33, 36)':'rgb(255, 255, 255)',session:'rgb(246, 249, 252)',footer:'rgb(255, 255, 255)',score:'rgb(24, 84, 138)',theme:assembled?'#ffffff':'#18548a'});
      assert.equal(await page.locator('h1').innerText(),assembled?'国会議員活動':'国会議員活動ランキング');
      assert.equal(await page.locator('footer').innerText().then(s=>s.replace(/\s+/g,' ')),'運営：PLUTUS 集計ルール・出典');
      assert.doesNotMatch(await page.locator('.mast').innerText(),/AGON|国会リーグ/);
      await page.locator('footer button').click();await page.locator('.rules').waitFor();
      assert.equal(await page.getByRole('link',{name:/公開データ・ソースコード/}).count(),1);
      await check(page,'footer rules link',width);
      await clickNav(page,'ランキング');await page.locator('.member-table tbody [data-member-row]').first().waitFor();
      await check(page,'ranking',width);await snap(page,width,'ranking');
      assert.equal(await page.locator('.leaderboard').count(),0,'no duplicated podium');
      if(width===390){
        const first=page.locator('.member-table a[data-member]').first(),id=await first.getAttribute('data-member');
        await first.focus();await page.keyboard.press('Enter');await page.locator('.profile-stats').waitFor();
        assert.ok(await page.evaluate(()=>document.activeElement.matches('#content h2')),'Keyboard entering profile focuses heading');
        await page.locator('[data-back]').focus();await page.keyboard.press('Enter');await page.locator('.member-table').waitFor();
        assert.equal(await page.evaluate(()=>document.activeElement.dataset.member),id,'Returning restores the original member link');
      }
      const ids=await page.locator('.member-table tbody [data-member-row]').evaluateAll(es=>es.map(e=>e.dataset.memberRow));
      assert.equal(new Set(ids).size,ids.length);
      assert.ok(ids.length>0&&ids.length<=40);
      assert.equal(await page.locator('.member-table tbody .rank').first().innerText(),'1');
      const roster=Object.fromEntries(['lower','upper'].map(h=>[h,meta.files[h].flatMap(file=>JSON.parse(fs.readFileSync(path.join(root,'data',file),'utf8')).members)]));
      const fmt=x=>Number(x??0).toLocaleString('ja-JP',{maximumFractionDigits:1});
      assert.equal(await page.locator('.member-table tbody .num').first().innerText(),fmt(Math.max(...roster.lower.map(m=>m.score))));
      if(width===411){
        const heading=await page.locator('.member-table th:nth-child(3)').evaluate(e=>{const r=document.createRange();r.selectNodeContents(e);return r.getClientRects().length});
        assert.equal(heading,1,'Activity score header fits one line');
      }
      // Search and facets retain focus, rank values, and the independently selected metric.
      const firstName=await page.locator('.member-table tbody .name').first().innerText();
      await page.locator('#search').evaluate(e=>window.__originalSearch=e);
      await page.locator('#search').fill(firstName);
      assert.ok(await page.evaluate(()=>window.__originalSearch===document.getElementById('search')&&document.activeElement===window.__originalSearch));
      assert.ok(await page.locator('.member-table [data-member-row]').count()>0);
      await page.locator('#search').fill('__agon_empty_9bd7__');
      assert.equal(await page.locator('#result-count').innerText(),'0人');
      assert.equal(await page.locator('.empty-result').count(),1);
      await page.locator('#clear-filters').click();
      assert.equal(await page.locator('#search').inputValue(),'');
      assert.equal(await page.locator('.member-table tbody .rank').first().innerText(),'1');
      const party=await page.locator('#party option').nth(1).getAttribute('value');
      await page.locator('#party').selectOption(party);
      assert.ok((await page.locator('.member-table .row-sub').allTextContents()).every(v=>v.startsWith(party+' · ')));
      await page.locator('#clear-filters').click();
      await page.locator('#metric').selectOption('attendance');
      assert.equal(await page.locator('.member-table thead th').nth(2).innerText(),'委員出席');
      assert.equal(await page.locator('.member-table tbody .num').first().innerText(),fmt(Math.max(...roster.lower.map(m=>m.attendance))));
      await page.locator('#metric').selectOption('score');
      await check(page,'ranking search and filters',width);
      
      // The actual mobile report was a tap on a non-name area of a row near the bottom.
      const deepRow=page.locator('.member-table tbody [data-member-row] .num').last();
      await deepRow.scrollIntoViewIfNeeded();
      const origin=await page.evaluate(()=>window.scrollY);
      await tapMember(page,deepRow,width<=411);
      await check(page,'ranking score cell to profile',width);
      await page.getByRole('button',{name:/一覧に戻る|分析に戻る/}).click();await page.locator('.member-table').waitFor();
      if(width===390)await page.waitForFunction(y=>Math.abs(window.scrollY-y)<15,origin);
      await tapMember(page,page.locator('.member-table tbody [data-member-row] .portrait').first(),width<=411);
      await check(page,'ranking portrait to profile',width);
      await page.getByRole('button',{name:/一覧に戻る|分析に戻る/}).click();await page.locator('.member-table').waitFor();
      await page.getByRole('button',{name:'参議院',exact:true}).click();await page.locator('.member-table tbody [data-member-row]').first().waitFor();
      if(width===390){assert.ok(forced.upper>=2,'A transient upper-house 503 should be retried automatically');console.log('PASS transient 503 recovery for both houses')}
      await tapMember(page,page.locator('.member-table .portrait').first(),width<=411);
      await check(page,'profile',width);await snap(page,width,'profile');
      assert.ok(await page.locator('.stats-group').count()>=2,'Metric groups have distinct surfaces');
      const profileStyle=await page.evaluate(()=>({key:getComputedStyle(document.querySelector('.key-stat')).backgroundColor,tile:getComputedStyle(document.querySelector('.compact-stats .stat')).backgroundColor,direction:getComputedStyle(document.querySelector('.compact-stats .stat')).flexDirection,statsBeforeActions:!!(document.querySelector('.profile-stats').compareDocumentPosition(document.querySelector('.profile-actions'))&Node.DOCUMENT_POSITION_FOLLOWING)}));
      assert.deepEqual(profileStyle,{key:'rgb(233, 241, 248)',tile:'rgba(0, 0, 0, 0)',direction:'row',statsBeforeActions:true});
      
      assert.equal(await page.getByRole('navigation',{name:'議員詳細'}).getByRole('button').count(),3);
      const credit=page.locator('#page-photo-credits .credit-line');
      if(await credit.count()){assert.equal(await credit.count(),1);assert.ok(await credit.locator('a').count()>=3);await check(page,'profile footer attribution',width);await credit.scrollIntoViewIfNeeded();if(width===390)await page.screenshot({path:path.join(output,'390-profile-footer.png')})}
      if(assembled)assert.ok(!dataRequests.some(f=>f.includes('events')),'Overview stays independent of event data');
      await page.getByRole('button',{name:/^活動記録/}).click();await page.locator('#event-type').waitFor();if(assembled)assert.equal(dataRequests.filter(f=>f==='activity-upper-events.json').length,1,'Events only fetched on demand');await check(page,'activity records',width);await snap(page,width,'records');
      if(await page.locator('[data-event-page="1"]').count()){await page.locator('[data-event-page="1"]').click();assert.match(await page.locator('.pager').innerText(),/2\s*\//)}
      await page.getByRole('button',{name:'所属委員会',exact:true}).click();await page.getByRole('heading',{name:'委員会名簿'}).waitFor();await check(page,'committee membership',width);
      await clickNav(page,'議員名鑑');await page.locator('.directory-table').waitFor();await check(page,'directory',width);await snap(page,width,'directory');
      const directoryRow=page.locator('.directory-table tbody [data-member-row]').first();
      await tapMember(page,directoryRow.locator('.num'),width<=411);await check(page,'directory score to profile',width);
      await page.getByRole('button',{name:/一覧に戻る|分析に戻る/}).click();await page.locator('.directory-table').waitFor();
      const footer=page.locator('#page-photo-credits details');if(await footer.count()){assert.equal(await footer.getAttribute('open'),null);await footer.locator('summary').click();assert.notEqual(await footer.getAttribute('open'),null);assert.ok(await footer.locator('.credit-line a').count()>0);await footer.locator('summary').click()}

      await clickNav(page,'会派成績');await page.locator('.party-table').waitFor();await check(page,'party ranking',width);await snap(page,width,'party-ranking');
      await clickNav(page,'分析');await page.locator('.compare-cards').waitFor();await check(page,'compare',width);await snap(page,width,'compare');
      await tapMember(page,page.locator('.compare-card .portrait').first(),width<=411);await check(page,'comparison portrait to profile',width);
      await page.getByRole('button',{name:/一覧に戻る|分析に戻る/}).click();await page.locator('.compare-cards').waitFor();
      const verifyMatrix=async count=>{
        assert.equal(await page.locator('.compare-matrix thead th').count(),count+1);
        const values=await page.locator('.compare-matrix tbody td').evaluateAll(cells=>cells.map(c=>({id:c.dataset.compareMember,key:c.closest('tr').dataset.metric,value:c.querySelector('strong').textContent})));
        for(const item of values){const m=[...roster.lower,...roster.upper].find(x=>x.id===item.id);assert.ok(m);assert.equal(item.value,fmt(m[item.key]))}
      };
      await verifyMatrix(2);
      for(const count of [3,4]){
        await page.locator('#a-search').fill('');await page.locator('#a-search-results button').first().click();await page.locator('.compare-card').nth(count-1).waitFor();await verifyMatrix(count);await check(page,`${count} members compared`,width);
      }
      await snap(page,width,'compare-four');
      await page.getByRole('button',{name:'政務・運営',exact:true}).click();await verifyMatrix(4);await check(page,'official activity comparison',width);
      await page.getByRole('button',{name:'議員活動',exact:true}).last().click();
      for(let n=4;n>2;n--){await page.locator('[data-a-remove]').last().click();assert.equal(await page.locator('.compare-card').count(),n-1)}
      await verifyMatrix(2);
      await page.getByRole('button',{name:'活動推移',exact:true}).click();await page.locator('#a-chart').waitFor();await check(page,'trend',width);await snap(page,width,'trend');
      await page.getByRole('button',{name:'累積',exact:true}).click();await check(page,'cumulative trend',width);
      await page.getByRole('button',{name:'委員会別分析',exact:true}).click();await page.locator('#a-committee').waitFor();await check(page,'committee analysis',width);await snap(page,width,'committee');
      if(await page.locator('.ranked-table [data-member-row]').count()){await tapMember(page,page.locator('.ranked-table [data-member-row] .num').first(),width<=411);await check(page,'committee score to profile',width);await page.getByRole('button',{name:/一覧に戻る|分析に戻る/}).click();await page.locator('#a-committee').waitFor()}
      await page.getByRole('button',{name:'会派詳細分析',exact:true}).click();await page.locator('.distribution').waitFor();await check(page,'party analysis',width);await snap(page,width,'party');
      if(await page.locator('.ranked-table [data-member-row]').count()){await tapMember(page,page.locator('.ranked-table [data-member-row] .portrait').first(),width<=411);await check(page,'party top member photo to profile',width);await page.getByRole('button',{name:/一覧に戻る|分析に戻る/}).click();await page.locator('.distribution').waitFor()}
      await clickNav(page,'内閣法案');await page.getByRole('heading',{name:'内閣法案',exact:true}).waitFor();await check(page,'government bills',width);await snap(page,width,'government');
      await clickNav(page,'集計ルール');await page.locator('.rules').waitFor();await check(page,'rules',width);await snap(page,width,'rules');
      assert.deepEqual(errors,[],`Browser errors at ${width}px: ${errors.join(';')}`);
      await context.close();
    }
    if(assembled){
      const context=await browser.newContext({viewport:{width:390,height:844}}),page=await context.newPage();
      await page.route('**/data/activity-lower-members.json?*',r=>r.fulfill({status:404,body:'Simulated missing bundle'}));
      const files=[];page.on('request',r=>{const file=new URL(r.url()).pathname.split('/').pop();if(/^lower-(members|events)-/.test(file))files.push(file)});
      await page.goto(base);await page.locator('.member-table tbody [data-member-row]').first().waitFor();
      const meta=JSON.parse(fs.readFileSync(path.join(root,'data/meta.json'),'utf8'));
      assert.deepEqual([...new Set(files)].sort(),[...meta.files.lower].sort(),'Missing bundle falls back to the unchanged complete shards');
      assert.equal(await page.locator('.member-table tbody .rank').first().innerText(),'1');
      await context.close();console.log('PASS missing bundle falls back to original shards');
    }
  }finally{await browser?.close();server.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
