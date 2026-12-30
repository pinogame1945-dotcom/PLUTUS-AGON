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
  const geom=await page.evaluate(()=>({width:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth,main:document.querySelector('main').getBoundingClientRect().width,table:[...document.querySelectorAll('.table-shell')].filter(x=>x.getBoundingClientRect().width>0).map(x=>({w:x.clientWidth,s:x.scrollWidth})),bad:[...document.querySelectorAll('main button, main select, main input, .nav button')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&(r.left< -1||r.right>window.innerWidth+1)}).map(e=>e.textContent.trim().slice(0,40))}));
  assert.ok(geom.scroll<=geom.width+1,`${label} at ${width}px document overflow: ${JSON.stringify(geom)}`);
  assert.equal(geom.bad.length,0,`${label} at ${width}px overflowing controls: ${JSON.stringify(geom.bad)}`);
  if(width<=390){const rankWidth=await page.locator('.ranked-table th:first-child').count()?await page.locator('.ranked-table th:first-child').first().evaluate(e=>e.getBoundingClientRect().width):0;assert.ok(!rankWidth||rankWidth<=40,`${label} oversized ranking column: ${rankWidth}`)}
  if(width<=390)assert.ok(geom.table.every(t=>t.s<=t.w+2),`${label} at ${width}px horizontal table scroll: ${JSON.stringify(geom.table)}`);
  assert.equal(await page.locator('.error').count(),0,`${label} error`);
  const body=await page.locator('body').innerText();
  assert.doesNotMatch(body,/トリミングなし|WebP変換|試作版|2資料一致|主管省庁未照合/);
  console.log(`PASS ${width}px ${label}`);
}
async function snap(page,width,label){if(width===390||width===1440){await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:path.join(output,`${width}-${label}.png`),animations:'disabled',fullPage:false})}}
async function clickNav(page,name){await page.getByRole('navigation',{name:'メインメニュー'}).getByRole('button',{name,exact:true}).click()}
(async()=>{
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const base=`http://127.0.0.1:${server.address().port}/`;
  let browser;
  try{
    browser=await chromium.launch({executablePath:process.env.CHROME_PATH||undefined,headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
    for(const width of [320,390,768,1440]){
      const context=await browser.newContext({viewport:{width,height:width<=390?844:960},deviceScaleFactor:1,isMobile:width<=390,hasTouch:width<=390});
      const page=await context.newPage(),errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      const meta=JSON.parse(fs.readFileSync(path.join(root,'data/meta.json'),'utf8'));
      const forced={lower:0,upper:0};
      if(width===390)for(const house of ['lower','upper'])await page.route('**/data/'+meta.files[house][0]+'?*',route=>++forced[house]===1?route.fulfill({status:503,body:'Temporary test outage'}):route.continue());
      await page.goto(base);await page.locator('.leader-main').first().waitFor();
      if(width===390)assert.ok(forced.lower>=2,'A transient lower-house 503 should be retried automatically');
      assert.equal(Number((await page.locator('#total').innerText()).replace(/,/g,'')),Object.values(meta.counts.roster).reduce((a,b)=>a+b,0));
      await check(page,'ranking',width);await snap(page,width,'ranking');
      await page.getByRole('button',{name:'参議院',exact:true}).click();await page.locator('.leader-main').first().waitFor();
      if(width===390){assert.ok(forced.upper>=2,'A transient upper-house 503 should be retried automatically');console.log('PASS transient 503 recovery for both houses')}
      await page.locator('.leader-main').first().click();await page.locator('.profile-stats').waitFor();
      await check(page,'profile',width);await snap(page,width,'profile');
      assert.equal(await page.getByRole('navigation',{name:'議員詳細'}).getByRole('button').count(),3);
      const credit=page.locator('.profile-photo .photo-credit');
      if(await credit.count()){await credit.click();await page.locator('#photo-dialog[open]').waitFor();assert.ok(await page.locator('#photo-dialog .credit-info a').count()>=3);await check(page,'photo credit',width);await snap(page,width,'photo-credit');await page.locator('.dialog-done').click();await page.locator('#photo-dialog[open]').waitFor({state:'hidden'})}
      await page.getByRole('button',{name:/^活動記録/}).click();await page.locator('#event-type').waitFor();await check(page,'activity records',width);
      if(await page.locator('[data-event-page="1"]').count()){await page.locator('[data-event-page="1"]').click();assert.match(await page.locator('.pager').innerText(),/2\s*\//)}
      await page.getByRole('button',{name:'所属委員会',exact:true}).click();await page.getByRole('heading',{name:'委員会名簿'}).waitFor();await check(page,'committee membership',width);
      await clickNav(page,'議員名鑑');await page.locator('.directory-table').waitFor();await check(page,'directory',width);await snap(page,width,'directory');
      await clickNav(page,'会派成績');await page.locator('.party-table').waitFor();await check(page,'party ranking',width);await snap(page,width,'party-ranking');
      await clickNav(page,'分析');await page.locator('.compare-cards').waitFor();await check(page,'compare',width);await snap(page,width,'compare');
      const add=page.locator('#a-search');await add.fill('');await page.locator('#a-search-results button').first().click();await page.locator('.compare-card').nth(2).waitFor();await check(page,'three members compared',width);
      await page.locator('[data-a-remove]').last().click();assert.equal(await page.locator('.compare-card').count(),2);
      await page.getByRole('button',{name:'活動推移',exact:true}).click();await page.locator('#a-chart').waitFor();await check(page,'trend',width);await snap(page,width,'trend');
      await page.getByRole('button',{name:'累積',exact:true}).click();await check(page,'cumulative trend',width);
      await page.getByRole('button',{name:'委員会別分析',exact:true}).click();await page.locator('#a-committee').waitFor();await check(page,'committee analysis',width);await snap(page,width,'committee');
      await page.getByRole('button',{name:'会派詳細分析',exact:true}).click();await page.locator('.distribution').waitFor();await check(page,'party analysis',width);await snap(page,width,'party');
      await clickNav(page,'内閣法案');await page.getByRole('heading',{name:'内閣法案',exact:true}).waitFor();await check(page,'government bills',width);await snap(page,width,'government');
      await clickNav(page,'集計ルール');await page.locator('.rules').waitFor();await check(page,'rules',width);await snap(page,width,'rules');
      assert.deepEqual(errors,[],`Browser errors at ${width}px: ${errors.join(';')}`);
      await context.close();
    }
  }finally{await browser?.close();server.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
