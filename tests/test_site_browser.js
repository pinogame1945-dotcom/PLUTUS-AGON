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
  const geometry=await page.evaluate(()=>({width:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth,menu:[...document.querySelectorAll('.agon-global-nav a,.agon-subnav a')].map(e=>({name:e.textContent,box:e.getBoundingClientRect().toJSON()}))}));
  assert.ok(geometry.scroll<=geometry.width+1,`${label} ${width}px horizontal overflow: ${geometry.scroll}`);
  for(const item of geometry.menu){assert.ok(item.box.left>=-1&&item.box.right<=geometry.width+1&&item.box.height>=44,`${label} ${width}px navigation out of bounds: ${item.name}`)}
  if(width>=390)await checkSingleLineLabels(page,'.agon-global-nav a,.agon-subnav a',label);
  const position=await globalPosition(page);
  if(reference)assert.deepEqual(position,reference,label+': common header alignment changed');
  console.log(`PASS ${width}px ${label} navigation`);
  return position;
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
      const page=await context.newPage(),errors=[];
      page.on('pageerror',e=>errors.push(e.message));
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
      await page.locator('.agon-global-nav').getByRole('link',{name:'戦後国会',exact:true}).click();
      await page.locator('.rank-row').first().waitFor();
      await checkNav(page,'history ranking',width,'戦後国会',true,reference);
      await checkTargets(page,'.year-picker button,.year-picker select,.tabs button','history ranking');
      if(process.env.UI_SCREENSHOT_DIR&&[320,390,1440].includes(width))await page.screenshot({path:path.join(process.env.UI_SCREENSHOT_DIR,`${width}-history-shell.png`),fullPage:false});
      await page.locator('.agon-subnav').getByRole('link',{name:'年別解説',exact:true}).click();
      await page.locator('main a[href="1959.html"]').click();
      await checkNav(page,'history article',width,'戦後国会',true,reference);
      assert.equal(await page.locator('.agon-subnav a[aria-current]').innerText(),'年別解説');
      await checkStory(page,width,'history');
      await page.locator('.agon-subnav').getByRole('link',{name:'政策論争史',exact:true}).click();
      assert.equal(await page.locator('h1').innerText(),'政策論争史');
      if([320,390,1440].includes(width)){
        await page.locator('.agon-subnav').getByRole('link',{name:'歴史年表',exact:true}).click();
        await checkNav(page,'timeline',width,'戦後国会',true,reference);
        await checkTargets(page,'#decade,#prev-decade,#next-decade','timeline decade');
        await page.locator('.agon-subnav').getByRole('link',{name:'ワード比較',exact:true}).click();
        await checkNav(page,'compare',width,'戦後国会',true,reference);
        await page.goto(base+'history/compare.html?words='+encodeURIComponent('消費税'));
        await page.locator('#comparison').waitFor({state:'visible'});
        await checkTargets(page,'#from-year,#until-year','comparison range');
        await page.locator('.agon-subnav').getByRole('link',{name:'国会発掘録',exact:true}).click();
        await checkNav(page,'discovery',width,'戦後国会',true,reference);
        await checkTargets(page,'#found-search,#found-year,#found-sort,#found-random','discovery');
      }
      await page.locator('.agon-global-nav').getByRole('link',{name:'帝国議会',exact:true}).click();
      await page.locator('.rank-row').first().waitFor();
      await checkNav(page,'imperial ranking',width,'帝国議会',true,reference);
      await page.locator('.agon-subnav').getByRole('link',{name:'年別解説',exact:true}).click();
      await page.locator('main a[href="1944.html"]').click();
      await checkNav(page,'imperial article',width,'帝国議会',true,reference);
      await checkStory(page,width,'imperial');
      await page.locator('.agon-global-brand').click();
      assert.equal(await page.url(),base);
      // A previously shared root URL retains both its session and profile hash.
      const legacy=base+'?session='+meta.session+'#member='+encodeURIComponent(member.id);
      await page.goto(legacy);await page.locator('.profile-stats').waitFor();
      assert.equal(new URL(page.url()).pathname,prefix+'activity/');
      assert.equal(new URL(page.url()).searchParams.get('session'),String(meta.session));
      assert.equal(decodeURIComponent(new URL(page.url()).hash.slice(8)),member.id);
      assert.deepEqual(errors,[],`Runtime errors at ${width}px: ${errors.join('; ')}`);
      await context.close();
    }
    console.log('PASS all five widths, section transitions, legacy profile links and archive noindex policy');
  }finally{await browser?.close();server.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
