'use strict';
// Adventure summary: one image to share, and two adventures side by side.
const SUMMARY_WIDTH=1200, SUMMARY_FALLEN=24;
const SUMMARY_FONT='Oxanium, "Segoe UI", sans-serif';
let summaryRuns=[],summaryDraw=0;
const summaryDate=value=>{const date=new Date(value??NaN);return Number.isNaN(date.getTime())?null:date};
const summaryDay=value=>summaryDate(value)?.toLocaleDateString('es',{day:'numeric',month:'long',year:'numeric'})||'';
// Calendar days, both ends included: a run started and finished today lasts 1 day.
function summaryDays(run){
  const from=summaryDate(run?.start?.at),to=summaryDate(run?.last_at);
  if(!from||!to||to<from)return null;
  const day=date=>Date.UTC(date.getFullYear(),date.getMonth(),date.getDate());
  return Math.round((day(to)-day(from))/86400000)+1;
}
const summaryCount=(n,one,many)=>n+' '+(n===1?one:many);
function summaryPeriod(run){
  const from=summaryDay(run?.start?.at),to=summaryDay(run?.last_at),days=summaryDays(run);
  if(!from)return '';
  const label=run.start.exact?'Desde el ':'Registrada desde el ';
  return label+from+(to&&to!==from?' hasta el '+to:'')+(days?' · '+summaryCount(days,'día','días'):'');
}
const summaryLabel=run=>run.name+' · '+run.game;
function summaryImage(id){
  return new Promise(resolve=>{
    const image=new Image(),done=value=>{clearTimeout(timer);resolve(value)};
    const timer=setTimeout(()=>done(null),6000);
    image.onload=()=>done(image);image.onerror=()=>done(null);
    image.src='/soullink/sprite/'+spriteId(id)+'.png';
  });
}
function summaryText(ctx,text,x,y,{size=24,color='#f5f5f5',weight=600,align='left',width=SUMMARY_WIDTH}={}){
  ctx.font=weight+' '+size+'px '+SUMMARY_FONT;ctx.fillStyle=color;ctx.textAlign=align;
  let shown=String(text);
  if(ctx.measureText(shown).width>width){
    while(shown.length>1&&ctx.measureText(shown+'…').width>width)shown=shown.slice(0,-1);
    shown=shown.trimEnd()+'…';
  }
  ctx.fillText(shown,x,y);
}
function summarySprite(ctx,image,x,y,size,gray){
  if(!image)return;
  ctx.save();ctx.imageSmoothingEnabled=false;
  if(gray){ctx.filter='grayscale(1)';ctx.globalAlpha=.75;}
  const scale=Math.min(size/image.width,size/image.height),w=image.width*scale,h=image.height*scale;
  ctx.drawImage(image,x+(size-w)/2,y+(size-h)/2,w,h);ctx.restore();
}
async function drawSummary(run){
  const turn=++summaryDraw,canvas=$('summary-canvas'),fallen=run.deaths.slice(-SUMMARY_FALLEN),more=run.deaths.length-fallen.length;
  const ids=[...new Set([...run.team,...fallen].map(mon=>mon.species_id))];
  const [images]=await Promise.all([Promise.all(ids.map(summaryImage)),document.fonts?.load('600 24px Oxanium').catch(()=>{})]);
  if(turn!==summaryDraw)return;  // Another adventure was chosen meanwhile.
  const sprites=new Map(ids.map((id,index)=>[id,images[index]]));
  const pad=56,inner=SUMMARY_WIDTH-pad*2,columns=8,cell=inner/columns,rows=Math.ceil(fallen.length/columns);
  const teamTop=344,fallenTop=teamTop+(run.team.length?272:24);
  canvas.width=SUMMARY_WIDTH;canvas.height=fallenTop+(fallen.length?60+rows*164+(more?36:0):56)+28;
  const ctx=canvas.getContext('2d');ctx.textBaseline='alphabetic';
  ctx.fillStyle='#101010';ctx.fillRect(0,0,canvas.width,canvas.height);
  summaryText(ctx,run.name,pad,92,{size:48,weight:700,width:inner});
  const stage=run.stage?' · '+run.stage.name+' (límite '+run.stage.cap+')':'';
  summaryText(ctx,run.game+stage,pad,134,{size:25,color:'#f05b65',width:inner});
  summaryText(ctx,summaryPeriod(run),pad,170,{size:21,color:'#aaaaaa',width:inner});
  const figures=[[run.captures,'Capturas'],[run.deaths.length,'Muertes'],[run.routes,'Rutas con captura'],[run.missed,'Rutas perdidas']];
  figures.forEach(([value,label],index)=>{
    const x=pad+index*inner/4;
    summaryText(ctx,value,x,262,{size:60,weight:700});
    summaryText(ctx,label,x,294,{size:20,color:'#aaaaaa',width:inner/4-12});
  });
  if(run.team.length){
    summaryText(ctx,'Equipo',pad,teamTop+14,{size:24,weight:700});
    run.team.forEach((mon,index)=>{
      const wide=inner/6,x=pad+index*wide,middle=x+wide/2;
      summarySprite(ctx,sprites.get(mon.species_id),middle-66,teamTop+22,132,false);
      summaryText(ctx,mon.nickname,middle,teamTop+182,{size:22,align:'center',width:wide-10});
      summaryText(ctx,mon.level?'Nv. '+mon.level:'',middle,teamTop+210,{size:19,color:'#aaaaaa',align:'center'});
    });
  }
  summaryText(ctx,run.deaths.length?'Caídos':'Sin muertes registradas',pad,fallenTop+14,{size:24,weight:700});
  fallen.forEach((mon,index)=>{
    const x=pad+index%columns*cell,y=fallenTop+30+Math.floor(index/columns)*164,middle=x+cell/2;
    summarySprite(ctx,sprites.get(mon.species_id),middle-44,y,88,true);
    summaryText(ctx,mon.nickname,middle,y+110,{size:18,align:'center',width:cell-10});
    summaryText(ctx,[mon.level?'Nv. '+mon.level:'',mon.route].filter(Boolean).join(' · '),middle,y+133,{size:14,color:'#aaaaaa',align:'center',width:cell-10});
  });
  if(more)summaryText(ctx,'Y '+summaryCount(more,'anterior','anteriores'),pad,canvas.height-34,{size:18,color:'#aaaaaa'});
  canvas.setAttribute('aria-label','Resumen de '+run.name+': '+summaryCount(run.captures,'captura','capturas')+', '+
    summaryCount(run.deaths.length,'muerte','muertes')+', '+summaryCount(run.missed,'ruta perdida','rutas perdidas')+'. '+
    (run.team.length?'Equipo: '+run.team.map(mon=>mon.nickname).join(', ')+'.':''));
}
// --- Comparison: same figures, one column per adventure.
function compareRows(run){
  const days=summaryDays(run);
  const last=run.deaths[run.deaths.length-1];
  return [['Juego',run.game],['Inicio',run.start?.at?summaryDay(run.start.at)+(run.start.exact?'':' (primer registro)'):'Sin fecha'],
    ['Último registro',summaryDay(run.last_at)||'Sin fecha'],['Duración',days?summaryCount(days,'día','días'):'Sin fecha'],
    ['Capturas',run.captures],['Rutas con captura',run.routes],['Rutas perdidas',run.missed],['Muertes',run.deaths.length],
    ['Última muerte',last?last.nickname+(last.level?' (Nv. '+last.level+')':''):'Ninguna'],
    ['Etapa vigente',run.stage?run.stage.name+' (límite '+run.stage.cap+')':'Sin etapa'],
    ['Equipo',run.team.map(mon=>mon.nickname+(mon.level?' (Nv. '+mon.level+')':'')).join(', ')||'Sin equipo guardado']];
}
function renderComparison(first,second){
  const table=$('summary-compare');table.hidden=!second;
  if(!second){table.replaceChildren();return;}
  const cell=(tag,text,scope)=>{const el=document.createElement(tag);el.textContent=text;if(scope)el.scope=scope;return el};
  const row=(...cells)=>{const el=document.createElement('tr');el.append(...cells);return el};
  const head=document.createElement('thead'),body=document.createElement('tbody'),other=compareRows(second);
  head.append(row(cell('td',''),cell('th',first.name,'col'),cell('th',second.name,'col')));
  body.append(...compareRows(first).map(([label,value],index)=>row(cell('th',label,'row'),cell('td',value),cell('td',other[index][1]))));
  table.replaceChildren(head,body);
}
// --- Dialog
const summaryRun=id=>summaryRuns.find(run=>run.id===$(id).value);
function updateSummary(redraw){
  const run=summaryRun('summary-run');if(!run)return;
  const other=$('summary-other');
  for(const option of other.options)option.disabled=option.value===run.id;
  if(other.value===run.id)other.value='';
  renderComparison(run,summaryRun('summary-other'));
  if(redraw){
    $('summary-feedback').textContent='';
    drawSummary(run).catch(()=>{$('summary-feedback').textContent='No se pudo dibujar el resumen.'});
  }
}
async function saveSummary(){
  const run=summaryRun('summary-run'),button=$('summary-save'),note=$('summary-feedback');if(!run)return;
  button.disabled=true;note.textContent='';
  try{
    await drawSummary(run);
    const canvas=$('summary-canvas');
    if(window.pywebview?.api?.save_export){
      const result=await window.pywebview.api.save_export('summary',canvas.toDataURL('image/png').split(',')[1]);
      if(result?.error)throw Error(result.error);
      note.textContent=result?.saved?'Imagen guardada: '+result.name:'No se guardó la imagen.';
      return;
    }
    const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
    if(!blob)throw Error('No se pudo crear la imagen.');
    const url=URL.createObjectURL(blob),link=document.createElement('a');
    link.href=url;link.download='resumen-aventura.png';document.body.appendChild(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
    note.textContent='Imagen descargada: resumen-aventura.png';
  }catch(error){note.textContent=error.message;}
  finally{button.disabled=false;}
}
async function openSummary(){
  try{summaryRuns=(await getJSON('/api/summary',{cache:'no-store'})).runs;}
  catch(error){$('status').textContent='No se pudo leer el resumen de la aventura.';return;}
  $('summary-run').replaceChildren(...summaryRuns.map(run=>new Option(summaryLabel(run),run.id)));
  $('summary-other').replaceChildren(new Option('Ninguna',''),...summaryRuns.map(run=>new Option(summaryLabel(run),run.id)));
  $('summary-other-row').hidden=summaryRuns.length<2;
  $('summary-dialog').showModal();updateSummary(true);
}
if($('open-summary')){
  $('open-summary').onclick=openSummary;
  $('summary-close').onclick=()=>$('summary-dialog').close();
  $('summary-run').onchange=()=>updateSummary(true);
  $('summary-other').onchange=()=>updateSummary(false);
  $('summary-save').onclick=saveSummary;
}
