'use strict';
// The page and the Python profiles must describe the same games.
const assert=require('node:assert/strict'),vm=require('node:vm'),{execFileSync}=require('node:child_process');
const {loadShared,read}=require('./ui_shared.js');
const profiles=JSON.parse(execFileSync(process.platform==='win32'?'python':'python3',['-c',
  'import json;from tracker.profiles import PROFILES;print(json.dumps({n:[p.family,p.box_count,p.max_species] for n,p in PROFILES.items()}))'],
  {cwd:require('node:path').join(__dirname,'..'),encoding:'utf8'}));
const ctx=vm.createContext({});loadShared(ctx,['GAME_FAMILIES','GEN6_GAMES','gameFamily','FAMILY_INFO','familyInfo']);
const select=read('index.html').match(/<select id="game">(.*?)<\/select>/s)[1];
assert.deepEqual([...select.matchAll(/<option>([^<]+)/g)].map(m=>m[1]).sort(),Object.keys(profiles).sort());
for(const [game,[family,boxes,dex]] of Object.entries(profiles)){
  const info=vm.runInContext('familyInfo('+JSON.stringify(game)+')',ctx);
  assert.deepEqual([info.boxes,info.dex,info.console||'3DS'],[boxes,dex,{'3ds':'3DS',ds:'DS',switch:'Switch'}[family]],game);
}
assert.equal(vm.runInContext('GEN6_GAMES.length',ctx),4);
console.log('Juegos, cajas y Pokédex iguales en la página y en los perfiles');
