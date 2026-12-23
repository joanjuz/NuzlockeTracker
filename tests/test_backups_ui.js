'use strict';
const assert=require('node:assert/strict'),vm=require('node:vm');
const {scripts,read}=require('./ui_shared.js');
class Node{
  constructor(){this.children=[];this.hidden=false;this.disabled=false;this.textContent='';this.attributes={};}
  append(...items){this.children.push(...items);}
  replaceChildren(...items){this.children=items;}
  setAttribute(name,value){this.attributes[name]=value;}
  showModal(){this.open=true;}
  close(){this.open=false;}
  focus(){this.focused=true;}
}
const copy=(id,kind,extra={})=>({id,kind,created:'2026-12-22T14:30:00',captures:1,deaths:2,...extra});
const status={active:'principal',copies:[copy('20261222-143000-auto','auto')],folder:'C:/copias',error:'',
  deleted:[{id:'run-9',name:'<b>Vieja</b>',copies:[copy('20261220-100000-eliminar','eliminar')]}]};
function harness(){
  const nodes={},requests=[],replies=[];let reloaded=0,reloadedRuns=0;
  const $=id=>nodes[id]??=new Node();
  const context={$,token:'secreto',document:{createElement:()=>new Node()},window:{location:{reload:()=>reloaded++}},
    loadRunProfiles:async()=>{reloadedRuns++;},
    fetch:async(url,options)=>{requests.push(options.body?JSON.parse(options.body):null);const reply=replies.shift();return {ok:reply.ok!==false,json:async()=>reply.data};}};
  vm.createContext(context);vm.runInContext(scripts['app/backups.js'],context);context.configureBackups();
  return {$,requests,replies,reloaded:()=>reloaded,runs:()=>reloadedRuns};
}
(async()=>{
  const html=read('index.html');
  for(const [,id] of scripts['app/backups.js'].matchAll(/\$\('([\w-]+)'\)/g))assert.ok(html.includes('id="'+id+'"'),id+' existe en la página');
  let h=harness();h.replies.push({data:status});await h.$('open-backups').onclick();
  assert.equal(h.$('backups-dialog').open,true);
  const row=h.$('backups-list').children[0];
  assert.match(row.children[0].children[1].textContent,/Automática · 1 captura · 2 muertes/);
  row.children[1].onclick();
  assert.deepEqual(h.requests,[null],'Restaurar pide confirmación antes de enviar nada');
  assert.equal(h.$('backups-main').hidden,true);
  h.$('backups-confirm-no').onclick();
  assert.equal(h.$('backups-main').hidden,false);assert.equal(row.children[1].focused,true);
  row.children[1].onclick();h.replies.push({ok:false,data:{error:'La copia está dañada.'}});await h.$('backups-confirm-yes').onclick();
  assert.equal(h.$('backups-feedback').textContent,'La copia está dañada.');
  assert.equal(h.reloaded(),0);assert.equal(h.$('backups-close').disabled,false);
  h.replies.push({data:status});await h.$('backups-confirm-yes').onclick();
  assert.deepEqual(h.requests.at(-1),{action:'restore',run:'principal',copy:'20261222-143000-auto'});
  assert.equal(h.reloaded(),1);

  h=harness();h.replies.push({data:status});await h.$('open-backups').onclick();
  const deleted=h.$('backups-deleted-list').children[0];
  assert.ok(deleted.children[0].children[0].textContent.startsWith('<b>Vieja</b> · '),'El nombre se muestra como texto');
  deleted.children[1].onclick();h.replies.push({data:{...status,deleted:[]}});await h.$('backups-confirm-yes').onclick();
  assert.equal(h.requests.at(-1).run,'run-9');assert.equal(h.reloaded(),0);assert.equal(h.runs(),1);
  assert.equal(h.$('backups-deleted').hidden,true);
  h.replies.push({data:{...status,created:null}});await h.$('backups-create').onclick();
  assert.match(h.$('backups-feedback').textContent,/nada que guardar/);
  console.log('Copias de seguridad: interfaz OK');
})().catch(error=>{console.error(error);process.exitCode=1;});
