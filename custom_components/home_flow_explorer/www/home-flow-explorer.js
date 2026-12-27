// home-flow-explorer v2.7.2 — https://github.com/bonello78/home-flow-explorer — MIT
// Interactive map of how messages travel through a smart home (Lovelace card).
// No data inside: nodes, edges and scenarios come from the card configuration.
const HFE_CSS = `
:host{--bg:var(--primary-background-color,#f2f4f9);--panel:var(--card-background-color,#fff);--box:var(--secondary-background-color,#e7ebf4);
--ink:var(--primary-text-color,#121829);--mute:var(--secondary-text-color,#596278);--line:var(--divider-color,#c3cad9);
--loc:#08867e;--cld:#d2470e;--wifi:#2d6be0;--zig:#c0237a;--warn:#c62828;display:block;color:var(--ink);font-size:16px;line-height:1.5}
:host([dark]){--loc:#3ee0cf;--cld:#ff8a5c;--wifi:#6ea2ff;--zig:#ff70b6;--warn:#ff6b6b}
*{box-sizing:border-box;min-width:0}
.wrap{padding:clamp(8px,2vw,24px)}
h1{font-size:clamp(24px,3vw,34px);line-height:1.1;margin:0 0 6px;font-weight:600}
.lead{margin:0;color:var(--mute)}.note{font-size:13px;color:var(--mute);margin:4px 0 0}
.tabs{display:inline-flex;gap:4px;margin:16px 0 10px;padding:4px;background:var(--panel);border:1px solid var(--line);border-radius:14px}
.tab{font:inherit;font-size:15px;font-weight:500;border:0;background:none;color:var(--mute);padding:8px 16px;min-height:42px;border-radius:10px;cursor:pointer}
.tab[aria-selected=true]{background:var(--ink);color:var(--panel)}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:8px}
.chip{font:inherit;font-size:15px;line-height:1.3;font-weight:500;text-align:left;background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:12px;padding:11px 14px;min-height:64px;cursor:pointer}
.chip small{display:block;font-size:13px;font-weight:400;color:var(--mute);margin-top:4px}
.chip small::before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;background:var(--loc)}
.chip.c small::before{background:var(--cld)}.chip.na small::before{background:var(--mute)}
.chip[aria-pressed=true]{border-color:var(--ink);box-shadow:inset 0 0 0 1px var(--ink)}
.hint{font-size:14px;color:var(--mute);margin:10px 0 0}
button:focus-visible,.n:focus-visible{outline:2px solid var(--wifi);outline-offset:2px}
.main{display:grid;grid-template-columns:minmax(0,1.75fr) minmax(0,1fr);grid-template-areas:"fig ctl" "fig side";grid-template-rows:auto 1fr;gap:14px 20px;margin-top:14px}
.figw{grid-area:fig;align-self:start;position:relative;background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:10px}
svg.map{display:block;width:100%}
.ctl{grid-area:ctl;display:flex;align-items:center;gap:8px;background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:8px 10px}
.cnt{flex:1;font-size:14px;color:var(--mute)}.cnt b{display:none;color:var(--ink);font-weight:500}
.btn{width:44px;height:44px;border-radius:10px;border:1px solid var(--line);background:var(--bg);color:var(--ink);display:grid;place-items:center;cursor:pointer}
.btn:disabled{opacity:.4;cursor:default}
.btn.pl{background:var(--ink);color:var(--panel);border-color:var(--ink)}
.btn svg{width:20px;height:20px;fill:currentColor}
aside{grid-area:side;background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:18px 20px}
aside h2{font-size:21px;line-height:1.15;margin:0 0 6px;font-weight:600}aside p{margin:0 0 10px}
.off{font-size:14px;color:var(--mute);border-left:3px solid var(--cld);padding-left:10px}.off.l{border-color:var(--loc)}.off.na{border-color:var(--mute)}
.step{border-top:1px solid var(--line);margin-top:14px;padding-top:14px}
.tag{font-size:13px;font-weight:500;padding:2px 9px;border-radius:20px;color:var(--panel);background:var(--loc)}.tag.c{background:var(--cld)}
.tag[hidden]{display:none}.tag:not([hidden])+.cf{margin-left:6px}.cf{font-size:13px;padding:1px 8px;border-radius:20px;border:1px solid var(--mute);color:var(--ink)}.cf:empty{display:none}.cf.guess{border-style:dashed}.cf.unread{border-width:2px;font-weight:500}
ol .cm{margin-left:auto;padding-left:8px;font-size:13px;color:var(--mute);white-space:nowrap}
.leg .gl{border-top-width:1.25px}.leg .q{display:inline-grid;place-items:center;width:16px;height:16px;border:1.5px solid var(--mute);border-radius:50%;font-size:11px;font-weight:600}
.pk .q{display:none;fill:var(--panel);font-weight:700;text-anchor:middle;dominant-baseline:central}.pk.un .q{display:block}
.step h3{font-size:18px;line-height:1.2;margin:8px 0 6px;font-weight:600}
dl{margin:12px 0 0;background:var(--bg);border-radius:12px;padding:10px 12px;font:14px/1.45 ui-monospace,SFMono-Regular,Menlo,monospace}
dl div{display:grid;grid-template-columns:8.5em minmax(0,1fr);gap:8px;padding:3px 0}dt{color:var(--mute)}dd{margin:0;overflow-wrap:anywhere}
ol{list-style:none;margin:16px 0 0;padding:0;counter-reset:s}
ol button{all:unset;box-sizing:border-box;display:flex;gap:10px;width:100%;padding:7px 4px;min-height:40px;align-items:center;font-size:15px;cursor:pointer;color:var(--mute);border-radius:8px}
ol button::before{counter-increment:s;content:counter(s);flex:none;width:24px;height:24px;border-radius:50%;display:grid;place-items:center;font-size:13px;border:1px solid var(--line)}
ol .c button::before{border-color:var(--cld)}
ol button.on{color:var(--ink);font-weight:500}ol button.on::before{background:var(--loc);border-color:var(--loc);color:var(--panel)}
ol .c button.on::before{background:var(--cld);border-color:var(--cld)}
.leg{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:13px;color:var(--mute);padding:6px 6px 2px}
.leg span{display:inline-flex;align-items:center;gap:6px}.leg i{display:inline-block;width:24px;height:0;border-top:3px solid}
.leg .dt{width:10px;height:10px;border:0;border-radius:50%}
.ni{position:absolute;left:18px;top:18px;max-width:min(340px,calc(100% - 36px));background:var(--panel);border:1px solid var(--ink);border-radius:14px;padding:14px 16px;box-shadow:0 10px 30px rgb(0 0 0/.25);display:none;z-index:5}
.ni.open{display:block}.ni h4{margin:0 40px 2px 0;font-size:18px}.ni .s{font:13px ui-monospace,monospace;color:var(--mute);margin:0 0 8px}.ni p{margin:0;font-size:15px}
.ni h5{margin:12px 0 4px;font-size:13px;font-weight:500;color:var(--mute)}
.nil{display:flex;flex-direction:column;gap:2px;max-height:190px;overflow-y:auto}
.nil button{all:unset;cursor:pointer;font-size:15px;padding:6px 0;min-height:32px;color:var(--wifi)}
.nix{position:absolute;right:6px;top:6px;width:40px;height:40px;border:0;background:none;color:var(--mute);font-size:22px;cursor:pointer}
.bd{stroke:var(--line);stroke-width:2;stroke-dasharray:10 8}.bt{fill:var(--mute);font-size:var(--f2)}
.bx{fill:var(--box);stroke:var(--line);stroke-width:1.5}.bxt{fill:var(--mute);font-size:var(--f2);font-weight:500}
.e{fill:none;stroke-width:2.5;transition:opacity .3s}
.e.c{stroke:var(--mute)}.e.w{stroke:var(--wifi);stroke-dasharray:7 6}
.e.z{stroke:var(--zig);stroke-dasharray:1 6;stroke-linecap:round;stroke-width:3.5}
.e.i{stroke:var(--cld);stroke-dasharray:1 7;stroke-linecap:round;stroke-width:3}
.e.p{stroke:var(--loc);opacity:.7}
/* a link the map assumes is thin, whatever its kind */
.e.g{stroke-width:1.25}
svg.run .e{opacity:.16}svg.run .e.on{opacity:1;stroke-width:5}svg.run .e.g.on{stroke-width:2}
.n{cursor:pointer;transition:opacity .3s}svg.run .n:not(.on){opacity:.4}
.hit{fill:transparent}.nd{fill:var(--panel);stroke-width:3}
.zc .nd{stroke:var(--cld)}.zr .nd{stroke:var(--ink)}.zs .nd{stroke:var(--loc)}.zd .nd{stroke:var(--wifi)}
.core{fill:var(--mute)}.n.on .core{fill:var(--ink)}.n.on .nd{stroke-width:5}
.pill{fill:var(--panel);opacity:.92}
.t1{fill:var(--ink);font-size:var(--f1);font-weight:500}.t2{fill:var(--mute);font-size:var(--f2);font-family:ui-monospace,monospace}
.pk .halo{fill:var(--pk);opacity:.28;animation:pulse 1.2s ease-in-out infinite}.pk .dot{fill:var(--pk);stroke:var(--panel);stroke-width:2}
@keyframes pulse{50%{opacity:.08}}
@media (prefers-reduced-motion:reduce){.pk .halo{animation:none}.e,.n{transition:none}}
.narrow .main{grid-template-columns:minmax(0,1fr);grid-template-areas:"fig" "ctl" "side";grid-template-rows:auto}
.narrow .ctl{position:sticky;bottom:10px;z-index:3;box-shadow:0 8px 24px rgb(0 0 0/.22)}
.narrow .cnt b{display:block;font-size:15px;line-height:1.25}
.narrow .figw{padding:4px}
.narrow .ni{position:fixed;left:12px;right:12px;top:auto;bottom:96px;max-width:none}
.phone .cards{grid-template-columns:repeat(2,minmax(0,1fr))}.phone .chip{font-size:14px;padding:9px 11px}
.phone dl div{grid-template-columns:minmax(0,1fr);gap:0}
.sec{display:none;margin:0 0 12px;background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:14px 16px}
.sec.open{display:block}.sech{margin:0;font-size:16px}.sech b{font-size:24px;font-weight:600;margin-right:4px}
.sech .wn{color:var(--warn);font-weight:500;margin-left:10px}.secn{font-size:13px;color:var(--mute);margin:4px 0 0}
.secl{list-style:none;margin:12px 0 0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:8px}
.secl button{all:unset;box-sizing:border-box;display:flex;flex-direction:column;align-items:flex-start;width:100%;height:100%;cursor:pointer;border:1px solid var(--line);border-left:4px solid var(--cld);border-radius:10px;padding:9px 12px;font-size:14px;color:var(--mute)}
.secl .w button{border-left-color:var(--warn)}.secl b{display:block;font-size:15px;font-weight:500;color:var(--ink);margin-bottom:2px}
.lv{display:inline-block;font-size:12px;font-weight:500;padding:1px 8px;border-radius:20px;margin-bottom:4px;color:var(--panel);background:var(--cld)}.w .lv,.lv.w{background:var(--warn)}
.wt{display:block;margin-top:auto;padding-top:4px;font-size:13px}
.secl li.x{display:none}.sec.all .secl li.x{display:block}
.more{font:inherit;font-size:14px;margin-top:10px;border:1px solid var(--line);background:var(--bg);color:var(--ink);border-radius:10px;padding:8px 14px;min-height:40px;cursor:pointer}.sec.all .more{display:none}
.nf{margin-top:10px;font-size:14px;color:var(--mute)}.nf p{margin:6px 0 0}
svg.sec .e:not(.i){opacity:.15}svg.sec .e.i{stroke-width:4}svg.sec.run .e.on{opacity:1}
svg.sec .bd{stroke:var(--cld);stroke-width:3;stroke-dasharray:none}svg.sec .bt{fill:var(--cld);font-weight:500}
svg.sec .n.rk-info .nd{stroke:var(--cld);stroke-width:5}svg.sec .n.rk-warn .nd{stroke:var(--warn);stroke-width:6}
svg.sec .n.rk-warn .core{fill:var(--warn)}
svg.sec:not(.run) .n:not(.rk-info):not(.rk-warn):not(.zc){opacity:.55}
.ni .o{font-size:13px;color:var(--mute);margin:0 0 6px}
.mem{margin-top:10px}.mem button.tg{all:unset;cursor:pointer;font-size:14px;color:var(--wifi);min-height:32px}
.mem ul{margin:6px 0 0;padding:0;list-style:none;max-height:190px;overflow-y:auto;font-size:14px}.mem li{padding:2px 0}.mem li small{color:var(--mute)}
.whd{margin-top:12px;font-size:14px}.whd summary{cursor:pointer;font-weight:500;min-height:32px}
.whd ul{list-style:none;margin:6px 0 0;padding:0;display:grid;gap:4px}.whd li{display:grid;grid-template-columns:minmax(0,9em) minmax(0,1fr);gap:8px}
.whd code{font:13px ui-monospace,monospace;overflow-wrap:anywhere}.whd .c{color:var(--warn)}
.lay{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:2px 6px 8px;font-size:14px;color:var(--mute)}
.lay:empty{display:none}.lay .lt{flex:1 1 220px}
.lb{font:inherit;font-size:14px;border:1px solid var(--line);background:var(--bg);color:var(--ink);border-radius:10px;padding:8px 14px;min-height:40px;cursor:pointer}
.lb.pr{background:var(--ink);color:var(--panel);border-color:var(--ink)}.lb:disabled{opacity:.5;cursor:default}
.edit svg.map{touch-action:none}.edit g.n{cursor:grab}.edit .figw{border-color:var(--wifi)}
.sat{pointer-events:none}.sat line{stroke:var(--mute);stroke-width:1.5;opacity:.7}
.sat circle{fill:var(--panel);stroke:var(--wifi);stroke-width:2.5}
.sat text{fill:var(--ink);font-size:var(--f2);paint-order:stroke;stroke:var(--panel);stroke-width:4px;stroke-linejoin:round}
.mem button.ex{margin-left:14px}`;

const HFE_I18N = {
 it: {lead:'Scegli cosa succede e segui il messaggio un salto alla volta, dal dispositivo al cloud e ritorno.',
  hint:'Oppure tocca un dispositivo sulla mappa per vedere dove passa.',
  groups:{gesti:'Gesti quotidiani',automazioni:'Automazioni',nodered:'Node-RED',sicurezza:'Cosa esce di casa',everyday:'Gesti quotidiani',automations:'Automazioni',security:'Cosa esce di casa'},
  src:'Origine',origin:{auto:'dedotto dalla mappa',ha:'letto da Home Assistant',nodered:'letto da Node-RED',manual:'inserito a mano'},
  showDev:n=>`Mostra i ${n} dispositivi`,hideDev:'Nascondi i dispositivi',moreDev:n=>`e altri ${n}`,
  secH:(n,w)=>`<b>${n}</b> ${n==1?'flusso esce':'flussi escono'} di casa${w?`<span class="wn">${w} da controllare</span>`:''}`,
  secN:'Conta ciò che passa da Home Assistant. TV, Echo e telecamere possono parlare col cloud anche per conto loro. Tocca un flusso per vederlo sulla mappa.',
  outside2:'fuori casa ↑ · confine di casa',more:n=>`Mostra tutti i ${n}`,
  out:'esce di casa',in:'resta in casa',steps:'passi',step:'Passo',of:'di',outside:'fuori casa ↑',inside:'in casa ↓',
  via:n=>n?`Ci passa in ${n} scenari`:'Nessuno scenario passa di qui',
  leg:['Cavo','Wi-Fi','Zigbee','Internet','Dentro il server','Resta in casa','Esce di casa'],
  sure:{read:'letto',guess:'probabile',unread:'non letto'},sureL:['Tratto probabile','Parte non letta'],partly:'in parte non letto',
  sureT:{read:'Letto dalla configurazione',guess:'Passa da un collegamento che la mappa suppone',unread:'Una parte si decide mentre gira o non si può leggere'},
  expShow:'Mostra sulla mappa',expHide:'Togli dalla mappa',
  layEdit:'Modifica il layout',laySave:'Salva',layReset:'Layout automatico',layCancel:'Annulla',
  layHint:'Trascina i nodi. Un tocco senza spostare cambia il lato dell\'etichetta. Frecce della tastiera: sposta il nodo selezionato.',
  laySaved:'Layout salvato.',layFail:'Non sono riuscito a salvare il layout.',layNone:'Nessuna modifica da salvare.',
  prev:'Indietro',next:'Avanti',play:'Riproduci',pause:'Pausa',close:'Chiudi',scen:'Scenari',map:'Mappa'},
 en: {lead:'Pick what happens and follow the message one hop at a time, from the device to the cloud and back.',
  hint:'Or tap a device on the map to see which flows pass through it.',
  groups:{gesti:'Everyday actions',automazioni:'Automations',nodered:'Node-RED',sicurezza:'What leaves the house',everyday:'Everyday actions',automations:'Automations',security:'What leaves the house'},
  src:'Source',origin:{auto:'worked out by the map',ha:'read from Home Assistant',nodered:'read from Node-RED',manual:'added by hand'},
  showDev:n=>`Show the ${n} devices`,hideDev:'Hide the devices',moreDev:n=>`and ${n} more`,
  secH:(n,w)=>`<b>${n}</b> ${n==1?'flow leaves':'flows leave'} the house${w?`<span class="wn">${w} worth checking</span>`:''}`,
  secN:'Counts what goes through Home Assistant. TVs, Echo devices and cameras can also talk to the cloud on their own. Tap a flow to see it on the map.',
  outside2:'internet ↑ · home boundary',more:n=>`Show all ${n}`,
  out:'leaves the house',in:'stays local',steps:'steps',step:'Step',of:'of',outside:'internet ↑',inside:'home ↓',
  via:n=>n?`Used by ${n} flows`:'No flow passes here',
  leg:['Cable','Wi-Fi','Zigbee','Internet','Inside the server','Stays local','Leaves the house'],
  sure:{read:'read',guess:'likely',unread:'not read'},sureL:['Likely link','Part not read'],partly:'partly not read',
  sureT:{read:'Read from the configuration',guess:'Goes over a link the map assumes',unread:'Part of it is decided while it runs or cannot be read'},
  expShow:'Show on the map',expHide:'Remove from the map',
  layEdit:'Edit layout',laySave:'Save',layReset:'Automatic layout',layCancel:'Cancel',
  layHint:'Drag the nodes. A tap without moving changes the side of the label. Keyboard: arrow keys move the selected node.',
  laySaved:'Layout saved.',layFail:'Could not save the layout.',layNone:'Nothing to save.',
  prev:'Previous',next:'Next',play:'Play',pause:'Pause',close:'Close',scen:'Flows',map:'Map'}};
const HFE_ICO = {prev:'<svg viewBox="0 0 24 24"><path d="M15.4 5.4 14 4l-8 8 8 8 1.4-1.4L8.8 12z"/></svg>',
 next:'<svg viewBox="0 0 24 24"><path d="M8.6 18.6 10 20l8-8-8-8-1.4 1.4 6.6 6.6z"/></svg>',
 play:'<svg viewBox="0 0 24 24"><path d="M8 5v14l11-7z"/></svg>',pause:'<svg viewBox="0 0 24 24"><path d="M7 5h4v14H7zm6 0h4v14h-4z"/></svg>'};
const ZC = {cloud:'c',net:'r',server:'s',device:'d'}, MC = {cable:'c',wifi:'w',zigbee:'z',internet:'i',internal:'p'}, POS = new Set(['u', 'd', 'l', 'r']);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const key = (a,b) => [a,b].sort().join('|');

class HomeFlowExplorer extends HTMLElement {
  static getStubConfig() { return {source: 'auto'}; }
  setConfig(c) {
    if (c && c.source === 'auto') {
      // the map comes from the Home Flow Explorer integration; the rest of the config adds or overrides
      this._raw = c; this._auto = true; this._loaded = false;
      if (this.isConnected) this._wait();
      return;
    }
    this._auto = false;
    if (!c || !Array.isArray(c.nodes) || !Array.isArray(c.scenarios)) throw new Error('home-flow-explorer: nodes and scenarios are required, or source: auto');
    this._apply(c);
  }
  _apply(c) {
    this.c = c; this.sc = 0; this.si = 0; this.playing = false; this.prog = 1; this.mob = null;
    this.nodes = {}; c.nodes.forEach(n => this.nodes[n.id] = n);
    this.S = c.scenarios;
    this.groups = [...new Set(this.S.map(s => s.group || 'gesti'))];
    this.grp = this.groups[0];
    if (this.isConnected) this.build();
  }
  _msg(text) {
    if (!this.root) this.root = this.attachShadow({mode:'open'});
    this.root.innerHTML = `<style>${HFE_CSS}</style><div class="wrap"><p class="lead">${esc(text)}</p></div>`;
  }
  _wait() {
    const it = String((this._raw && this._raw.language) || (this._h && this._h.language) || document.documentElement.lang || 'en').startsWith('it');
    this._msg(it ? 'Preparo la mappa…' : 'Building the map…');
    if (this._h) this._fetch();
  }
  _fetch() {
    if (this._loading || this._loaded || !this._h) return;
    this._loading = true;
    const it = String((this._raw && this._raw.language) || this._h.language || 'en').startsWith('it');
    this._h.callWS({type: 'home_flow_explorer/graph', language: String(this._h.language || '')}).then(data => {
      this._loading = false; this._loaded = true;
      this._saved = data.layout || {};
      this._apply(HomeFlowExplorer.merge(data, this._raw || {}));
    }).catch(err => {
      this._loading = false;
      const code = err && (err.code || err.error && err.error.code);
      this._msg(code === 'unknown_command' || code === 'not_configured'
        ? (it ? 'Aggiungi e configura l\'integrazione Home Flow Explorer per generare la mappa.' : 'Add and set up the Home Flow Explorer integration to build the map.')
        : code === 'unauthorized'
          ? (it ? 'La mappa descrive tutta la rete: la vedono solo gli amministratori.' : 'The map describes the whole network: only administrators can see it.')
          : (it ? 'Non riesco a generare la mappa: ' : 'Could not build the map: ') + ((err && err.message) || code || ''));
    });
  }
  static merge(auto, raw) {
    const m = {...auto};
    for (const k of ['title', 'intro', 'note', 'language', 'start', 'autoplay', 'group_labels', 'debug']) if (raw[k] !== undefined) m[k] = raw[k];
    const lay = HomeFlowExplorer.mergeLayout(auto.layout, raw.layout);
    if (lay) m.layout = lay;
    const byId = (base, add) => { const out = (base || []).map(x => ({...x})); for (const x of add || []) { const i = out.findIndex(y => y.id === x.id); if (i >= 0) out[i] = {...out[i], ...x}; else out.push(x); } return out; };
    m.nodes = byId(auto.nodes, raw.nodes);
    m.boxes = byId(auto.boxes, raw.boxes);
    m.scenarios = byId(auto.scenarios, raw.scenarios);
    // an edge listed in the card replaces the generated one between the same two nodes; new pairs are added
    const mine = new Map((raw.edges || []).filter(Array.isArray).map(e => [key(e[0], e[1]), e]));
    m.edges = [...(auto.edges || []).map(e => { const k = key(e[0], e[1]), r = mine.get(k); mine.delete(k); return r || e; }), ...mine.values()];
    const cut = new Set((raw.hide_edges || []).filter(Array.isArray).map(e => key(e[0], e[1])));
    if (cut.size) {
      m.edges = m.edges.filter(e => !cut.has(key(e[0], e[1])));
      m.scenarios = m.scenarios.filter(s => !s.steps.some(st => st.path.some((p, i) => i && cut.has(key(st.path[i - 1], p)))));
    }
    const hide = new Set(raw.hide || []);
    if (hide.size) {
      m.nodes = m.nodes.filter(n => !hide.has(n.id));
      m.edges = m.edges.filter(e => !hide.has(e[0]) && !hide.has(e[1]));
      m.scenarios = m.scenarios.filter(s => !hide.has(s.id) && !s.steps.some(st => st.path.some(p => hide.has(p))));
    }
    return m;
  }
  // positions saved by the integration, with the ones in the card configuration winning
  static mergeLayout(saved, mine) {
    const out = {};
    for (const md of ['desktop', 'mobile']) {
      const a = saved && saved[md], r = mine && mine[md];
      if (a || r) out[md] = {...a, ...r, nodes: {...(a && a.nodes), ...(r && r.nodes)}};
    }
    return Object.keys(out).length ? out : null;
  }
  set hass(h) { this._h = h; if (this._auto && !this._loaded) this._fetch(); const d = !!(h && h.themes && h.themes.darkMode); if (d !== this._dark) { this._dark = d; this.toggleAttribute('dark', d); } }
  getCardSize() { return 14; }
  connectedCallback() {
    if (this._hass === undefined && !this.hasAttribute('dark') && matchMedia('(prefers-color-scheme: dark)').matches && this.c && this.c.standalone) this.setAttribute('dark', '');
    if (this._auto && !this._loaded) { this._wait(); return; }
    if (this.c && !this.built) this.build();
  }
  disconnectedCallback() { cancelAnimationFrame(this.anim); clearTimeout(this.timer); this.ro && this.ro.disconnect(); this.built = false; this._loading = false; }
  $(s) { return this.root.querySelector(s); }
  build() {
    this.built = true; this.ro && this.ro.disconnect();
    if (!this.root) this.root = this.attachShadow({mode:'open'});
    const c = this.c, lang = String(c.language || (this._h && this._h.language) || document.documentElement.lang || 'en').slice(0, 2);
    const t = this.t = HFE_I18N[lang] || HFE_I18N.en;
    if (c.standalone) this.toggleAttribute('dark', matchMedia('(prefers-color-scheme: dark)').matches);
    const gl = g => (c.group_labels && c.group_labels[g]) || t.groups[g] || g;
    this.root.innerHTML = `<style>${HFE_CSS}</style><div class="wrap">
${c.title ? `<h1>${esc(c.title)}</h1>` : ''}<p class="lead">${esc(c.intro || t.lead)}</p>${c.note ? `<p class="note">${esc(c.note)}</p>` : ''}
${this.groups.length > 1 ? `<div class="tabs" role="tablist">${this.groups.map(g => `<button class="tab" role="tab" type="button" data-g="${esc(g)}">${esc(gl(g))}</button>`).join('')}</div>` : '<div style="height:14px"></div>'}
${this._secHtml()}<nav class="cards" aria-label="${t.scen}"></nav><p class="hint">${esc(t.hint)}</p>
<div class="main"><div class="figw"><div class="lay"></div><div class="mapw"></div>
<div class="leg"><span><i style="border-color:var(--mute)"></i>${t.leg[0]}</span><span><i style="border-top-style:dashed;border-color:var(--wifi)"></i>${t.leg[1]}</span><span><i style="border-top-style:dotted;border-color:var(--zig)"></i>${t.leg[2]}</span><span><i style="border-top-style:dotted;border-color:var(--cld)"></i>${t.leg[3]}</span><span><i style="border-color:var(--loc)"></i>${t.leg[4]}</span><span><i class="dt" style="background:var(--loc)"></i>${t.leg[5]}</span><span><i class="dt" style="background:var(--cld)"></i>${t.leg[6]}</span>${this._sureKey()}</div>
<div class="ni" role="dialog"><button class="nix" type="button" aria-label="${t.close}">×</button><h4></h4><p class="s"></p><p class="o"></p><p class="d"></p><div class="mem"></div><div class="nf"></div><h5></h5><div class="nil"></div></div></div>
<div class="ctl"><div class="cnt"><span class="cn"></span><b></b></div><button class="btn prev" type="button" aria-label="${t.prev}">${HFE_ICO.prev}</button><button class="btn pl" type="button"></button><button class="btn next" type="button" aria-label="${t.next}">${HFE_ICO.next}</button></div>
<aside><h2 class="scT"></h2><p class="scS"></p><p class="off"></p><div class="step"><span class="tag"></span><span class="cf"></span><h3></h3><p class="stD"></p><dl></dl></div><ol></ol></aside></div></div>`;
    this.mapw = this.$('.mapw'); this.fig = this.$('.figw'); this.wrap = this.$('.wrap');
    this.root.querySelectorAll('.tab').forEach(b => b.onclick = () => this.cards(b.dataset.g));
    this.$('.cards').onclick = e => { const b = e.target.closest('.chip'); if (b) this.sel(+b.dataset.i, true); };
    this.$('ol').onclick = e => { const b = e.target.closest('button'); if (b) { this.playing = false; this.go(+b.dataset.i); } };
    this.$('.prev').onclick = () => { if (this.si > 0) { this.playing = false; this.go(this.si - 1); } };
    this.$('.next').onclick = () => { if (this.si < this.cur().steps.length - 1) { this.playing = false; this.go(this.si + 1); } };
    this.$('.pl').onclick = () => { this.playing = !this.playing; if (this.playing) this.go(this.si == this.cur().steps.length - 1 ? 0 : this.si + 1); else { clearTimeout(this.timer); this.ui(); } };
    this.mapw.onclick = e => { const g = e.target.closest('g.n'); if (g && !this._edit) this.info(g.dataset.id); };
    this.mapw.onkeydown = e => { const g = e.target.closest('g.n'); if (!g) return;
      if (this._edit) { const d = {ArrowLeft: [-10, 0], ArrowRight: [10, 0], ArrowUp: [0, -10], ArrowDown: [0, 10]}[e.key]; if (d) { e.preventDefault(); this._nudge(g.dataset.id, d[0], d[1]); } return; }
      if (e.key == 'Enter' || e.key == ' ') { e.preventDefault(); this.info(g.dataset.id); } };
    this.mapw.onpointerdown = e => this._down(e);
    this.mapw.onpointermove = e => this._move(e);
    this.mapw.onpointerup = e => this._up(e, true);
    this.mapw.onpointercancel = e => this._up(e, false);
    this.$('.lay').onclick = e => { const b = e.target.closest('button'); if (b) this._layAct(b.dataset.a); };
    this._layUi();
    this.$('.nix').onclick = () => this.$('.ni').classList.remove('open');
    const mo = this.$('.more'); if (mo) mo.onclick = () => this.$('.sec').classList.add('all');
    const sl = this.$('.secl'); if (sl) sl.onclick = e => { const b = e.target.closest('button'); if (b) this.info(b.dataset.n); };
    this.$('.nil').onclick = e => { const b = e.target.closest('button'); if (b) { this.$('.ni').classList.remove('open'); this.sel(+b.dataset.i, true); } };
    this.ro = new ResizeObserver(() => { try { this.resize(); } catch (e) { this.log('home-flow-explorer errore resize: ' + e); } }); this.ro.observe(this.wrap);
    try { this.resize(true); } catch (e) { this.log('home-flow-explorer errore draw: ' + (e && e.stack || e)); }
    const i0 = Math.max(0, this.S.findIndex(s => s.id === c.start));
    this.cards(this.S[i0].group || 'gesti'); this.sel(i0, c.autoplay !== false);
  }
  _flows() { return (this.c.security && this.c.security.flows) || []; }
  _secHtml() {
    const F = this._flows(), t = this.t, L = (this.c.security && this.c.security.labels) || {};
    const WH = (this.c.security && this.c.security.webhooks) || {}, wl = WH.items || [];
    const hooks = wl.length ? `<details class="whd"><summary>${esc(WH.title || 'Webhooks')} (${wl.length})</summary><ul>${wl.map(h => `<li><code>${esc(h.id)}</code><span class="${h.scope == 'cloud' ? 'c' : ''}">${esc(h.source)} · ${esc(h.label)}</span></li>`).join('')}</ul></details>` : '';
    if (!F.length) return wl.length ? `<section class="sec">${hooks}</section>` : '';
    const w = F.filter(f => f.level == 'warn').length;
    return `<section class="sec"><p class="sech">${t.secH(F.length, w)}</p><p class="secn">${esc(t.secN)}</p><ul class="secl">${F.map((f, i) => `<li class="${f.level == 'warn' ? 'w' : 'i'}${i >= Math.max(6, w) ? ' x' : ''}"><button type="button" data-n="${esc(f.node)}"><span class="lv">${esc(L[f.level] || f.level)}</span><b>${esc(f.title)}</b>${esc(f.why)}${f.what && f.what.length ? `<span class="wt">${esc(f.what.join(' · '))}</span>` : ''}</button></li>`).join('')}</ul>${F.length > Math.max(6, w) ? `<button class="more" type="button">${esc(t.more(F.length))}</button>` : ''}${hooks}</section>`;
  }
  _secMode() {
    const on = this.grp == 'sicurezza' || this.grp == 'security';
    const box = this.$('.sec'); if (box) box.classList.toggle('open', on);
    if (this.svg) { this.svg.classList.toggle('sec', on); const bt = this.svg.querySelector('.bt'); if (bt) bt.textContent = on ? this.t.outside2 : this.t.outside; }
  }
  resize(force) {
    const w = this.wrap.clientWidth || 800;
    this.wrap.classList.toggle('narrow', w < 900); this.wrap.classList.toggle('phone', w < 600);
    const m = (this.fig.clientWidth || w) < 640;
    if (force || m !== this.mob) { this.mob = m;
      try { this._place(); } catch (e) { this.log('home-flow-explorer layout: ' + e.name + ': ' + e.message + ' @' + e.line + ':' + e.column); throw e; }
      try { this.draw(); } catch (e) { this.log('home-flow-explorer draw: ' + e.name + ': ' + e.message + ' @' + e.line + ':' + e.column); throw e; } }
    this.fitH();
  }
  // Safari ignores the viewBox aspect ratio with height:auto: set an explicit height
  fitH() { if (!this.svg) return; const w = this.svg.getBoundingClientRect().width; if (w && this.W) this.svg.style.height = Math.round(w * (this.HH || this.H) / this.W) + 'px'; }
  cur() { return this.S[this.sc]; }
  // Method names start with _: HA sets properties such as layout and preview on cards, which would overwrite them
  _place() {
    const m = this.mob, W = m ? 400 : 1200, P = {}, ns = this.c.nodes, zone = n => ZC[n.zone] || 'd';
    const cl = ns.filter(n => zone(n) == 'c'), net = ns.filter(n => zone(n) == 'r'), srv = ns.filter(n => zone(n) == 's'), dev = ns.filter(n => zone(n) == 'd');
    const per = m ? 4 : 8; let y = m ? 62 : 80, rows = Math.ceil(cl.length / per) || 0;
    for (let r = 0; r < rows; r++) { const row = cl.slice(r * per, r * per + per); row.forEach((n, i) => P[n.id] = [(i + .5) * W / row.length, y, r == 0 ? 'u' : 'd']); if (r < rows - 1) y += m ? 88 : 95; }
    const by = rows ? y + (rows > 1 ? 70 : 55) : 20; this.by = by;
    if (net.length) { P[net[0].id] = [W / 2, by + 50, m ? 'l' : 'r']; const o = net.slice(1); o.forEach((n, i) => P[n.id] = [o.length == 1 ? W * .28 : (i + .5) * W / o.length, by + 130, 'd']); }
    let top = by + (net.length > 1 ? 205 : net.length ? 125 : 30);
    // devices: network-attached ones (Wi-Fi) above the servers, server-attached ones (Zigbee, USB) below
    const sid = new Set(srv.map(n => n.id)), E = this.c.edges || [];
    const onSrv = n => E.some(([a, b]) => (a == n.id && sid.has(b)) || (b == n.id && sid.has(a)));
    const devA = dev.filter(n => !onSrv(n)), devB = dev.filter(onSrv);
    const dp = m ? 4 : 9, rowsOf = (list, y0) => { let y = y0; for (let r = 0; r * dp < list.length; r++) { const row = list.slice(r * dp, r * dp + dp); const sp = W / Math.max(row.length, m ? 3 : 6); row.forEach((n, i) => P[n.id] = [W / 2 + (i - (row.length - 1) / 2) * sp, y, 'd']); y += 100; } return y; };
    if (devA.length) top = rowsOf(devA, top + 15) - 10;
    const bm = {}; srv.forEach(n => { const b = n.box || '_s'; (bm[b] = bm[b] || []).push(n); });
    const bl = (this.c.boxes || []).reduce((a, b) => (a[b.id] = b.label, a), {});
    const cw = m ? 120 : 135, chh = 90, boxes = Object.keys(bm).map(id => { const list = bm[id], cols = Math.min(m ? 2 : 3, list.length), rws = Math.ceil(list.length / cols); return {id, list, cols, w: cols * cw + 20, h: 45 + rws * chh}; });
    const lines = []; let line = [], lw = 0;
    boxes.forEach(b => { if (line.length && lw + b.w + 20 > W - 20) { lines.push(line); line = []; lw = 0; } line.push(b); lw += b.w + (line.length > 1 ? 20 : 0); });
    if (line.length) lines.push(line);
    this.B = [];
    lines.forEach(L => { const tw = L.reduce((a, b) => a + b.w, 0) + 20 * (L.length - 1); let x = (W - tw) / 2, lh = 0;
      L.forEach(b => { this.B.push([x, top, b.w, b.h, bl[b.id] || (b.id == '_s' ? 'Server' : b.id)]);
        // snake order: odd rows run right to left, so chained nodes stay next to each other
        b.list.forEach((n, i) => { const r = Math.floor(i / b.cols), k = i % b.cols, col = r % 2 ? b.cols - 1 - k : k; P[n.id] = [x + 10 + (col + .5) * cw, top + 55 + r * chh, 'd']; }); x += b.w + 20; lh = Math.max(lh, b.h); });
      top += lh + 20; });
    let H = top + 10;
    if (devB.length) H = rowsOf(devB, top + 45) - 30;
    // manual coordinates, when given, win
    const man = this.c.layout && this.c.layout[m ? 'mobile' : 'desktop'];
    // manual layout comes from the card configuration: keep only numbers and the four label positions
    const num = v => { const x = Number(v); return Number.isFinite(x) ? x : 0; };
    if (man) {
      ns.forEach(n => { const v = man.nodes && man.nodes[n.id]; if (Array.isArray(v)) P[n.id] = [num(v[0]), num(v[1]), POS.has(v[2]) ? v[2] : 'd']; });
      if (Array.isArray(man.boxes)) this.B = man.boxes.filter(Array.isArray).map(b => [num(b[0]), num(b[1]), num(b[2]), num(b[3]), String(b[4] ?? '')]);
      if (man.height) H = num(man.height) || H; if (man.boundary) this.by = num(man.boundary);
    }
    this.P = P; this.W = W; this.H = H;
  }
  lab(x, y, pos, R, f1, f2) {
    if (pos == 'u') return [x, y - R - 6 - f2 - 3, x, y - R - 6, 'middle'];
    if (pos == 'd') return [x, y + R + f1, x, y + R + f1 + f2 + 3, 'middle'];
    const dx = pos == 'r' ? R + 9 : -R - 9; return [x + dx, y - 3, x + dx, y + f2 + 3, pos == 'r' ? 'start' : 'end'];
  }
  draw() {
    const m = this.mob, W = this.W, f1 = m ? 14 : 21, f2 = m ? 12 : 17, R = m ? 14 : 17, P = this.P, t = this.t; this.R = R;
    const fw = this.mapw.getBoundingClientRect().width || (m ? 380 : 800);
    // an opened group needs room below its node
    let H = this.H; for (const id of this._exp || []) { const q = P[id]; if (q) H = Math.max(H, q[1] + (m ? 56 : 80) + 30); }
    this.HH = H;
    const by = this.by;
    let h = this.c.nodes.some(n => n.zone == 'cloud') ? `<line class="bd" x1="10" y1="${by}" x2="${W - 10}" y2="${by}"/><text class="bt" x="${W - 10}" y="${by - 8}" text-anchor="end">${t.outside}</text><text class="bt" x="${W - 10}" y="${by + f2 + 6}" text-anchor="end">${t.inside}</text>` : '';
    h += this.B.map(b => `<rect class="bx" x="${b[0]}" y="${b[1]}" width="${b[2]}" height="${b[3]}" rx="14"/><text class="bxt" x="${b[0] + 12}" y="${b[1] + f2 + 4}">${esc(b[4])}</text>`).join('');
    h += (this.c.edges || []).map(([a, b, k, c]) => { const p = P[a], q = P[b]; if (!p || !q) return ''; return `<line class="e ${esc(MC[k] || k)}${c == 'guess' ? ' g' : ''}" data-k="${esc(key(a, b))}" data-a="${esc(a)}" data-b="${esc(b)}" x1="${p[0]}" y1="${p[1]}" x2="${q[0]}" y2="${q[1]}"/>`; }).join('');
    h += [...(this._exp || [])].map(id => this._sat(id, f2)).join('');
    h += this.c.nodes.map(n => { const p = P[n.id]; if (!p) return ''; const [x, y, pos] = p, l = this.lab(x, y, pos || 'd', R, f1, f2);
      return `<g class="n z${ZC[n.zone] || 'd'}${n.risk ? ' rk-' + esc(n.risk) : ''}" data-id="${esc(n.id)}" tabindex="0" role="button" aria-label="${esc(n.name)}"><circle class="hit" cx="${x}" cy="${y}" r="${R + 12}"/><circle class="nd" cx="${x}" cy="${y}" r="${R}"/><circle class="core" cx="${x}" cy="${y}" r="${R * .36}"/><rect class="pill" rx="6"/><text class="t1" x="${l[0]}" y="${l[1]}" text-anchor="${l[4]}">${esc(n.name)}</text><text class="t2" x="${l[2]}" y="${l[3]}" text-anchor="${l[4]}">${esc(n.sub)}</text></g>`; }).join('');
    h += `<g class="pk" style="display:none"><circle class="halo" r="${R * 1.15}"/><circle class="dot" r="${R * .55}"/><text class="q" style="font-size:${R * .9}px">?</text></g>`;
    // whole SVG built by the HTML parser: the most Safari-friendly way
    this.mapw.innerHTML = `<svg class="map" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${t.map}" style="height:${Math.round(fw * H / W)}px;--f1:${f1}px;--f2:${f2}px">${h}</svg>`;
    const svg = this.svg = this.mapw.querySelector('svg');
    // label background: union of the non-empty label lines (an empty line has a 0,0 box that would stretch it)
    svg.querySelectorAll('g.n').forEach(g => { try { const bs = [g.querySelector('.t1'), g.querySelector('.t2')].filter(x => x.textContent).map(x => x.getBBox()).filter(x => x.width), r = g.querySelector('.pill');
      if (!bs.length) return;
      const x0 = Math.min(...bs.map(b => b.x)) - 5, y0 = Math.min(...bs.map(b => b.y)) - 1, x1 = Math.max(...bs.map(b => b.x + b.width)) + 5, y1 = Math.max(...bs.map(b => b.y + b.height)) + 1;
      r.setAttribute('x', x0); r.setAttribute('y', y0); r.setAttribute('width', x1 - x0); r.setAttribute('height', y1 - y0); } catch (e) {} });
    this._secMode();
    if (this.S.length) { this.mark(); this.place(); }
    if (this.c.debug && !this._dbg) { this._dbg = 1; setTimeout(() => this.report(), 2500); }
  }
  report() {
    const r = this.svg.getBoundingClientRect(), f = this.fig.getBoundingClientRect();
    const msg = 'home-flow-explorer debug ' + JSON.stringify({v: '1.0.0', mob: this.mob, W: this.W, H: this.H, vb: this.svg.getAttribute('viewBox'), svg: [Math.round(r.width), Math.round(r.height)], fig: [Math.round(f.width), Math.round(f.height)], kids: this.svg.childElementCount, lines: this.svg.querySelectorAll('line').length, ns: this.svg.namespaceURI, ua: navigator.userAgent.slice(0, 140)});
    this.log(msg);
  }
  log(msg) {
    try { this._h && this._h.callService('system_log', 'write', {message: msg, level: 'warning', logger: 'home_flow_explorer'}); } catch (e) {}
  }
  isOut(s) { return !!s.out; }
  // how sure the map is of a step: generated steps say "read" or "unread", and a read step over an assumed link is only likely.
  // Steps written by hand say nothing, and neither does the card.
  static certainty(s, edges) {
    if (s.certainty == 'unread') return 'unread';
    if (s.certainty != 'read') return '';
    const g = new Set((edges || []).filter(e => e[3] == 'guess').map(e => key(e[0], e[1])));
    return s.path.some((p, i) => i && g.has(key(s.path[i - 1], p))) ? 'guess' : 'read';
  }
  _sure(s) { return HomeFlowExplorer.certainty(s, this.c.edges); }
  // where a flow ends up: 'out', 'in', or 'na' when nothing seen leaves the house but a part was not read
  static reach(c) { return c.out || c.steps.some(s => s.out) ? 'out' : c.steps.some(s => s.certainty == 'unread') ? 'na' : 'in'; }
  _sureKey() {
    const all = new Set(this.S.flatMap(c => c.steps.map(s => this._sure(s)))), L = this.t.sureL;
    return ((this.c.edges || []).some(e => e[3] == 'guess') ? `<span><i class="gl" style="border-top-color:var(--mute)"></i>${L[0]}</span>` : '') + (all.has('unread') ? `<span><b class="q">?</b>${L[1]}</span>` : '');
  }
  mark() {
    const s = this.cur().steps[this.si], p = s.path, ks = new Set();
    for (let i = 0; i < p.length - 1; i++) ks.add(key(p[i], p[i + 1]));
    this.svg.classList.add('run');
    this.svg.querySelectorAll('.e').forEach(e => e.classList.toggle('on', ks.has(e.dataset.k)));
    this.svg.querySelectorAll('g.n').forEach(g => g.classList.toggle('on', p.includes(g.dataset.id)));
    this.svg.querySelector('.pk').classList.toggle('un', this._sure(s) == 'unread');
    this.svg.style.setProperty('--pk', s.out ? 'var(--cld)' : s.certainty == 'unread' ? 'var(--mute)' : 'var(--loc)');
  }
  at(t) {
    const Q = this.cur().steps[this.si].path.map(id => this.P[id]).filter(Boolean); if (!Q.length) return [0, 0]; if (Q.length < 2) return Q[0];
    const seg = []; let tot = 0; for (let i = 0; i < Q.length - 1; i++) { const d = Math.hypot(Q[i + 1][0] - Q[i][0], Q[i + 1][1] - Q[i][1]); seg.push(d); tot += d; }
    let d = t * tot; for (let i = 0; i < seg.length; i++) { if (d <= seg[i] || i == seg.length - 1) { const f = seg[i] ? Math.min(1, d / seg[i]) : 1; return [Q[i][0] + (Q[i + 1][0] - Q[i][0]) * f, Q[i][1] + (Q[i + 1][1] - Q[i][1]) * f]; } d -= seg[i]; }
  }
  place() { const g = this.svg.querySelector('.pk'); if (!g) return; const q = this.at(this.prog); g.style.display = ''; g.setAttribute('transform', `translate(${q[0]},${q[1]})`); }
  run() {
    cancelAnimationFrame(this.anim); clearTimeout(this.timer);
    const s = this.cur().steps[this.si], hops = Math.max(1, s.path.length - 1), red = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const dur = red ? 0 : Math.min(4200, 650 + hops * 520), t0 = performance.now(); this.prog = 0;
    const f = now => { this.prog = dur ? Math.min(1, (now - t0) / dur) : 1; this.place();
      if (this.prog < 1) this.anim = requestAnimationFrame(f);
      else if (this.playing) { if (this.si < this.cur().steps.length - 1) this.timer = setTimeout(() => this.go(this.si + 1), 2600); else { this.playing = false; this.ui(); } } };
    this.anim = requestAnimationFrame(f);
  }
  ui() { const b = this.$('.pl'); b.innerHTML = this.playing ? HFE_ICO.pause : HFE_ICO.play; b.setAttribute('aria-label', this.playing ? this.t.pause : this.t.play);
    this.$('.prev').disabled = this.si == 0; this.$('.next').disabled = this.si == this.cur().steps.length - 1; }
  _panel() {
    const c = this.cur(), s = c.steps[this.si], t = this.t;
    this.$('.cn').textContent = `${t.step} ${this.si + 1} ${t.of} ${c.steps.length}`; this.$('.cnt b').textContent = s.title;
    const k = this.$('.tag'); k.textContent = s.out ? t.out : t.in; k.className = 'tag' + (s.out ? ' c' : ''); k.hidden = !s.out && s.certainty == 'unread';
    const q = this._sure(s), cf = this.$('.cf'); cf.textContent = q ? t.sure[q] : ''; cf.className = 'cf ' + q; cf.title = q ? t.sureT[q] : '';
    this.$('.step h3').textContent = s.title; this.$('.stD').textContent = s.text || '';
    this.$('dl').innerHTML = (s.data || []).map(r => `<div><dt>${esc(r[0])}</dt><dd>${esc(r[1])}</dd></div>`).join('');
    this.$('dl').style.display = (s.data || []).length ? '' : 'none';
    this.root.querySelectorAll('ol button').forEach((b, i) => b.classList.toggle('on', i == this.si));
    this.ui();
  }
  go(i) { this.si = i; this.mark(); this._panel(); this.run(); }
  cards(g) {
    this.grp = g; const t = this.t; this._secMode();
    this.root.querySelectorAll('.tab').forEach(b => b.setAttribute('aria-selected', b.dataset.g == g));
    this.$('.cards').innerHTML = this.S.map((c, i) => { if ((c.group || 'gesti') != g) return ''; const o = HomeFlowExplorer.reach(c), un = c.steps.some(s => s.certainty == 'unread'), txt = [o == 'out' ? t.out : o == 'in' ? t.in : '', `${c.steps.length} ${t.steps}`, un ? t.partly : ''].filter(Boolean).join(' · ');
      return `<button class="chip ${{out: 'c', in: 'l', na: 'na'}[o]}" type="button" data-i="${i}" aria-pressed="${i == this.sc}">${esc(c.title)}<small>${txt}</small></button>`; }).join('');
  }
  sel(i, auto) {
    this.sc = i; this.si = 0; this.playing = auto; const c = this.cur(), o = HomeFlowExplorer.reach(c);
    if ((c.group || 'gesti') != this.grp) this.cards(c.group || 'gesti'); else this.root.querySelectorAll('.chip').forEach(b => b.setAttribute('aria-pressed', +b.dataset.i == i));
    this.$('.scT').textContent = c.title; this.$('.scS').textContent = c.summary || '';
    const off = this.$('.off'); off.textContent = c.offline || ''; off.className = 'off' + ({out: '', in: ' l', na: ' na'}[o]); off.style.display = c.offline ? '' : 'none';
    this.$('ol').innerHTML = c.steps.map((s, j) => `<li class="${s.out ? 'c' : 'l'}"><button type="button" data-i="${j}">${esc(s.title)}${['guess', 'unread'].includes(this._sure(s)) ? `<span class="cm">${this.t.sure[this._sure(s)]}</span>` : ''}</button></li>`).join('');
    this.go(0);
  }
  // a group opened on the map: its devices in a ring around the node (not part of any flow)
  _sat(id, f2) {
    const n = this.nodes[id], p = this.P[id]; if (!n || !p) return '';
    const all = n.members || [], names = all.slice(0, 24).map(m => m.name), more = all.length - names.length + (n.members_more || 0);
    if (more > 0) names.push('+' + more);
    const r = this.mob ? 56 : 80, rs = this.mob ? 5 : 7;
    return `<g class="sat">${names.map((nm, i) => { const a = -Math.PI / 2 + 2 * Math.PI * i / names.length, c = Math.cos(a), s = Math.sin(a), x = p[0] + r * c, y = p[1] + r * s;
      const tx = x + c * (rs + 5), ty = y + s * (rs + 5) + (s > .3 ? f2 : s < -.3 ? -3 : f2 / 3), an = c > .3 ? 'start' : c < -.3 ? 'end' : 'middle';
      return `<line x1="${p[0]}" y1="${p[1]}" x2="${x}" y2="${y}"/><circle cx="${x}" cy="${y}" r="${rs}"/><text x="${tx}" y="${ty}" text-anchor="${an}">${esc(String(nm).slice(0, 22))}</text>`; }).join('')}</g>`;
  }
  _mode() { return this.mob ? 'mobile' : 'desktop'; }
  _layUi(msg) {
    const box = this.$('.lay'), t = this.t; if (!box) return;
    if (!this._auto || !this._h) { box.innerHTML = ''; return; }
    box.innerHTML = this._edit
      ? `<span class="lt">${esc(msg || t.layHint)}</span><button class="lb pr" type="button" data-a="save">${t.laySave}</button><button class="lb" type="button" data-a="reset">${t.layReset}</button><button class="lb" type="button" data-a="cancel">${t.layCancel}</button>`
      : `<button class="lb" type="button" data-a="edit">${t.layEdit}</button>${msg ? `<span class="lt">${esc(msg)}</span>` : ''}`;
  }
  _layAct(a) {
    const t = this.t;
    if (a == 'edit') { this._edit = true; this._moved = {desktop: {}, mobile: {}}; this.wrap.classList.add('edit'); this.$('.ni').classList.remove('open'); this._layUi(); return; }
    if (a == 'cancel') { this._edit = false; this.wrap.classList.remove('edit'); this._layUi(); this.resize(true); return; }
    const reset = a == 'reset', lay = {};
    if (!reset) {
      const sv = this._saved || {};
      for (const md of ['desktop', 'mobile']) { const nodes = {...(sv[md] && sv[md].nodes), ...this._moved[md]}; if (Object.keys(nodes).length) lay[md] = {nodes}; }
      if (!Object.keys(this._moved.desktop).length && !Object.keys(this._moved.mobile).length) { this._layUi(t.layNone); return; }
    }
    this._h.callWS({type: 'home_flow_explorer/save_layout', layout: lay}).then(r => {
      this._saved = (r && r.layout) || {}; this._edit = false; this.wrap.classList.remove('edit');
      const l = HomeFlowExplorer.mergeLayout(this._saved, this._raw && this._raw.layout); if (l) this.c.layout = l; else delete this.c.layout;
      this._layUi(t.laySaved); this.resize(true);
    }).catch(() => this._layUi(t.layFail));
  }
  _pt(e) { const q = new DOMPoint(e.clientX, e.clientY).matrixTransform(this.svg.getScreenCTM().inverse()); return [q.x, q.y]; }
  _down(e) {
    if (!this._edit) return; const g = e.target.closest('g.n'), p = g && this.P[g.dataset.id]; if (!p) return;
    e.preventDefault(); const q = this._pt(e);
    this._drag = {id: g.dataset.id, g, dx: q[0] - p[0], dy: q[1] - p[1], x0: p[0], y0: p[1], moved: false};
    try { g.setPointerCapture(e.pointerId); } catch (x) {}
  }
  _move(e) {
    const d = this._drag; if (!d) return; const q = this._pt(e), p = this.P[d.id];
    const x = Math.max(0, Math.min(this.W, q[0] - d.dx)), y = Math.max(0, Math.min(this.H, q[1] - d.dy));
    if (!d.moved && Math.hypot(x - d.x0, y - d.y0) < 5) return;
    d.moved = true; p[0] = x; p[1] = y; d.g.setAttribute('transform', `translate(${x - d.x0},${y - d.y0})`);
    this.svg.querySelectorAll('line.e').forEach(l => { if (l.dataset.a == d.id) { l.setAttribute('x1', x); l.setAttribute('y1', y); } if (l.dataset.b == d.id) { l.setAttribute('x2', x); l.setAttribute('y2', y); } });
  }
  _up(e, ok) {
    const d = this._drag; if (!d) return; this._drag = null; const p = this.P[d.id];
    if (!ok) { p[0] = d.x0; p[1] = d.y0; this.draw(); return; }
    if (!d.moved) p[2] = {d: 'r', r: 'u', u: 'l', l: 'd'}[p[2] || 'd'];
    this._keep(d.id); this.draw();
  }
  _keep(id) { const p = this.P[id]; this._moved[this._mode()][id] = [Math.round(p[0]), Math.round(p[1]), p[2] || 'd']; }
  _nudge(id, dx, dy) {
    const p = this.P[id]; if (!p) return; p[0] = Math.max(0, Math.min(this.W, p[0] + dx)); p[1] = Math.max(0, Math.min(this.H, p[1] + dy));
    this._keep(id); this.draw(); const g = [...this.svg.querySelectorAll('g.n')].find(x => x.dataset.id == id); if (g) g.focus();
  }
  info(id) {
    const n = this.nodes[id], L = this.S.map((c, i) => [c, i]).filter(([c]) => c.steps.some(s => s.path.includes(id)));
    this.$('.ni h4').textContent = n.name; this.$('.ni .s').textContent = n.sub || ''; this.$('.ni .d').textContent = n.info || '';
    const t = this.t; this.$('.ni .o').textContent = n.origin ? `${t.src}: ${t.origin[n.origin] || n.origin}` : '';
    const mem = this.$('.mem'), M = n.members || [];
    mem.innerHTML = M.length ? `<button class="tg" type="button" aria-expanded="false">${esc(t.showDev(M.length + (n.members_more || 0)))}</button><ul hidden>${M.map(m => `<li>${esc(m.name)}${m.from || (m.also && m.also.length) ? ` <small>(${esc(m.from || m.also.join(', '))})</small>` : ''}</li>`).join('')}${n.members_more ? `<li><small>${esc(t.moreDev(n.members_more))}</small></li>` : ''}</ul>` : '';
    if (M.length && this.P[id]) { const on = this._exp && this._exp.has(id), b = document.createElement('button'); b.type = 'button'; b.className = 'tg ex'; b.textContent = on ? t.expHide : t.expShow;
      b.onclick = () => { this._exp = this._exp || new Set(); if (this._exp.has(id)) this._exp.delete(id); else this._exp.add(id); this.draw(); b.textContent = this._exp.has(id) ? t.expHide : t.expShow; };
      mem.appendChild(b); }
    const tg = mem.querySelector('.tg'); if (tg) tg.onclick = () => { const ul = mem.querySelector('ul'), open = ul.hidden; ul.hidden = !open; tg.setAttribute('aria-expanded', String(open)); tg.textContent = open ? t.hideDev : t.showDev(M.length + (n.members_more || 0)); };
    const F = this._flows().filter(f => f.node == id), lb = (this.c.security && this.c.security.labels) || {};
    this.$('.nf').innerHTML = F.map(f => `<p><span class="lv ${f.level == 'warn' ? 'w' : ''}">${esc(lb[f.level] || f.level)}</span> ${esc(f.why)}</p>`).join('');
    this.$('.ni h5').textContent = this.t.via(L.length);
    this.$('.nil').innerHTML = L.map(([c, i]) => `<button type="button" data-i="${i}">${esc(c.title)}</button>`).join('');
    this.$('.ni').classList.add('open');
  }
}
if (!customElements.get('home-flow-explorer')) customElements.define('home-flow-explorer', HomeFlowExplorer);
window.customCards = window.customCards || [];
if (!window.customCards.some(c => c.type === 'home-flow-explorer')) window.customCards.push({type:'home-flow-explorer', name:'Home Flow Explorer', description:'Interactive map of how messages travel through your smart home'});
