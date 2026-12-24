'use strict';
// OBS editor: one group of settings at a time, with the preview always above.
const editorTabs=[...document.querySelectorAll('[role="tab"]')];
const LAST_TAB='progressive-obs-tab';
function showLayer(layer){
  if(!layer||$('preview-layer').value===layer)return;
  $('preview-layer').value=layer;sourceDimensions();
}
function openTab(tab,preview=true){
  for(const other of editorTabs){
    const active=other===tab;
    other.setAttribute('aria-selected',String(active));other.tabIndex=active?0:-1;
    $(other.getAttribute('aria-controls')).hidden=!active;
  }
  if(preview)showLayer(tab.dataset.layer);
  try{localStorage.setItem(LAST_TAB,tab.id)}catch(_){}
  scheduleHeight();
}
for(const [index,tab] of editorTabs.entries()){
  tab.onclick=()=>openTab(tab);
  tab.onkeydown=event=>{
    const last=editorTabs.length-1;
    const next={ArrowRight:index===last?0:index+1,ArrowLeft:index?index-1:last,Home:0,End:last}[event.key];
    if(next===undefined)return;
    event.preventDefault();editorTabs[next].focus();openTab(editorTabs[next]);
  };
}
// The preview shows the source of the section being edited.
for(const section of document.querySelectorAll('.group [data-layer]'))
  section.addEventListener('focusin',()=>showLayer(section.dataset.layer));
if(editorTabs.length){
  let last=null;
  try{last=localStorage.getItem(LAST_TAB)}catch(_){}
  // Without redrawing: the settings are not loaded yet.
  const first=editorTabs.find(tab=>tab.id===last)||editorTabs[0];
  $('preview-layer').value=first.dataset.layer;openTab(first,false);
}
