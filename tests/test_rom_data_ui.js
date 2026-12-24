'use strict';
// Reads a synthetic .nds the way the page does: header, folder table and only the needed parts.
const assert=require('node:assert/strict');
const vm=require('node:vm');
const {read,scripts,slice}=require('./ui_shared.js');
const html=read('index.html');
for(const [,id] of scripts['app/rom-data.js'].matchAll(/\$\('([\w-]+)'\)/g))assert.ok(html.includes('id="'+id+'"'),id+' existe en la página');

// Folders: / -> a (0xF001), z.bin; /a -> one.narc, two.narc
function synthetic(code='CPUE'){
  const rom=Buffer.alloc(0x2000),entry=(name,folder)=>Buffer.concat([Buffer.from([name.length|(folder?0x80:0)]),Buffer.from(name),
    folder?Buffer.from([folder&255,folder>>8]):Buffer.alloc(0)]);
  const root=Buffer.concat([entry('z.bin'),entry('a',0xF001),Buffer.from([0])]);
  const inside=Buffer.concat([entry('one.narc'),entry('two.narc'),Buffer.from([0])]);
  const names=Buffer.alloc(16+root.length+inside.length);
  names.writeUInt32LE(16,0);names.writeUInt16LE(0,4);names.writeUInt32LE(16+root.length,8);names.writeUInt16LE(1,12);
  root.copy(names,16);inside.copy(names,16+root.length);
  rom.write(code,12,'latin1');
  rom.writeUInt32LE(0x400,0x20);rom.writeUInt32LE(5,0x2C);rom.write('ARM9!',0x400,'latin1');
  rom.writeUInt32LE(0x600,0x40);rom.writeUInt32LE(names.length,0x44);names.copy(rom,0x600);
  rom.writeUInt32LE(0x800,0x48);rom.writeUInt32LE(24,0x4C);
  [[0x1000,0x1001],[0x1100,0x1103],[0x1200,0x1204]].forEach(([a,b],i)=>{rom.writeUInt32LE(a,0x800+8*i);rom.writeUInt32LE(b,0x804+8*i)});
  rom.write('uno',0x1100,'latin1');rom.write('dos!',0x1200,'latin1');
  return rom;
}
const fileOf=(rom,reads=[])=>({name:'juego.nds',size:rom.length,slice:(a,b)=>{reads.push([a,b]);
  return {arrayBuffer:async()=>Uint8Array.from(rom.subarray(a,b)).buffer}}});
const FILES={one:['/no/existe.narc','/a/one.narc'],two:['/a/two.narc']};

async function run(){
  const elements={},el=id=>elements[id]??={hidden:false,disabled:false,value:'',textContent:'',innerHTML:'',files:[],
    addEventListener(type,fn){this['on_'+type]=fn},showModal(){this.open=true},close(){this.open=false}};
  const calls=[];let answers=[];
  const context=vm.createContext({$:el,companionView:false,token:'csrf',btoa,atob,Uint8Array,DataView,String,Number,Error,JSON,
    localState:{game:'Renegade Platinum'},confirm:()=>true,forgetRouteCatalogs:()=>calls.push('rutas'),learnsetCache:{clear:()=>calls.push('movimientos')},
    routeCatalog:[{id:16,name:'Ruta <201>',wild:[{method:'Surf',pokemon:[{species_id:72,name:'<b>Tentacool',min:20,max:30},{species_id:73,name:'Tentacruel',min:5,max:5}]}]},{id:17,name:'Ruta 202'}],
    fetch:async(url,options)=>{calls.push({url,options});const [status,body]=answers.shift();return {ok:status===200,status,json:async()=>body}}});
  vm.runInContext(slice('app/helpers.js',"const $=id",'// One delegated fallback').replace('const $=id=>document.getElementById(id);',''),context);
  vm.runInContext(scripts['app/rom-data.js'],context);
  const readRom=(rom,code='CPU',files=FILES,reads=[])=>{context.input={file:fileOf(rom,reads),code,files};return vm.runInContext('readRomParts(input.file,input.code,input.files)',context)};

  const reads=[],result=await readRom(synthetic(),'CPU',FILES,reads);
  assert.deepEqual(JSON.parse(JSON.stringify(result)),{code:'CPUE',parts:{arm9:btoa('ARM9!'),one:btoa('uno'),two:btoa('dos!')}});
  assert.ok(reads.reduce((sum,[a,b])=>sum+b-a,0)<0x400,'Solo se leen los trozos necesarios');
  await assert.rejects(readRom(synthetic('IRDO')),/otro juego/);
  await assert.rejects(readRom(Buffer.alloc(0x2000)),/no es una ROM/);
  await assert.rejects(readRom(Buffer.alloc(10)),/no es una ROM/);
  await assert.rejects(readRom(synthetic(),'CPU',{one:['/a/falta.narc']}),/falta un archivo/);
  const cut=synthetic();cut.writeUInt32LE(0x99999,0x804+8);
  await assert.rejects(readRom(cut),/no es una ROM/);

  // Load, show and remove.
  el('game').value='Renegade Platinum';context.configureRomData();
  await el('rom-data-load').onclick();assert.match(el('rom-data-status').textContent,/Elige primero/);
  el('rom-data-file').files=[fileOf(synthetic())];
  const info={loaded:false,active:false,error:'',code:'CPU',files:FILES};
  const done={...info,loaded:true,active:true,game:'Renegade Platinum',file:'juego.nds',warning:'',counts:{species:505,moves:467,encounters:63}};
  answers=[[200,info],[200,done]];calls.length=0;await el('rom-data-load').onclick();
  assert.equal(calls[1].url,'/api/rom-data/load');assert.equal(calls[1].options.headers['X-Tracker-Token'],'csrf');
  assert.equal(JSON.parse(calls[1].options.body).code,'CPUE');assert.equal(calls[2],'rutas');
  assert.match(el('rom-data-status').textContent,/juego\.nds.*63 lugares con encuentros\. En uso/);
  assert.equal(el('rom-data-remove').hidden,false);assert.equal(el('rom-data-load').disabled,false);
  el('rom-data-file').files=[fileOf(synthetic())];answers=[[200,info],[400,{error:'No válida'}]];
  await el('rom-data-load').onclick();assert.equal(el('rom-data-status').textContent,'Error: No válida');
  answers=[[200,info]];await el('rom-data-remove').onclick();assert.equal(el('rom-data-remove').hidden,true);
  el('game').value='Ultra Moon 1.0';await el('game').on_change();assert.equal(el('rom-data-settings').hidden,true);

  // Wild Pokémon of a route: escaped, one level or a range.
  const press=id=>el('places').on_click({target:{closest:()=>({dataset:{routeWild:id}})}});
  press('17');assert.ok(!el('wild-detail').open,'Sin datos no se abre');
  press('16');assert.equal(el('wild-detail').open,true);
  const shown=el('wild-content').innerHTML;
  assert.ok(shown.includes('&lt;b&gt;Tentacool')&&!shown.includes('<b>'));assert.match(shown,/Nv\. 20–30/);assert.match(shown,/Nv\. 5</);
  assert.equal(el('wild-title').textContent,'Pokémon salvajes · Ruta <201>');
}
run().then(()=>console.log('rom data ui ok')).catch(error=>{console.error(error);process.exit(1)});
