'use strict';
// Data from the player's own .nds: the page reads a few parts of the chosen file; the ROM is never uploaded whole.
const ROM_PART_LIMIT=4000000;
async function romBytes(file,start,length){
  if(!(start>=0&&length>0&&start+length<=file.size))throw Error('El archivo no es una ROM de DS válida.');
  return new Uint8Array(await file.slice(start,start+length).arrayBuffer());
}
// Walks the cartridge's folder table and returns the number of the file, or -1.
function romFileNumber(names,path){
  const view=new DataView(names.buffer,names.byteOffset,names.byteLength),parts=path.split('/').filter(Boolean);
  let folder=0;
  for(const [index,part] of parts.entries()){
    const last=index===parts.length-1;
    let at=view.getUint32(folder*8,true),number=view.getUint16(folder*8+4,true),next=-1;
    while(names[at]){
      const size=names[at]&127,isFolder=names[at]>127,name=String.fromCharCode(...names.subarray(at+1,at+1+size));
      at+=1+size;
      if(isFolder){if(name===part&&!last)next=view.getUint16(at,true)&0xFFF;at+=2}
      else{if(name===part&&last)return number;number++}
    }
    if(next<0)return -1;
    folder=next;
  }
  return -1;
}
function romBase64(bytes){
  let text='';
  for(let i=0;i<bytes.length;i+=8192)text+=String.fromCharCode(...bytes.subarray(i,i+8192));
  return btoa(text);
}
async function readRomParts(file,code,files){
  const invalid=()=>Error('El archivo no es una ROM de DS válida.');
  const header=await romBytes(file,0,0x200),view=new DataView(header.buffer),word=at=>view.getUint32(at,true);
  const found=String.fromCharCode(...header.subarray(12,16));
  if(!/^[A-Z0-9]{4}$/.test(found))throw invalid();
  if(!found.startsWith(code))throw Error('Esa ROM es de otro juego. Elige el juego correcto y vuelve a intentarlo.');
  if([word(0x44),word(0x4C),word(0x2C)].some(size=>size>ROM_PART_LIMIT))throw invalid();
  const names=await romBytes(file,word(0x40),word(0x44)),table=await romBytes(file,word(0x48),word(0x4C));
  const places=new DataView(table.buffer),parts={arm9:romBase64(await romBytes(file,word(0x20),word(0x2C)))};
  for(const [name,paths] of Object.entries(files)){
    let number=-1;
    try{for(const path of paths){number=romFileNumber(names,path);if(number>=0)break}}
    catch(error){throw invalid()}
    if(number<0||number*8+8>table.length)throw Error('A esta ROM le falta un archivo que el Tracker necesita.');
    const start=places.getUint32(number*8,true),length=places.getUint32(number*8+4,true)-start;
    if(length>ROM_PART_LIMIT)throw invalid();
    parts[name]=romBase64(await romBytes(file,start,length));
  }
  return {code:found,parts};
}

let romDataRequest=0;
function renderRomData(status){
  $('rom-data-remove').hidden=!status.loaded;
  $('rom-data-file').disabled=$('rom-data-load').disabled=!status.files;
  if(status.error){$('rom-data-status').textContent=status.error;return}
  if(!status.loaded){$('rom-data-status').textContent='Sin datos de ROM. Se usan los del juego original.';return}
  $('rom-data-status').textContent=`${status.file||'ROM'} · ${status.game} · ${status.counts.species} Pokémon y formas · `
    +`${status.counts.moves} movimientos · ${status.counts.encounters} lugares con encuentros. `
    +(status.active?'En uso en esta partida.':'Se usará al conectar ese juego.')+(status.warning?' '+status.warning:'');
}
async function romDataStatus(){
  const request=++romDataRequest,game=$('game').value;
  $('rom-data-settings').hidden=familyInfo(game).console!=='DS';
  if($('rom-data-settings').hidden)return null;
  try{
    const status=await getJSON('/api/rom-data?game='+encodeURIComponent(game));
    if(request===romDataRequest)renderRomData(status);
    return status;
  }catch(error){if(request===romDataRequest)$('rom-data-status').textContent='No se pudo consultar el estado: '+error.message;return null}
}
async function romDataPost(action,data){
  if(companionView)throw Error('La sesión del compañero es de solo lectura.');
  const response=await fetch('/api/rom-data/'+action,{method:'POST',
    headers:{'Content-Type':'application/json','X-Tracker-Token':token},body:JSON.stringify(data)});
  const result=await response.json();
  if(!response.ok)throw Error(result.error||'No se pudieron guardar los datos de la ROM.');
  forgetRouteCatalogs();learnsetCache.clear();
  return result;
}
async function loadRomData(){
  const button=$('rom-data-load'),game=$('game').value,file=$('rom-data-file').files?.[0];
  if(!file){$('rom-data-status').textContent='Elige primero el archivo .nds.';return}
  button.disabled=true;$('rom-data-status').textContent='Leyendo la ROM…';
  try{
    const {code,files}=await getJSON('/api/rom-data?game='+encodeURIComponent(game));
    if(!files)throw Error('Elige primero un juego de DS.');
    const rom=await readRomParts(file,code,files);
    const status=await romDataPost('load',{game,file:file.name,...rom});
    $('rom-data-file').value='';
    if($('game').value===game)renderRomData(status);else await romDataStatus();
  }catch(error){$('rom-data-status').textContent='Error: '+error.message}
  finally{button.disabled=false}
}

// Wild Pokémon of one route, as read from the ROM.
function wildList(route){
  return list(route.wild).map(({method,pokemon})=>`<section class="wild-method"><h3>${esc(method)}</h3><ul class="wild-list">${
    list(pokemon).map(p=>{
      const id=spriteId(p.species_id),levels=p.min===p.max?num(p.min):num(p.min)+'–'+num(p.max);
      return `<li><img src="/sprites/${id}.png" data-fallback="${id}" alt="" loading="lazy"><span>${esc(p.name)}</span><small>Nv. ${levels}</small></li>`;
    }).join('')}</ul></section>`).join('');
}
function showWild(id){
  const route=routeCatalog.find(r=>String(r.id)===String(id));
  if(!route?.wild)return;
  $('wild-title').textContent='Pokémon salvajes · '+route.name;
  $('wild-content').innerHTML=wildList(route);
  $('wild-detail').showModal();
}
function configureRomData(){
  $('rom-data-load').onclick=loadRomData;
  $('rom-data-remove').onclick=async()=>{
    if(!confirm('¿Quitar los datos de la ROM de esta partida? El archivo .nds no se toca.'))return;
    try{renderRomData(await romDataPost('remove',{game:$('game').value}))}
    catch(error){$('rom-data-status').textContent='Error: '+error.message}
  };
  $('game').addEventListener('change',romDataStatus);
  $('rom-data-settings').ontoggle=()=>{if($('rom-data-settings').open)romDataStatus()};
  $('close-wild').onclick=()=>$('wild-detail').close();
  $('places').addEventListener('click',event=>{
    const button=event.target.closest('[data-route-wild]');
    if(button&&!companionView)showWild(button.dataset.routeWild);
  });
}
