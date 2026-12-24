'use strict';
// OBS editor: importing sprites, icons, frames and fonts.
const encodeFile=async(file)=>{
  const bytes=new Uint8Array(await file.arrayBuffer());
  let result='';
  for(let i=0;i<bytes.length;i+=24000){
    result+=btoa(String.fromCharCode(...bytes.subarray(i,i+24000)));
  }
  return result;
};
$('counter_icon_upload').onchange=async()=>{
  const control=$('counter_icon_upload'),file=control.files?.[0];
  if(!file)return;
  try{
    if(file.size>8_000_000)throw new Error('El PNG supera los 8 MB');
    if(!file.name.toLowerCase().endsWith('.png'))throw new Error('Selecciona un archivo PNG');
    await post('/api/overlay/counter-icon',{data:await encodeFile(file)});
    $('counter_custom_icon').checked=true;
    if(!await save(control))return;
    say('Icono de vidas importado',false,control);
  }catch(error){say('Icono: '+error.message,true,control)}
  finally{control.value=''}
};
// Destination set for imports: the typed new name, else the selected set.
function importTarget(){
  const typed=$('sprite-set-new').value.trim();
  if(typed&&!/^[A-Za-z0-9][A-Za-z0-9 _-]{0,39}$/.test(typed))
    throw new Error('Nombre de conjunto inválido: letras, números, espacios, - o _ (máx. 40)');
  return typed||$('sprite_set').value||'';
}
async function importImages(control,endpoint,noun){
  const files=[...(control.files||[])];
  if(!files.length)return;
  if(files.length>30){say('Importa hasta 30 archivos por lote',true,control);return;}
  let imported=0,folder='';
  try{
    const target=importTarget();
    for(const file of files){
      if(file.size>8_000_000)throw new Error(file.name+': máximo 8 MB por archivo');
      const ext=(file.name.split('.').pop()||'').toLowerCase();
      if(!['png','apng','gif','webp','jpg','jpeg','bmp'].includes(ext))
        throw new Error(file.name+': extensión no admitida');
      const rawName=file.name.slice(0,-ext.length-1);
      const stem=rawName.normalize('NFKD').replace(/[\u0300-\u036f]/g,'')
        .replace(/[^A-Za-z0-9_-]+/g,'-').replace(/^-+|-+$/g,'').slice(0,80);
      if(!stem)throw new Error('Nombre de archivo inválido');
      const result=await post(endpoint,{name:stem+'.'+ext,data:await encodeFile(file),sprite_set:target});
      folder=result.path_hint||folder;
      imported++;
      say(noun+' importados: '+imported+' / '+files.length,false,control);
    }
    return {imported,folder,target};
  }catch(error){say('Importación ('+imported+'/'+files.length+'): '+error.message,true,control);return null;}
  finally{control.value='';}
}
$('sprite-upload').onchange=async()=>{
  const result=await importImages($('sprite-upload'),'/api/overlay/sprite','Sprites');
  if(!result)return;
  $('sprite-import-info').textContent='Importados '+result.imported+' sprites en '+result.folder+'. OBS los actualizará automáticamente.';
  if(result.target&&result.target!==$('sprite_set').value){$('sprite-set-new').value='';await loadSpriteSets(result.target);}
};
// Outside .controls, so it is wired explicitly: switching sets saves at once.
$('sprite_set').onchange=()=>{if(loading)return;lastEdited=$('sprite_set');save($('sprite_set'));};
$('item-sprite-upload').onchange=async()=>{
  const result=await importImages($('item-sprite-upload'),'/api/overlay/item-sprite','Iconos');
  if(!result)return;
  $('item-sprite-info').textContent='Importados '+result.imported+' iconos en '+result.folder+'.';
  if(result.target&&result.target!==$('sprite_set').value){$('sprite-set-new').value='';await loadSpriteSets();}
};
async function loadSpriteSets(select){
  try{
    const response=await fetch('/api/overlay/sprite-sets');
    if(!response.ok)return;
    const data=await response.json(),input=$('sprite_set'),prior=select??input.value;
    if(typeof data.folder==='string'){$('sprite-folder').textContent='Carpeta en este equipo: '+data.folder;$('sprite-folder').hidden=false}
    input.replaceChildren(new Option('Carpeta principal',''));
    for(const name of Array.isArray(data.sets)?data.sets:[])input.add(new Option(name,name));
    if([...input.options].some(o=>o.value===prior))input.value=prior;
    if(select!==undefined&&input.value===select&&!loading){lastEdited=input;save(input);}
  }catch(_){}
}
async function importHealth(kind){
  const control=$('hp_'+kind+'_upload');
  const file=control.files?.[0];if(!file)return;
  try{
    if(file.size>8_000_000)throw new Error('El PNG supera los 8 MB');
    if(!file.name.toLowerCase().endsWith('.png'))throw new Error('Selecciona un archivo PNG');
    const info=await post('/api/overlay/hp-image',{kind,data:await encodeFile(file)});
    $('hp_custom_'+kind).checked=true;
    if(!await save(control))return;
    say('Imagen de '+(kind==='fill'?'relleno':'marco')+' importada ('+info.width+'×'+info.height+')',false,control);
  }catch(error){say('PNG: '+error.message,true,control)}
  finally{control.value=''}
}
$('hp_fill_upload').onchange=()=>importHealth('fill');
$('hp_frame_upload').onchange=()=>importHealth('frame');
// Frame behind each sprite: same PNG endpoint as the HP bar, kind 'slot'.
$('slot_frame_upload').onchange=async()=>{
  const control=$('slot_frame_upload'),file=control.files?.[0];
  if(!file)return;
  try{
    if(file.size>8_000_000)throw new Error('El PNG supera los 8 MB');
    if(!file.name.toLowerCase().endsWith('.png'))throw new Error('Selecciona un archivo PNG');
    const info=await post('/api/overlay/hp-image',{kind:'slot',data:await encodeFile(file)});
    $('slot_frame').checked=true;
    if(!await save(control))return;
    say('Marco importado'+(info.width?' ('+info.width+'×'+info.height+')':''),false,control);
  }catch(error){say('Marco: '+error.message,true,control)}
  finally{control.value=''}
};

$('upload').onchange=async()=>{
  const file=$('upload').files?.[0];if(!file)return;
  try{
    if(file.size>3_000_000)throw new Error('La fuente supera 3 MB');
    const bytes=await file.arrayBuffer();
    const array=new Uint8Array(bytes);let text='';
    // Convert small user-selected fonts to base64 without external libraries.
    for(let i=0;i<array.length;i+=24000){
      text+=btoa(String.fromCharCode(...array.subarray(i,i+24000)));
    }
    // Each part's length is divisible by 3, so individual btoa chunks concatenate.
    const ext=(file.name.split('.').pop()||'').toLowerCase();
    if(!['ttf','otf','woff','woff2'].includes(ext))throw new Error('Formato de fuente no compatible');
    const rawName=file.name.slice(0,-ext.length-1);
    const stem=(rawName.normalize('NFKD').replace(/[\u0300-\u036f]/g,'')
      .replace(/[^A-Za-z0-9_-]+/g,'_').slice(0,60))||'Fuente';
    const safeName=stem+'.'+ext;
    const fonts=await post('/api/overlay/font',{name:safeName,data:text});
    populateFonts(fonts);
    $('font_file').value=safeName;
    if(await save($('upload')))say('Fuente importada',false,$('upload'));
  }catch(error){say(error.message,true,$('upload'))}
  $('upload').value='';
};
function populateFonts(fonts){
  for(const [id,none] of [['font_file','Usar fuente del sistema'],['alerts_font_file','La misma que los motes']]){
    const input=$(id),prior=input.value;input.replaceChildren(new Option(none,''));
    for(const name of fonts)input.add(new Option(name,name));
    if(fonts.includes(prior))input.value=prior;
  }
}
