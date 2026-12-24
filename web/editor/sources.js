'use strict';
// OBS editor: live preview, links for OBS and the VPN address.
function reportHeight(){
  if(window.parent===window)return;
  const height=Math.ceil(document.body.getBoundingClientRect().height);
  if(height===reportHeight.last)return;
  reportHeight.last=height;
  window.parent.postMessage({type:'tracker-overlay-resize',height},location.origin);
}
let resizePending=false;
function scheduleHeight(){
  if(resizePending)return;
  resizePending=true;requestAnimationFrame(()=>{resizePending=false;reportHeight()});
}
if(typeof ResizeObserver!=='undefined')new ResizeObserver(scheduleHeight).observe(document.body);
window.addEventListener('resize',scheduleHeight);
document.fonts?.ready.then(scheduleHeight);
function sourceDimensions(){
  const c=read(),scale=c.render_scale||1;
  const boxes=OverlayLayout.measure(c,$('slot').value?1:6);
  for(const el of document.querySelectorAll('[data-source-size]')){
    const box=boxes[el.dataset.sourceSize];
    el.textContent=Math.ceil(box.width*scale)+' \u00d7 '+Math.ceil(box.height*scale)+' px';
  }
  $('source-size').textContent='Dimensiones fijas para OBS. El contenido se ajusta dentro del recuadro.';
  const box=boxes[$('preview-layer').value];
  updatePreview(Math.ceil(box.width*scale),Math.ceil(box.height*scale));
  $('graveyard_columns').disabled=c.graveyard_layout!=='custom';
}
// Live preview: the real overlay page in a same-origin iframe. It re-reads the
// saved settings by itself, so only its URL and its box size are managed here.
function previewUrl(){
  const layer=$('preview-layer').value,slot=$('slot').value;
  return '/overlay?layer='+encodeURIComponent(layer)+(slot&&!SINGLE_LAYERS.has(layer)?'&slot='+slot:'')+(layer==='alerts'?'&sample=1&kind='+encodeURIComponent($('alert-kind').value):layer==='battle'?'&sample=1':'')+($('preview-bounds').checked?'&bounds=1':'');
}
const PREVIEW_HEIGHT=300;
function updatePreview(width,height){
  const frame=$('preview-frame'),stage=$('preview-stage');
  const url=previewUrl();
  if(frame.dataset.src!==url){frame.dataset.src=url;frame.src=url;}
  const w=Math.max(40,width),h=Math.max(40,height);
  const available=stage.clientWidth||w;
  // A tall source (column, alerts) is reduced: the settings stay near the preview.
  const fit=Math.min(1,available/w,PREVIEW_HEIGHT/h);
  frame.style.width=w+'px';frame.style.height=h+'px';
  frame.style.transform=fit<1?'scale('+fit+')':'';
  stage.style.height=Math.ceil(h*fit)+'px';
  $('preview-size').textContent='Fuente de '+width+' × '+height+' px'+
    (fit<1?', mostrada al '+Math.round(fit*100)+' % para que quepa.':'.');
}
// This window's own loopback address: it stays the same when the tracker's
// port changes. The demo has none and keeps using its current address.
let fixedAddress=null;
async function loadAddress(){
  try{
    const address=await(await fetch('/api/overlay/address')).json();
    fixedAddress=address.base_url?address:null;
  }catch(_){fixedAddress=null;}
  $('address-status').textContent=!fixedAddress?'Estos enlaces pueden cambiar al reiniciar.':fixedAddress.ready
    ?'Los enlaces de esta computadora no cambian: solo tienes que pegarlos en OBS una vez.'
    :'Otro programa ocupa la dirección de OBS. El enlace seguirá siendo el mismo y se activará cuando quede libre.';
  if(fixedAddress&&!fixedAddress.ready)setTimeout(loadAddress,5000);
  setupLinks();
}
function setupLinks(){
  const slot=$('slot').value,container=$('links');container.replaceChildren();
  const remote=$('link-target').value==='vpn'&&shared.enabled;
  const base=remote?shared.base_url:fixedAddress?.base_url||location.origin;
  const pinned=$('preset-pin').checked?$('preset-list').value:'';
  for(const [label,layer] of LINKS){
    const url=base+'/overlay?layer='+layer+(slot&&!SINGLE_LAYERS.has(layer)?'&slot='+slot:'')+
      (pinned?'&preset='+encodeURIComponent(pinned):'');
    const row=document.createElement('div');row.className='link-line';
    const title=document.createElement('label');title.textContent=label;title.htmlFor='source-url-'+layer;
    const input=document.createElement('input');input.id='source-url-'+layer;input.readOnly=true;input.value=url;
    const copy=document.createElement('button');copy.type='button';copy.textContent='Copiar';copy.setAttribute('aria-label','Copiar enlace de '+label);
    copy.onclick=async()=>{try{await navigator.clipboard.writeText(url);say('Enlace de '+label+' copiado',false,input);}catch(e){input.select();say('Selecciona y copia el enlace',false,input)}};
    const size=document.createElement('small');size.className='source-dimensions';size.dataset.sourceSize=layer;
    row.append(title,input,copy,size);container.append(row);
  }
}
function displayShare(){
  const status=$('share-status');
  status.textContent=shared.enabled
    ?'Compartiendo solo el overlay en '+shared.base_url+'. Comparte los enlaces VPN con tu compañero.'
    :shared.warning||'Acceso remoto apagado: tu compañero no puede ver el overlay.';
  $('share-disable').disabled=!shared.enabled;
  if(shared.enabled)$('share-vpn').open=true;
  setupLinks();
}
$('link-target').onchange=setupLinks;
$('share-enable').onclick=async()=>{
  try{
    const ip=$('share-ip').value.trim();
    const result=await post('/api/overlay/share',{enabled:true,ip});
    shared=result;
    try{localStorage.setItem('progressive-obs-vpn-ip',ip)}catch(_){}
    $('link-target').value='vpn';
    displayShare();sourceDimensions();say('Fuente VPN activada · comparte estas URL con tu compañero',false,$('share-ip'));
  }catch(error){say('VPN: '+error.message,true,$('share-ip'))}
};
$('share-disable').onclick=async()=>{
  try{
    shared=await post('/api/overlay/share',{enabled:false});
    $('link-target').value='local';
    displayShare();sourceDimensions();say('Acceso VPN desactivado',false,$('share-ip'));
  }catch(error){say('VPN: '+error.message,true,$('share-ip'))}
};
$('slot').onchange=()=>{setupLinks();sourceDimensions()};

// --- Preview -------------------------------------------------------------
$('preview-layer').onchange=sourceDimensions;
$('preview-bounds').onchange=sourceDimensions;
let stageWidth=0;
if(typeof ResizeObserver!=='undefined')new ResizeObserver(entries=>{
  const width=Math.round(entries[0].contentRect.width);
  if(width!==stageWidth){stageWidth=width;sourceDimensions();}
}).observe($('preview-stage'));
