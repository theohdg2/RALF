#pragma once
const char PAGE[] PROGMEM = R"HTML(
<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>RALF - Mesures</title>
<style>
:root{color-scheme:dark;--bg:#101923;--panel:#192634;--line:#34485c;--text:#edf3fa;--muted:#a9bacb;--blue:#85c1ff;--ochre:#e3b46b}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,sans-serif}
main{max-width:1080px;margin:auto;padding:28px 18px}
h1{margin:0;letter-spacing:2px;font-size:34px}
.sub,.muted{color:var(--muted)}
.sub{margin:6px 0 16px}
.cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:22px 0}
.card,.controls{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px}
.card span{font-size:14px;color:var(--muted)}
.card strong{display:block;color:var(--blue);font-size:24px;margin-top:8px;overflow-wrap:anywhere}
.controls{margin-bottom:26px}
.bar{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
button{border:1px solid var(--line);border-radius:9px;padding:12px 18px;background:#26394d;color:var(--text);font:inherit;cursor:pointer}
button:disabled{opacity:.45;cursor:default}
.primary{background:var(--ochre);color:#18212b;border-color:var(--ochre)}
.danger{background:#a82d38;border-color:#db6570;font-weight:700}
.mode{position:relative;display:inline-flex;align-items:center;gap:8px;cursor:pointer}
.mode input{position:absolute;width:1px;height:1px;opacity:0}
.mode-track{position:relative;display:grid;grid-template-columns:repeat(2,1fr);align-items:center;min-height:44px;padding:4px;border:1px solid var(--line);border-radius:999px;background:#111e2a}
.mode-track::before{content:"";position:absolute;inset:4px auto 4px 4px;width:calc(50% - 4px);border-radius:999px;background:var(--blue);transition:transform .18s ease,background .18s ease}
.mode-track span{position:relative;min-width:56px;padding:5px;text-align:center;font-size:.82rem;font-weight:750;color:var(--muted)}
.mode input:not(:checked)+.mode-track span:first-child,.mode input:checked+.mode-track span:last-child{color:#18212b}
.mode input:checked+.mode-track::before{transform:translateX(100%);background:var(--ochre)}
.mode input:focus-visible+.mode-track{outline:2px solid var(--text);outline-offset:3px}
.mode:has(input:disabled){cursor:default;opacity:.5}
.data-state{margin:8px 0;color:var(--muted)}
.data-state[data-live="true"]{color:#9de3b4}
@media(prefers-reduced-motion:reduce){.mode-track::before{transition:none}
}
#command{min-height:24px;margin:12px 0 0}
.hint{font-size:13px;line-height:1.6;color:var(--muted)}
h2{font-size:21px;margin:0}
#journal{height:470px;overflow:auto;background:#111e2a;border:1px solid var(--line);border-radius:12px;padding:14px;font:13px/1.65 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
.log{padding:7px 0;border-bottom:1px solid #26384a}
.stamp{color:var(--ochre)}
.footer{margin-top:14px;display:flex;gap:12px}
.good{color:#9de3b4}
.bad{color:#ffabb2}
#count{font-size:13px;color:var(--muted)}
@media(max-width:720px){.cards{grid-template-columns:repeat(2,minmax(0,1fr))}
.bar button{flex:1}
.card strong{font-size:21px}
}
.trapdoor-controls{margin-top:16px;padding-top:16px;border-top:1px solid var(--line)}
.angle-controls{display:flex;align-items:center;gap:12px;margin-top:12px;max-width:440px}
.angle-controls input{flex:1;min-width:80px;accent-color:var(--blue)}
.angle-controls output{min-width:3ch;color:var(--blue);font-variant-numeric:tabular-nums}
.mission-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:16px 0}
.mission-fields label{display:grid;gap:6px;color:var(--muted);font-size:.875rem}
.mission-fields input,.mission-fields select{width:100%;padding:9px;border:1px solid var(--line);border-radius:8px;background:#111e2a;color:var(--text);font:inherit}
.mission-fields input[type="checkbox"]{width:1.2rem;height:1.2rem;margin:0;accent-color:var(--blue)}
#journal{overflow-anchor:none}
.journal-limit select{margin-left:6px;padding:6px;border:1px solid var(--line);border-radius:8px;background:#111e2a;color:var(--text);font:inherit}
</style></head><body><main>
<h1>R.A.L.F.</h1><p class="sub">Suivi des mesures du robot</p>
<div id="status">Connexion à l’ESP32…</div>
<p id="dataState" class="data-state" role="status">Actualisation des mesures en attente de connexion.</p>
<section class="cards">
<div class="card"><span>Hauteur du câble</span><strong id="distance">—</strong></div>
<div class="card"><span>Luminosité</span><strong id="brightness">—</strong></div>
<div class="card"><span>Phase</span><strong id="phase">—</strong></div>
<div class="card"><span>Trappe</span><strong id="trapdoor">—</strong></div>
</section>
<section class="controls"><div class="bar">
<button class="primary" id="start" disabled>Lancer une mission</button>
<label class="mode" title="Décoché : DEV. Coché : PROD."><input id="mode" type="checkbox" role="switch" aria-label="Mode production" disabled><span class="mode-track" aria-hidden="true"><span>DEV</span><span>PROD</span></span></label>
<button class="danger" id="stop">ARRÊT D’URGENCE</button>
</div><div class="trapdoor-controls">
<button id="openTrapdoor" disabled>Ouvrir la trappe</button>
<div class="angle-controls"><label for="trapdoorAngle">Ouverture</label>
<input id="trapdoorAngle" type="range" min="0" max="90" value="0" disabled>
<output id="trapdoorAngleValue" for="trapdoorAngle">0°</output></div>
</div><p id="modeState" class="hint">Mode appliqué sur le Pico : inconnu</p>
<p id="command" role="status" aria-live="polite">Aucune commande envoyée.</p>
<p class="hint">Après un arrêt d’urgence, maintiens le bouton du robot environ 2 s pour le réarmer.</p></section>
<section class="controls" aria-labelledby="triggerTitle">
<h2 id="triggerTitle">Déclenchements</h2>
<p id="triggerDistance" class="hint">Ultrasons —</p>
<p id="triggerLight" class="hint">Luminosité —</p>
<p id="lastTransition" role="status">Aucune transition reçue.</p>
</section>
<section class="controls" aria-labelledby="missionSettingsTitle">
<h2 id="missionSettingsTitle">Paramètres de mission</h2>
<p class="hint">Les réglages s’appliquent aux prochaines missions jusqu’au redémarrage du Pico.</p>
<form id="missionSettings">
<fieldset id="missionInputs" disabled style="border:0;padding:0;margin:0">
<div class="mission-fields">
<label>Début du largage (cm)<input name="start_propagation_height" type="number" min="0.01" max="320" step="any" required></label>
<label>Fin du largage (cm)<input name="end_propagation_height" type="number" min="0.01" max="320" step="any" required></label>
<label>Arrêt (cm)<input name="stop_propagation_height" type="number" min="0.01" max="320" step="any" required></label>
<label>Puissance en armement (%)<input name="motor_power_arming" type="number" min="1" max="100" step="any" required></label>
<label>Décalage d’armement (cm, 0 = immédiat)<input name="arming_end_offset_cm" type="number" min="0" max="320" step="any" required></label>
<label>Délai de validation du départ (s)<input name="start_validation_timeout_s" type="number" min="0.01" max="10" step="any" required></label>
<label><span>Vérifier la hauteur avant le départ</span><input name="start_height_check" type="checkbox" checked disabled></label>
<label>Puissance avant (%)<input name="motor_power_before_release" type="number" min="1" max="100" step="any" required></label>
<label>Puissance pendant (%)<input name="motor_power_during_release" type="number" min="1" max="100" step="any" required></label>
<label>Puissance après (%)<input name="motor_power_after_release" type="number" min="1" max="100" step="any" required></label>
<label>Déclenchement du début<select name="start_trigger_mode"><option value="distance">Ultrasons uniquement</option><option value="both">Les deux (premier seuil)</option><option value="dual">Validation des deux</option><option value="light">Luminosité uniquement</option></select></label>
<label>Déclenchement de la fin<select name="end_trigger_mode"><option value="distance">Ultrasons uniquement</option><option value="both">Les deux (premier seuil)</option><option value="dual">Validation des deux</option><option value="light">Luminosité uniquement</option></select></label>
<label>Déclenchement de l’arrêt<select name="stop_trigger_mode"><option value="distance">Ultrasons uniquement</option><option value="both">Les deux (premier seuil)</option><option value="dual">Validation des deux</option><option value="light">Luminosité uniquement</option></select></label>
<label>Capteur sous le câble (cm)<input name="sensor_below_cable_cm" type="number" min="0" max="320" step="any" required></label>
<label>Marge de secours (cm)<input name="security_leeway" type="number" min="0.01" max="10" step="any" required></label>
<label>Demi-fenêtre optique début et fin (cm)<input name="brightness_detection_window" type="number" min="0.01" max="10" step="any" required></label>
<label>Demi-fenêtre optique arrêt (cm)<input name="stop_brightness_detection_window" type="number" min="0.01" max="10" step="any" required></label>
<label>Ordre des scotchs<select name="tape_order"><option value="black_white" selected>Noir puis blanc</option><option value="white_black">Blanc puis noir</option><option value="contrast">Contraste simple (historique)</option></select></label>
<label>Hausse de luminosité du blanc (%)<input name="brightness_rise_detection" type="number" min="0.01" max="100" step="any" required></label>
<label>Baisse de luminosité du noir (%)<input name="brightness_drop_detection" type="number" min="0.01" max="100" step="any" required></label>
<label>Contraste à l’arrêt, mode historique (%)<input name="stop_brightness_change_percent" type="number" min="0.01" max="100" step="any" required></label>
<label>Confirmations optiques<input name="brightness_confirm_samples" type="number" min="1" step="1" required></label>
</div>
<button type="submit" class="primary">Appliquer les réglages</button>
</fieldset>
<p id="settingsFeedback" class="hint" role="status">En attente des réglages du Pico.</p>
</form>
</section>
<section class="controls">
<h2>Dernière mission</h2>
<p id="recordingState" class="hint" role="status">Aucune mission enregistrée.</p>
<a id="missionDownload" href="/mission.tsv" download hidden>Télécharger la mission (TSV)</a>
</section>
<div class="bar">
<h2>Journal des messages reçus</h2>
<label class="muted"><input type="checkbox" id="follow" checked> Défilement automatique</label>
<label class="muted journal-limit">Lignes affichées<select id="journalLimit">
<option value="50">50</option><option value="100">100</option><option value="200" selected>200</option>
<option value="500">500</option><option value="all">Infini</option>
</select></label>
</div>
<p id="count">Aucun message reçu.</p>
<div id="journal" role="log" aria-label="Messages du robot">En attente du premier message.</div>
<div class="footer"><button id="export" class="primary" disabled>Exporter en TXT</button><button id="clear">Effacer le journal</button></div>
<p class="hint">L’ESP32 conserve les 200 derniers messages. Cet onglet garde toutes les lignes reçues jusqu’au rechargement de la page, au redémarrage de l’ESP32 ou à l’effacement du journal. Horaires calculés depuis l’horloge de cet appareil.</p>
</main><script>
const el=id=>document.getElementById(id);
let logs=[];
let lastId=0;
let boot=null;
let clockBase=null;
let generation=0;
let clearing=false;
let gap=false;
let renderedStart=0;
let renderedEnd=0;

let actionBusy=false;
let awaitId=null;
let pendingAngle=null;
let currentAction=null;
let stopRequested=false;

let connected=false;
let robotActive=false;
let robotEmergency=false;
let actualMode='inconnu';
let settingsAvailable=false;
let settingsDirty=false;

const fmt=value=>value==null?'—':String(value);
function stamp(ms){
 const date=new Date(ms);
 const day=date.toLocaleDateString('fr-BE');
 const time=date.toLocaleTimeString('fr-BE',{hour12:false});
 const milliseconds=String(date.getMilliseconds()).padStart(3,'0');
 return day+' '+time+'.'+milliseconds;
}
const decimal=value=>value==null?'—':Number(value).toFixed(2);
const delta=(value,unit)=>value==null?'—':(value>0?'+':'')+decimal(value)+' '+unit;
function transitionLabel(t){
 const phase=['Fin de l’armement','Ouverture','Fermeture','Arrêt'][t.marker]||'Repère '+t.marker;
 return phase+' · '+t.source.replace('luminosite','luminosité')+
  (t.distance_delta_cm==null?'':' | Δ hauteur '+delta(t.distance_delta_cm,'cm'))+
  (t.optical_margin_pct==null?'':' | Marge optique '+delta(t.optical_margin_pct,'pt'));
}
function triggerDistanceLabel(d){
 return d.median_cm==null?'Ultrasons ignorés':'Ultrasons · médiane '+fmt(d.median_cm)+' cm · seuil '+fmt(d.distance_threshold_cm)+' cm · Δ '+delta(d.distance_delta_cm,'cm');
}
function triggerLightLabel(d){
 const band={white:' · bande attendue : blanc',black:' · bande attendue : noir'}[d.expected_band]||'';
 const window=d.window_low_cm==null?'':' · fenêtre '+fmt(d.window_low_cm)+'–'+fmt(d.window_high_cm)+' cm ('+(d.in_window?'dedans':'dehors')+')';
 return 'Luminosité'+band+' · réf. '+decimal(d.brightness_reference_pct)+' % · seuil '+decimal(d.optical_threshold_pct)+' % · marge '+delta(d.optical_margin_pct,'pt')+window+' · confirmations '+d.confirmations+'/'+d.required;
}
function updateTriggerReadings(d){
 el('triggerDistance').textContent=d?triggerDistanceLabel(d):'Ultrasons —';
 el('triggerLight').textContent=d?triggerLightLabel(d):'Luminosité —';
}
function formatted(d){
 if(d.type==='transition')return transitionLabel(d);
 if(d.type==='ack')return 'CONFIRMATION | '+fmt(d.action)+' | '+(d.ok?'ACCEPTÉE':'REFUSÉE')+' | '+fmt(d.detail);
 if(d.type==='telemetry'||'distance_cm' in d){
  const summary='Hauteur du câble : '+fmt(d.distance_cm)+' cm | Luminosité : '+fmt(d.luminosite_pct)+' % | Phase : '+fmt(d.phase)+' | Trappe : '+(d.trappe_ouverte==null?'—':d.trappe_ouverte?'ouverte':'fermée')+' | Mode : '+fmt(d.mode)+' | Mission : '+(d.mission_active?'active':'inactive')+' | Arrêt verrouillé : '+(d.emergency?'oui':'non');
  return d.diagnostics?[summary,triggerDistanceLabel(d.diagnostics),triggerLightLabel(d.diagnostics)].join('\n'):summary;
 }
 return JSON.stringify(d);
}
function visibleLogStart(){
 const limit=el('journalLimit').value;
 return limit==='all'?0:Math.max(0,logs.length-Number(limit));
}
function resetJournal(){
 logs=[];
 renderedStart=renderedEnd=0;
 el('journal').replaceChildren();
}
function scrollToLatest(){
 if(el('follow').checked){
  const box=el('journal');
  box.scrollTop=box.scrollHeight;
 }
}
function render(){
 const box=el('journal'),start=visibleLogStart(),scroll=box.scrollTop;
 if(!logs.length){
  box.textContent='En attente du premier message.';
 }else{
  const sharedIndex=Math.max(start,renderedStart);
  const oldAnchor=sharedIndex<renderedEnd?box.children[sharedIndex-renderedStart]:null;
  const oldOffset=oldAnchor?.offsetTop;

  // Conserver les lignes communes et ajouter seulement les nouveaux messages.
  if(start<renderedStart||start>=renderedEnd){
   box.replaceChildren();
   renderedEnd=start;
  }else{
   for(let i=renderedStart;i<start;i++)box.firstElementChild.remove();
  }
  const fragment=document.createDocumentFragment();
  for(let i=renderedEnd;i<logs.length;i++){
   const message=logs[i];
   const row=document.createElement('div');
   row.className='log';
   const date=document.createElement('span');
   date.className='stamp';
   date.textContent='['+stamp(message.date)+'] ';
   row.append(date,document.createTextNode(formatted(message.data)));
   fragment.append(row);
  }
  box.append(fragment);
  renderedStart=start;
  renderedEnd=logs.length;
  if(!el('follow').checked&&oldAnchor){
   box.scrollTop=scroll+box.children[sharedIndex-start].offsetTop-oldOffset;
  }
 }
 scrollToLatest();
 el('count').textContent=(logs.length-start)+' message(s) affiché(s).'+(gap?' Certains anciens messages ont été remplacés sur l’ESP32.':'');
 el('export').disabled=!logs.length;
}
el('follow').onchange=scrollToLatest;
el('journalLimit').onchange=render;
function updateDataState(live){
 const state=el('dataState');
 if(connected&&!settingsDirty&&el('settingsFeedback').textContent==='En attente des réglages du Pico.')
  el('settingsFeedback').textContent=settingsAvailable?'Réglages reçus du Pico.':'En attente des réglages du Pico.';
 const active=connected&&actualMode==='dev'&&live;
 state.dataset.live=String(active);
 state.textContent=!connected?'Actualisation indisponible · Pico hors ligne':
  actualMode==='prod'?'Actualisation des mesures en pause · PROD':
  active?'Actualisation des mesures active · DEV':'Actualisation en attente de mesures · DEV';
}
function syncMissionSettings(values){
 settingsAvailable=Boolean(values);
 if(!settingsAvailable||settingsDirty)return;
 for(const input of el('missionSettings').querySelectorAll('input,select')){
  if(input.type==='checkbox'){
   input.disabled=typeof values[input.name]!=='boolean';
   input.checked=values[input.name]!==false;
  }else input.value=values[input.name];
 }
}
function buttons(){
 const blocked=!connected||robotActive||robotEmergency||actualMode==='inconnu';
 const busy=actionBusy||!!awaitId;
 el('start').disabled=blocked||busy;
 el('missionInputs').disabled=blocked||busy||!settingsAvailable;
 el('mode').disabled=blocked||busy;
 el('openTrapdoor').disabled=blocked||busy;
 el('trapdoorAngle').disabled=blocked||(busy&&currentAction!=='trapdoor');
}
function updateAngle(angle){
 el('trapdoorAngle').value=angle;
 el('trapdoorAngleValue').textContent=angle+'°';
}
function sendPendingAngle(){
 if(pendingAngle===null||actionBusy||awaitId)return;
 const angle=pendingAngle;
 pendingAngle=null;
 if(connected&&!robotActive&&!robotEmergency)action('trapdoor','',angle+90);
}
async function readJsonResponse(response){
 const type=response.headers.get('Content-Type')||'';
 const body=await response.text();
 let data;
 if(type.toLowerCase().includes('application/json')){
  try{data=JSON.parse(body);}catch{}
 }
 if(!response.ok){
  const detail=data?.error||(type.startsWith('text/plain')?body.trim().slice(0,200):'');
  throw Error('HTTP '+response.status+(detail?' · '+detail:''));
 }
 if(!data||typeof data!=='object')throw Error('Réponse JSON invalide (HTTP '+response.status+')');
 return data;
}
async function post(url,body){
 return readJsonResponse(await fetch(url,{
  method:'POST',
  headers:{'X-RALF-Token':boot||'','Content-Type':'application/x-www-form-urlencoded'},
  body,
 }));
}
async function action(name,mode,angle,settings){
 currentAction=name;
 actionBusy=true;
 buttons();
 const status=el('command');
 status.className='';
 status.textContent=name==='stop'?'Envoi de l’arrêt…':'Envoi de la commande…';

 // Les commandes partent sans attendre le rafraîchissement du tableau de bord.
 try{
  const parameters=new URLSearchParams({
   action:name,
   mode:mode||'',
   angle:angle??'',
   settings:settings?JSON.stringify(settings):'',
  });
  const response=await post('/action',parameters);
  // Une réponse tardive de démarrage ne remplace pas l’affichage d’un arrêt plus récent.
  if(name!=='stop'&&stopRequested)return;
  awaitId=response.id;
  status.textContent='Commande envoyée. Confirmation du Pico attendue.';
 }catch(error){
  if(name==='stop'||!stopRequested){
   status.textContent=error.message;
   status.className='bad';
  }
  el('mode').checked=actualMode==='prod';
  if(name==='mission_settings')el('settingsFeedback').textContent=error.message;
 }finally{
  actionBusy=false;
  buttons();
 }
}
el('start').onclick=()=>{
 stopRequested=false;
 action('start');
};
el('stop').onclick=()=>{
 pendingAngle=null;
 stopRequested=true;
 action('stop');
};
el('mode').onchange=()=>{
 stopRequested=false;
 action('mode',el('mode').checked?'prod':'dev');
};
el('openTrapdoor').onclick=()=>{
 pendingAngle=null;
 stopRequested=false;
 action('trapdoor');
};
el('trapdoorAngle').oninput=()=>{
 if(el('trapdoorAngle').disabled)return;
 pendingAngle=Number(el('trapdoorAngle').value);
 updateAngle(pendingAngle);
 stopRequested=false;
 sendPendingAngle();
};
el('missionSettings').oninput=()=>{
 settingsDirty=true;
};
el('missionSettings').onsubmit=event=>{
 event.preventDefault();
 if(el('missionInputs').disabled)return;
 const form=el('missionSettings');
 const fields={};
 for(const [key,value] of new FormData(form)){
  const isChoice=key.endsWith('_trigger_mode')||key==='tape_order';
  fields[key]=isChoice?value:Number(value);
 }
 const heightCheck=form.elements.start_height_check;
 if(!heightCheck.disabled)fields.start_height_check=heightCheck.checked;
 if(!(fields.stop_propagation_height<fields.end_propagation_height&&fields.end_propagation_height<fields.start_propagation_height)){
  el('settingsFeedback').textContent='Les hauteurs doivent respecter début > fin > arrêt.';
  return;
 }
 stopRequested=false;
 el('settingsFeedback').textContent='En attente de confirmation du Pico…';
 action('mission_settings','',null,fields);
};
function updateJournal(snapshot){
 let changed=false;
 if(boot!==snapshot.boot){
  resetJournal();
  lastId=0;
  gap=false;
  boot=snapshot.boot;
  clockBase=Date.now()-snapshot.uptime_ms;
  awaitId=null;
  pendingAngle=null;
  settingsDirty=false;
  changed=true;
 }
 if(snapshot.oldest>lastId+1&&snapshot.messages.length)gap=true;
 for(const message of snapshot.messages){
  if(message.id<=lastId)continue;
  logs.push({id:message.id,date:clockBase+message.ms,data:message.data});
  lastId=message.id;
  changed=true;
 }
 if(changed)render();
}
function updatePicoStatus(snapshot){
 connected=snapshot.connected;
 robotActive=snapshot.active;
 robotEmergency=snapshot.emergency;
 actualMode=snapshot.mode;

 updateDataState(snapshot.measures_live);
 const status=el('status');
 status.textContent=connected?'Réception active':'Aucune donnée récente du Pico';
 status.className=connected?'good':'bad';
 const emergency=robotEmergency?' — arrêt verrouillé':'';
 el('modeState').textContent='Mode appliqué sur le Pico : '+actualMode.toUpperCase()+emergency;
 if(!actionBusy)el('mode').checked=actualMode==='prod';
}
function updateMeasurements(data,live){
 el('distance').textContent=data.distance_cm==null?'—':fmt(data.distance_cm)+' cm';
 el('brightness').textContent=data.luminosite_pct==null?'—':fmt(data.luminosite_pct)+' %';
 el('phase').textContent=fmt(data.phase);
 el('trapdoor').textContent=data.trappe_ouverte==null?'—':data.trappe_ouverte?'Ouverte':'Fermée';
 updateTriggerReadings(live?data.diagnostics:null);
}
function updateMissionRecording(snapshot){
 el('missionDownload').hidden=!snapshot.mission_download;
 const status=el('recordingState');
 const refusal=snapshot.start_refusal;
 if(refusal){
  const lastHeight=refusal.last_height_cm==null?'indisponible':refusal.last_height_cm+' cm';
  status.textContent='Départ refusé · hauteur au-dessus de '+refusal.minimum_height_cm+
   ' cm non confirmée. Dernière mesure : '+lastHeight+'.';
 }else if(snapshot.mission_recording){
  status.textContent='Enregistrement en cours.';
 }else{
  status.textContent=snapshot.mission_download?'Mesures et paramètres disponibles.':'Aucune mission enregistrée.';
 }
}
function updateCommand(command){
 if(!awaitId||command.id!==awaitId||command.status==='envoyee')return;
 const accepted=command.status==='confirmee';
 const status=el('command');
 status.textContent=command.detail;
 status.className=accepted?'good':'bad';
 awaitId=null;
 if(command.action==='mission_settings'){
  el('settingsFeedback').textContent=command.detail;
  if(accepted)settingsDirty=false;
 }
 if(command.action==='trapdoor'&&accepted&&pendingAngle===null&&Number.isInteger(command.angle)){
  updateAngle(command.angle-90);
 }
}
async function refresh(){
 const startedGeneration=generation;
 try{
  if(clearing)return;
  const snapshot=await readJsonResponse(await fetch('/data?after='+lastId,{cache:'no-store'}));
  if(startedGeneration!==generation)return;

  updateJournal(snapshot);
  updatePicoStatus(snapshot);
  updateMeasurements(snapshot.data||{},snapshot.measures_live);
  updateMissionRecording(snapshot);
  el('lastTransition').textContent=snapshot.last_transition?
   transitionLabel(snapshot.last_transition):'Aucune transition reçue.';
  updateCommand(snapshot.command);
  syncMissionSettings(snapshot.mission_settings);
  if(robotActive||robotEmergency)pendingAngle=null;
  buttons();
  sendPendingAngle();
 }catch(error){
  connected=false;
  updateDataState(false);
  const status=el('status');
  status.textContent='Connexion ou données indisponibles ('+error.message+')';
  status.className='bad';
  buttons();
 }finally{
  setTimeout(refresh,250);
 }
}
el('export').onclick=()=>{
 const lines=['R.A.L.F. — Journal des messages reçus','Export : '+stamp(Date.now()),''];
 for(let i=visibleLogStart();i<logs.length;i++){
  const message=logs[i];
  lines.push('['+stamp(message.date)+'] '+formatted(message.data),'JSON : '+JSON.stringify(message.data),'');
 }
 const blob=new Blob(['\uFEFF'+lines.join('\r\n')],{type:'text/plain;charset=utf-8'});
 const url=URL.createObjectURL(blob);
 const link=document.createElement('a');
 link.href=url;
 link.download='RALF-'+new Date().toISOString().replace(/[:.]/g,'-')+'.txt';
 document.body.append(link);
 link.click();
 link.remove();
 setTimeout(()=>URL.revokeObjectURL(url),1000);
};
el('clear').onclick=async()=>{
 if(!confirm('Effacer le journal ? La mission continue.'))return;
 clearing=true;
 generation++;
 try{
  const response=await post('/clear','');
  resetJournal();
  lastId=response.sequence;
  gap=false;
  render();
 }catch(error){
  el('count').textContent=error.message;
 }finally{
  clearing=false;
 }
};
refresh();
</script></body></html>
)HTML";
