'use strict';
// Render the real, cached public site in Chromium. No live scraping or network-dependent data.
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const http=require('node:http');
const root=path.resolve(__dirname,'..');
const output=process.env.UI_SCREENSHOT_DIR||path.join(root,'ui-screenshots');
fs.mkdirSync(output,{recursive:true});
const types={'.html':'text/html; charset=utf-8','.js':'text/javascript','.css':'text/css','.json':'application/json','.webp':'image/webp','.png':'image/png','.jpg':'image/jpeg'};
const server=http.createServer((req,res)=>{const url=new URL(req.url,'http://localhost');const file=path.resolve(root,'.'+decodeURIComponent(url.pathname==='/'?'/index.html':url.pathname));if(!file.startsWith(root+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404);res.end();return}res.writeHead(200,{'Content-Type':types[path.extname(file)]||'application/octet-stream'});fs.createReadStream(file).pipe(res)});
async function check(page,label,width){
  const geom=await page.evaluate(()=>({width:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth,main:document.querySelector('main').getBoundingClientRect().width,table:[...document.querySelectorAll('.table-shell')].filter(x=>x.getBoundingClientRect().width>0).map(x=>({w:x.clientWidth,s:x.scrollWidth})),bad:[...document.querySelectorAll('main button, main select, main input, .nav button, .mast h1, .mast .parent, .footer-inner a, .footer-inner button')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&(r.left< -1||r.right>window.innerWidth+1)}).map(e=>e.textContent.trim().slice(0,40))}));
  assert.ok(geom.scroll<=geom.width+1,`${label} at ${width}px document overflow: ${JSON.stringify(geom)}`);
  assert.equal(geom.bad.length,0,`${label} at ${width}px overflowing controls: ${JSON.stringify(geom.bad)}`);
  if(width<=411){const rankWidth=await page.locator('.ranked-table th:first-child').count()?await page.locator('.ranked-table th:first-child').first().evaluate(e=>e.getBoundingClientRect().width):0;assert.ok(!rankWidth||rankWidth<=40,`${label} oversized ranking column: ${rankWidth}`)}
  if(width<=411)assert.ok(geom.table.every(t=>t.s<=t.w+2),`${label} at ${width}px horizontal table scroll: ${JSON.stringify(geom.table)}`);
  assert.equal(await page.locator('.error').count(),0,`${label} error`);
  const body=await page.locator('body').innerText();
  assert.doesNotMatch(await page.locator('#content').innerText(),/写真出典|写真の出典/,`${label}: no photo credits around portraits`);
  const attribution=await page.evaluate(()=>({images:new Set([...document.querySelectorAll('#content [data-portrait-member] img')].map(img=>img.parentElement.dataset.portraitMember)).size,credits:document.querySelectorAll('#page-photo-credits .credit-line').length,footerAfterMain:!!(document.querySelector('main').compareDocumentPosition(document.querySelector('#page-photo-credits'))&Node.DOCUMENT_POSITION_FOLLOWING)}));
  assert.equal(attribution.credits,attribution.images,`${label}: one credit per visible portrait identity`);assert.ok(attribution.footerAfterMain);
  assert.doesNotMatch(body,/トリミングなし|WebP変換|試作版|2資料一致|主管省庁未照合/);
  console.log(`PASS ${width}px ${label}`);
}
async function snap(page,width,label){if(width===390||width===411||width===1440){await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:path.join(output,`${width}-${label}.png`),animations:'disabled',fullPage:false})}}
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
  const base=`http://127.0.0.1:${server.address().port}/`;
  let browser;
  try{
    browser=await chromium.launch({executablePath:process.env.CHROME_PATH||undefined,headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
    for(const width of [320,390,411,768,1440]){
      const context=await browser.newContext({viewport:{width,height:width<=411?844:960},deviceScaleFactor:1,isMobile:width<=411,hasTouch:width<=411});
      const page=await context.newPage(),errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      const meta=JSON.parse(fs.readFileSync(path.join(root,'data/meta.json'),'utf8'));
      const forced={lower:0,upper:0};
      if(width===390)for(const house of ['lower','upper'])await page.route('**/data/'+meta.files[house][0]+'?*',route=>++forced[house]===1?route.fulfill({status:503,body:'Temporary test outage'}):route.continue());
      await page.goto(base);await page.locator('.leader-main').first().waitFor();
      if(width===390)assert.ok(forced.lower>=2,'A transient lower-house 503 should be retried automatically');
      assert.equal(Number((await page.locator('#total').innerText()).replace(/,/g,'')),Object.values(meta.counts.roster).reduce((a,b)=>a+b,0));
      assert.equal(await page.title(),'国会議員活動ランキング | PLUTUS');
      const palette=await page.evaluate(()=>({header:getComputedStyle(document.querySelector('.mast')).backgroundColor,headerText:getComputedStyle(document.querySelector('.mast')).color,session:getComputedStyle(document.querySelector('.session-band')).backgroundColor,footer:getComputedStyle(document.querySelector('.site-footer')).backgroundColor,score:getComputedStyle(document.querySelector('.num')).color,theme:document.querySelector('meta[name="theme-color"]').content}));
      assert.deepEqual(palette,{header:'rgb(24, 84, 138)',headerText:'rgb(255, 255, 255)',session:'rgb(246, 249, 252)',footer:'rgb(255, 255, 255)',score:'rgb(24, 84, 138)',theme:'#18548a'});
      assert.equal(await page.locator('h1').innerText(),'国会議員活動ランキング');
      assert.equal(await page.locator('footer').innerText().then(s=>s.replace(/\s+/g,' ')),'運営：PLUTUS 集計ルール・出典');
      assert.doesNotMatch(await page.locator('.mast').innerText(),/AGON|国会リーグ/);
      await page.locator('footer button').click();await page.locator('.rules').waitFor();
      assert.equal(await page.getByRole('link',{name:/公開データ・ソースコード/}).count(),1);
      await check(page,'footer rules link',width);
      await clickNav(page,'ランキング');await page.locator('.leader-main').first().waitFor();
      await check(page,'ranking',width);await snap(page,width,'ranking');
      assert.equal(await page.locator('.leaderboard').count(),1);
      assert.equal(await page.locator('.leaderboard-heading span').innerText(),'活動ポイント');
      const leaderboard=await page.locator('.leaderboard').evaluate(e=>({width:e.getBoundingClientRect().width,radius:getComputedStyle(e).borderRadius,background:getComputedStyle(e).backgroundColor}));
      assert.equal(leaderboard.radius,'12px');
      assert.equal(leaderboard.background,'rgb(255, 255, 255)');
      if(width===411){
        assert.ok(Math.abs(leaderboard.width-391)<=1,'411px phone: 10px gutters');
        const centered=await page.locator('.leader-main .portrait').evaluateAll(es=>es.every(e=>{const r=e.getBoundingClientRect(),p=e.parentElement.getBoundingClientRect();return Math.abs(r.left+r.width/2-p.left-p.width/2)<2}));
        assert.ok(centered,'Leader portraits must be centered above names');
        const heading=await page.locator('.member-table th:nth-child(3)').evaluate(e=>{const r=document.createRange();r.selectNodeContents(e);return r.getClientRects().length});
        assert.equal(heading,1,'Activity score header must fit one line');
      }
      
      // The actual mobile report was a tap on a non-name area of a row near the bottom.
      await tapMember(page,page.locator('.member-table tbody [data-member-row] .num').last(),width<=411);
      await check(page,'ranking score cell to profile',width);
      await page.getByRole('button',{name:/一覧に戻る/}).click();await page.locator('.member-table').waitFor();
      await tapMember(page,page.locator('.member-table tbody [data-member-row] .portrait').first(),width<=411);
      await check(page,'ranking portrait to profile',width);
      await page.getByRole('button',{name:/一覧に戻る/}).click();await page.locator('.member-table').waitFor();
      await page.getByRole('button',{name:'参議院',exact:true}).click();await page.locator('.leader-main').first().waitFor();
      if(width===390){assert.ok(forced.upper>=2,'A transient upper-house 503 should be retried automatically');console.log('PASS transient 503 recovery for both houses')}
      await tapMember(page,page.locator('.leader-main .portrait').first(),width<=411);
      await check(page,'profile',width);await snap(page,width,'profile');
      assert.ok(await page.locator('.stats-group').count()>=2,'Metric groups have distinct surfaces');
      const profileStyle=await page.evaluate(()=>({key:getComputedStyle(document.querySelector('.key-stat')).backgroundColor,tile:getComputedStyle(document.querySelector('.compact-stats .stat')).backgroundColor,gap:getComputedStyle(document.querySelector('.compact-stats')).gap}));
      assert.deepEqual(profileStyle,{key:'rgb(233, 241, 248)',tile:'rgb(241, 244, 247)',gap:'5px'});
      
      assert.equal(await page.getByRole('navigation',{name:'議員詳細'}).getByRole('button').count(),3);
      const credit=page.locator('#page-photo-credits .credit-line');
      if(await credit.count()){assert.equal(await credit.count(),1);assert.ok(await credit.locator('a').count()>=3);await check(page,'profile footer attribution',width);await credit.scrollIntoViewIfNeeded();if(width===390)await page.screenshot({path:path.join(output,'390-profile-footer.png')})}
      await page.getByRole('button',{name:/^活動記録/}).click();await page.locator('#event-type').waitFor();await check(page,'activity records',width);
      if(await page.locator('[data-event-page="1"]').count()){await page.locator('[data-event-page="1"]').click();assert.match(await page.locator('.pager').innerText(),/2\s*\//)}
      await page.getByRole('button',{name:'所属委員会',exact:true}).click();await page.getByRole('heading',{name:'委員会名簿'}).waitFor();await check(page,'committee membership',width);
      await clickNav(page,'議員名鑑');await page.locator('.directory-table').waitFor();await check(page,'directory',width);await snap(page,width,'directory');
      const directoryRow=page.locator('.directory-table tbody [data-member-row]').first();
      await tapMember(page,directoryRow.locator('.num'),width<=411);await check(page,'directory score to profile',width);
      await page.getByRole('button',{name:/一覧に戻る/}).click();await page.locator('.directory-table').waitFor();
      const footer=page.locator('#page-photo-credits details');if(await footer.count()){assert.equal(await footer.getAttribute('open'),null);await footer.locator('summary').click();assert.notEqual(await footer.getAttribute('open'),null);assert.ok(await footer.locator('.credit-line a').count()>0);await footer.locator('summary').click()}

      await clickNav(page,'会派成績');await page.locator('.party-table').waitFor();await check(page,'party ranking',width);await snap(page,width,'party-ranking');
      await clickNav(page,'分析');await page.locator('.compare-cards').waitFor();await check(page,'compare',width);await snap(page,width,'compare');
      await tapMember(page,page.locator('.compare-card .portrait').first(),width<=411);await check(page,'comparison portrait to profile',width);
      await page.getByRole('button',{name:/一覧に戻る/}).click();await page.locator('.compare-cards').waitFor();
      const add=page.locator('#a-search');await add.fill('');await page.locator('#a-search-results button').first().click();await page.locator('.compare-card').nth(2).waitFor();await check(page,'three members compared',width);
      await page.locator('[data-a-remove]').last().click();assert.equal(await page.locator('.compare-card').count(),2);
      await page.getByRole('button',{name:'活動推移',exact:true}).click();await page.locator('#a-chart').waitFor();await check(page,'trend',width);await snap(page,width,'trend');
      await page.getByRole('button',{name:'累積',exact:true}).click();await check(page,'cumulative trend',width);
      await page.getByRole('button',{name:'委員会別分析',exact:true}).click();await page.locator('#a-committee').waitFor();await check(page,'committee analysis',width);await snap(page,width,'committee');
      if(await page.locator('.ranked-table [data-member-row]').count()){await tapMember(page,page.locator('.ranked-table [data-member-row] .num').first(),width<=411);await check(page,'committee score to profile',width);await page.getByRole('button',{name:/一覧に戻る/}).click();await page.locator('#a-committee').waitFor()}
      await page.getByRole('button',{name:'会派詳細分析',exact:true}).click();await page.locator('.distribution').waitFor();await check(page,'party analysis',width);await snap(page,width,'party');
      if(await page.locator('.ranked-table [data-member-row]').count()){await tapMember(page,page.locator('.ranked-table [data-member-row] .portrait').first(),width<=411);await check(page,'party top member photo to profile',width);await page.getByRole('button',{name:/一覧に戻る/}).click();await page.locator('.distribution').waitFor()}
      await clickNav(page,'内閣法案');await page.getByRole('heading',{name:'内閣法案',exact:true}).waitFor();await check(page,'government bills',width);await snap(page,width,'government');
      await clickNav(page,'集計ルール');await page.locator('.rules').waitFor();await check(page,'rules',width);await snap(page,width,'rules');
      assert.deepEqual(errors,[],`Browser errors at ${width}px: ${errors.join(';')}`);
      await context.close();
    }
  }finally{await browser?.close();server.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
