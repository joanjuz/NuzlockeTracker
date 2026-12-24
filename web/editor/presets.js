'use strict';
// OBS editor: saved styles and the backup file.
// Same rule as the server (tracker/overlay/presets.py): 1-40 characters, no surrounding spaces.
const PRESET_NAME=/^[A-Za-z0-9 _\-áéíóúüñÁÉÍÓÚÜÑ]{1,40}$/;
// --- Style presets -------------------------------------------------------
function sectionMessage(id,text,problem=false,control=null){
  say(text,problem);
  const message=$(id);message.textContent=text;message.dataset.error=String(problem);
  for(const el of document.querySelectorAll('[aria-invalid="true"]'))
    if(el.closest('.panel')===message.closest('.panel'))el.removeAttribute('aria-invalid');
  if(control&&problem)control.setAttribute('aria-invalid','true');
}
const presetSay=(text,problem,control)=>sectionMessage('preset-status',text,problem,control);
const backupSay=(text,problem,control)=>sectionMessage('backup-status',text,problem,control);
let presetNames=[],deleteTimer=null;
function resetDeleteConfirm(){
  clearTimeout(deleteTimer);
  const button=$('preset-delete');delete button.dataset.confirm;button.textContent='Eliminar';
}
function updatePresetButtons(){
  const has=Boolean($('preset-list').value);
  $('preset-apply').disabled=!has;$('preset-delete').disabled=!has;$('preset-pin').disabled=!has;
  if(!has)$('preset-pin').checked=false;
  resetDeleteConfirm();
}
function renderPresets(list,select){
  presetNames=(Array.isArray(list)?list:[]).map(p=>typeof p==='string'?p:p?.name)
    .filter(name=>typeof name==='string'&&name);
  const input=$('preset-list'),prior=select??input.value;
  input.replaceChildren();
  if(!presetNames.length)input.add(new Option('Sin perfiles guardados',''));
  for(const name of presetNames)input.add(new Option(name,name));
  input.value=presetNames.includes(prior)?prior:(presetNames[0]||'');
  updatePresetButtons();setupLinks();sourceDimensions();
}
// Settings replaced on the server (preset applied or file imported).
async function loadReplacedSettings(settings){
  await settleSaves();
  await loadSpriteSets();
  if(settings)fill(settings);
}
// Store a debounced edit now, so a preset or export never misses the last
// change. Resolves to null when that save failed.
async function flushEdits(){
  const waiting=pending!==null;
  clearTimeout(pending);pending=null;
  if(waiting)return save();
  if(queue)return queue;
  return true;
}
// Drop a debounced edit and wait for saves in flight: used right before the
// server replaces the settings, so an older save cannot land afterwards.
async function settleSaves(){
  clearTimeout(pending);pending=null;
  if(queue)await queue;
}
$('preset-list').onchange=()=>{updatePresetButtons();setupLinks();sourceDimensions();};
$('preset-pin').onchange=()=>{
  setupLinks();sourceDimensions();
  presetSay($('preset-pin').checked
    ?'Los enlaces copiados mostrarán siempre el perfil «'+$('preset-list').value+'».'
    :'Los enlaces copiados siguen la personalización actual.');
};
$('preset-save').onclick=async()=>{
  const control=$('preset-name'),name=control.value.trim();
  if(!PRESET_NAME.test(name)){
    presetSay('Escribe un nombre de 1 a 40 caracteres: letras, números, espacios, - o _',true,control);
    control.focus();return;
  }
  const existed=presetNames.some(n=>n.toLowerCase()===name.toLowerCase());
  try{
    if(await flushEdits()===null)throw new Error('no se pudo guardar el último cambio');
    const result=await post('/api/overlay/presets',{action:'save',name});
    control.value='';
    renderPresets(result.presets,name);
    presetSay('Perfil «'+name+'» '+(existed?'actualizado':'guardado')+' con la personalización actual.');
  }catch(error){presetSay('Perfil: '+error.message,true,control)}
};
$('preset-name').addEventListener('keydown',event=>{
  if(event.key==='Enter'){event.preventDefault();$('preset-save').click();}
});
$('preset-apply').onclick=async()=>{
  const name=$('preset-list').value;if(!name)return;
  try{
    await settleSaves();
    const result=await post('/api/overlay/presets',{action:'apply',name});
    renderPresets(result.presets,name);
    await loadReplacedSettings(result.settings);
    presetSay('Perfil «'+name+'» aplicado. Las fuentes de OBS lo mostrarán en unos segundos.');
  }catch(error){presetSay('Perfil: '+error.message,true,$('preset-list'))}
};
$('preset-delete').onclick=async()=>{
  const name=$('preset-list').value,button=$('preset-delete');if(!name)return;
  if(button.dataset.confirm!==name){
    resetDeleteConfirm();
    button.dataset.confirm=name;button.textContent='Confirmar eliminación';
    presetSay('Pulsa «Confirmar eliminación» para borrar «'+name+'». Las fuentes fijadas a él volverán a la personalización actual.');
    deleteTimer=setTimeout(resetDeleteConfirm,6000);
    return;
  }
  resetDeleteConfirm();
  try{
    const result=await post('/api/overlay/presets',{action:'delete',name});
    renderPresets(result.presets);
    presetSay('Perfil «'+name+'» eliminado.');
  }catch(error){presetSay('Perfil: '+error.message,true,$('preset-list'))}
};
async function loadPresets(){
  try{
    const response=await fetch('/api/overlay/presets',{cache:'no-store'});
    if(!response.ok)throw new Error('sin perfiles');
    renderPresets((await response.json()).presets);
  }catch(_){renderPresets([]);}
}
updatePresetButtons();

// --- Export / import -------------------------------------------------------
function nativeApi(){
  // The editor lives in an iframe of the main window: the bridge is the parent's.
  for(const host of [window.parent,window]){
    try{if(host?.pywebview?.api?.save_export)return host.pywebview.api;}catch(_){}
  }
  return null;
}
// Exports stay under the import limit: very large fonts/images may be left out.
const omittedNote=list=>Array.isArray(list)&&list.length
  ?' No se incluyeron por tamaño: '+list.map(String).slice(0,8).join(', ')+'.':'';
$('overlay-export').onclick=async()=>{
  const control=$('overlay-export');
  control.disabled=true;
  try{
    if(await flushEdits()===null)throw new Error('no se pudo guardar el último cambio');
    const api=nativeApi();
    if(api){
      const result=await api.save_export('obs');
      if(result?.saved)backupSay('Ajustes exportados en '+result.name+'.'+omittedNote(result.omitted));
      else if(result?.cancelled)backupSay('Exportación cancelada.');
      else throw new Error(result?.error||'No se pudo exportar');
      return;
    }
    const response=await fetch('/api/overlay/export',{cache:'no-store'});
    if(!response.ok)throw new Error('No se pudo preparar el archivo');
    const text=await response.text();
    let omitted=[];
    try{omitted=JSON.parse(text).omitted||[];}catch(_){}
    const blob=new Blob([text],{type:'application/json'});
    const url=URL.createObjectURL(blob),link=document.createElement('a');
    const day=new Date().toISOString().slice(0,10);
    link.href=url;link.download='overlay-obs-'+day+'.json';
    document.body.append(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(url),2000);
    backupSay('Archivo de ajustes descargado.'+omittedNote(omitted));
  }catch(error){backupSay('Exportación: '+error.message,true,control)}
  finally{control.disabled=false}
};
$('overlay-import').onchange=async()=>{
  const control=$('overlay-import'),file=control.files?.[0];
  if(!file)return;
  try{
    if(file.size>45_000_000)throw new Error('el archivo supera los 45 MB');
    let bundle;
    try{bundle=JSON.parse(await file.text());}catch(_){throw new Error('el archivo no es un JSON válido');}
    await settleSaves();
    const result=await post('/api/overlay/import',{bundle});
    try{
      const fontRes=await fetch('/api/overlay/fonts');
      if(fontRes.ok)populateFonts(await fontRes.json());
    }catch(_){}
    renderPresets(result.presets);
    await loadReplacedSettings(result.settings);
    backupSay('Ajustes importados desde '+file.name+'.');
  }catch(error){backupSay('Importación: '+error.message,true,control)}
  finally{control.value=''}
};
