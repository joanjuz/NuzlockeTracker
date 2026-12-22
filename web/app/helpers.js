'use strict';
// Tracker UI: shared helpers, sprite fallback and shared state. Load order lives in index.html.
// Shared helpers (companion.js uses them too). Partner snapshots are untrusted.
const $=id=>document.getElementById(id);
const esc=value=>String(value??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num=value=>{const n=typeof value==='number'?value:typeof value==='string'&&value.trim()?Number(value):NaN;return Number.isFinite(n)?String(n):'—'};
const list=value=>Array.isArray(value)?value:[];
const GAME_FAMILIES=Object.freeze({'Pokémon X 1.0':'xy','Pokémon Y 1.0':'xy','Omega Ruby 1.0':'oras','Alpha Sapphire 1.0':'oras','Ultra Sun 1.0':'usum','Ultra Moon 1.0':'usum','Pokémon Diamond':'dp','Pokémon Pearl':'dp','Pokémon Platinum':'pt','Renegade Platinum':'pt','Pokémon HeartGold':'hgss','Pokémon SoulSilver':'hgss','Sacred Gold':'hgss','Pokémon Black':'bw','Pokémon White':'bw','Pokémon Black 2':'b2w2','Pokémon White 2':'b2w2','Volt White 2':'b2w2','Pokémon Sword':'swsh','Pokémon Shield':'swsh','Brilliant Diamond':'bdsp','Shining Pearl':'bdsp'});
// Region, places (origin versions), boxes and National Dex of each family; must match tracker/profiles.py.
const FAMILY_INFO=Object.freeze({xy:{region:'Kalos',versions:[24,25],boxes:31,dex:721},oras:{region:'Hoenn',versions:[26,27],boxes:31,dex:721},usum:{region:'Alola',versions:[30,31,32,33],boxes:32,dex:807},dp:{region:'Sinnoh',versions:[10,11],boxes:18,dex:493,console:'DS'},pt:{region:'Sinnoh',versions:[12],boxes:18,dex:493,console:'DS'},hgss:{region:'Johto',versions:[7,8],boxes:18,dex:493,console:'DS'},bw:{region:'Teselia',versions:[20,21],boxes:24,dex:649,console:'DS'},b2w2:{region:'Teselia',versions:[22,23],boxes:24,dex:649,console:'DS'},swsh:{region:'Galar',versions:[44,45],boxes:32,dex:898,console:'Switch'},bdsp:{region:'Sinnoh',versions:[48,49],boxes:40,dex:493,console:'Switch'}});
const GEN6_GAMES=Object.freeze(Object.keys(GAME_FAMILIES).filter(game=>['xy','oras'].includes(GAME_FAMILIES[game])));
const gameFamily=game=>Object.prototype.hasOwnProperty.call(GAME_FAMILIES,game)?GAME_FAMILIES[game]:null;
const familyInfo=game=>FAMILY_INFO[gameFamily(game)]||FAMILY_INFO.usum;
const spriteId=value=>{const n=Number(value);return Number.isInteger(n)&&n>0?n:0};
// End shared helpers.
async function getJSON(url,options){
  const response=await fetch(url,options);
  if(!response.ok)throw Error('Respuesta '+response.status+' de '+url);
  return response.json();
}
// One delegated fallback for every sprite: local file -> PokeAPI -> number (or Poké Ball).
const SPRITE_REMOTE='https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/';
function spriteFallback(event){
  const img=event.target;
  if(!img||img.tagName!=='IMG'||!img.dataset)return;
  // Item icons have no fallback chain: a missing icon just disappears, the item name stays.
  if(img.dataset.itemIcon!==undefined){img.hidden=true;return;}
  if(img.dataset.fallback===undefined)return;
  const id=Number(img.dataset.fallback);
  if(!img.dataset.remote&&Number.isInteger(id)&&id>0){img.dataset.remote='1';img.src=SPRITE_REMOTE+id+'.png';return;}
  if(img.dataset.fallbackDone)return;
  img.dataset.fallbackDone='1';
  if(img.dataset.fallbackFinal==='ball'){img.src='/app-icon.png';img.classList.add('living-dex-ball');return;}
  img.hidden=true;const next=img.nextElementSibling;if(next)next.hidden=false;
}
document.addEventListener('error',spriteFallback,true);
// Live regions announce only real changes, not every websocket frame.
function setText(node,text){if(node.textContent!==text)node.textContent=text}
function normalize(v){return String(v).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase()}
// Shared UI state. Classic scripts share these top-level bindings in load order.
let routeGame='';
let state=null,localState=null,companionView=false,token=null,selected=null,boxSignature='',socket,miniSignature='',placeSignature='',detailSignature='',routeCatalog=[],detailPokemon=null,moveRequest=0,analysisData=null,analysisSignature='',analysisTeamSignature='',deadSignature='';
