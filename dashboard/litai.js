/* Litai: no provider tokens, remote scripts, email HTML, or background video loads. */
(() => {
  'use strict';
  const root = document.getElementById('litai-root');
  const labels = {today:'Today',holdings:'Holdings',email:'Email',stocks:'Watchlist',news:'News',traffic:'Traffic',classes:'Classes',calendar:'Calendar',settings:'Settings & status'};
  const e = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const link = (url, title) => { try { return new URL(url).protocol === 'https:' ? `<a href="${e(url)}" target="_blank" rel="noopener noreferrer">${e(title)} ↗</a>` : e(title); } catch { return e(title); } };
  let data, tab='today', loading=false, lastSeen={}, lastVisit=null, currentSeen={}, sessionStarted=false;
  const dateValue = value => new Date(typeof value==='number' ? value*1000 : value).getTime();
  const stamp = value => {
    if (!value) return 'Never updated';
    const date = new Date(typeof value==='number' ? value*1000 : value);
    return Number.isNaN(date.getTime()) ? 'Publication time unavailable' : date.toLocaleString([], {dateStyle:'medium',timeStyle:'short',timeZone:data?.settings.timezone});
  };
  const empty = (title, body) => `<div class="lt-empty"><strong>${e(title)}</strong>${e(body)}</div>`;
  const badge = state => `<span class="lt-badge ${e(state)}">${e(state)}</span>`;
  const changed = item => lastVisit && lastSeen[item.change_id] !== item.change_signature;
  function status(source) {
    return `<div class="lt-status">${badge(source.state)}<span>${e(source.name||source.title||"Source")} · ${e(stamp(source.updated))}</span></div>${source.error ? `<p class="lt-error">${e(source.error)}</p>`:''}`;
  }
  const itemMeta = item => `<small>${e(item.source || item.account || '')} · ${e(stamp(item.published || item.retrieved))}</small>${changed(item)?' <span class="lt-badge">New / changed</span>':''}`;
  function email() {
    const sources=data.sections.email;
    if (!sources.length) return empty('Your inbox, together.', 'Connect Gmail or Microsoft in Settings. Litai keeps each account separate; read-status sync needs separate permission. School accounts may need administrator approval.');
    const items=sources.flatMap(s=>s.items).sort((a,b)=>dateValue(b.published)-dateValue(a.published));
    return sources.map(status).join('') + ['needs attention','updates','newsletters'].map(group=>{
      const list=items.filter(x=>x.group===group);
      return `<h3>${e(group[0].toUpperCase()+group.slice(1))} · ${list.length}</h3>` + list.slice(0,tab==='today'?3:50).map(x=>`<article class="lt-item"><h3>${link(x.url,x.subject || '(No subject)')}</h3><small>${e(x.sender)}</small><p>${e(x.summary)}</p>${itemMeta(x)}<br><button type="button" data-open-email="${e(x.id)}" data-account="${e(x.account_id)}">Read in Litai</button><small>${e(x.is_read===false?'Unread':'Read status: '+(x.is_read===true?'read':'unknown'))}${x.read_error?' · '+e(x.read_error):''}</small><br><small>${e(x.summary_kind)}${x.summary_error?" · "+e(x.summary_error):""}${group==='needs attention'?' · unread; grouping is a heuristic':''}</small></article>`).join('');
    }).join('') + (!items.length ? empty('No cached messages yet.', 'A connected account polls at its configured interval. Up to 50 recent inbox messages per account appear here; Read-status changes follow your preferences and account permissions.') : '');
  }
  function stocks() {
    if (!data.sections.stocks.length) return empty('Keep your market in view.', 'Connect Robinhood or select an alternative provider in Settings.');
    return data.sections.stocks.map(s=>status(s)+s.items.map(x=>`<article class="lt-item"><h3>${e(x.symbol)} <small>${e(x.currency)}</small></h3><div class="lt-number">${Number.isFinite(x.price)?e(x.price.toLocaleString(undefined,{maximumFractionDigits:4})):'Unavailable'}</div>${x.error?`<p class="lt-error">${e(x.error)}</p>`:''}<p>${Number.isFinite(x.change)&&Number.isFinite(x.percent_change)?`${e(x.change)} (${e(x.percent_change)}%) vs ${e(x.change_basis||'previous close')}`:'Daily change unavailable'} · ${e(x.market_status)}</p>${itemMeta(x)}<br><small>${e(x.delay)} · fetched ${e(stamp(x.retrieved))}</small></article>`).join('')).join('');
  }
  function news() {
    const sources=data.sections.news;
    const seen=new Set();
    return ['local','world','video'].map(section=>{
      const feeds=sources.filter(s=>s.section===section);
      const items=feeds.flatMap(s=>s.items).filter(x=>{if(seen.has(x.id))return false;seen.add(x.id);return true;}).sort((a,b)=>dateValue(b.published)-dateValue(a.published));
      return `<h3>${section==='local'?e(data.settings.location || 'Local news'):section==='world'?'Around the world':'News in five minutes or less'}</h3>`+feeds.map(status).join('')+(!feeds.length?empty(section==='video'?'Short news videos':'Choose a local publisher',section==='video'?'Add the BBC News video feed in Settings and configure a YouTube Data API key. Verified short videos load only when you click.':'Set your location label and select a local publisher feed in Settings. Location is never tracked.'):'')+items.slice(0,tab==='today'?3:30).map(x=>`<article class="lt-item"><h3>${link(x.url,x.title)}</h3>${x.summary?`<p>${e(x.summary)}</p>`:''}${itemMeta(x)}<br><small>${e(x.summary_kind)}</small>${x.video_id&&x.duration?`<div class="lt-actions"><button class="lt-video" type="button" data-video="${e(x.video_id)}" data-title="${e(x.title)}">▶ Load publisher video · ${Math.ceil(x.duration/60)} min<br><small>Connects to YouTube on click</small></button></div>`:''}</article>`).join('')+(!items.length&&feeds.length?'<p class="lt-muted">No current stories cached. Check feed status above.</p>':'');
    }).join('');
  }
  function traffic() {
    if (!data.sections.traffic.length) return commuteSettings()+empty('A clearer road ahead.', 'Save a named route, direction, roads and commute window in Settings. Litai uses fixed endpoints; continuous location tracking is never needed.');
    return commuteSettings()+data.sections.traffic.map(s=>`<h3>${e(s.name)} · ${e(s.direction)}</h3>${status(s)}${data.commute?.enabled&&data.commute.routes.some(r=>'route:'+r.id===s.key)?(()=>{const r=data.commute.routes.find(r=>'route:'+r.id===s.key);return `<p>${e(r.basis)}${r.planned_departure?' · planned '+e(stamp(r.planned_departure)):''}</p><button type="button" data-commute-refresh="${e(r.id)}">Check this direction now</button>`;})():''}${!s.active_window?'<p class="lt-muted">Outside your commute window. Background refresh is paused for this route.</p>':''}`+s.items.map(x=>`<article class="lt-item"><div class="lt-number">${Math.ceil(x.seconds/60)} <small>min</small></div><p>${x.delay_seconds==null?'Traffic delay unavailable':`${Math.ceil(x.delay_seconds/60)} min traffic delay`} · ${(x.distance_meters/1609.344).toFixed(1)} mi</p><small>TomTom · ${x.forecast?'forecast departure '+e(stamp(x.departure)):'leaving now'} · fetched ${e(stamp(x.retrieved))}</small>${(x.route_alerts||[]).map(a=>`<p>${e(a.description)}${Number.isFinite(a.delay_seconds)?' · '+Math.ceil(a.delay_seconds/60)+' min delay':''}</p>`).join('')}${changed(x)?' <span class="lt-badge">Changed</span>':''}</article>`).join('')+`<p class="lt-muted">Roads: ${e(s.roads.join(', ')||'not specified')}</p>`+(s.incidents?`<h3>Area incidents · road-filtered when configured</h3>${status({...s.incidents,name:'TomTom incidents'})}`+s.incidents.items.map(x=>`<p>${e(x.description)}<br><small>${e(x.from)} → ${e(x.to)}</small></p>`).join('')+(s.incidents.state==='ready'&&!s.incidents.items.length?'<p class="lt-muted">No matching incidents returned in your selected area. Coverage may be incomplete.</p>':''):'<p class="lt-muted">Route traffic alerts appear above when TomTom supplies them. Additional area incidents need an optional bounding box; an empty result does not guarantee a clear road.</p>')).join('');
  }
  function today() {
    const b=data.briefing;
    if(!b)return empty('Briefing update needed','The server needs the in-app briefing update. Your existing sections remain available.');
    return `<div class="lt-card lt-full"><div class="lt-kicker">Your morning briefing · ${e(b.day)}</div><h2>Your day, at a glance.</h2><p>${e(b.message)}</p><small>${e(b.summary_kind)} · checked ${e(stamp(b.updated))}</small></div>`+
      b.sections.map(c=>`<section class="lt-card"><h2>${e(c.title)}</h2>${status(c)}<p>${e(c.text)}</p>${c.items.map(x=>`<article class="lt-item"><h3>${x.url?link(x.url,x.title):e(x.title)}</h3><small>${e(x.detail)}</small></article>`).join('')}<button type="button" data-tab="${e(c.id==='agenda'?'calendar':c.id)}">Open ${e(c.id==='agenda'?'calendar':c.title.toLowerCase())}</button></section>`).join('');
  }
  function commuteSettings() {
    const c=data.commute?.config;if(!c)return '';
    return `<section class="lt-card lt-full"><h2>Ewing ↔ NJIT school commute</h2><p>Monday–Thursday. Your usual departure is 7 a.m.; timed course events guide the return estimate. Assignment deadlines and online events do not count as classes.</p><p>${e(data.commute.endpoint_note)}</p><form id="lt-commute"><label><span><input type="checkbox" name="enabled" ${c.enabled?'checked':''}> Follow both school commute directions</span></label><label>Ewing starting point · latitude, longitude<input name="home" value="${e(c.home.join(', '))}" required></label><label>NJIT parking area · latitude, longitude<input name="campus" value="${e(c.campus.join(', '))}" required></label><label>Usual morning departure<input name="morning" type="time" value="${e(c.morning)}" required></label><label>Parking / walking buffer (minutes)<input name="parking_minutes" type="number" min="0" max="90" value="${c.parking_minutes}" required></label><label>Time after final class before leaving (minutes)<input name="return_buffer_minutes" type="number" min="0" max="90" value="${c.return_buffer_minutes}" required></label><button type="submit">Save school commute</button></form><h3>TomTom connection</h3><p>${data.connections.traffic?'Key configured on Mount Olympus.':'Traffic is disconnected until you add a free TomTom API key.'} Use your TomTom developer account to create a key with Routing access. No purchase is required. Never send the key in chat.</p><form id="lt-tomtom"><label>TomTom API key<input name="key" type="password" autocomplete="off" required></label><label><span><input name="confirm_free_plan" type="checkbox" required> I checked my free plan covers the app’s limits (18,000 routing and 2,000 incident requests per month); paid overages are disabled.</span></label><button type="submit">Save key securely</button></form></section>`;
  }
  function holdingsView() {
    const h=data.holdings,p=h.positions,d=h.daily;
    return status({...p,name:'Active holdings'})+(p.items.length?`<p class="lt-muted">${p.items.length} active positions · quantities and costs are encrypted on the server · checked ${e(stamp(p.updated))}</p>`:'')+p.items.map(x=>`<article class="lt-item"><h3>${e(x.symbol)} · ${e(x.asset_type)}</h3><small>${e(x.account)}</small><p>${e(x.quantity)} ${x.asset_type==='option'?'contracts':'units'} · ${e(x.position_type)}${Number.isFinite(x.average_cost)&&x.average_cost>0?` · average cost $${e(x.average_cost)}`:''}${x.expiration?` · expires ${e(x.expiration)} · contract …${e(x.contract_suffix)}`:''}</p>${x.quote?`<p>${x.asset_type==='option'?'Underlying':'Quote'}: ${Number.isFinite(x.quote.price)?e(x.quote.price):'unavailable'} · ${e(stamp(x.quote.published))}</p>`:''}${x.pending&&Object.keys(x.pending).length?`<p class="lt-error">Pending option events: ${e(JSON.stringify(x.pending))}</p>`:''}</article>`).join('')+(!p.items.length?empty('Choose the accounts to follow.', 'Connect Robinhood and select accounts in Settings. Empty or failed syncs are reported explicitly; no holdings are assumed.'):'')+`<h2>Daily holdings rundown · 6:00 a.m. Eastern</h2>${status({...d,name:'Daily rundown'})}`+d.items.map(report=>`<h3>${e(report.day)} · ${e(report.headline)}</h3><p class="lt-muted">${e(report.coverage)}<br>${e(report.summary_kind)}</p><h3>Largest observed moves</h3>${report.movers.map(x=>`<p>${e(x.symbol)} · ${e(x.percent_change)}% vs ${e(x.basis)} <small>as of ${e(stamp(x.published))}</small></p>`).join('')}<h3>Company news</h3>${report.news.map(x=>`<article class="lt-item"><h3>${e(x.symbol)} · ${link(x.url,x.title)}</h3><p>${e(x.summary)}</p>${itemMeta(x)}</article>`).join('')||'<p class="lt-muted">No company stories returned.</p>'}<h3>Recent SEC filings</h3>${report.filings.map(x=>`<p>${link(x.url,x.symbol+' · '+x.form+' · '+x.date)}<br><small>${e(x.description)} · ${e(x.source)}</small></p>`).join('')||'<p class="lt-muted">No matching filings returned.</p>'}${report.issues.length?`<details><summary>Coverage gaps · ${report.issues.length}</summary><p>${report.issues.map(e).join('<br>')}</p></details>`:''}`).join('');
  }
  function holdingsSettings() {
    const h=data.holdings;
    return `<section class="lt-card"><h2>Holdings monitoring</h2><p class="lt-muted">All active accounts were requested. Holdings are encrypted and used only for a factual daily rundown. The daily rundown is available in this app after 6:00 a.m. Eastern.</p>${h.accounts.length?`<form id="lt-holdings">${h.accounts.map(a=>`<label><span><input name="account" type="checkbox" value="${e(a.id)}" ${h.selected.includes(a.id)?'checked':''}> ${e(a.label)}</span></label>`).join('')}<button type="submit">Save monitored accounts</button></form>`:'<p class="lt-muted">Account choices appear after connecting Robinhood or importing an authorized read.</p>'}</section>`;
  }
  function marketSettings() {
    const m=data.market,s=data.settings;
    return `<section class="lt-card"><h2>Market watch · ${e(m.provider==='robinhood'?'Robinhood':'Twelve Data')}</h2><form id="lt-market-source"><label>Market source<select name="provider"><option value="robinhood" ${m.provider==='robinhood'?'selected':''}>My Robinhood watchlist · read-only</option><option value="twelve" ${m.provider==='twelve'?'selected':''}>Twelve Data · manual ticker list</option></select></label><button type="submit">Save market source</button></form><details ${m.provider==='robinhood'?'open':''}><summary>Robinhood connection</summary><p class="lt-muted">${e(m.account_label||'Use your actual Robinhood profile and watchlists. Account balances are not imported. Selected active holdings are encrypted and monitored read-only.')}</p><p>${badge(m.connected?'connected':'snapshot / not connected')}</p><p class="lt-muted">${e(m.authorization_note)}</p><p class="lt-muted">The existing Codex connection can supply an initial real snapshot. Mount Olympus needs its own authorization for background refresh. No brokerage password or Codex credentials are copied.</p>${m.connected?`<button type="button" data-disconnect="${e(m.account_id)}">Disconnect Robinhood from Litai</button>`:''}<button type="button" data-action="rh-connect">${m.connected?'Reconnect':'Connect'} Robinhood for automatic refresh ↗</button>${m.lists.length?`<form id="lt-market-list"><label>Robinhood watchlist<select name="list_id">${m.lists.map(x=>`<option value="${e(x.id)}" ${x.id===m.list_id?'selected':''}>${e(x.name)} · ${e(x.count)} items</option>`).join('')}</select></label><button type="submit">Use selected watchlist</button></form>`:''}<p class="lt-muted">Litai never adds, removes or edits Robinhood watchlist entries. Edit them in Robinhood; the next successful sync reflects your changes. Refresh uses the Stocks interval below and a local call budget.</p></details>${m.provider==='twelve'?`<form id="lt-watch"><label>Ticker symbols, separated by commas<input name="tickers" value="${e(s.watchlist.join(', '))}" placeholder="AAPL, MSFT, SPY" maxlength="750"></label><button type="submit">Save watchlist</button></form><p class="lt-muted">Twelve Data needs a server key and confirmed display rights. Requests are capped at 7/minute and 700/day.</p>`:''}</section>`;
  }
  function googleSetup() {
    if(data.connections.gmail)return '';
    return `<details open><summary>Set up Google connection</summary><p>Create a dedicated Google Cloud project, enable Gmail API, configure an External consent screen in Testing, add each Gmail address as a test user, and create a Web application client. Request only gmail.readonly. No paid services or public ingress are needed.</p><p>Authorized redirect URI: <code>https://homeserver.tail7acae5.ts.net/api/litai/oauth/gmail/callback</code></p><form id="lt-google-client"><label>Google OAuth web client ID<input name="client_id" required autocomplete="off" placeholder="…apps.googleusercontent.com"></label><label>Client secret<input name="client_secret" type="password" required autocomplete="off"></label><button type="submit">Save Google setup securely</button></form><small>Values stay in protected server configuration. Never paste secrets into chat. Then connect each Gmail account separately.</small></details>`;
  }
  function settings() {
    const s=data.settings;
    return `<section class="lt-card"><h2>Email connections</h2>${googleSetup()}<p class="lt-muted">Each account uses its provider’s consent screen. Read-only permissions: Gmail gmail.readonly; Microsoft delegated Mail.Read + offline_access. Mark-read is optional: Gmail gmail.modify / Microsoft Mail.ReadWrite are broader provider permissions. Litai only changes unread → read; it cannot send, archive, delete, or mark unread.</p>${data.sections.email.map(a=>`<div class="lt-item"><h3>${e(a.name)}</h3>${status(a)}<p>${a.can_mark_read?"Read-status sync authorized":"Read-only · reconnect to sync read status"}</p><button type="button" data-read-consent="${e(a.provider)}" data-label="${e(a.name)}">Enable / reconnect read-status sync ↗</button><button type="button" data-disconnect="${e(a.account_id)}">Disconnect from Litai</button></div>`).join('')}<form id="lt-connect"><label>Provider<select name="provider"><option value="gmail">Gmail / Google Workspace</option><option value="microsoft">Microsoft / Outlook / School</option></select></label><label>Account label<input name="label" type="text" required maxlength="120" placeholder="My school email"></label><button type="submit">Connect a read-only account ↗</button></form><form id="lt-read-policy"><label><span><input type="checkbox" name="on_open" ${data.mail_read_policy?.on_open?"checked":""}> Mark read when I open an email in Litai</span></label><label><span><input type="checkbox" name="on_summary" ${data.mail_read_policy?.on_summary?"checked":""}> Mark read after a new local AI summary succeeds</span></label><p>Scrolling, polling, provider previews, failed summaries and reused summaries do not change read status. These switches require mark-read consent for each account.</p><button type="submit">Save read-status preferences</button></form><p class="lt-muted">Configure OAuth clients and the separate encryption key on the server first. Microsoft labels are user supplied. Disconnect removes Litai data; revoke the provider grant to invalidate its refresh token.</p></section>
    <section class="lt-card"><h2>Connections & freshness</h2>${Object.entries(data.connections).filter(([k])=>k!=='config_error').map(([k,v])=>`<p>${e(k)}: ${badge(typeof v==='boolean'?(v?'configured':'not configured'):v)}</p>`).join('')}${data.connections.config_error?'<p class="lt-error">Provider configuration could not be read. Check JSON and mode 0600.</p>':''}<p class="lt-muted">Worker last completed: ${e(stamp(data.worker_tick))}</p><p class="lt-muted">Keys and OAuth clients are configured in ~/.config/homelab-dashboard/litai/providers.json. See dashboard/litai/README.md for setup and approved feed hosts. Provider secrets are never entered in this page.</p><button type="button" data-action="refresh">Refresh due providers</button></section>
    <section class="lt-card"><h2>Calendar connections</h2>${calendarSettings()}</section>
    ${marketSettings()}
    ${holdingsSettings()}
    <section class="lt-card"><h2>Daily preferences</h2><form id="lt-prefs"><label>Local area label<input name="location" value="${e(s.location)}" maxlength="120" placeholder="City or county, state"></label><label>Timezone<input name="timezone" value="${e(s.timezone)}" required></label><label>AI summaries<select name="summarization"><option value="off" ${s.summarization==='off'?'selected':''}>Off · provider previews only</option><option value="local" ${s.summarization==='local'?'selected':''}>Local Ollama · email previews only</option></select></label><p class="lt-muted">Enabling local summaries sends short email previews to the configured private Ollama worker. Output is labeled AI-generated and cannot trigger actions. External AI providers are disabled.</p><div class="lt-form-grid">${Object.entries(s.intervals).map(([k,v])=>`<label>${e(labels[k]||k)} refresh (seconds)<input type="number" name="${e(k)}" value="${v}" min="${['email','traffic','stocks'].includes(k)?300:900}" max="86400" required></label>`).join('')}</div><label>Cache retention (days)<input type="number" name="retention" min="1" max="30" value="${s.retention_days}" required></label><button type="submit">Save preferences</button></form></section>
    <section class="lt-card"><h2>News publishers</h2><p class="lt-muted">The area label does not perform geolocation or automatically select a feed. Add a trusted local publisher explicitly.</p>${s.feeds.map((f,i)=>`<div class="lt-item"><h3>${e(f.name)} · ${e(f.section)}</h3><p class="lt-muted">${e(f.url)}</p><button type="button" data-remove-feed="${i}">Remove source</button></div>`).join('')}<form id="lt-feed"><label>Publisher name<input name="name" maxlength="80" required></label><label>HTTPS RSS / Atom URL<input name="url" type="url" required placeholder="https://www.njspotlightnews.org/feed/"></label><label>Section<select name="section"><option value="local">Local</option><option value="world">World</option><option value="video">Short video</option></select></label><button type="submit">Add publisher feed</button></form><button type="button" data-action="bbc">Add BBC short news video feed</button><p class="lt-muted">Videos require a YouTube Data API key to verify duration ≤5 minutes and embedding permission. Only the approved BBC News channel is allowed in this version. No videos are downloaded.</p></section>
    <section class="lt-card"><h2>Saved routes</h2>${s.routes.map(r=>`<div class="lt-item"><h3>${e(r.name)} · ${e(r.direction)}</h3><p class="lt-muted">${e(r.origin.join(', '))} → ${e(r.destination.join(', '))}<br>${e(r.windows.map(w=>w.start+'–'+w.end).join(', ')||'All day')} · ${e(r.roads.join(', '))}</p><button type="button" data-remove-route="${e(r.id)}">Remove route</button></div>`).join('')}<form id="lt-route"><div class="lt-form-grid"><label>Route name<input name="name" required maxlength="100" placeholder="Campus commute"></label><label>Direction<input name="direction" required maxlength="100" placeholder="Home → Campus"></label><label>Origin: latitude, longitude<input name="origin" required placeholder="40.7, -74.2"></label><label>Destination: latitude, longitude<input name="destination" required placeholder="40.8, -74.1"></label></div><label>Road numbers, comma-separated<input name="roads" placeholder="I-280, I-78"></label><div class="lt-form-grid"><label>Usual start<input name="start" type="time"></label><label>Usual end<input name="end" type="time"></label></div><label>Days (0=Mon … 6=Sun)<input name="days" value="0,1,2,3,4"></label><label>Optional incident area: west,south,east,north<input name="bbox" placeholder="-74.3,40.6,-74.0,40.9"></label><small>A small incident area can include nearby roads; it is not an exact route corridor. Roads filter incident results, not the route chosen by TomTom. Add a separate route for the return direction.</small><button type="submit">Save route</button></form><details><summary>Edit all routes and sources</summary><p class="lt-muted">Advanced JSON editor: use this to change existing routes, multiple commute windows, or several sources at once. Coordinates stay private in Litai.</p><form id="lt-advanced"><label>Settings JSON<textarea name="json" rows="18" spellcheck="false">${e(JSON.stringify(s,null,2))}</textarea></label><button type="submit">Validate & save settings</button></form></details></section>`;
  }
  function agendaView() {
    const a=data.agenda;if(!a)return empty('Calendar unavailable','Update the Mount Olympus backend.');
    const now=Date.now()/1000;
    return `<p>${e(a.day)} · ${e(a.timezone)} · ${e(a.summary_kind)}</p><p>${e(a.message)}</p>`+a.sources.map(status).join('')+
      a.events.map(x=>`<article class="lt-item"><h3>${link(x.url,x.title)}</h3><p>${x.all_day?'All day':e(stamp(x.start))+' – '+e(stamp(x.end))}${!x.all_day&&x.end<=now?' · ended':!x.all_day&&x.start<=now?' · happening now':''}</p><small>${e(x.account)} · ${e(x.calendar)}${x.location?' · '+e(x.location):''}</small></article>`).join('')+
      (!a.events.length?'<p>No calendar events cached for today. Check connection and freshness above before relying on an empty agenda.</p>':'')+
      `<h3>Assignments due today · ${a.assignments.length}</h3>`+status({name:'Canvas',state:a.classes_state,updated:a.classes_updated,error:a.classes_error})+
      a.assignments.map(x=>`<article class="lt-item"><h3>${link(x.url,x.title)}</h3><p>${e(x.course)} · due ${e(stamp(x.due))}</p></article>`).join('')+
      `<button type="button" data-tab="settings">Manage calendar accounts</button>`;
  }
  function calendarSettings() {
    const a=data.agenda;
    return `<p>Connect each Google account separately with read-only calendar permission. Enable Google Calendar API in the existing Cloud project and add the calendar callback (see README). Selected and primary calendars are followed by default, up to twelve per account. Refresh: five minutes; no events are created or changed.</p><form id="lt-calendar-connect"><label>Account label / email<input name="label" type="email" required placeholder="you@gmail.com"></label><button type="submit" ${data.connections.gmail?'':'disabled'}>Connect Google Calendar ↗</button></form>`+
      (a?.sources||[]).map(source=>`<h3>${e(source.name)}</h3>${status(source)}<form class="lt-calendar-select"><input type="hidden" name="account_id" value="${e(source.account_id)}">${source.calendars.map(c=>`<label><span><input type="checkbox" name="calendar" value="${e(c.id)}" ${source.selected.includes(c.id)?'checked':''}> ${e(c.name)}${c.primary?' · primary':''}</span></label>`).join('')}<button type="submit">Save calendars</button></form><button type="button" data-disconnect="${e(source.account_id)}">Disconnect calendar</button>`).join('');
  }
  function classesView() {
    const c=data.classes;if(!c)return empty('Classes unavailable','Update the Mount Olympus backend.');
    const rows=items=>items.map(x=>`<article class="lt-item"><small>${e(x.course)}</small><h3>${link(x.url,x.title)}</h3><p>${x.due?'Due '+e(stamp(x.due)):'No due date published'}</p><p>${e(x.summary||'')}</p><small>${e(x.summary_kind||'Canvas')}</small></article>`).join('');
    return status({...c,name:'NJIT Canvas'})+`<p>${e(c.briefing)}</p>${c.coverage?`<p>${e(c.coverage)}</p>`:''}<small>Canvas sync every 15 minutes. Factual briefing, not AI. Verify instructor changes in Canvas.</small><h3>Upcoming · next 14 days</h3>${rows(c.upcoming)}<h3>Past due · not submitted in Canvas</h3>${rows(c.overdue)}<h3>No published due date</h3>${rows(c.undated)}<h3>Changed today</h3>${rows(c.changes)}<details ${c.connected?'':'open'}><summary>Canvas connection</summary><p>Canvas Account → Settings → Approved Integrations → New Access Token, if NJIT permits it. Enter the token here; never send it in chat. Personal tokens can inherit broad permissions; Mount Olympus only uses fixed GET courses and assignments routes. Provider-enforced read-only OAuth requires an administrator-issued scoped developer key.</p><form id="lt-canvas"><label>Canvas URL<input name="url" value="https://njit.instructure.com" type="url" required></label><label>Access token<input name="token" type="password" autocomplete="off" required></label><button type="submit">Connect Canvas securely</button></form>${c.connected?'<button type="button" data-action="canvas-disconnect">Disconnect & remove coursework</button>':''}</details><p class="lt-muted">Assignments supply dates and instruction excerpts. Syllabi, weekly schedules, lecture notes/slides, readings, and rubrics are needed for deeper study briefings. This version does not download course files or send coursework to external AI.</p>`;
  }
  function render() {
    const date=new Date().toLocaleDateString([], {weekday:'long',month:'long',day:'numeric',timeZone:data.settings.timezone});
    root.innerHTML=`<div class="lt-hero"><div class="lt-top"><div><div class="lt-kicker">Litai · A moment of clarity</div><h1>${e(tab==='today'?'Your day, in perspective.':labels[tab])}</h1><p>${e(date)} · ${e(data.settings.location || 'Mount Olympus')}</p><p>Your inbox, the world, and the road ahead.</p></div><button type="button" data-action="refresh">↻ Refresh</button></div></div>${data.preview?'<div class="lt-notice">Local preview · Provider polling is disabled. Empty states are real; no sample messages, quotes or routes are shown as live.</div>':''}${data.worker_error?`<div class="lt-notice">${e(data.worker_error)}</div>`:''}<div class="lt-tabs" aria-label="Litai sections">${Object.entries(labels).map(([id,label])=>`<button type="button" data-tab="${id}" aria-pressed="${id===tab}">${e(label)}</button>`).join('')}</div><div id="lt-flash" class="lt-flash" role="status"></div><div class="lt-grid">${tab==='today'?today():tab==='settings'?settings():`<section class="lt-card lt-full"><h2>${e(labels[tab])}</h2>${({email,stocks,news,traffic,classes:classesView,holdings:holdingsView,calendar:agendaView})[tab]()}</section>`}</div><p class="lt-muted">${e(data.privacy)} · Screen checked ${e(stamp(data.now))}</p>`;
  }
  async function api(path, body) {
    const response=await fetch('/api/litai/'+path,{credentials:'same-origin',cache:'no-store',...(body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})});
    const result=await response.json();
    if(!response.ok) throw new Error(result.error || 'Litai is unavailable.');
    return result;
  }
  function flash(message) { const el=document.getElementById('lt-flash'); if(el)el.textContent=message; }
  async function load(force=false) {
    if(loading || location.hash!=='#litai' || !force&&tab==='settings'&&data)return;
    loading=true;
    try {
      data=await api('snapshot');
      if(!sessionStarted) {
        try {const saved=JSON.parse(localStorage.getItem('litai-visit')||'null'); if(saved){lastSeen=saved.items||{};lastVisit=saved.time;}}catch{}
        sessionStarted=true;
      }
      currentSeen=Object.fromEntries(Object.values(data.sections).flatMap(s=>s.flatMap(x=>x.items)).map(x=>[x.change_id,x.change_signature]));
      render();
    } catch(error) { if(data)flash(error.message); else root.textContent=error.message; }
    finally {loading=false;}
  }
  function remember() { if(sessionStarted)try{localStorage.setItem('litai-visit',JSON.stringify({time:Date.now(),items:currentSeen}));}catch{} }
  async function save(settings) {const result=await api('settings',settings); await load(true);flash(result.message);}
  root.addEventListener('click',async event=>{
    const button=event.target.closest('button');if(!button)return;
    try {
      if(button.dataset.tab){tab=button.dataset.tab;render();return;}
      if(button.dataset.video){
        if(!/^[A-Za-z0-9_-]{11}$/.test(button.dataset.video))return;
        const frame=document.createElement('iframe'); frame.src='https://www.youtube.com/embed/'+button.dataset.video;
        frame.title=button.dataset.title;frame.referrerPolicy='strict-origin-when-cross-origin';frame.allow='encrypted-media; picture-in-picture';frame.allowFullscreen=true;
        button.replaceWith(frame);return;
      }
      if(button.dataset.openEmail){
        const dialog=document.createElement('dialog');dialog.className='lt-mail-dialog';
        dialog.innerHTML='<form method="dialog"><button type="submit">Close message</button></form><h2>Email</h2><p role="status">Loading message…</p>';
        document.body.append(dialog);dialog.addEventListener('close',()=>{dialog.remove();load(true);},{once:true});dialog.showModal();
        try {const r=await api('email/open',{account_id:button.dataset.account,message_id:button.dataset.openEmail});
          if(dialog.isConnected)dialog.querySelector('p').outerHTML=`<p role="status">${e(r.read_error||r.message)}</p><pre class="lt-mail-body">${e(r.body)}</pre>`;
        }catch(error){if(dialog.isConnected)dialog.querySelector('p').textContent=error.message;}return;
      }
      if(button.dataset.readConsent){const r=await api('connections/start',{provider:button.dataset.readConsent,label:button.dataset.label,permission_mode:'mark_read'});location.assign(r.url);return;}
      if(button.dataset.disconnect){const r=await api('connections/disconnect',{id:button.dataset.disconnect});await load(true);flash(r.message);return;}
      if(button.dataset.removeFeed!==undefined){const s=structuredClone(data.settings);s.feeds.splice(Number(button.dataset.removeFeed),1);await save(s);return;}
      if(button.dataset.removeRoute){const s=structuredClone(data.settings);s.routes=s.routes.filter(x=>x.id!==button.dataset.removeRoute);await save(s);return;}
      if(button.dataset.action==='canvas-disconnect'){const result=await api('classes/disconnect',{});await load(true);flash(result.message);return;}
      if(button.dataset.action==='rh-connect'){const result=await api('connections/start',{provider:'robinhood',label:'Robinhood'});location.assign(result.url);return;}
      if(button.dataset.action==='bbc'){
        const s=structuredClone(data.settings),url='https://www.youtube.com/feeds/videos.xml?channel_id=UC16niRr50-MSBwiO3YDb3RA';
        if(!s.feeds.some(x=>x.url===url))s.feeds.push({name:'BBC News video',url,section:'video'});await save(s);return;
      }
      if(button.dataset.commuteRefresh){const r=await api('commute/refresh',{route_id:button.dataset.commuteRefresh});await load(true);flash(r.message);return;}
      if(button.dataset.action==='refresh'){button.disabled=true;const r=await api('refresh',{});await load(true);flash(r.message);}
    }catch(error){flash(error.message);}finally{button.disabled=false;}
  });
  root.addEventListener('submit',async event=>{
    event.preventDefault(); const form=event.target, f=new FormData(form), fields=Object.fromEntries(f), button=form.querySelector('[type=submit]');
    button.disabled=true;
    try {
      if(form.id==='lt-commute'){const r=await api('commute/settings',{enabled:f.has('enabled'),home:fields.home.split(',').map(Number),campus:fields.campus.split(',').map(Number),morning:fields.morning,parking_minutes:Number(fields.parking_minutes),return_buffer_minutes:Number(fields.return_buffer_minutes)});await load(true);flash(r.message);return;}
      if(form.id==='lt-tomtom'){const payload={key:fields.key,confirm_free_plan:f.has('confirm_free_plan')};form.reset();const r=await api('connections/tomtom',payload);await load(true);flash(r.message);return;}
      if(form.id==='lt-read-policy'){const r=await api('email/read-policy',{on_open:f.has('on_open'),on_summary:f.has('on_summary')});await load(true);flash(r.message);return;}
      if(form.id==='lt-calendar-connect'){const r=await api('connections/start',{provider:'google_calendar',label:fields.label});location.assign(r.url);return;}
      if(form.classList.contains('lt-calendar-select')){const r=await api('calendar/settings',{account_id:fields.account_id,calendars:f.getAll('calendar')});await load(true);flash(r.message);return;}
      if(form.id==='lt-google-client'){const payload={client_id:fields.client_id,client_secret:fields.client_secret};form.reset();const result=await api('connections/google-client',payload);await load(true);flash(result.message);return;}
      if(form.id==='lt-canvas'){const value=fields.token;form.reset();const result=await api('classes/connect',{url:fields.url,token:value});await load(true);flash(result.message);return;}
      if(form.id==='lt-holdings'){const result=await api('holdings/settings',{accounts:f.getAll('account')});await load(true);flash(result.message);return;}
      if(form.id==='lt-market-source'||form.id==='lt-market-list'){const result=await api('market/settings',form.id==='lt-market-list'?{provider:'robinhood',list_id:fields.list_id}:fields);await load(true);flash(result.message);return;}
      if(form.id==='lt-connect'){const result=await api('connections/start',fields);location.assign(result.url);return;}
      const s=structuredClone(data.settings);
      if(form.id==='lt-watch')s.watchlist=fields.tickers.split(',').map(x=>x.trim().toUpperCase()).filter(Boolean);
      if(form.id==='lt-prefs'){
        s.location=fields.location;s.timezone=fields.timezone;s.summarization=fields.summarization;s.retention_days=Number(fields.retention);
        for(const key of Object.keys(s.intervals))s.intervals[key]=Number(fields[key]);
      }
      if(form.id==='lt-feed')s.feeds.push(fields);
      if(form.id==='lt-route'){
        const coord=value=>value.split(',').map(x=>Number(x.trim()));
        if(Boolean(fields.start)!==Boolean(fields.end))throw new Error('Set both commute start and end, or leave both empty for all day.');
        s.routes.push({id:'route-'+crypto.randomUUID().slice(0,8),name:fields.name,direction:fields.direction,origin:coord(fields.origin),destination:coord(fields.destination),roads:fields.roads.split(',').map(x=>x.trim()).filter(Boolean),windows:fields.start?[{start:fields.start,end:fields.end,days:coord(fields.days)}]:[],incident_bbox:fields.bbox?coord(fields.bbox):null});
      }
      await save(form.id==='lt-advanced'?JSON.parse(fields.json):s);
    }catch(error){flash(error.message);}finally{button.disabled=false;}
  });
  window.addEventListener('hashchange',()=>{if(location.hash==='#litai')load(true);else remember();});
  window.addEventListener('pagehide',remember);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)remember();else load();});
  document.getElementById('refresh').addEventListener('click',()=>{if(location.hash==='#litai')load(true);});
  setInterval(()=>{if(!document.hidden)load();},30000);
  load();
})();
