'use strict';
// OBS editor: starts once every web/editor/*.js file is loaded.
async function init(){
  setupLinks();
  try{
    const session=await(await fetch('/api/session')).json();token=session.token;
    const [response,fontRes,shareRes]=await Promise.all([
      fetch('/api/overlay/settings'),fetch('/api/overlay/fonts'),fetch('/api/overlay/share')]);
    if(!response.ok||!fontRes.ok||!shareRes.ok)throw new Error('No se encuentra el editor local');
    const current=await response.json();populateFonts(await fontRes.json());
    await loadSpriteSets(current.sprite_set||'');
    shared=await shareRes.json();
    try{$('share-ip').value=shared.ip||localStorage.getItem('progressive-obs-vpn-ip')||''}catch(_){}
    $('link-target').value=shared.enabled?'vpn':'local';
    displayShare();
    await loadAddress();
    defaultConfig=await(await fetch('/api/overlay/defaults')).json();
    fill(current);say('Listo · los cambios se guardan automáticamente');
    await loadPresets();
    try{publicParty=(await(await fetch('/api/overlay/public')).json()).party||[];sourceDimensions()}catch(_){}
    scheduleHeight();
  }catch(error){say('No se pudo abrir el editor: '+error.message,true)}
}
init();
