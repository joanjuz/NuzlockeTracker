'use strict';
// Ejecuta web/app/summary.js real: fechas, duración y tabla de comparación.
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const read=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8');
class Element{
  constructor(tag){this.tag=tag;this.children=[];this.textContent='';}
  append(...items){this.children.push(...items);}
  replaceChildren(...items){this.children=items;}
}
const table=new Element('table');
const context={$:id=>id==='summary-compare'?table:null,document:{createElement:tag=>new Element(tag)}};
vm.createContext(context);
vm.runInContext(read('web/app/summary.js')+'\nglobalThis.api={summaryDays,summaryPeriod,compareRows,renderComparison};',context);
const {summaryDays,summaryPeriod,compareRows,renderComparison}=context.api;
const at=(month,day)=>new Date(2026,month-1,day,20).toISOString();
const run=(extra={})=>({id:'a',name:'Una',game:'Ultra Moon 1.0',start:{at:at(12,1),exact:true},last_at:at(12,3),captures:4,routes:3,missed:1,
  deaths:[{nickname:'Primero',level:9},{nickname:'Último',level:12}],stage:null,team:[{nickname:'Pika',level:20}],...extra});

assert.equal(summaryDays(run()),3);
assert.equal(summaryDays(run({last_at:at(12,1)})),1);
assert.equal(summaryDays(run({last_at:null})),null);
assert.equal(summaryDays(run({last_at:at(11,1)})),null,'nunca una duración negativa');
assert.equal(summaryPeriod(run()),'Desde el 1 de diciembre de 2026 hasta el 3 de diciembre de 2026 · 3 días');
assert.equal(summaryPeriod(run({last_at:at(12,1)})),'Desde el 1 de diciembre de 2026 · 1 día');
assert.match(summaryPeriod(run({start:{at:at(12,1),exact:false}})),/^Registrada desde el /,'no presenta el primer registro como el inicio');
assert.equal(summaryPeriod(run({start:{at:null,exact:false}})),'');

const rows=Object.fromEntries(compareRows(run()));
assert.equal(rows.Muertes,2);assert.equal(rows['Última muerte'],'Último (Nv. 12)');assert.equal(rows['Etapa vigente'],'Sin etapa');
const empty=Object.fromEntries(compareRows(run({start:{at:null,exact:false},last_at:null,deaths:[],team:[]})));
assert.equal(empty.Inicio,'Sin fecha');assert.equal(empty.Duración,'Sin fecha');assert.equal(empty['Última muerte'],'Ninguna');

renderComparison(run(),run({name:'<b>Otra',captures:9}));
assert.equal(table.hidden,false);
const [head,body]=table.children;
assert.deepEqual(head.children[0].children.map(c=>c.textContent),['','Una','<b>Otra']);
assert.deepEqual(body.children[4].children.map(c=>c.textContent),['Capturas',4,9]);
renderComparison(run(),undefined);
assert.equal(table.hidden,true);assert.equal(table.children.length,0);

const html=read('web/index.html');
for(const id of ['open-summary','summary-dialog','summary-close','summary-run','summary-other','summary-other-row','summary-compare','summary-canvas','summary-save','summary-feedback'])
  assert.equal(html.split('id="'+id+'"').length,2,id);
console.log('Resumen y comparación OK');
