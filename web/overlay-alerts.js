'use strict';
// «Avisos» layer of the OBS overlay (loaded before overlay.js, which draws the rest).
// `mk` and `graveImage` are the ones of overlay.js; refreshSettings() asks for the settings on the next poll.
const createOverlayAlerts=({args,mk,graveImage,refreshSettings})=>{
  // Alerts: one at a time, only for what happens while this source is open.
  // ?sample=1 (editor preview) repeats an example instead, or only the kind in ?kind=.
  const ALERT_OPTIONS={capture:'alerts_show_captures',death:'alerts_show_deaths',stage:'alerts_show_stages'};
  const ALERT_TITLES={capture:'¡Nueva captura!',death:'Ha caído',stage:'Nueva etapa'};
  const isKind=kind=>Object.prototype.hasOwnProperty.call(ALERT_OPTIONS,kind);
  const isAlert=e=>e&&typeof e.id==='string'&&isKind(e.kind);
  const sampling=args.get('sample')==='1';
  const sampleKinds=isKind(args.get('kind'))?[args.get('kind')]:Object.keys(ALERT_OPTIONS);
  const seenAlerts=new Set(), alertQueue=[];
  let settings={}, lastConfig='', shownAlert='';
  let alertsReady=false, alertUntil=0, sampleIndex=0, alertCount=0, alertAudio=null, alertConfig='', alertSample=false;
  const alertSetting=(kind,name,other)=>settings['alert_'+kind+'_'+name]??other;
  // Examples use real pictures: a fallen Pokémon for deaths, the team otherwise, and
  // a bundled one when the run is still empty.
  function sampleAlert(kind,state,test){
    if(kind==='stage')return {id:'ejemplo',kind,name:'Primer gimnasio',cap:20,test};
    const fallen=kind==='death'&&Array.isArray(state.graveyard)?state.graveyard[0]:null;
    if(fallen?.image_rev)return {...fallen,id:'ejemplo',kind,test};
    const mon=(state.party||[]).find(p=>p?.present&&!p.dead)||{};
    const format=['png','gif','webp'].includes(mon.image_format)?mon.image_format:'png';
    return {id:'ejemplo',kind,nickname:mon.nickname||'Ejemplo',species:mon.nickname?'':'Gengar',level:mon.level||24,route:'Ruta 1',test,
      src:mon.slot?'/overlay/media/pokemon_'+mon.slot+'.'+format+'?v='+encodeURIComponent(mon.image_rev||'0'):'/overlay/example.png'};
  }
  function alertText(event,template){
    const nick=String(event.nickname||event.species||''),species=String(event.species||'');
    const level=Number.isInteger(event.level)?String(event.level):'',route=String(event.route||'');
    const values={mote:nick,especie:species||nick,nivel:level,ruta:route,etapa:String(event.name||''),
      limite:Number.isInteger(event.cap)?String(event.cap):'',
      nombre:species&&species!==nick?nick+' · '+species:nick,
      detalle:[level&&'Nv. '+level,route].filter(Boolean).join(' · ')};
    return String(template).replace(/\{([a-z0-9]+)\}/g,(whole,key)=>Object.prototype.hasOwnProperty.call(values,key)?values[key]:whole).trim();
  }
  const alertFile=(kind,part)=>{
    const version=(settings.alert_media_versions||{})[kind+'_'+part];
    return version?'/overlay/alert-media/'+kind+'/'+part+'?v='+encodeURIComponent(version):'';
  };
  const withOpacity=(hex,percent)=>/^#[0-9a-f]{6}$/i.test(hex)
    ?'rgba('+[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)).join(',')+','+percent/100+')':'transparent';
  function alertPicture(event,mode){
    if(mode==='custom'){
      const src=alertFile(event.kind,'image');if(!src)return null;
      const img=mk('img','alert-own');img.alt='';img.draggable=false;img.src=src;return img;
    }
    if(mode==='none')return null;
    if(event.image_rev)return graveImage(event,20,500);
    if(!event.src)return null;
    const img=mk('img','grave-sprite');img.alt='';img.draggable=false;img.src=event.src;return img;
  }
  function playAlert(kind){
    if(alertAudio){alertAudio.pause();alertAudio=null;}
    const src=alertFile(kind,'sound');
    if(!src||!alertSetting(kind,'sound',false)||typeof Audio==='undefined')return;
    alertAudio=new Audio(src);alertAudio.volume=Math.min(1,Math.max(0,alertSetting(kind,'volume',80)/100));
    alertAudio.play()?.catch?.(()=>{});  // The browser may block it until the page is clicked.
  }
  function showAlert(group,event,total){
    group.replaceChildren();
    const kind=event.kind,get=(name,other)=>alertSetting(kind,name,other);
    const card=mk('div','alert alert-'+kind,group),box=OverlayLayout.measure(settings).alertBoxes[kind];
    const speed=get('speed',350),mode=get('image',kind==='stage'?'none':'pokemon'),effect=get('effect','none');
    const own=mode==='behind'?alertFile(kind,'image'):'',background=withOpacity(get('bg','#14181f'),get('bg_opacity',85));
    Object.assign(card.dataset,{style:get('style','card'),align:get('align','center'),valign:get('valign','center'),
      text:get('text_pos','below'),enter:get('enter','slide'),effect,gray:String(Boolean(get('gray',kind==='death'))&&effect!=='gray')});
    const vars={'--alert':get('color','#5de09a'),'--alert-width':box.width+'px','--alert-height':box.height+'px','--alert-media':box.media+'px',
      '--alert-speed':speed+'ms','--alert-effect':get('effect_ms',1200)+'ms',
      '--alert-back':own?'url("'+own+'") center/cover no-repeat,'+background:background};
    for(const [key,value] of Object.entries(vars))card.style.setProperty(key,value);
    const picture=alertPicture(event,mode);
    if(picture)mk('div','alert-media',card).append(picture);
    const text=mk('div','alert-text',card),title=get('title',ALERT_TITLES[kind]);
    const lines=[['alert-title',event.egg&&kind==='capture'&&title===ALERT_TITLES.capture?'¡Nuevo huevo!':title],
      ['alert-name',get('line1',kind==='stage'?'{etapa}':'{nombre}')],
      ['alert-detail',get('line2',kind==='stage'?'Límite de nivel {limite}':'{detalle}')]];
    for(const [cls,template] of lines){
      const shown=alertText(event,template);
      if(shown)mk('span',cls,text).textContent=shown;
    }
    if(!text.children.length)text.hidden=true;
    // The exit animation ends exactly when the alert does.
    const turn=++alertCount,exit=get('exit','none');
    if(exit!=='none')setTimeout(()=>{if(turn===alertCount)card.dataset.exit=exit;},Math.max(0,total-speed));
    if(!sampling||event.test)playAlert(kind);
  }
  function clearAlert(group){shownAlert='';alertCount++;group.replaceChildren();}
  function startAlert(group,event,now){
    const total=(alertSetting(event.kind,'seconds',0)||settings.alerts_seconds||6)*1000;
    shownAlert=event.id;alertUntil=now+total;alertConfig=lastConfig;alertSample=sampling&&!event.test;
    showAlert(group,event,total);
  }
  function draw(state,group,current){
    ({settings,config:lastConfig}=current);
    if(!group)return;
    const now=Date.now();
    let test=null;
    for(const event of (Array.isArray(state.events)?state.events:[]).filter(isAlert)){
      if(seenAlerts.has(event.id))continue;
      if(event.test){
        // First read the look that was just saved, then show the test at once.
        if(!seenAlerts.has('*'+event.id)){seenAlerts.add('*'+event.id);refreshSettings();continue;}
        test=event;
      }
      seenAlerts.add(event.id);
      if(!event.test&&alertsReady&&!sampling)alertQueue.push(event);
    }
    alertsReady=true;
    if(test){startAlert(group,sampleAlert(test.kind,state,true),now);return;}
    // The preview starts again when its look changes.
    if(shownAlert&&now<alertUntil&&!(alertSample&&alertConfig!==lastConfig))return;
    const wanted=e=>settings[ALERT_OPTIONS[e.kind]]!==false;
    let next=alertQueue.shift();
    while(next&&!wanted(next))next=alertQueue.shift();
    if(sampling){
      const kinds=sampleKinds.length===1?sampleKinds:sampleKinds.filter(kind=>wanted({kind}));
      // A short pause shows how the alert leaves.
      if(shownAlert&&now>=alertUntil&&kinds.length){clearAlert(group);return;}
      next=kinds.length?sampleAlert(kinds[sampleIndex++%kinds.length],state,false):null;
    }
    if(!next){if(shownAlert)clearAlert(group);return;}
    startAlert(group,next,now);
  }
  // The layer was drawn again from scratch: nothing is on screen.
  return {draw,reset(){shownAlert='';}};
};
