'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const app=require('./ui_shared.js').source;
const html=fs.readFileSync(path.join(__dirname,'../web/index.html'),'utf8');
const process=fs.readFileSync(path.join(__dirname,'../tracker/process_memory.py'),'utf8');
const service=['connection','polling','polling_gen6','core'].map(name=>fs.readFileSync(path.join(__dirname,'../tracker/service/'+name+'.py'),'utf8')).join('\n');
for(const game of ['Pokémon X 1.0','Pokémon Y 1.0','Omega Ruby 1.0','Alpha Sapphire 1.0']){
 assert.ok(html.includes('<option>'+game+'</option>'),'Falta '+game);
 assert.ok(app.includes(game),'No hay selección para '+game);
}
assert.match(html,/id="places-heading"/);
assert.match(html,/id="game-region"/);
assert.doesNotMatch(html,/id="refresh-boxes"/);
assert.doesNotMatch(app,/refresh-boxes/);
assert.match(html,/Mostrar todas las cajas leídas/);
assert.match(app,/regi[oó]n|const region=gen6/);
assert.match(app,/const \{versions\}=familyInfo\(state\.game\)/);
assert.match(app,/\$\('box'\)\.options\[i\]\.hidden=.*i>=totalBoxes/);
assert.match(app,/cajas PK6 verificadas/);
assert.match(app,/\$\('open-companion'\)\.disabled=gen6/);
assert.match(service,/self\.profile\.generation==6/);
assert.match(service,/box_verified=False/);
assert.match(service,/max_species=721/);
assert.match(process,/generation==6/);
assert.match(process,/start_addr,end_addr=/);
console.log('Gen6: XY ORAS, 31 cajas automáticas, regiones y Soul Link sin activar');
