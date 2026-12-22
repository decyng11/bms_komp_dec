// Chart.js tylko z kopii dostarczonej z integracją — panel nigdy nie pobiera skryptów z internetu (działałyby z sesją HA).
const { chromium } = require('playwright'); const fs=require('fs');
const js=fs.readFileSync(require('path').resolve(__dirname, '../../custom_components/bms_komp_dec/frontend') + '/bms-panel.js','utf8');
const CHART="window.__order=(window.__order||[]).concat(['chart']);window.Chart=class{};window.Chart._adapters={_date:class{formats(){throw new Error('base')}}};";
const ADAPT="window.__order=(window.__order||[]).concat(['adapter']);if(!window.Chart)throw new Error('adapter before chart');window.Chart._adapters._date=class{formats(){return {}}};";
let FAIL=0, PASS=0;
const check=(n,c,x)=>{ if(c) PASS++; else { FAIL++; console.log('FAIL:', n, x===undefined?'':JSON.stringify(x)); } };
async function run(name, handler){
  const b=await chromium.launch(); const p=await b.newPage(); const errs=[]; const hits=[];
  p.on('pageerror',e=>errs.push(e.message.slice(0,60)));
  await p.route('**/*', async r=>{ const u=r.request().url(); hits.push(u);
    if(u==='http://ha.local/') return r.fulfill({status:200,contentType:'text/html',body:'<html><body></body></html>'});
    const h=handler(u); if(h) return r.fulfill(h); return r.abort(); });
  await p.goto('http://ha.local/'); await p.addScriptTag({content:js}); await p.waitForTimeout(800);
  const r=await p.evaluate(()=>{let ok=false;try{new window.Chart._adapters._date({}).formats();ok=true}catch(e){}; return {ok, order:window.__order||[]};});
  await b.close();
  const outside=hits.filter(u=>!u.startsWith('http://ha.local/'));
  check(name+': bez pobierania z internetu', outside.length===0, outside);
  return r;
}
const V='http://ha.local/bms_komp_dec/vendor/';
const js200=(body)=>({status:200,contentType:'application/javascript',body});
(async()=>{
  let r=await run('A lokalne',u=>u===V+'chart.umd.min.js'?js200(CHART):u===V+'chartjs-adapter-date-fns.bundle.min.js'?js200(ADAPT):null);
  check('A lokalne: wykres gotowy, adapter po Chart.js', r.ok && r.order.join()==='chart,adapter', r);
  r=await run('B brak lokalnych',u=>u.startsWith(V)?{status:404,body:'nf'}:js200(CHART));
  check('B brak lokalnych: nic nie wczytane', !r.ok && r.order.length===0, r);
  r=await run('C lokalny zwraca HTML',u=>u.startsWith(V)?{status:200,contentType:'text/html',body:'<html>index</html>'}:js200(CHART));
  check('C lokalny zwraca HTML: nic nie wczytane', !r.ok && r.order.length===0, r);
  r=await run('D adapter lokalny nie odpowiada',u=>u===V+'chart.umd.min.js'?js200(CHART):u===V+'chartjs-adapter-date-fns.bundle.min.js'?null:null);
  check('D brak adaptera: sam Chart.js', r.order.join()==='chart', r);
  console.log(`LOADER PASS=${PASS} FAIL=${FAIL}`);
  process.exit(FAIL?1:0);
})();
