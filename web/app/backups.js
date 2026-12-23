'use strict';
// Dated copies of the open run, and recovery of deleted runs.
const BACKUP_KINDS={auto:'Automática',manual:'Manual',restaurar:'Antes de restaurar',eliminar:'Antes de eliminar'};
async function backupRequest(payload){
  const response=await fetch('/api/backups',payload?{method:'POST',headers:{'Content-Type':'application/json','X-Tracker-Token':token},body:JSON.stringify(payload)}:{});
  const result=await response.json();
  if(!response.ok)throw Error(result.error||'No se pudieron abrir las copias.');
  return result;
}
function backupLabel(copy){
  const date=new Date(copy.created),count=(n,one,many)=>n+' '+(n===1?one:many);
  return {title:Number.isNaN(date.getTime())?copy.created:date.toLocaleString('es',{dateStyle:'medium',timeStyle:'short'}),
    detail:(BACKUP_KINDS[copy.kind]||'Copia')+' · '+count(copy.captures,'captura','capturas')+' · '+count(copy.deaths,'muerte','muertes')};
}
function backupRow(run,copy,name){
  const row=document.createElement('li'),text=document.createElement('div'),title=document.createElement('strong'),detail=document.createElement('span'),button=document.createElement('button');
  const label=backupLabel(copy);
  title.textContent=(name?name+' · ':'')+label.title;detail.textContent=label.detail;
  button.type='button';button.textContent=name?'Recuperar…':'Restaurar…';
  button.setAttribute('aria-label',(name?'Recuperar '+name+', copia del ':'Restaurar la copia del ')+label.title);
  button.onclick=()=>askBackupRestore(run,copy,name,button);
  text.append(title,detail);row.append(text,button);
  return row;
}
function renderBackups(result){
  $('backups-list').replaceChildren(...result.copies.map(copy=>backupRow(result.active,copy,'')));
  $('backups-empty').hidden=result.copies.length>0;
  // One row per deleted run: its latest copy is the one made before deleting it.
  $('backups-deleted-list').replaceChildren(...result.deleted.map(run=>backupRow(run.id,run.copies[0],run.name)));
  $('backups-deleted').hidden=!result.deleted.length;
  $('backups-folder').textContent=result.folder;
  $('backups-feedback').textContent=result.error||'';
  $('backups-confirm').hidden=true;$('backups-main').hidden=false;
}
function askBackupRestore(run,copy,name,opener){
  const label=backupLabel(copy);
  $('backups-confirm-text').textContent=name
    ?'La partida «'+name+'» volverá a la lista como estaba el '+label.title+'. Tu partida abierta no cambia.'
    :'La partida abierta volverá a como estaba el '+label.title+' ('+label.detail+'). Antes se guarda una copia de cómo está ahora.';
  $('backups-main').hidden=true;$('backups-confirm').hidden=false;$('backups-feedback').textContent='';
  $('backups-confirm-no').onclick=()=>{$('backups-confirm').hidden=true;$('backups-main').hidden=false;opener.focus();};
  $('backups-confirm-yes').onclick=()=>runBackupAction({action:'restore',run,copy:copy.id},async result=>{
    if(!name){window.location.reload();return;}
    renderBackups(result);await loadRunProfiles();
    $('backups-feedback').textContent='Partida «'+name+'» recuperada. Ábrela desde el selector Partida.';
    $('backups-close').focus();
  });
  $('backups-confirm-yes').focus();
}
async function runBackupAction(payload,done){
  const buttons=['backups-create','backups-close','backups-confirm-yes','backups-confirm-no'];
  for(const id of buttons)$(id).disabled=true;
  $('backups-feedback').textContent=payload.action==='create'?'Guardando copia…':'Restaurando…';
  let result=null;
  try{result=await backupRequest(payload);}
  catch(error){$('backups-feedback').textContent=error.message;}
  finally{for(const id of buttons)$(id).disabled=false;}
  if(result)await done(result);
}
function configureBackups(){
  const open=$('open-backups');if(!open)return;
  open.hidden=false;
  open.onclick=async()=>{
    // Restoring reloads the page: unsaved level-cap stages are asked about first.
    if(typeof confirmLevelCapsLeave==='function'&&!(await confirmLevelCapsLeave()))return;
    try{renderBackups(await backupRequest());}
    catch(error){$('status').textContent=error.message;return;}
    $('backups-dialog').showModal();
  };
  $('backups-close').onclick=()=>$('backups-dialog').close();
  $('backups-dialog').oncancel=event=>{if($('backups-close').disabled)event.preventDefault();};
  $('backups-create').onclick=()=>runBackupAction({action:'create'},result=>{
    renderBackups(result);
    $('backups-feedback').textContent=result.created?'Copia guardada.':'Todavía no hay nada que guardar en esta partida.';
  });
}
// End backup controls.
