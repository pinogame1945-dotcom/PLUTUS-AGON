'use strict';
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const source=fs.readFileSync('app.js','utf8').replace(/\ninit\(\);\s*$/,'');
const context=vm.createContext({
 document:{getElementById:()=>({}),addEventListener:()=>{}},
 window:{addEventListener:()=>{}},
 console
});
vm.runInContext(source,context);
vm.runInContext(`
const example={id:'衆議院-123456789abc',name:'架空 太郎',kana:'かくう たろう',house:'衆議院'};
const entry={member_id:example.id,identity:{name:'架空太郎',kana:'かくうたろう',house:example.house},review_status:'auto_verified',
 local_path:'images/'+'a'.repeat(64)+'.webp',author:'Example <author>',license:'CC BY-SA 4.0',
 source_url:'https://commons.wikimedia.org/wiki/File:Example.jpg',license_url:'https://creativecommons.org/licenses/by-sa/4.0/',
 modifications:'縮小・WebP変換（トリミングなし）',source_file:'File:Example.jpg'};
portraits[example.id]=entry;
globalThis.testResults={
 approved:portrait(example,'profile'),
 href:memberHref(example.id),
 details:creditDetails(example),
 alternate:alternateName({...example,name:"石垣 のりこ[小川 のり子]"}),
 short:shortName({...example,name:"石垣 のりこ[小川 のり子]"}),
 wrongIdentity:portrait({...example,kana:'ちがう'}),
 invalidPath:(( )=>{entry.local_path='../private.jpg';return portrait(example)})()
};
`,context);
const r=context.testResults;
assert.match(r.approved,/<img src="\.\/photos\/images\/[a-f0-9]{64}\.webp"/);
assert.match(r.approved,/data-portrait-member=/);
assert.equal(r.href,"#member="+encodeURIComponent("衆議院-123456789abc"));
assert.doesNotMatch(r.approved,/写真出典|WebP|トリミング/);
assert.match(r.details,/Example &lt;author&gt;/);
assert.match(r.details,/creativecommons\.org\/licenses\/by-sa\/4\.0/);
assert.match(r.details,/縮小・形式変換/);
assert.doesNotMatch(r.details,/WebP|トリミングなし/);
assert.equal(r.alternate,"小川 のり子");
assert.equal(r.short,"石垣 のりこ");
assert.match(r.wrongIdentity,/portrait-empty/);
assert.doesNotMatch(r.wrongIdentity,/<img/);
assert.doesNotMatch(r.invalidPath,/<img/);
console.log('Portrait UI: approved image, credit, escaping, mismatched identity and unsafe path tests passed.');
