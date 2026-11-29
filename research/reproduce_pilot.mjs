// Optional research pilot: Node.js 18+, no third-party packages.
// Run from repository root: node research/reproduce_pilot.mjs
import fs from 'node:fs';
import crypto from 'node:crypto';
const passport=JSON.parse(fs.readFileSync('research/source_passport.json','utf8'));
const forms=/^(?:чат-бот(?:а|у|ом|е|ы|ов|ам|ами|ах)?|it-специалист(?:а|у|ом|е|ы|ов|ам|ами|ах)?|e-mail(?:а|у|ом|е|ы|ов|ам|ами|ах)?|веб-страниц(?:а|ы|е|у|ей|ою|ам|ами|ах)?|веб-сервер(?:а|у|ом|е|ы|ов|ам|ами|ах)?|веб-приложени(?:е|я|ю|ем|и|й|ям|ями|ях)|ip-адрес(?:а|у|ом|е|ы|ов|ам|ами|ах)?|http-запрос(?:а|у|ом|е|ы|ов|ам|ами|ах)?|dns-сервер(?:а|у|ом|е|ы|ов|ам|ами|ах)?)$/i;
function extract(s){
 return s.replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n/,"")
 .replace(/^(\x60\x60\x60|~~~)[^\n]*\n[\s\S]*?^\1[^\n]*(?:\n|$)/gm,"")
 .replace(/\{\{\s*glossary\(\s*"([^"]+)"\s*(?:,\s*"([^"]+)")?\s*\)\s*\}\}/gi,(_,a,b)=>b??a)
 .replace(/\{\{[^{}]*\}\}/g,"").replace(/!\[[^\]]*\]\([^)\n]*\)/g,"")
 .replace(/\[([^\]\n]*)\]\([^)\n]*\)/g,"$1").replace(/\x60[^\x60\n]*\x60/g," ")
 .replace(/https?:\/\/[^\s<>]+/g," ").replace(/<[^>\n]*>/g," ").replace(/[*_#]/g," ").trim();
}
const csv=a=>a.map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(",");
const rows=[],results=[],contexts=[],hashes=[];
for(const m of passport){
 const bytes=fs.readFileSync(m.raw_path);
 const blob=crypto.createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex');
 if(blob!==m.git_blob_sha)throw Error('RAW changed: '+m.record_key);
 hashes.push({record_key:m.record_key,sha256:crypto.createHash('sha256').update(bytes).digest('hex')});
 const t=extract(bytes.toString('utf8'));
 rows.push([m.record_key,m.source_key,m.source_name,m.license,m.genre,m.date,t]);
 const a=t.toLowerCase().match(/[a-zа-яё]+/g)||[], b=[...t.matchAll(/[a-zа-яё]+(?:-[a-zа-яё]+)*/gi)];
 const h=b.filter(x=>forms.test(x[0]));
 results.push({id:m.record_key,source:m.source_key,words:b.length,A:a.filter(x=>forms.test(x)).length,B:h.length});
 for(const x of h) contexts.push({id:m.record_key,word:x[0],context:t.slice(Math.max(0,x.index-60),x.index+x[0].length+60).replace(/\s+/g," ")});
}
const derived=[csv(["record_key","source_key","source_name","license","genre","date","text"]),...rows.map(csv)].join("\n")+"\n";
if(fs.readFileSync('data/raw/research_from_lr1.csv','utf8')!==derived)throw Error('CSV differs');
const stored=JSON.parse(fs.readFileSync('research/pilot_results.json','utf8'));
if(JSON.stringify(stored)!==JSON.stringify({results,contexts}))throw Error('Pilot results differ');
console.log(JSON.stringify({results,hashes,derived_sha256:crypto.createHash('sha256').update(derived).digest('hex')},null,2));
