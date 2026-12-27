// Strona wersji bez HA i panel chmury (jeśli leżą obok repozytorium): czy skrypty w ogóle się wczytują
const fs = require('fs'), path = require('path'), vm = require('vm');
let bad = 0, n = 0;
for (const f of ['ems-pi/app/index.html', 'ems-cloud/cloud/panel.html', 'ems-cloud/cloud/index.html', 'ems-cloud/cloud/strona.html']) {
  const p = path.join(__dirname, '../../..', f); if (!fs.existsSync(p)) continue;
  const js = [...fs.readFileSync(p, 'utf8').matchAll(/<script(?![^>]*\bsrc=)([^>]*)>([\s\S]*?)<\/script>/g)];
  js.forEach((m, i) => { if (/application\/json/.test(m[1])) return; n++; const mod = /type=["']?module/.test(m[1]);
    try { new vm.Script(mod ? `(async()=>{${m[2].replace(/^\s*import\s[^(].*$/gm, '')}\n})` : m[2], { filename: f }); console.log('ok  ', f, i); } catch (e) { bad++; console.log('FAIL', f, i, e.message); } });
}
console.log(bad ? 'FAILS ' + bad : `ALL OK (${n})`); process.exit(bad ? 1 : 0);
