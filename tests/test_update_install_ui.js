'use strict';
// Update button: one click downloads, another (confirmed) restarts.
const assert=require('node:assert/strict'),vm=require('node:vm');
const {scripts,read}=require('./ui_shared.js');
const html=read('index.html');
for(const id of ['update-install','update-progress'])assert.ok(html.includes('id="'+id+'"'));
const release='https://github.com/joanjuz/NuzlockeTracker/releases/tag/v1.9.0';
const info=(state,extra={})=>({latest:'1.9.0',update_available:true,url:release,install:{available:true,state,version:'1.9.0',percent:0,error:'',...extra}});
(async()=>{
  const nodes={},$=id=>nodes[id]??={hidden:true,disabled:false,textContent:'',dataset:{},setAttribute(){}};
  const sent=[],timers=[];let reply=null,answer=true;
  const context=vm.createContext({$,token:'t',num:String,setText:(n,v)=>{n.textContent=v},localStorage:{getItem:()=>null,setItem(){}},confirm:()=>answer,
    setTimeout:fn=>timers.push(fn),clearTimeout(){},setInterval(){},getJSON:async()=>reply,
    fetch:async(url,options)=>{sent.push([url,options.headers['X-Tracker-Token'],JSON.parse(options.body).action]);return {ok:!reply.error,json:async()=>reply}}});
  vm.runInContext(scripts['app/update-notice.js'],context);
  const button=$('update-install'),note=$('update-progress');
  context.showUpdateNotice({...info('idle'),install:undefined});assert.equal(button.hidden,true,'Sin ejecutable solo queda el enlace');
  context.showUpdateNotice(info('raro'));assert.equal(button.hidden,true);
  context.showUpdateNotice(info('idle'));assert.equal(button.textContent,'Actualizar');assert.equal(note.hidden,true);
  reply=info('downloading',{percent:42});await button.onclick();
  assert.deepEqual(sent,[['/api/update','t','download']]);
  assert.equal(button.hidden,true);assert.equal(note.textContent,'Descargando… 42 %');assert.equal($('update-notice-dismiss').hidden,true);
  reply=info('checking');await timers.pop()();assert.match(note.textContent,/Comprobando/);
  reply=info('ready');await timers.pop()();assert.equal(button.textContent,'Reiniciar y actualizar');assert.equal(timers.length,0);
  answer=false;await button.onclick();assert.equal(sent.length,1,'Sin confirmar no se instala');
  answer=true;reply={error:'Cierra la otra ventana'};await button.onclick();
  assert.equal(sent[1][2],'install');assert.equal(note.textContent,'Cierra la otra ventana');assert.equal(button.disabled,false);
  reply=info('installed');await button.onclick();assert.equal(button.hidden,true);assert.match(note.textContent,/Reiniciando/);
  context.showUpdateNotice(info('error',{error:'Sin espacio'}));assert.equal(button.textContent,'Reintentar');assert.equal(note.textContent,'Sin espacio');
  console.log('Actualización desde la aplicación: interfaz OK');
})().catch(error=>{console.error(error);process.exitCode=1});
