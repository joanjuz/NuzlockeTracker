'use strict';
// Ejecuta overlay.js real: fuente «Combate» de OBS.
const assert=require('node:assert/strict');
const vm=require('node:vm');
const source=require('./ui_shared.js').pageSource('overlay.html');

class Element {
  constructor(tag){this.tag=tag;this.children=[];this.dataset={};this.className='';this.style={setProperty(){}};this.classList={toggle(){}};}
  append(child){this.children.push(child);}
  addEventListener(){}
  replaceChildren(){this.children=[];}
  setAttribute(){}
  get firstElementChild(){return this.children[0]||null;}
  get lastElementChild(){return this.children.at(-1)||null;}
}
function harness(search='?layer=battle'){
  const root=new Element('main');
  const context={location:{search},URLSearchParams,setTimeout(){},document:{head:new Element('head'),getElementById:id=>id==='overlay'?root:null,
    createElement:tag=>new Element(tag),documentElement:{clientWidth:1280,style:{setProperty(){}}}}};
  context.OverlayLayout=require('../web/overlay-layout.js');vm.createContext(context);
  vm.runInContext(source.replace(/\r?\n  poll\(\);\r?\n/,'\n  globalThis.overlayTest={appearance,draw};\n'),context);
  const config={order:['sprites','names','hp'],direction:'row',font:'Arial',slot_width:142,hp_label:'none',counter_mode:'off',
    hp_low:'#f00000',hp_mid:'#ff0000',hp_good:'#00ff00',hp_low_threshold:25,hp_mid_threshold:50};
  const apply=changes=>{Object.assign(config,changes);context.overlayTest.appearance({...config})};
  apply({});
  return {apply,draw:battle=>context.overlayTest.draw({party:[],battle}),sides:()=>root.children[0].children};
}
const find=(el,name)=>el.children.flatMap(child=>[...(child.className.split(' ').includes(name)?[child]:[]),...find(child,name)]);
const mon=extra=>({name:'<b>Gyarados',level:64,types:['Agua','Volador'],hp_percent:20,image_rev:'abc000000000',moves:[{name:'Cascada',type:'Agua'}],...extra});

{ // Vacía fuera de combate; el rival siempre y el propio solo si se pide.
  const h=harness();h.draw(null);
  assert.deepEqual([...h.sides()].map(side=>side.children.length),[0,0]);
  h.draw({mine:[mon({name:'Mía'})],rival:[mon()]});
  const [rival,mine]=h.sides();
  assert.equal(mine.children.length,0);
  assert.equal(find(rival,'battle-name')[0].textContent,'<b>Gyarados');
  assert.deepEqual(find(rival,'battle-move').map(el=>[el.textContent,el.className]),[['Cascada','battle-move type-agua']]);
  assert.deepEqual(find(rival,'battle-hp-fill')[0].style.width,'20%');
  assert.equal(find(rival,'battle-hp-fill')[0].style.backgroundColor,'#f00000');
  h.apply({battle_show_mine:true});h.draw({mine:[mon({name:'Mía'})],rival:[mon()]});
  assert.equal(h.sides()[1].children.length,1);
  h.draw(null);assert.deepEqual([...h.sides()].map(side=>side.children.length),[0,0]);
}
{ // Un movimiento nuevo no vuelve a pedir el sprite; otro Pokémon, sí.
  const h=harness();h.draw({mine:[],rival:[mon()]});
  const picture=find(h.sides()[0],'grave-sprite')[0];
  assert.equal(picture.src,'/overlay/graveyard/abc000000000');
  h.draw({mine:[],rival:[mon({hp_percent:90,moves:[{name:'Cascada',type:'Agua'},{name:'Raro',type:'x'}]})]});
  assert.equal(find(h.sides()[0],'grave-sprite')[0],picture);
  assert.equal(find(h.sides()[0],'battle-move')[1].className,'battle-move type-desconocido');
  h.draw({mine:[],rival:[mon({image_rev:'def000000000'}),mon()]});
  assert.notEqual(find(h.sides()[0],'grave-sprite')[0],picture);
  assert.equal(h.sides()[0].dataset.count,'2','combate doble');
}
{ // Cada dato se puede quitar y la vista previa del editor enseña un ejemplo.
  const h=harness('?layer=battle&sample=1');h.draw(null);
  assert.equal(find(h.sides()[0],'grave-sprite')[0].src,'/overlay/example.png');
  h.apply({battle_show_sprite:false,battle_show_types:false,battle_show_hp:false,battle_show_moves:false});h.draw(null);
  for(const name of ['grave-sprite','battle-types','battle-hp','battle-moves'])assert.equal(find(h.sides()[0],name).length,0,name);
}
{ // El recuadro depende de los ajustes, nunca del contenido.
  const {measure}=require('../web/overlay-layout.js');
  const base=measure({battle_size:20}).battle;
  assert.deepEqual(base,{width:380,height:153});
  assert.ok(measure({battle_size:20,battle_show_mine:true}).battle.width>base.width*2);
  assert.ok(measure({battle_size:20,battle_show_moves:false}).battle.height<base.height);
}
console.log('test_overlay_battle_ui: OK');
