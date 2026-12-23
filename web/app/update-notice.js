'use strict';
// Update notice: asks the local server (GET /api/update) at startup and every 6 h.
// Any failure, including a server without the endpoint, stays silent.
const UPDATE_CHECK_INTERVAL=6*60*60*1000;
const UPDATE_DISMISSED_KEY='progressive-update-dismissed';
// Only release pages of this repository; no "..", "%" or characters outside a plain URL path.
const UPDATE_URL_PATTERN=/^https:\/\/github\.com\/joanjuz\/NuzlockeTracker\/(?!.*\.\.)[A-Za-z0-9\-._~\/?#=&+]*$/;
let updateCheckTimer=null;
function updateDownloadUrl(url){return typeof url==='string'&&UPDATE_URL_PATTERN.test(url)?url:null}
function dismissedUpdate(){try{return localStorage.getItem(UPDATE_DISMISSED_KEY)}catch(e){return null}}
function showUpdateNotice(info){
  const box=$('update-notice');if(!box)return;
  const latest=typeof info?.latest==='string'?info.latest.replace(/^v/,''):'';
  const url=updateDownloadUrl(info?.url);
  if(info?.update_available!==true||!/^\d+\.\d+\.\d+$/.test(latest)||!url||dismissedUpdate()===latest){box.hidden=true;return;}
  setText($('update-notice-version'),'v'+latest);
  $('update-notice-link').href=url;
  $('update-notice-link').setAttribute('aria-label','Descargar la versión '+latest+' desde GitHub');
  box.dataset.version=latest;
  box.hidden=false;
  showUpdateInstall(info.install);
}
// The packaged app can replace itself; elsewhere only the link is offered.
let updateInstallTimer=null;
const UPDATE_STATES={idle:['Actualizar',''],error:['Reintentar',''],downloading:['','Descargando…'],checking:['','Comprobando que la versión nueva funciona…'],
  ready:['Reiniciar y actualizar','Lista para instalar.'],installed:['','Reiniciando el Tracker…']};
function showUpdateInstall(install){
  const button=$('update-install'),note=$('update-progress');if(!button||!note)return;
  const known=install?.available===true&&Object.prototype.hasOwnProperty.call(UPDATE_STATES,install.state);
  const [action,text]=known?UPDATE_STATES[install.state]:['',''];
  button.hidden=!action;button.disabled=false;button.dataset.state=known?install.state:'';setText(button,action);
  const busy=known&&['downloading','checking'].includes(install.state);
  setText(note,install?.state==='error'?String(install.error||'No se pudo actualizar.'):install?.state==='downloading'?text+' '+num(install.percent)+' %':text);
  note.hidden=!note.textContent;
  $('update-notice-dismiss').hidden=busy||install?.state==='installed';
  clearTimeout(updateInstallTimer);
  if(busy)updateInstallTimer=setTimeout(checkForUpdate,1000);
}
async function updateAction(){
  const button=$('update-install'),ready=button.dataset.state==='ready';
  if(ready&&!confirm('El Tracker guardará una copia de la partida, se cerrará y se abrirá con la versión nueva. ¿Continuar?'))return;
  button.disabled=true;
  try{
    const response=await fetch('/api/update',{method:'POST',headers:{'Content-Type':'application/json','X-Tracker-Token':token},
      body:JSON.stringify({action:ready?'install':'download'})});
    const result=await response.json();
    if(!response.ok)throw Error(result.error||'No se pudo actualizar.');
    showUpdateNotice(result);
  }catch(error){button.disabled=false;$('update-progress').hidden=false;setText($('update-progress'),error.message)}
}
async function checkForUpdate(){
  try{showUpdateNotice(await getJSON('/api/update',{cache:'no-store'}))}catch(error){}
}
// Called by start() once the local server answers; later restarts reuse the same timer.
function scheduleUpdateCheck(){
  if(updateCheckTimer!==null)return;
  checkForUpdate();
  updateCheckTimer=setInterval(checkForUpdate,UPDATE_CHECK_INTERVAL);
}
if($('update-install'))$('update-install').onclick=updateAction;
if($('update-notice-dismiss'))$('update-notice-dismiss').onclick=()=>{
  const box=$('update-notice');box.hidden=true;
  try{localStorage.setItem(UPDATE_DISMISSED_KEY,box.dataset.version||'')}catch(e){}
};
