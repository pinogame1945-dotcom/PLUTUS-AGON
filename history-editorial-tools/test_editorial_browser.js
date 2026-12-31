const assert=require("node:assert/strict"),{spawn}=require("node:child_process"),fs=require("node:fs"),path=require("node:path");
let playwright;try{playwright=require("playwright-core")}catch{playwright=require("playwright")}
const root=process.env.HISTORY_SITE||"preview-site",port=18394,base="http://127.0.0.1:"+port;
const server=spawn("python",["-m","http.server",String(port),"--bind","127.0.0.1","--directory",root],{stdio:"ignore"});
(async()=>{let browser;try{
 for(let i=0;i<50;i++){try{if((await fetch(base)).ok)break}catch{}await new Promise(r=>setTimeout(r,100))}
 browser=await playwright.chromium.launch({executablePath:process.env.CHROME_PATH||"/usr/bin/chromium",headless:true,args:["--no-sandbox"]});
 const ss=process.env.UI_SCREENSHOT_DIR;if(ss)fs.mkdirSync(ss,{recursive:true});
 for(const width of [320,411,768,1440]){
   const page=await browser.newPage({viewport:{width,height:900}}),errors=[];
   page.on("pageerror",e=>errors.push(e.message));
   const fit=async()=>assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"Page overflow "+width);
   await page.goto(base+"/stories/");assert.equal(await page.locator(".story-list a").count(),80);await fit();assert.equal(await page.locator(".decade-jumps a").count(),9);
   const hrefs=await page.locator(".story-list a").evaluateAll(a=>a.map(x=>x.href));
   if(ss)await page.screenshot({path:path.join(ss,"stories-"+width+".png")});
   for(const url of (width===320?hrefs:hrefs.filter((_,i)=>i%10===0||i===79))){
     const response=await page.goto(url);assert(response.ok());
     assert.match(await page.locator('meta[name=robots]').getAttribute("content"),/noindex/);
     assert((await page.locator(".story-topic").count())>=4);
     assert((await page.locator(".story-words a").count())>=25);
     await page.locator(".story-source summary").first().click();
     assert.match(await page.locator(".story-source a").first().getAttribute("href"),/^https:\/\//);
     await fit();
   }
   await page.goto(base+"/stories/2019.html");if(ss)await page.screenshot({path:path.join(ss,"story-2019-"+width+".png")});
   await page.locator(".story-words a").filter({hasText:/虐待$/}).first().click();
   await page.locator("#word-title").waitFor();assert.equal(await page.locator("#word-title").innerText(),"虐待");
   assert.equal(await page.locator("#year").inputValue(),"2019");assert.match(page.url(),/word=/);
   await page.locator(".evidence a").first().waitFor();
   await page.locator("#year-story").waitFor();await page.locator("#year-story").click();assert.match(page.url(),/stories\/2019.html/);
   await page.goto(base+"/?year=1948");await page.locator(".rank-row").first().waitFor();assert(await page.locator("#year-story").isVisible());await page.locator("#year-story").click();assert.match(page.url(),/stories\/1948.html/);
   await page.goto(base+"/timeline.html?year=1970");await page.locator(".timeline-story").first().waitFor();
   await page.locator(".timeline-story").first().click();assert.match(page.url(),/stories\/1970.html/);
   assert.deepEqual(errors,[]);await page.close();console.log("EDITORIAL_BROWSER_OK",width);
 }
}finally{if(browser)await browser.close();server.kill()}})().catch(e=>{console.error(e);process.exitCode=1});
