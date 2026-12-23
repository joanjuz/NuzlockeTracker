'use strict';
// Ejecuta overlay.js real: capa «Avisos» de OBS.
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../web/overlay.js'),'utf8');

class Element {
  constructor(tag){this.tag=tag;this.children=[];this.dataset={};this.attributes={};this.className='';
    this.style={setProperty(){}};this.classList={toggle(){},contains(){return false;}};}
  append(child){this.children.push(child);}
  addEventListener(type,fn){(this.listeners??={})[type]=fn;}
  fire(type){this.listeners?.[type]?.();}
  replaceChildren(){this.children=[];}
  setAttribute(n,v){this.attributes[n]=v;}
  removeAttribute(n){delete this.attributes[n];}
  get firstElementChild(){return this.children[0]||null;}
  get lastElementChild(){return this.children[this.children.length-1]||null;}
}
function harness(search='?layer=alerts'){
  const root=new Element('main');let now=1000;
  const context={location:{search},URLSearchParams,setTimeout(){},fetch:async()=>{throw new Error('sin red');},Date:{now:()=>now},
    document:{getElementById:id=>id==='overlay'?root:null,createElement:tag=>new Element(tag),
      documentElement:{clientWidth:1280,style:{setProperty(){}}}}};
  context.OverlayLayout=require('../web/overlay-layout.js');vm.createContext(context);
  vm.runInContext(source.replace(/\r?\n  poll\(\);\r?\n/,'\n  globalThis.overlayTest={appearance,draw};\n'),context);
  const config={order:['sprites','names','hp'],direction:'row',font:'Arial',slot_width:142,hp_border_width:1,hp_label:'none',counter_mode:'off',
    alerts_show_captures:true,alerts_show_deaths:true,alerts_show_stages:true,alerts_seconds:6,alerts_size:24};
  context.overlayTest.appearance({...config});
  const group=()=>root.children.find(el=>el.className==='overlay-alerts');
  return {root,wait:s=>{now+=s*1000},draw:(...events)=>context.overlayTest.draw({party:[],events}),
    apply(changes){Object.assign(config,changes);context.overlayTest.appearance({...config})},
    card:()=>group().children[0]||null,texts:()=>group().children[0]?.children.at(-1).children.map(el=>el.textContent)};
}
const capture={id:'a',kind:'capture',nickname:'<b>Pika',species:'Pikachu',route:'Ruta 1',level:null,image_rev:'abc000000000'};
const death={id:'b',kind:'death',nickname:'Pikachu',species:'Pikachu',route:'Ruta 1',level:12,image_rev:'def000000000'};
const stage={id:'c',kind:'stage',name:'Primer gimnasio',cap:20};

{ // Lo ocurrido antes de abrir la fuente no se repite; lo nuevo sale una vez y de uno en uno.
  const h=harness();h.draw(capture);assert.equal(h.card(),null);
  h.draw(capture,death,stage);
  assert.deepEqual(h.texts(),['Ha caído','Pikachu','Nv. 12 · Ruta 1']);
  assert.equal(h.card().children[0].src,'/overlay/graveyard/def000000000');
  h.wait(5);h.draw(capture,death,stage);assert.equal(h.texts()[0],'Ha caído');
  h.wait(2);h.draw(stage);assert.deepEqual(h.texts(),['Nueva etapa','Primer gimnasio','Límite de nivel 20']);
  assert.equal(h.card().children.length,1,'una etapa no tiene sprite');
  h.wait(7);h.draw(stage);assert.equal(h.card(),null,'vuelve a quedar transparente');
  h.draw(capture,death,stage);assert.equal(h.card(),null);
}
{ // El texto nunca es HTML y cada tipo se puede apagar.
  const h=harness();h.draw();h.draw(capture);
  assert.deepEqual(h.texts(),['¡Nueva captura!','<b>Pika · Pikachu','Ruta 1']);
  h.wait(7);h.apply({alerts_show_deaths:false});h.draw(death,stage);assert.equal(h.texts()[0],'Nueva etapa');
  h.wait(7);h.draw({...capture,id:'e',egg:true});assert.equal(h.texts()[0],'¡Nuevo huevo!');
  h.wait(7);h.draw({id:'x',kind:'toString'},{id:5,kind:'death'},null);assert.equal(h.card(),null);
}
{ // Vista previa del editor: ejemplos en bucle, sin mezclar los reales.
  const h=harness('?layer=alerts&sample=1'),seen=[];
  h.draw();for(let i=0;i<4;i++){seen.push(h.texts()[0]);h.wait(7);h.draw(death)}
  assert.deepEqual(seen,['¡Nueva captura!','Ha caído','Nueva etapa','¡Nueva captura!']);
  h.apply({alerts_show_captures:false,alerts_show_deaths:false,alerts_show_stages:false});h.wait(7);h.draw();h.wait(7);h.draw();assert.equal(h.card(),null);
}
{ // Las demás fuentes no cambian.
  const h=harness('?layer=all');h.draw();h.draw(death);
  assert.ok(!h.root.children.some(el=>el.className==='overlay-alerts'));
}
console.log('Avisos de OBS OK');
