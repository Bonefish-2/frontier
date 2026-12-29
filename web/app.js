const $ = selector => document.querySelector(selector);
const issues = JSON.parse($('#issues').textContent);
const escapeText = text => String(text).replace(/[&<>"']/g, c =>
  ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[c]);
const href = url => /^https?:\/\//i.test(url) ? escapeText(url) : '#';
function storyLink(s) {
  return `<a href="${href(s.url)}" target="_blank" rel="noopener noreferrer">${escapeText(s.title)}</a>`;
}
const paths = {
  bookmark: 'M6 4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v17l-6-4-6 4z',
  paper: 'M5 4h16v15a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8h2M6 4v14M10 8h7M10 12h7M10 16h4',
  sources: 'M3 7l9-4 9 4-9 4zM3 12l9 4 9-4M3 17l9 4 9-4',
};
function icon(name, size=18) {
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="${paths[name]}"/></svg>`;
}
let section = 'Briefing', issue = issues[0], saved = [], visible = [];
try { saved = JSON.parse(localStorage.getItem('frontier.saved') || '[]'); } catch {}
function bookmark(s, i) {
  const active = saved.some(item => item.url === s.url);
  const label = active ? 'Remove bookmark' : 'Save story';
  return `<button type="button" class="bookmark" data-save="${i}" aria-label="${label}"
    title="${label}" aria-pressed="${active}">${icon('bookmark', 20)}</button>`;
}
function sourcesView() {
  const x = issue.sources.find(s => s.category === 'X');
  const status = x ? x.error || x.count + ' posts imported' + (x.note ? '. ' + x.note : '') : 'Watchlist only · No posts imported';
  return `<div class="columns"><section>
    <h2>Feed status</h2>
    <p>Counts include all dated entries in the latest feed, before filtering.</p>
    ${issue.sources.filter(s => s.category !== 'X').map(s =>
      `<div class="feed"><b>${escapeText(s.name)}</b><small>${escapeText(s.category)}</small>
        <span>${escapeText(s.error || s.count + ' entries')}</span></div>`).join('')}
    </section><aside><h2>X accounts</h2><p>${escapeText(status)}</p>
    ${Object.entries(issue.accounts).map(([handle,name]) =>
      `<a class="account" rel="noopener noreferrer" target="_blank" href="https://x.com/${encodeURIComponent(handle)}">
      <b>${escapeText(name)}</b> <span>@${escapeText(handle)}</span></a>`).join('')}
    </aside></div>`;
}

Object.assign(paths, {
  calendar:'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2M7 3v4m10-4v4M3 10h18',
  down:'M6 9l6 6 6-6',
  moon:'M20 14A9 9 0 0 1 10 3a9 9 0 1 0 10 11Z',
  sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
  search:'M18 10.5A7.5 7.5 0 1 1 3 10.5a7.5 7.5 0 1 1 15 0Zm-2 5.5 5 5',
  sunrise:'M2 17h20M6 21h12M6 17a6 6 0 0 1 12 0M12 3v4M4 7l2 2m12 0 2-2M2 13h1m18 0h1',
  bolt:'M14 2 4 14h7l-1 8 10-12h-7z',
  arrow:'M6 18 18 6M6 6h12v12'
});
const wordmark = `<button class="logo" aria-label="Frontier home" data-section="Briefing">
  <svg width="37" height="32" viewBox="0 0 40 34" fill="currentColor" aria-hidden="true">
    <path d="M1 31 16 3h7L8 31zM12 31 27 3h7L19 31zM23 31l9-17 7 17z"/></svg>frontier</button>`;
let category = 'All', query = '', dark = false;
try { dark = localStorage.getItem('frontier.theme') === 'dark'; } catch {}
const fmt = (e, weekday=false) => new Date(e.created.slice(0,10)+'T12:00:00')
  .toLocaleDateString('en-US', {year:'numeric', month:'long', day:'numeric', weekday:weekday?'long':undefined});

function header() {
  document.documentElement.dataset.mode = dark ? 'dark' : 'light';
  const tabs = {Briefing: 'paper', Saved: 'bookmark', Sources: 'sources'};
  $('header').innerHTML = `<div class="bar">${wordmark}
    <nav>${Object.entries(tabs).map(([name,symbol]) =>
      `<button data-section="${name}" aria-pressed="${name === section}">${icon(symbol)}${name}</button>`).join('')}</nav>
    <div class="controls"><button id="archive" aria-expanded="false">${icon('calendar',16)} Archive ${icon('down',14)}</button>
    <div hidden id="dates"><small>Past editions</small>
    ${issues.map((e,i) => `<button data-edition="${i}" aria-pressed="${e===issue}">${fmt(e)}</button>`).join('')}</div>
    <button id="theme" aria-label="Switch to ${dark?'light':'dark'} mode">${icon(dark?'sun':'moon',20)}</button></div></div>`;
}
function cover() {
  const count = issue.stories.length;
  const feeds = issue.sources.filter(s=>!s.error && s.count).length;
  const words = issue.stories.reduce((n,s)=>n+(s.title+' '+s.summary).trim().split(/\s+/).length,0);
  const title = {Briefing:'Morning Brief', Saved:'Saved stories', Sources:'Sources'}[section];
  const info = {
    Briefing: `${count} ${count===1?'story':'stories'} <i></i> ${feeds} ${feeds===1?'source':'sources'} <i></i> ${Math.ceil(words/180)} min read`,
    Saved:'Bookmarked in this browser',
    Sources:`${feeds} active feeds <i></i> ${Object.keys(issue.accounts).length} X accounts`
  };
  $('#cover').innerHTML = `<canvas width="2250" height="440" aria-hidden="true"></canvas>
    <div class="folio">${icon('sunrise',20)} ${fmt(issue,true)}</div>
    <h1>${title}</h1><div class="meta">${info[section]}</div>`;
  if (typeof paint === 'function') paint($('canvas'));
}
function tools() {
  const options = ['All', ...new Set((section==='Saved'?saved:issue.stories).map(s=>s.category))];
  if (!options.includes(category)) category='All';
  $('#tools').innerHTML = section === 'Sources' ? '' : `<div class="filters">
    ${options.map((name,i)=>`<button aria-pressed="${category===name}" data-category="${escapeText(name)}">${i?escapeText(name):'All stories'}</button>`).join('')}
    </div><label class="search">${icon('search')}<input type="search" aria-label="Search stories" placeholder="Search stories" value="${escapeText(query)}"></label>`;
  if ($('input')) $('input').oninput = e => {query=e.target.value; list();};
}
function age(s) {
  const minutes = Math.max(0, Math.floor((Date.parse(issue.created)-Date.parse(s.published))/60000));
  if (section==='Saved' || minutes>=1440) return new Date(s.published).toLocaleDateString('en-US',{month:'short',day:'numeric'});
  return minutes<60?`${minutes}m ago`:`${Math.floor(minutes/60)}h ago`;
}
function story(s,i) {
  const marks = {'TechCrunch':['TC','#00834b'],'The Guardian':['G','#15458a'],
    'Analytics India Magazine':['A','#d44b30'],'The Decoder':['D','#18243f'],
    'Latent Space':['L','#7057cb'],'The Verge':['V','#551cef'],'Google AI':['G','#3478db']};
  const [mark,color] = Object.hasOwn(marks,s.source) ? marks[s.source]:[s.source.slice(0,1),'#315da4'];
  return `<article>${bookmark(s,i)}
    <div class="byline"><span class="mark" style="background:${color}">${escapeText(mark)}</span>
    <b>${escapeText(s.source)}</b> <i></i> ${age(s)} <small>${escapeText(s.category)}</small></div>
    <h3>${storyLink(s)}</h3>
    ${s.summary ? `<p>${escapeText(s.summary)}</p>` : ''}
    ${s.also.length ? `<div class="also">Also covered by ${s.also.map(a=>`<a href="${href(a.url)}" target="_blank" rel="noopener noreferrer">${escapeText(a.source)}</a>`).join(', ')}</div>` : ''}</article>`;
}
function list() {
  if (section === 'Sources') { $('#reader').innerHTML = sourcesView(); return; }
  visible = (section === 'Saved' ? saved : issue.stories).filter(s=>
    (category==='All' || category===s.category) &&
    [s.source,s.title,s.summary].join(' ').toLowerCase().includes(query.trim().toLowerCase()));
  if (!visible.length) {
    const message = query || category!=='All' ? 'No matching stories' : section==='Saved' ?
      'No saved stories yet' : 'No new stories in this edition';
    $('#reader').innerHTML=`<h2 class="empty">${message}</h2>`;
    return;
  }
  const quick = section === 'Briefing' && visible.length>=6 ? Math.min(4,Math.floor(visible.length*.44)) : 0;
  const n = visible.length-quick;
  const side = quick ? `<aside><h2>${icon('bolt',21)} Quick reads</h2>${visible.slice(n).map((s,j) =>
    `<div class="short"><span>0${j+1}</span><div>${storyLink(s)}
    <div class="caption">${escapeText(s.source)} <i></i> ${age(s)}</div></div>${bookmark(s,n+j)}</div>`).join('')}</aside>` : '';
  $('#reader').innerHTML=`<div class="${quick?'columns':'single'}"><section>
    <h2>${section==='Saved'?'Reading list':query?'Results':'Top stories'}</h2>
    ${visible.slice(0,n).map(story).join('')}</section>${side}</div>`;
}
function render() {
  header(); cover(); tools(); list();
  const time = issue.created.slice(11,16);
  $('footer').textContent=`Frontier   ·   ${issue.hours}-hour edition   ·   Compiled at ${time} UTC${issue.created.slice(-6)}   ·   Headlines and excerpts from publishers`;
}
document.addEventListener('keydown', e => {
  if (e.key==='Escape') { $('#dates').hidden=true; $('#archive').setAttribute('aria-expanded','false'); }
});
document.addEventListener('click', event => {
  const btn = event.target.closest('button');
  const menu = $('#dates');
  menu.hidden = btn?.id==='archive' ? !menu.hidden : true;
  $('#archive').setAttribute('aria-expanded', String(!menu.hidden));
  if (!btn) return;
  const d=btn.dataset;
  if (d.section || d.edition!==undefined) {
    section=d.section || 'Briefing';
    if (section==='Briefing') issue=issues[Number(d.edition || 0)];
    category='All'; query=''; render();
    window.scrollTo(0,0);
  } else if (btn.id==='theme') {
    dark=!dark;
    try { localStorage.setItem('frontier.theme',dark?'dark':'light'); } catch {}
    header(); cover();
  } else if (d.category) {
    category=d.category; tools(); list();
  } else if (d.save!==undefined) {
    const s=visible[Number(d.save)];
    saved = saved.some(item=>item.url===s.url) ? saved.filter(item=>item.url!==s.url) : [s,...saved];
    try { localStorage.setItem('frontier.saved', JSON.stringify(saved)); }
    catch { alert('Browser storage is unavailable. Bookmarks will only last for this session.'); }
    if(section==='Saved') { tools(); list(); }
    else btn.outerHTML=bookmark(s,d.save);
  }
});
render();
