// Obcy tekst (nazwa encji, jednostka, komunikat z falownika, wpis z chmury) nie może stać się kodem strony.
const { spawnSync } = require('child_process'); const fs = require('fs'), os = require('os'), path = require('path');
const LOG = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'xss-')), 'hits.txt'); let fails = 0;
fs.writeFileSync(LOG, '');
const hook = path.join(__dirname, 'xss_hook.js');
// próba samej metody: niezabezpieczony napis musi zostać wykryty
const probe = path.join(path.dirname(LOG), 'p.js');
fs.writeFileSync(probe, `const {chromium}=require(${JSON.stringify(require.resolve('playwright'))});(async()=>{const b=await chromium.launch();const c=await b.newContext();const p=await c.newPage();await p.setContent('<div id=a></div>');await p.evaluate(()=>{document.getElementById('a').innerHTML='<b>x"><img src=x class=pwn></b>'});await p.waitForTimeout(300);await b.close()})()`);
const run = (f) => spawnSync(process.execPath, ['--require', hook, f], { cwd: __dirname, encoding: 'utf8', timeout: 150000, env: { ...process.env, XSS_LOG: LOG } });
run(probe); const found = fs.readFileSync(LOG, 'utf8').includes('XSSHIT'); if (!found) { fails++; console.log('FAIL metoda nie wykrywa wstrzyknięcia'); } else console.log('ok   metoda wykrywa wstrzyknięcie');
for (const f of (process.env.XSS_ALL ? fs.readdirSync(__dirname).filter((x) => /_test\.js$/.test(x) && x !== 'xss_fuzz_test.js') : ['extras_test.js', 'extras2_test.js', 'more_module_test.js', 'devices_ui_test.js', 'diag_test.js', 'models_ui_test.js', 'loadhist_suspect_test.js', 'pge_konto_ui_test.js', 'batteries_ui_test.js'])) {
  if (!fs.existsSync(path.join(__dirname, f))) continue;
  fs.writeFileSync(LOG, ''); run(f);
  const hits = [...new Set(fs.readFileSync(LOG, 'utf8').split('\n').filter(Boolean))];
  if (hits.length) { fails++; console.log('FAIL', f, hits.slice(0, 5).join('\n     ')); } else console.log('ok  ', f, 'bez surowego HTML');
}
console.log(fails ? 'FAILS ' + fails : 'ALL OK'); process.exit(fails ? 1 : 0);
