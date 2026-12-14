#pragma once
const char PAGE[] PROGMEM = R"HTML(
<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>RALF - Mesures</title>
<style>
:root{color-scheme:dark;--bg:#101923;--panel:#192634;--line:#34485c;--text:#edf3fa;--muted:#a9bacb;--blue:#85c1ff;--ochre:#e3b46b}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,sans-serif}main{max-width:1080px;margin:auto;padding:28px 18px}h1{margin:0;letter-spacing:2px;font-size:34px}.sub,.muted{color:var(--muted)}.sub{margin:6px 0 16px}.cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:22px 0}.card,.controls{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px}.card span{font-size:14px;color:var(--muted)}.card strong{display:block;color:var(--blue);font-size:24px;margin-top:8px;overflow-wrap:anywhere}.controls{margin-bottom:26px}.bar{display:flex;align-items:center;gap:12px;flex-wrap:wrap}button{border:1px solid var(--line);border-radius:9px;padding:12px 18px;background:#26394d;color:var(--text);font:inherit;cursor:pointer}button:disabled{opacity:.45;cursor:default}.primary{background:var(--ochre);color:#18212b;border-color:var(--ochre)}.danger{background:#a82d38;border-color:#db6570;font-weight:700}.mode{position:relative;display:inline-flex;align-items:center;gap:8px;cursor:pointer}.mode input{position:absolute;width:1px;height:1px;opacity:0}.mode-track{position:relative;display:grid;grid-template-columns:repeat(2,1fr);align-items:center;min-height:44px;padding:4px;border:1px solid var(--line);border-radius:999px;background:#111e2a}.mode-track::before{content:"";position:absolute;inset:4px auto 4px 4px;width:calc(50% - 4px);border-radius:999px;background:var(--blue);transition:transform .18s ease,background .18s ease}.mode-track span{position:relative;min-width:56px;padding:5px;text-align:center;font-size:.82rem;font-weight:750;color:var(--muted)}.mode input:not(:checked)+.mode-track span:first-child,.mode input:checked+.mode-track span:last-child{color:#18212b}.mode input:checked+.mode-track::before{transform:translateX(100%);background:var(--ochre)}.mode input:focus-visible+.mode-track{outline:2px solid var(--text);outline-offset:3px}.mode:has(input:disabled){cursor:default;opacity:.5}.data-state{margin:8px 0;color:var(--muted)}.data-state[data-live="true"]{color:#9de3b4}@media(prefers-reduced-motion:reduce){.mode-track::before{transition:none}}#command{min-height:24px;margin:12px 0 0}.hint{font-size:13px;line-height:1.6;color:var(--muted)}h2{font-size:21px;margin:0}#journal{height:470px;overflow:auto;background:#111e2a;border:1px solid var(--line);border-radius:12px;padding:14px;font:13px/1.65 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}.log{padding:7px 0;border-bottom:1px solid #26384a}.stamp{color:var(--ochre)}.footer{margin-top:14px;display:flex;gap:12px}.good{color:#9de3b4}.bad{color:#ffabb2}#count{font-size:13px;color:var(--muted)}@media(max-width:720px){.cards{grid-template-columns:repeat(2,minmax(0,1fr))}.bar button{flex:1}.card strong{font-size:21px}}
 .trapdoor-controls{margin-top:16px;padding-top:16px;border-top:1px solid var(--line)}.angle-controls{display:flex;align-items:center;gap:12px;margin-top:12px;max-width:440px}.angle-controls input{flex:1;min-width:80px;accent-color:var(--blue)}.angle-controls output{min-width:3ch;color:var(--blue);font-variant-numeric:tabular-nums}
 .mission-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:16px 0}.mission-fields label{display:grid;gap:6px;color:var(--muted);font-size:.875rem}.mission-fields input,.mission-fields select{width:100%;padding:9px;border:1px solid var(--line);border-radius:8px;background:#111e2a;color:var(--text);font:inherit}
 .mission-fields input[type="checkbox"]{width:1.2rem;height:1.2rem;margin:0;accent-color:var(--blue)}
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
<section class="controls">
<h2>Dernière mission</h2>
<p id="recordingState" class="hint" role="status">Aucune mission enregistrée.</p>
<a id="missionDownload" href="/mission.tsv" download hidden>Télécharger la mission (TSV)</a>
</section>
<div class="bar"><h2>Journal des messages reçus</h2><label class="muted"><input type="checkbox" id="follow" checked> Défilement automatique</label></div>
<p id="count">Aucun message reçu.</p>
<div id="journal" role="log" aria-label="Messages du robot">En attente du premier message.</div>
<div class="footer"><button id="export" class="primary" disabled>Exporter en TXT</button><button id="clear">Effacer le journal</button></div>
<p class="hint">200 derniers messages conservés en mémoire vive. Horaires locaux calculés depuis l’horloge de cet appareil. Exporter avant de couper l’alimentation.</p>
</main><script>
const el=id=>document.getElementById(id);
let logs=[],lastId=0,boot=null,clockBase=null,generation=0,clearing=false,actionBusy=false,awaitId=null,connected=false,robotActive=false,robotEmergency=false,actualMode='inconnu',gap=false;
const fmt=v=>v==null?'—':String(v);
function stamp(ms){const d=new Date(ms);return d.toLocaleDateString('fr-BE')+' '+d.toLocaleTimeString('fr-BE',{hour12:false})+'.'+String(d.getMilliseconds()).padStart(3,'0');}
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
function render(){const box=el('journal'),scroll=box.scrollTop;box.replaceChildren();if(!logs.length)box.textContent='En attente du premier message.';for(const m of logs){const row=document.createElement('div');row.className='log';const date=document.createElement('span');date.className='stamp';date.textContent='['+stamp(m.date)+'] ';row.append(date,document.createTextNode(formatted(m.data)));box.append(row);}box.scrollTop=el('follow').checked?box.scrollHeight:scroll;el('count').textContent=logs.length+' message(s) affiché(s).'+(gap?' Certains anciens messages ont été remplacés sur l’ESP32.':'');el('export').disabled=!logs.length;}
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
let pendingAngle=null,currentAction=null,settingsAvailable=false,settingsDirty=false;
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
async function post(url,body){return readJsonResponse(await fetch(url,{method:'POST',headers:{'X-RALF-Token':boot||'','Content-Type':'application/x-www-form-urlencoded'},body}));}
async function action(name,mode,angle,settings){
 currentAction=name;actionBusy=true;buttons();el('command').className='';el('command').textContent=name==='stop'?'Envoi de l’arrêt…':'Envoi de la commande…';
 // Chaque clic lance directement sa requête HTTP, même si le rafraîchissement est en cours.
 try{const response=await post('/action',new URLSearchParams({action:name,mode:mode||'',angle:angle??'',settings:settings?JSON.stringify(settings):''}));
 // Une réponse tardive de démarrage ne remplace pas l'affichage d'un stop plus récent.
 if(name!=='stop'&&stopRequested)return;
 awaitId=response.id;el('command').textContent='Commande envoyée. Confirmation du Pico attendue.';
 }catch(e){if(name==='stop'||!stopRequested){el('command').textContent=e.message;el('command').className='bad';}el('mode').checked=actualMode==='prod';if(name==='mission_settings')el('settingsFeedback').textContent=e.message;}
 finally{actionBusy=false;buttons();}
}
let stopRequested=false;
el('start').onclick=()=>{stopRequested=false;action('start');};
el('stop').onclick=()=>{pendingAngle=null;stopRequested=true;action('stop');};
el('mode').onchange=()=>{stopRequested=false;action('mode',el('mode').checked?'prod':'dev');};
el('openTrapdoor').onclick=()=>{pendingAngle=null;stopRequested=false;action('trapdoor');};
el('trapdoorAngle').oninput=()=>{
 if(el('trapdoorAngle').disabled)return;
 pendingAngle=Number(el('trapdoorAngle').value);
 updateAngle(pendingAngle);
 stopRequested=false;
 sendPendingAngle();
};
el('missionSettings').oninput=()=>{settingsDirty=true;};
el('missionSettings').onsubmit=event=>{
 event.preventDefault();
 if(el('missionInputs').disabled)return;
 const fields=Object.fromEntries([...new FormData(el('missionSettings'))].map(([key,value])=>[key,key.endsWith('_trigger_mode')||key==='tape_order'?value:Number(value)]));
 const heightCheck=el('missionSettings').elements.start_height_check;
 if(!heightCheck.disabled)fields.start_height_check=heightCheck.checked;
 if(!(fields.stop_propagation_height<fields.end_propagation_height&&fields.end_propagation_height<fields.start_propagation_height)){
  el('settingsFeedback').textContent='Les hauteurs doivent respecter début > fin > arrêt.';
  return;
 }
 stopRequested=false;
 el('settingsFeedback').textContent='En attente de confirmation du Pico…';
 action('mission_settings','',null,fields);
};
async function refresh(){const gen=generation;try{
 if(clearing)return;
 const d=await readJsonResponse(await fetch('/data?after='+lastId,{cache:'no-store'}));if(gen!==generation)return;
 let changed=false;if(boot!==d.boot){logs=[];lastId=0;gap=false;boot=d.boot;clockBase=Date.now()-d.uptime_ms;awaitId=null;pendingAngle=null;settingsDirty=false;changed=true;}
 connected=d.connected;robotActive=d.active;robotEmergency=d.emergency;actualMode=d.mode;
 updateDataState(d.measures_live);
 el('status').textContent=connected?'Réception active':'Aucune donnée récente du Pico';el('status').className=connected?'good':'bad';
 el('modeState').textContent='Mode appliqué sur le Pico : '+actualMode.toUpperCase()+(robotEmergency?' — arrêt verrouillé':'');
 if(!actionBusy)el('mode').checked=actualMode==='prod';
 const data=d.data||{};el('distance').textContent=fmt(data.distance_cm)+(data.distance_cm==null?'':' cm');el('brightness').textContent=fmt(data.luminosite_pct)+(data.luminosite_pct==null?'':' %');el('phase').textContent=fmt(data.phase);el('trapdoor').textContent=data.trappe_ouverte==null?'—':data.trappe_ouverte?'Ouverte':'Fermée';
 if(d.oldest>lastId+1&&d.messages.length)gap=true;
 for(const m of d.messages){if(m.id<=lastId)continue;logs.push({id:m.id,date:clockBase+m.ms,data:m.data});lastId=m.id;changed=true;}
 if(logs.length>200)logs=logs.slice(-200);if(changed)render();
 updateTriggerReadings(d.measures_live?data.diagnostics:null);
 el('missionDownload').hidden=!d.mission_download;
 const refusal=d.start_refusal;
 el('recordingState').textContent=refusal?'Départ refusé · hauteur au-dessus de '+refusal.minimum_height_cm+' cm non confirmée. Dernière mesure : '+(refusal.last_height_cm==null?'indisponible':refusal.last_height_cm+' cm')+'.':
  d.mission_recording?'Enregistrement en cours.':
  d.mission_download?'Mesures et paramètres disponibles.':'Aucune mission enregistrée.';
 el('lastTransition').textContent=d.last_transition?transitionLabel(d.last_transition):'Aucune transition reçue.';
 const c=d.command;
 if(awaitId&&c.id===awaitId&&c.status!=='envoyee'){
  el('command').textContent=c.detail;el('command').className=c.status==='confirmee'?'good':'bad';awaitId=null;
  if(c.action==='mission_settings'){
   el('settingsFeedback').textContent=c.detail;
   if(c.status==='confirmee')settingsDirty=false;
  }
  if(c.action==='trapdoor'&&c.status==='confirmee'&&pendingAngle===null&&Number.isInteger(c.angle))updateAngle(c.angle-90);
 }
 syncMissionSettings(d.mission_settings);
 if(robotActive||robotEmergency)pendingAngle=null;
 buttons();
 sendPendingAngle();
 }catch(e){connected=false;updateDataState(false);el('status').textContent='Connexion ou données indisponibles ('+e.message+')';el('status').className='bad';buttons();}
 finally{setTimeout(refresh,250);}}
el('export').onclick=()=>{const lines=['R.A.L.F. — Journal des messages reçus','Export : '+stamp(Date.now()),''];for(const m of logs){lines.push('['+stamp(m.date)+'] '+formatted(m.data),'JSON : '+JSON.stringify(m.data),'');}const url=URL.createObjectURL(new Blob(['\uFEFF'+lines.join('\r\n')],{type:'text/plain;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='RALF-'+new Date().toISOString().replace(/[:.]/g,'-')+'.txt';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);};
el('clear').onclick=async()=>{if(!confirm('Effacer le journal ? La mission continue.'))return;clearing=true;generation++;try{const d=await post('/clear','');logs=[];lastId=d.sequence;gap=false;render();}catch(e){el('count').textContent=e.message;}finally{clearing=false;}};
refresh();
</script></body></html>
)HTML";
