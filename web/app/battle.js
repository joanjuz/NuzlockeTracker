'use strict';
// «Combate» tab: who is fighting and the moves the rival has already used.
let battleSignature='',battleLearnsetKey='';
// Text of the first line of the tab; the only live region, so only real news are announced.
function battleStatus(battle){
  if(!battle)return 'Cuando empiece un combate verás aquí a los dos Pokémon y los movimientos que use el rival.';
  const last=list(battle.log).at(-1);
  if(!battle.open)return 'Último combate. Se conserva hasta que empiece otro o cierres el tracker.';
  if(!last)return 'Combate en curso. Aún no se ha usado ningún movimiento.';
  return `${last.side==='rival'?'Rival: ':''}${last.species} usó ${last.move?.name}.`;
}
// Damage of a move against the Pokémon in front, with the current type table.
function battleEffect(move,from,to){
  if(!move||!move.type||move.category==='Estado'||!analysisData?.chart||!to)return null;
  return TypeAnalysis.offensive(analysisData.chart,move,from||{},list(to.types),false);
}
function battleEffectTag(value){
  if(value===null||value===1)return '';
  const text=value===0?'No le afecta':value>1?'Muy eficaz':'Poco eficaz';
  return `<span class="battle-effect ${value===0?'none':value>1?'high':'low'}">${text} · ${multiplier(value)}</span>`;
}
function battleType(name){
  return `<span class="type-tag type-${normalize(name||'').replace(/[^a-z]/g,'')}">${esc(name)}</span>`;
}
function battleMove(move,from,to,note){
  return `<li><button type="button" data-battle-move="${num(move.id)}"><strong>${esc(move.name)}</strong>`
    +(move.type?battleType(move.type):'')
    +battleEffectTag(battleEffect(move,from,to))
    +`<small>${note}</small></button></li>`;
}
function battleUses(uses){return uses>1?num(uses)+' usos':uses===1?'1 uso':'Usado antes de abrir el tracker'}
function battleStages(p){
  const rows=Object.entries(p.stages||{}).filter(([,value])=>Number.isInteger(value)&&value);
  return rows.length?`<p class="battle-stages">${rows.map(([key,value])=>`<span>${esc(key)} ${value>0?'+':'−'}${Math.abs(value)}</span>`).join('')}</p>`:'';
}
function battleHeader(p,name,hpText,percent){
  const id=spriteId(p.species_id);
  return `<div class="battle-who"><img src="/sprites/${id}.png" data-fallback="${id}" alt=""><div class="sprite-fallback" hidden>${num(p.species_id)}</div>`
    +`<div><h3>${esc(name)}</h3><p>${name===p.species?'':esc(p.species)+' · '}Nivel ${num(p.level)}</p><p class="battle-types">${list(p.types).map(battleType).join('')}</p></div></div>`
    +`<div class="hp-label"><span>PS</span><span>${hpText}</span></div><div class="hp-track"><span style="width:${percent}%"></span></div>`
    +battleStages(p);
}
function battleMine(p,rival){
  if(!p)return '<h2>Tu Pokémon</h2><p class="reference-note">Aparecerá cuando use su primer movimiento: en este juego no se sabe antes cuál está en el campo.</p>';
  const member=list(state.party).find(x=>x&&x.encryption_constant===p.identity);
  return '<h2>Tu Pokémon</h2>'+battleHeader(p,member?.nickname||p.species,`${num(p.hp)} / ${num(p.max_hp)}`,hpPercent(p))
    +`<ul class="battle-moves">${list(p.moves).map(m=>battleMove(m,p,rival,num(m.pp)+' PP')).join('')}</ul>`;
}
function battleRival(p,mine){
  if(!p)return '<h2>Rival</h2><p class="reference-note">Aparecerá cuando use su primer movimiento.</p>';
  const moves=list(p.moves);
  return '<h2>Rival</h2>'+battleHeader(p,p.species,num(p.hp_percent)+' %',Math.max(0,Math.min(100,Number(p.hp_percent)||0)))
    +(moves.length?`<ul class="battle-moves">${moves.map(m=>battleMove(m,p,mine,battleUses(m.uses))).join('')}</ul>`
      :'<p class="battle-none">Aún no ha usado ningún movimiento.</p>')
    +(moves.length<4?`<p class="reference-note">${moves.length?`${num(moves.length)} vistos; puede tener hasta 4.`:'Puede tener hasta 4.'}</p>`:'');
}
function battleOthers(rows,mine){
  if(!rows.length)return '';
  return '<h2>Otros Pokémon del rival</h2><ul class="battle-others">'+rows.map(p=>{
    const id=spriteId(p.species_id);
    return `<li><img src="/sprites/${id}.png" data-fallback="${id}" alt=""><span class="sprite-fallback" hidden>${num(p.species_id)}</span>`
      +`<div><strong>${esc(p.species)}</strong> <small>Nivel ${num(p.level)} · ${p.hp_percent===0?'Debilitado':num(p.hp_percent)+' % de PS'}</small>`
      +`<ul class="battle-moves">${list(p.moves).map(m=>battleMove(m,p,mine,battleUses(m.uses))).join('')||'<li class="battle-none">Sin movimientos vistos.</li>'}</ul></div></li>`;
  }).join('')+'</ul>';
}
// What this rival (or one with the same Pokémon) showed in an earlier battle of the run.
function battleEarlier(earlier,mine,rival){
  if(!earlier)return '';
  const date=new Date(earlier.at),when=Number.isNaN(date.getTime())?'':' · '+date.toLocaleDateString('es',{day:'numeric',month:'short',year:'numeric'});
  const fighting=p=>rival.some(x=>x.species_id===p.species_id&&x.form===p.form&&x.level===p.level);
  const rows=[...list(earlier.pokemon)].sort((a,b)=>fighting(b)-fighting(a));
  return `<h2>Visto en un combate anterior${esc(when)}</h2><p class="reference-note">Coinciden la especie y el nivel; podría ser otro rival.</p><ul class="battle-others">`+rows.map(p=>{
    const id=spriteId(p.species_id);
    return `<li><img src="/sprites/${id}.png" data-fallback="${id}" alt=""><span class="sprite-fallback" hidden>${num(p.species_id)}</span>`
      +`<div><strong>${esc(p.species)}</strong> <small>Nivel ${num(p.level)}</small>`
      +`<ul class="battle-moves">${list(p.moves).map(m=>battleMove(m,null,mine,'Ya lo usó')).join('')||'<li class="battle-none">No llegó a usar ningún movimiento.</li>'}</ul></div></li>`;
  }).join('')+'</ul>';
}
function battleLogHtml(log){
  if(!log.length)return '';
  return '<h2>Movimientos usados</h2><ol class="battle-log">'+[...log].reverse().map(line=>
    `<li value="${num(line.number)}" class="${line.side==='rival'?'rival':'mine'}"><span>${line.side==='rival'?'Rival':'Tú'}</span><strong>${esc(line.species)}</strong> usó ${esc(line.move?.name)}</li>`).join('')+'</ol>';
}
function renderBattle(){
  const battle=state.battle||null;
  setText($('battle-status'),battleStatus(battle));
  $('battle-unverified').hidden=!battle||battle.verified!==false;
  const signature=JSON.stringify([battle,state.game,Boolean(analysisData),list(state.party).map(p=>p&&[p.encryption_constant,p.nickname])]);
  if(signature===battleSignature)return;
  battleSignature=signature;
  const panel=$('battle-panel'),focused=panel.contains(document.activeElement)?document.activeElement?.getAttribute?.('data-battle-move'):null;
  const mine=list(battle?.mine),rival=list(battle?.rival);
  $('battle-field').hidden=!battle;
  $('battle-mine').innerHTML=battle?battleMine(mine[0],rival[0])+mine.slice(1).map(p=>battleMine(p,rival[0]).replace('<h2>Tu Pokémon</h2>','<hr>')).join(''):'';
  $('battle-rival').innerHTML=battle?battleRival(rival[0],mine[0])+rival.slice(1).map(p=>battleRival(p,mine[0]).replace('<h2>Rival</h2>','<hr>')).join(''):'';
  $('battle-others').innerHTML=battleOthers(list(battle?.others),mine[0]);
  $('battle-earlier').innerHTML=battleEarlier(battle?.earlier,mine[0],rival);
  $('battle-log').innerHTML=battleLogHtml(list(battle?.log));
  $('battle-learnset').hidden=!rival[0];
  renderBattleLearnset(rival[0]);
  if(focused!==null&&focused!==undefined)panel.querySelector(`[data-battle-move="${focused}"]`)?.focus({preventScroll:true});
}
// Moves the rival's species learns by level: asked for only when the list is opened.
async function renderBattleLearnset(p=state?.battle?.rival?.[0]){
  const box=$('battle-learnset-list');
  if(!p||!$('battle-learnset').open)return;
  const rival={species_id:p.species_id,form:p.form,level:p.level,moves:[]},url=learnsetUrl(rival);
  const key=[url,state.game,state.rom_data?.active].join('|');
  if(key===battleLearnsetKey)return;
  battleLearnsetKey=key;
  box.innerHTML='<p class="reference-note">Cargando…</p>';
  try{
    const data=await getJSON(url);
    if(key===battleLearnsetKey)box.innerHTML=learnsetHtml(rival,data);
  }catch(error){
    if(key===battleLearnsetKey){battleLearnsetKey='';box.innerHTML='<p class="reference-note">No se pudieron cargar los movimientos por nivel.</p>';}
  }
}
// The mark in the navigation bar: there is a battle going on.
function renderBattleMark(){$('battle-live').hidden=companionView||!state.battle?.open}
$('battle-learnset').addEventListener('toggle',()=>renderBattleLearnset());
$('battle-panel').addEventListener('click',event=>{
  const button=event.target.closest('[data-battle-move],[data-learned-move]');
  if(button)openMoveSheet(Number(button.dataset.battleMove||button.dataset.learnedMove));
});
