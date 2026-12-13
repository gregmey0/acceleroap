const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path')
const source=fs.readFileSync(path.join(__dirname,'../acceleroap/static/recherche.html'),'utf8').split('<script>')[1].split('</script>')[0]
const assert=require("node:assert/strict"),els={},document={getElementById:id=>els[id]??={value:({metric:'0',hours:'4',days:'1',pct:'0',target:'8'})[id]||''}}
vm.runInNewContext(source+';\n('+checks.toString()+')()', {document,assert,console})
function checks(){
const old='<script>const DATA = '+JSON.stringify({jours:[{participant:'XYZ123',date:'2026-12-01',duree_port_min:480,temps_sedentaire_min:120}]})+';</script>'
assert.equal(parse(fromExplorer(old))[0].temps_sedentaire_min,'120')
assert.throws(()=>fromExplorer('<script>alert(1)</script>'))

assert.equal(log.length,121)
assert.equal(log.filter(r=>r.status===1).length,2)
assert.equal(log.filter(r=>r.status===3).length,1)
for(let i=0;i<7;i++){$('metric').value=i;render();assert.equal(files.audit.length,122)}
$('metric').value=0
load('participant;date;duree_port_min;temps_sedentaire_min\nA;01/01/2026;240;120\nA;2026-01-02;480;360\nB;2026-01-01;300;0','test')
assert.equal(files.save[1][9],31.25);assert.equal(files.save[5][12],12.5)
$('days').value=2;render();assert.equal(files.save[5][9],null);assert.equal(files.save[1][9],62.5)
$('days').value=1;$('pct').value=80;render();assert.equal(files.save[1][9],75)
assert.equal(date('2026-02-29'),'');assert.equal(parse('participant,date,duree_port_min,pas_total\n"A,B",2026-01-01,400,123')[0].participant,'A,B');console.log('OK')
$('vdemo').onclick()
assert.equal(results.length,13)
const r=parse(csv(example),true)
assert.throws(()=>agreement([...r,r[0]]),/Doublon/)
assert.throws(()=>agreement([{...r[0],reference:''},...r.slice(1)]),/valeurs/)
const perfect=agreement(r.map(x=>({...x,telephone:x.reference})))
assert.equal(perfect.icc,1)
assert.equal(perfect.rmse,0)
const shifted=agreement(r.map(x=>({...x,telephone:String(+x.reference+7)})))
assert.equal(shifted.lo,7)
assert.equal(shifted.hi,7)
assert.equal(shifted.mae,7)
const unbalanced=agreement(parse('participant;periode;telephone;reference;unite\nA;1;10;12;pas\nA;2;14;16;pas\nB;1;18;16;pas',true))
assert.equal(unbalanced.bias,0)
assert.equal(unbalanced.rmse,2)
assert.ok(Math.abs(unbalanced.hi-1.96*Math.sqrt(8))<1e-8)
$('kind').value='class'
$('kind').onchange()
$('vdemo').onclick()
assert.equal(results.length,5)
const c=confusion(parse(csv(sample()),true))
assert.equal(c.acc,1900/24)
assert.equal(c.n,12)
assert.equal(c.stats[0][1],6)
assert.equal(c.matrix[0][0],4)
console.log('Accord et classification OK')
}