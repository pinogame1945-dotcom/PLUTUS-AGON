const assert=require("node:assert/strict"),{spawn}=require("node:child_process"),fs=require("node:fs"),path=require("node:path");
let playwright;try{playwright=require("playwright-core")}catch{playwright=require("playwright")}
const root=process.env.HISTORY_SITE||"preview-site",port=18393,base="http://127.0.0.1:"+port;
const server=spawn("python",["-m","http.server",String(port),"--bind","127.0.0.1","--directory",root],{stdio:"ignore"});
(async()=>{let browser;
try{
 for(let i=0;i<50;i++){try{if((await fetch(base)).ok)break}catch{}await new Promise(r=>setTimeout(r,100))}
 browser=await playwright.chromium.launch({executablePath:process.env.CHROME_PATH||"/usr/bin/chromium",headless:true,args:["--no-sandbox"]});
 const screenshot=process.env.UI_SCREENSHOT_DIR;if(screenshot)fs.mkdirSync(screenshot,{recursive:true});
 for(const width of [320,411,768,1440]){
   const page=await browser.newPage({viewport:{width,height:900}}),errors=[];
   page.on("pageerror",e=>errors.push(e.message));
   const fit=async()=>assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"Page overflow "+width);
   await page.goto(base+"/timeline.html",{waitUntil:"networkidle"});await page.locator(".timeline-entry").first().waitFor();
   assert.equal(await page.locator(".timeline-entry").count(),3);await fit();
   await page.locator("#decade").selectOption("1970");assert.equal(await page.locator(".timeline-entry").count(),10);
   assert.match(await page.locator(".timeline-entry").first().innerText(),/公害/);
   if(screenshot)await page.screenshot({path:path.join(screenshot,"timeline-"+width+".png")});
   await page.locator(".timeline-entry").first().getByRole("link",{name:"公害",exact:true}).click();
   await page.locator("#word-title").waitFor();assert.equal(await page.locator("#word-title").innerText(),"公害");
   assert.equal(await page.locator("#year").inputValue(),"1970");
   assert.equal(await page.locator("#peak-years .peak").count(),5);
   await page.locator("#compare-link").click();await page.locator(".chip").waitFor();assert.equal(await page.locator(".chip strong").innerText(),"公害");
   await page.goto(base+"/themes.html",{waitUntil:"networkidle"});await page.locator(".theme-row").first().waitFor();assert.equal(await page.locator(".theme-row").count(),16);await fit();
   if(screenshot)await page.screenshot({path:path.join(screenshot,"themes-"+width+".png")});
   await page.locator(".theme-row").filter({hasText:"公害と環境"}).click();
   await page.waitForFunction(()=>document.querySelectorAll(".chip").length===4);
   await page.locator("#comparison").waitFor();await fit();
   assert.equal(await page.locator("#compare-table-body tr").count(),80);
   assert(await page.locator("#compare-input").isDisabled());
   await page.locator("#from-year").selectOption("1970");await page.locator("#until-year").selectOption("2000");
   assert.equal(await page.locator("#compare-table-body tr").count(),31);
   await page.locator("#compare-count").click();assert.equal(await page.locator("#unit-label").innerText(),"出現回数");
   if(screenshot)await page.screenshot({path:path.join(screenshot,"compare-"+width+".png")});
   await page.locator(".chip button").first().click();assert.equal(await page.locator(".chip").count(),3);
   await page.locator("#compare-input").fill("消費");await page.locator("#match-list button").first().waitFor();
   await page.locator("#compare-input").fill("消費税");await page.locator("#compare-form button[type=submit]").click();await page.waitForFunction(()=>document.querySelectorAll(".chip").length===4);assert(await page.locator(".chip strong").allTextContents().then(v=>v.includes("消費税")));
   await fit();assert.deepEqual(errors,[]);await page.close();console.log("EXPLORE_BROWSER_OK",width);
 }
}finally{if(browser)await browser.close();server.kill()}})().catch(e=>{console.error(e);process.exitCode=1});
