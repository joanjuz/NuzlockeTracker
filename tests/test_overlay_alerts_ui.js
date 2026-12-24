'use strict';
// Ejecuta overlay.js real: capa «Avisos» de OBS.
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=require('./ui_shared.js').pageSource('overlay.html');

class Element {
  constructor(tag){this.tag=tag;this.children=[];this.dataset={};this.attributes={};this.className='';
    this.vars={};this.style={setProperty:(k,v)=>{this.vars[k]=v}};this.classList={toggle(){},contains(){return false;}};}
  append(child){this.children.push(child);}
  remove(){}
  addEventListener(type,fn){(this.listeners??={})[type]=fn;}
  fire(type){this.listeners?.[type]?.();}
  replaceChildren(){this.children=[];}
  setAttribute(n,v){this.attributes[n]=v;}
  removeAttribute(n){delete this.attributes[n];}
  get firstElementChild(){return this.children[0]||null;}
  get lastElementChild(){return this.children[this.children.length-1]||null;}
}
function harness(search='?layer=alerts'){
  const root=new Element('main'),timers=[],sounds=[],head=new Element('head');let now=1000;
  const context={location:{search},URLSearchParams,setTimeout(fn,ms){timers.push({fn,ms})},Audio:class{constructor(src){this.src=src;sounds.push(this)}play(){this.played=true;return Promise.reject(Error('bloqueado'))}pause(){this.paused=true}},fetch:async()=>{throw new Error('sin red');},Date:{now:()=>now},
    document:{head,getElementById:id=>id==='overlay'?root:head.children.find(el=>el.id===id)||null,createElement:tag=>new Element(tag),
      documentElement:{clientWidth:1280,style:{setProperty(){}}}}};
  context.OverlayLayout=require('../web/overlay-layout.js');vm.createContext(context);
  vm.runInContext(source.replace(/\r?\n  poll\(\);\r?\n/,'\n  globalThis.overlayTest={appearance,draw};\n'),context);
  const config={order:['sprites','names','hp'],direction:'row',font:'Arial',slot_width:142,hp_border_width:1,hp_label:'none',counter_mode:'off',
    alerts_show_captures:true,alerts_show_deaths:true,alerts_show_stages:true,alerts_seconds:6,alerts_size:24};
  context.overlayTest.appearance({...config});
  const group=()=>root.children.find(el=>el.className==='overlay-alerts');
  return {context,root,timers,sounds,head,wait:s=>{now+=s*1000},draw:(...events)=>context.overlayTest.draw({party:[],events}),
    drawTeam:(party,...events)=>context.overlayTest.draw({party,events}),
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
  assert.equal(h.card().children[0].children[0].src,'/overlay/graveyard/def000000000');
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
{ // Vista previa del editor: ejemplos en bucle con una pausa, sin mezclar los reales ni sonar.
  const h=harness('?layer=alerts&sample=1'),seen=[];
  h.apply({alert_death_sound:true,alert_media_versions:{death_sound:'1'}});
  h.draw();for(let i=0;i<4;i++){seen.push(h.texts()[0]);h.wait(7);h.draw(death);assert.equal(h.card(),null);h.draw(death)}
  assert.deepEqual(seen,['¡Nueva captura!','Ha caído','Nueva etapa','¡Nueva captura!']);
  assert.equal(h.sounds.length,0);
  h.apply({alerts_show_captures:false,alerts_show_deaths:false,alerts_show_stages:false});h.wait(7);h.draw();h.wait(7);h.draw();assert.equal(h.card(),null);
  const one=harness('?layer=alerts&sample=1&kind=death');one.draw();assert.equal(one.texts()[0],'Ha caído');
  one.apply({alert_death_title:'Muerto'});one.draw();assert.equal(one.texts()[0],'Muerto','la vista previa se repite al cambiar un ajuste');
  assert.equal(harness('?layer=alerts&sample=1&kind=toString').card(),null);
}
{ // La prueba del aviso de muerte siempre enseña un sprite: el último caído, el equipo o, sin partida, uno incluido.
  const fallen={image_rev:'aaa000000000',nickname:'Rex',species:'Tyrantrum',level:40,route:'Ruta 9'},prueba=n=>({id:'prueba-'+n,kind:'death',test:true});
  const image=h=>h.card().children[0].children[0].src,run=(state,n)=>{const h=harness(),d=s=>h.context.overlayTest.draw(s);d(state);d({...state,events:[prueba(n)]});d({...state,events:[prueba(n)]});return h};
  let h=run({party:[],events:[],graveyard:[fallen]},1);
  assert.equal(image(h),'/overlay/graveyard/aaa000000000');assert.deepEqual(h.texts(),['Ha caído','Rex · Tyrantrum','Nv. 40 · Ruta 9']);
  h=run({party:[{present:true,slot:3,nickname:'Vivo',level:9,image_rev:'5',image_format:'png'}],events:[],graveyard:[]},2);
  assert.match(image(h),/^\/overlay\/media\/pokemon_3\.png/);
  h=run({party:[],events:[],graveyard:[]},3);assert.equal(image(h),'/overlay/example.png');
}
{ // Un sprite real que aún se está descargando se vuelve a pedir mientras dura el aviso.
  const h=harness();h.draw();h.draw(death);
  const img=h.card().children[0].children[0];h.timers.length=0;
  img.listeners.error();assert.equal(img.style.visibility,'hidden');
  const retry=h.timers.find(t=>t.ms<=1000);assert.ok(retry,'reintento en menos de un segundo');retry.fn();
  assert.equal(img.src,'/overlay/graveyard/def000000000?retry=1');img.listeners.load();assert.equal(img.style.visibility,'visible');
}
{ // Textos propios: campos conocidos, líneas vacías fuera y nunca HTML.
  const h=harness();h.draw();
  h.apply({alert_death_title:'{mote} ha muerto',alert_death_line1:'',alert_death_line2:'{especie} Nv. {nivel} en {ruta} {otro}'});
  h.draw({...death,nickname:'<i>Rayo'});
  assert.deepEqual(h.texts(),['<i>Rayo ha muerto','Pikachu Nv. 12 en Ruta 1 {otro}']);
  h.wait(7);h.apply({alert_capture_title:'Atrapado'});h.draw({...capture,id:'h',egg:true});assert.equal(h.texts()[0],'Atrapado','un título propio se respeta');
}
{ // Formato, animaciones y salida: la salida termina con el aviso.
  const h=harness();h.draw();
  h.apply({alert_death_style:'big',alert_death_effect:'gray',alert_death_gray:true,alert_death_enter:'zoom',alert_death_exit:'fade',alert_death_speed:500,
    alert_death_seconds:3,alert_death_bg_opacity:0,alert_death_color:'#112233'});
  h.draw(death);
  const card=h.card();
  assert.equal(card.dataset.style,'big');assert.equal(card.dataset.effect,'gray');assert.equal(card.dataset.enter,'zoom');
  assert.equal(card.dataset.gray,'false','el efecto necesita empezar en color');
  assert.equal(card.vars['--alert'],'#112233');assert.equal(card.vars['--alert-back'],'rgba(20,24,31,0)');
  assert.equal(h.timers.at(-1).ms,2500);assert.equal(card.dataset.exit,undefined);
  h.timers.at(-1).fn();assert.equal(card.dataset.exit,'fade');
  h.wait(3);h.draw(stage);const later=h.card();assert.equal(h.texts()[0],'Nueva etapa','duración propia');
  h.timers.at(-1).fn();assert.equal(later.dataset.exit,undefined,'un temporizador viejo no toca otro aviso');
}
{ // Imagen y sonido propios.
  const h=harness();h.draw();
  h.apply({alert_media_versions:{capture_image:'7',capture_sound:'8',death_image:'9'},alert_capture_image:'custom',alert_capture_sound:true,alert_capture_volume:30,alert_death_image:'behind'});
  h.draw(capture);
  assert.equal(h.card().children[0].children[0].src,'/overlay/alert-media/capture/image?v=7');
  assert.equal(h.sounds[0].src,'/overlay/alert-media/capture/sound?v=8');assert.equal(h.sounds[0].volume,.3);assert.equal(h.sounds[0].played,true);
  h.wait(7);h.draw(death);
  assert.match(h.card().vars['--alert-back'],/^url\("\/overlay\/alert-media\/death\/image\?v=9"\)/);
  assert.equal(h.card().children[0].children[0].src,'/overlay/graveyard/def000000000');
  assert.equal(h.sounds.length,1);assert.equal(h.sounds[0].paused,true);
}
{ // «Probar aviso»: espera a los ajustes nuevos, interrumpe y funciona aunque el tipo esté apagado.
  const h=harness();const test={id:'prueba-1',kind:'death',test:true};
  h.apply({alerts_show_deaths:false});h.draw(test);assert.equal(h.card(),null);
  h.drawTeam([{slot:2,present:true,nickname:'Botella',level:50,image_rev:'5',image_format:'gif'}],test);
  assert.deepEqual(h.texts(),['Ha caído','Botella','Nv. 50 · Ruta 1']);
  assert.equal(h.card().children[0].children[0].src,'/overlay/media/pokemon_2.gif?v=5');
  h.wait(7);h.draw(test);assert.equal(h.card(),null,'una sola vez');
}
{ // Fuente propia, separada de la de los motes.
  const h=harness();h.apply({alerts_font_file:'Mia.woff2'});
  assert.match(h.head.children[0].textContent,/UserAlertsFont.*Mia\.woff2.*woff2/);
}
{ // Medidas: con los valores de siempre no cambian; el formato grande reserva su sitio.
  const {measure}=require('../web/overlay-layout.js');
  assert.deepEqual(measure({}).alerts,{width:528,height:111});
  const big=measure({alert_death_style:'big'});
  assert.ok(big.alerts.height>=360);assert.equal(big.alertBoxes.capture.height,111);
  assert.ok(measure({alert_death_style:'big',alert_death_text_pos:'over'}).alerts.height<big.alerts.height);
}
{ // Las demás fuentes no cambian.
  const h=harness('?layer=all');h.draw();h.draw(death);
  assert.ok(!h.root.children.some(el=>el.className==='overlay-alerts'));
}
console.log('Avisos de OBS OK');
