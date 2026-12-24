'use strict';
// «Combate» layer of the OBS overlay (loaded before overlay.js, which draws the rest).
// Transparent outside a battle. `mk`, `graveImage` and `typeSlug` are the ones of overlay.js.
const createOverlayBattle=({args,mk,graveImage,typeSlug})=>{
  const SAMPLE={mine:[{name:'Tu Pokémon',level:50,types:['Fantasma','Veneno'],hp_percent:80,moves:[{name:'Bola Sombra',type:'Fantasma'}]}],
    rival:[{name:'Rival',level:52,types:['Fantasma','Veneno'],hp_percent:45,
      moves:[{name:'Rayo',type:'Eléctrico'},{name:'Bomba Lodo',type:'Veneno'},{name:'Hipnosis',type:'Psíquico'}]}]};
  const percent=value=>Math.min(100,Math.max(0,Number(value)||0));
  function picture(p){
    if(p.image_rev)return graveImage(p,20,500);
    const img=mk('img','grave-sprite');img.alt='';img.draggable=false;img.src='/overlay/example.png';return img;
  }
  // The picture stays between readings: only a different Pokémon asks for it again.
  function drawSide(group,kind,list,settings){
    let side=group.children[kind==='rival'?0:1];
    const identity=JSON.stringify([kind,list.map(p=>[p.image_rev,p.name]),settings.battle_show_sprite,settings.sprite_set||'']);
    if(side.dataset.identity!==identity){
      side.dataset.identity=identity;side.dataset.count=String(list.length);side.replaceChildren();
      for(const p of list){
        const card=mk('article','battle-mon',side);
        if(settings.battle_show_sprite!==false)mk('div','battle-picture',card).append(picture(p));
        mk('div','battle-data',card);
      }
    }
    list.forEach((p,index)=>{
      const box=side.children[index].lastElementChild,signature=JSON.stringify([p,settings.battle_show_types,settings.battle_show_hp,settings.battle_show_moves]);
      if(box.dataset.signature===signature)return;
      box.dataset.signature=signature;box.replaceChildren();
      const head=mk('div','battle-head',box);
      mk('strong','battle-name',head).textContent=p.name||'';
      if(Number.isInteger(p.level))mk('span','battle-level',head).textContent='Nv. '+p.level;
      if(settings.battle_show_types!==false){
        const types=mk('div','battle-types',box);
        for(const type of p.types||[])mk('span','info-type type-'+typeSlug(type),types).textContent=type;
      }
      if(settings.battle_show_hp!==false){
        const value=percent(p.hp_percent),fill=mk('div','battle-hp-fill',mk('div','battle-hp',box));
        fill.style.width=value+'%';
        fill.style.backgroundColor=value<=settings.hp_low_threshold?settings.hp_low:value<=settings.hp_mid_threshold?settings.hp_mid:settings.hp_good;
      }
      if(settings.battle_show_moves!==false){
        const moves=mk('div','battle-moves',box);
        for(const move of p.moves||[])mk('span','battle-move type-'+typeSlug(move.type||''),moves).textContent=move.name;
      }
    });
  }
  function draw(state,group,settings){
    if(!group)return;
    const battle=state.battle||(args.get('sample')==='1'?SAMPLE:null);
    while(group.children.length<2)mk('div','battle-team',group);
    drawSide(group,'rival',battle?.rival||[],settings);
    drawSide(group,'mine',settings.battle_show_mine&&battle?.mine||[],settings);
  }
  return {draw};
};
