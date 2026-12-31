const assert=require("node:assert/strict"),{spawn}=require("node:child_process"),fs=require("node:fs"),path=require("node:path");
let playwright;try{playwright=require("playwright-core")}catch(e){playwright=require("playwright")}
const root=process.env.HISTORY_SITE||"preview-site", port=18392, base="http://127.0.0.1:"+port;
const server=spawn("python",["-m","http.server",String(port),"--bind","127.0.0.1","--directory",root],{stdio:"ignore"});
(async()=>{
 let browser;
 try{
  for(let i=0;i<50;i++){try{if((await fetch(base)).ok)break}catch{}await new Promise(r=>setTimeout(r,100))}
  browser=await playwright.chromium.launch({executablePath:process.env.CHROME_PATH||"/usr/bin/chromium",headless:true,args:["--no-sandbox"]});
  const screenshots=process.env.UI_SCREENSHOT_DIR;if(screenshots)fs.mkdirSync(screenshots,{recursive:true});
  for(const width of [320,411,768,1440]){
   const page=await browser.newPage({viewport:{width,height:900}});const errors=[];
   page.on("pageerror",e=>errors.push(e.message));
   await page.goto(base,{waitUntil:"networkidle"});
   await page.locator(".rank-row").first().waitFor();
   assert.match(await page.locator("#coverage").innerText(),/1947–2026/);
   assert.equal(await page.locator("#year").inputValue(),"2026");
   assert.equal(await page.locator("#year option").count(),80);
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"Page overflow "+width);
   if(screenshots)await page.screenshot({path:path.join(screenshots,"history-rank-"+width+".png")});
   const term=await page.locator(".rank-row .term").first().evaluate(e=>e.firstChild.textContent);
   await page.locator(".rank-row").first().click();await page.locator("#word-title").waitFor();
   assert.equal(await page.locator("#word-title").innerText(),term);
   assert.equal(await page.locator("#series-rows tr").count(),80);
   await page.locator(".evidence a").first().waitFor();
   assert.match(await page.locator(".evidence a").first().getAttribute("href"),/^https:\/\/kokkai\.ndl\.go\.jp\//);
   await page.locator("#count-mode").click();assert.equal(await page.locator("#count-mode").getAttribute("aria-pressed"),"true");
   if(screenshots)await page.screenshot({path:path.join(screenshots,"history-detail-"+width+".png")});
   await page.locator("#close-detail").click();
   await page.locator("#year").selectOption("1947");
   await page.locator("[data-kind=rising_yoy]").click();
   await page.getByText("この年は比較条件を満たすワードがありません。").waitFor();
   await page.locator("#year").selectOption("2026");
   await page.locator("[data-kind=distinctive]").click();
   await page.locator(".rank-row").first().waitFor();
   await page.locator("#word-input").fill("消費");
   await page.locator("#suggestions button").first().waitFor();
   await page.locator("#word-input").fill("消費税");
   await page.locator("#word-form button[type=submit]").click();
   await page.locator("#word-title").waitFor();
   assert.equal(await page.locator("#word-title").innerText(),"消費税");
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"Detail overflow "+width);
   assert.deepEqual(errors,[]);
   await page.close();
   console.log("BROWSER_OK",width);
  }
 }finally{if(browser)await browser.close();server.kill()}
})().catch(e=>{console.error(e);process.exitCode=1});
