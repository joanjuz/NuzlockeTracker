'use strict';
// OBS editor: the settings form, how it is read, filled and saved, and its messages.
// The editor/*.js files share one global scope, like web/app/; overlay-editor.js starts them.
const ALERT_KINDS=['capture','death','stage'];
const alertFields=(...names)=>ALERT_KINDS.flatMap(kind=>names.map(name=>'alert_'+kind+'_'+name));
const ALERT_NUMBERS=alertFields('sprite_scale','speed','effect_ms','seconds','bg_opacity','volume'),ALERT_CHECKS=alertFields('gray','sound');
const $=id=>document.getElementById(id), fields=[
  'frame_enabled','frame_color','frame_width','frame_radius',
  'frame_names_height','frame_items_height','frame_info_height','graveyard_layout','graveyard_gap',
  'direction','gap','slot_width','sprite_size','name_size','name_color',
  'name_weight','font','font_file','name_outline','hp_height','hp_radius',
  'hp_background','hp_border','hp_border_width','hp_good','hp_mid','hp_low',
  'hp_low_threshold','hp_mid_threshold','hp_label','hp_text_color','hp_text_size',
  'hp_style','hp_reverse','hp_glow','show_empty','hp_custom_fill','hp_custom_frame',
  'counter_mode','counter_total','counter_lost','counter_icon_size','counter_in_composition','counter_custom_icon',
  'render_scale','sprite_scaling','sprite_shadow','sprite_padding','hp_animation_ms',
  'items_in_composition','item_size','item_color','item_display','item_icon_size',
  'sprite_set','graveyard_max','graveyard_columns','graveyard_sprite_size','graveyard_order',
  'graveyard_title','graveyard_show_name','graveyard_show_species','graveyard_show_level','graveyard_show_route',
  'death_style','death_animation','slot_frame',
  'info_in_composition','info_size','info_show_level','info_show_types','info_show_shiny','info_show_gender',
  'stats_show_captures','stats_show_deaths','stats_show_alive','stats_show_missed','stats_direction','stats_size',
  'battle_size','battle_show_mine','battle_show_sprite','battle_show_types','battle_show_hp','battle_show_moves',
  'alerts_show_captures','alerts_show_deaths','alerts_show_stages','alerts_seconds','alerts_size',
  'alerts_text_color','alerts_font_file','alerts_outline','alerts_outline_color',...ALERT_NUMBERS,...ALERT_CHECKS,
  ...alertFields('style','image','text_pos','align','valign','enter','effect','exit','title','line1','line2','color','bg'),
];
const numberFields=new Set(['frame_width','frame_radius','frame_names_height','frame_items_height','frame_info_height','graveyard_gap','gap','slot_width','sprite_size','name_size','name_weight','hp_height',
  'hp_radius','hp_border_width','hp_low_threshold','hp_mid_threshold','hp_text_size',
  'render_scale','sprite_padding','hp_animation_ms','counter_total','counter_icon_size','item_size','item_icon_size',
  'graveyard_max','graveyard_columns','graveyard_sprite_size','info_size','stats_size','battle_size','alerts_seconds','alerts_size',...ALERT_NUMBERS]);
const checkFields=new Set(['frame_enabled','hp_reverse','hp_glow','show_empty','hp_custom_fill','hp_custom_frame','sprite_shadow','counter_in_composition','counter_custom_icon','items_in_composition',
  'graveyard_title','graveyard_show_name','graveyard_show_species','graveyard_show_level','graveyard_show_route',
  'slot_frame','info_in_composition','info_show_level','info_show_types','info_show_shiny','info_show_gender',
  'stats_show_captures','stats_show_deaths','stats_show_alive','stats_show_missed','battle_show_mine','battle_show_sprite','battle_show_types','battle_show_hp','battle_show_moves','alerts_show_captures','alerts_show_deaths','alerts_show_stages','alerts_outline',...ALERT_CHECKS]);
// OBS sources drawn once for the whole team: a slot number does not apply.
const SINGLE_LAYERS=new Set(['counter','graveyard','stats','alerts','battle']);
const LINKS=[['Composición','all'],['Sprites','sprites'],['Motes','names'],['Vida','hp'],['Objetos','items'],
  ['Datos','info'],['Muertes / vidas','counter'],['Cementerio','graveyard'],['Estadísticas','stats'],['Avisos','alerts'],['Combate','battle']];
const status=$('status');
let token='',pending=null,defaultConfig=null,loading=true;
let shared={enabled:false,ip:'',port:null,base_url:''},lastEdited=null,publicParty=[];
function localMessage(control,text,problem=false){
  if(!control)return;
  const id='message-'+control.id;
  let message=$(id);
  if(!message){
    message=document.createElement('p');message.id=id;message.className='control-status';
    message.setAttribute('role','status');message.setAttribute('aria-live','polite');
    const anchor=control.closest('label')||control;
    anchor.insertAdjacentElement('afterend',message);
    const described=control.getAttribute('aria-describedby')||'';
    control.setAttribute('aria-describedby',(described+' '+id).trim());
  }
  message.textContent=text;message.dataset.error=String(problem);
  if(problem&&control.matches('input,select'))control.setAttribute('aria-invalid','true');
  else control.removeAttribute('aria-invalid');
}
function say(text,problem=false,control=null){
  status.textContent=text;status.dataset.error=String(problem);
  if(control)localMessage(control,text,problem);
}
function read(){
  const out={};
  for(const key of fields) {
    const control=$(key);
    out[key]=checkFields.has(key)?control.checked:
      numberFields.has(key)?Number(control.value):control.value;
  }
  out.order=$('order').value.split(',');
  return out;
}
function fill(settings){
  loading=true;
  for(const key of fields){
    // A key the server did not send keeps the control's own default value.
    const input=$(key);if(!input||!(key in settings))continue;
    if(checkFields.has(key))input.checked=settings[key];
    else input.value=settings[key];
    const output=document.querySelector('[data-for="'+key+'"]');
    if(output)output.textContent=String(settings[key]);
  }
  $('order').value=settings.order.join(',');
  loading=false;sourceDimensions();scheduleHeight();
}
async function post(endpoint,payload){
  const response=await fetch(endpoint,{method:'POST',headers:{'X-Tracker-Token':token,
    'Content-Type':'application/json'},body:JSON.stringify(payload)});
  const data=await response.json();
  if(!response.ok)throw new Error(data.error||'No se pudo guardar');
  return data;
}
// Serialize saves: two overlapping POSTs could land out of order and leave
// the older configuration stored. A request made while one is in flight is
// coalesced and sent with the latest values once the previous one finishes.
// `queue` resolves only after the values current at call time are stored,
// and a coalesced save reports on the control edited last.
let queue=null,queuedControl=null;
function save(control=lastEdited||$('save')){
  if(loading)return Promise.resolve();
  queuedControl=control;
  if(queue)return queue;
  queue=(async()=>{
    let result=null;
    while(queuedControl){
      const target=queuedControl;queuedControl=null;
      result=await saveNow(target);
    }
    // Same synchronous step as the loop check: no call can slip in between.
    queue=null;
    return result;
  })();
  return queue;
}
async function saveNow(control){
  try{
    const saved=await post('/api/overlay/settings',read());
    say('Personalización guardada');
    if($('message-'+control.id))localMessage(control,'Personalización guardada');
    $('save-status').textContent='Personalización guardada';sourceDimensions();
    return saved;
  }catch(error){say(error.message,true,control);$('save-status').textContent=error.message;return null;}
}
$('save').onclick=()=>save($('save'));
$('reset').onclick=()=>{if(!defaultConfig)return;fill(defaultConfig);save()};
for(const control of [...document.querySelectorAll('.controls input,.controls select'),$('order')]){
  control.addEventListener('input',()=>{
    const output=document.querySelector('[data-for="'+control.id+'"]');
    if(output)output.textContent=control.value;
    if(loading||control.type==='file')return;
    lastEdited=control;sourceDimensions();
    clearTimeout(pending);pending=setTimeout(save,350);
  });
}
