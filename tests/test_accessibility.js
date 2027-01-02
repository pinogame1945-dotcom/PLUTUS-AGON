'use strict';
// Browser-based WCAG checks of the public templates and dynamic states.
// Static structure checks separately cover every HTML page in the build.
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),http=require('node:http');
const root=path.resolve(process.env.AGON_SITE_ROOT||'_site'),prefix='/PLUTUS-AGON/';
const types={'.html':'text/html; charset=utf-8','.js':'text/javascript','.css':'text/css','.json':'application/json','.webp':'image/webp'};
const server=http.createServer((req,res)=>{
 const url=new URL(req.url,'http://localhost');
 if(!url.pathname.startsWith(prefix)){res.writeHead(404).end();return}
 let file=path.resolve(root,decodeURIComponent(url.pathname.slice(prefix.length)));
 if(fs.existsSync(file)&&fs.statSync(file).isDirectory())file=path.join(file,'index.html');
 if(!file.startsWith(root+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404).end();return}
 res.writeHead(200,{'Content-Type':types[path.extname(file)]||'application/octet-stream'});fs.createReadStream(file).pipe(res)
});
(async()=>{
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const base='http://127.0.0.1:'+server.address().port+prefix;
 let browser;const failures=[];let checked=0;
 try{
  browser=await chromium.launch({executablePath:process.env.CHROME_PATH||undefined,headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
  for(const width of [390,1440]){
   const context=await browser.newContext({viewport:{width,height:900},deviceScaleFactor:1,reducedMotion:'reduce'});
   const page=await context.newPage();
   const scan=async label=>{
    await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
    // Let the checker inspect all twelve rendered discovery entries, including
    // those currently outside the viewport. The production rendering optimization remains intact.
    const scanStyle=label==='history discovery'?await page.addStyleTag({content:'.found-item{content-visibility:visible!important}'}):null;
    const result=await page.evaluate(async()=>{const {violations,incomplete}=await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}});return {violations:violations.map(v=>({id:v.id,impact:v.impact,nodes:v.nodes.map(n=>({target:n.target,summary:n.failureSummary}))})),incomplete:incomplete.map(v=>({id:v.id,nodes:v.nodes.length,examples:v.nodes.slice(0,2).map(n=>({target:n.target,summary:n.failureSummary,detail:n.any.map(a=>a.message)}))}))}});
    if(scanStyle)await scanStyle.evaluate(e=>e.remove());
    checked++;console.log('ACCESSIBILITY',width,label,'violations',result.violations.map(v=>v.id+':'+v.nodes.length).join(',')||'0','needs-manual',JSON.stringify(result.incomplete));
    for(const v of result.violations){failures.push({width,label,id:v.id,impact:v.impact,examples:v.nodes.slice(0,3)});console.log('A11Y ISSUE',JSON.stringify(failures.at(-1)))}
   };
   await page.goto(base);await scan('portal');
   await page.keyboard.press('Tab');await page.keyboard.press('Enter');assert.equal(await page.evaluate(()=>document.activeElement.id),'agon-main');
   await page.goto(base+'activity/');await page.locator('.member-table [data-member]').first().waitFor();await scan('activity ranking');
   await page.locator('.member-table [data-member]').first().click();await page.locator('.profile-stats').waitFor();await scan('member profile');
   await page.locator('[data-profile-view="activity"]').click();await page.locator('#event-type').waitFor();await scan('member records');
   const nav=name=>page.getByRole('navigation',{name:'メインメニュー'}).getByRole('button',{name,exact:true});
   await nav('議員名鑑').click();await page.locator('.directory-table').waitFor();await scan('directory');
   await nav('会派成績').click();await page.locator('.party-table').waitFor();await scan('party ranking');
   for(const [view,selector] of [['compare','.compare-cards'],['trend','#a-chart'],['committee','#a-committee'],['party','.distribution']]){
    await page.goto(base+'activity/#analysis='+view);await page.locator(selector).waitFor();await scan('activity '+view);
   }
   await nav('内閣法案').click();await page.locator('.government-ministries').waitFor();await scan('government');
   await nav('集計ルール').click();await page.locator('.rules').waitFor();await scan('rules');
   for(const region of ['history','imperial']){
    await page.goto(base+region+'/');await page.locator('.rank-row').first().waitFor();await scan(region+' ranking');
    await page.locator('.rank-row').first().click();await page.locator('#detail-year').waitFor();await scan(region+' evidence');
    for(const [url,selector,label] of [
     ['compare.html?words='+encodeURIComponent(region==='history'?'消費税,所得税':'普通選挙,憲法'),'.chip','comparison'],
     ['timeline.html','.timeline-entry','timeline'],['themes.html','h1','themes'],
     ['debates/','h1','debate index'],['stories/','h1','story index'],
     ['stories/'+(region==='history'?'1959':'1944')+'.html','h1','annual story'],['discovery/','h1','discovery']
    ]){
     await page.goto(base+region+'/'+url);await page.locator(selector).first().waitFor();await scan(region+' '+label);
    }
   }
   await page.goto(base+'history/topics/economy.html');await scan('postwar topic');
   await page.goto(base+'imperial/themes/1.html');await scan('imperial theme');
   await context.close();
  }
 }finally{await browser?.close();server.close()}
 console.log('Accessibility browser audit:',checked,'states;',failures.length,'rule/state failures');
 assert.equal(failures.length,0,JSON.stringify(failures,null,2));
})().catch(e=>{console.error(e);process.exitCode=1});
