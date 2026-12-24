'use strict';
// OBS editor: alerts.
// --- Alerts: one kind is edited (and previewed) at a time ------------------
const alertSay=(text,problem=false)=>{say(text,problem);$('alert-status').textContent=text;$('alert-status').dataset.error=String(problem);};
function showAlertPreview(){$('preview-layer').value='alerts';sourceDimensions();}
$('alert-kind').onchange=()=>{
  for(const kind of ALERT_KINDS)$('alert-'+kind).hidden=kind!==$('alert-kind').value;
  showAlertPreview();scheduleHeight();
};
$('alert-test').onclick=async()=>{
  try{
    if(await flushEdits()===null)throw new Error('no se pudo guardar el último cambio');
    showAlertPreview();
    await post('/api/overlay/alert-test',{kind:$('alert-kind').value});
    alertSay('Mostrando el aviso de prueba.');
  }catch(error){alertSay('Aviso: '+error.message,true)}
};
// Starting point asked for most often; every value stays editable.
$('alert-death-example').onclick=()=>{
  const example={style:'big',image:'pokemon',effect:'gray',enter:'zoom',exit:'fade',speed:500,effect_ms:1800,bg_opacity:0,title:'Muerto',line1:'{mote}',line2:'{detalle}',text_pos:'below'};
  for(const [name,value] of Object.entries(example))$('alert_death_'+name).value=String(value);
  $('alerts_outline').checked=true;
  showAlertPreview();save($('alert_death_style'));
};
const ALERT_MEDIA={image:['Imagen',8_000_000,['png','gif','webp']],sound:['Sonido',4_000_000,['mp3','ogg','wav']]};
for(const kind of ALERT_KINDS)for(const part of ['image','sound']){
  const [noun,limit,types]=ALERT_MEDIA[part],upload=$('alert-'+kind+'-'+part+'-upload');
  // The choice that uses the file follows it, so loading one is enough.
  const use=on=>{
    const control=$('alert_'+kind+'_'+part);
    if(part==='sound')control.checked=on;
    else if(on&&!['custom','behind'].includes(control.value))control.value='custom';
    else if(!on&&control.value!=='none')control.value=kind==='stage'?'none':'pokemon';
    return save(control);
  };
  upload.onchange=async()=>{
    const file=upload.files?.[0];if(!file)return;
    try{
      if(file.size>limit)throw new Error('el archivo supera los '+limit/1_000_000+' MB');
      if(!types.includes((file.name.split('.').pop()||'').toLowerCase()))throw new Error('usa '+types.join(', ').toUpperCase());
      await post('/api/overlay/alert-media',{kind,part,data:await encodeFile(file)});
      if(await use(true))alertSay(noun+' cargada'.replace(/a$/,part==='sound'?'o':'a')+': '+file.name);
    }catch(error){alertSay(noun+': '+error.message,true)}
    finally{upload.value=''}
  };
  $('alert-'+kind+'-'+part+'-remove').onclick=async()=>{
    try{
      await post('/api/overlay/alert-media',{kind,part,data:null});
      if(await use(false))alertSay(part==='sound'?'Sonido quitado.':'Imagen quitada.');
    }catch(error){alertSay(noun+': '+error.message,true)}
  };
}
