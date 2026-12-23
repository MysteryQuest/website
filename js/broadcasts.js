(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const add = (parent, tag, text, style = '') => {
    const el = document.createElement(tag);
    el.textContent = text;
    el.className = style;
    parent.append(el);
    return el;
  };
  const date = value => new Date(value).toLocaleDateString('en-US', {
    year:'numeric', month:'short', day:'numeric', timeZone:'UTC'
  });
  const storyId = () => new URLSearchParams(location.hash.slice(1)).get('story');
  let platform = '', stories = [];
  const format = $('format'), search = $('search');

  function card(story, editions) {
    const box = add($('videos'), 'article', '', 'card');
    const first = editions[0];
    const art = add(box, 'a', '', 'broadcast-art');
    art.href = first.url;
    art.target = '_blank';
    art.rel = 'noopener noreferrer';
    art.setAttribute('aria-label', 'Watch '+first.title+' on '+first.platform);
    if (story.thumbnail) {
      const image = add(art,'img','');
      image.alt = '';
      image.loading = 'lazy';
      image.src = story.thumbnail;
    }
    add(art, 'span', '▶  '+first.platform+' · '+first.format);
    const body = add(box,'div','','broadcast-copy');
    add(body,'div',date(first.date)+' · '+editions.length+(editions.length===1?' edition':' editions'),'meta');
    add(body,'h2',story.title);
    const links = add(body,'div','','editions');
    for (const e of editions) {
      const repeated = editions.filter(x => x.platform===e.platform && x.format===e.format).length>1;
      const text = e.platform+' '+e.format+(repeated?' · '+date(e.date):'')+' ↗';
      const link = add(links,'a',text);
      link.href=e.url;
      link.title=e.title+' · '+date(e.date);
      link.target='_blank';
      link.rel='noopener noreferrer';
      if (storyId()) add(body,'p',date(e.date)+' · '+e.title);
    }
    const evidence = add(body,'div','','research-links');
    for (const [index,[label,path]] of story.links.entries()) {
      const count=story.links.filter(([name])=>name===label).length;
      add(evidence,'a',label+(count>1?' '+(index+1):'')).href=path;
    }
    if (!storyId()) add(evidence,'a','Story details').href='#story='+encodeURIComponent(story.id);
  }

  function render() {
    const query=search.value.toLowerCase().trim();
    const filtered=[];
    for (const story of stories) {
      if (storyId() && story.id!==storyId()) continue;
      if (![story.title,...story.editions.map(e=>e.title)].join(' ').toLowerCase().includes(query)) continue;
      const editions=story.editions.filter(e=>(!platform||platform===e.platform)&&(!format.value||format.value===e.format));
      if (editions.length) filtered.push({story, editions});
    }
    filtered.sort((a,b)=>b.editions[0].date.localeCompare(a.editions[0].date));
    $('videos').replaceChildren();
    for (const {story,editions} of filtered) card(story,editions);
    const n=filtered.length, total=filtered.reduce((sum,x)=>sum+x.editions.length,0);
    $('count').textContent=n?n+(n===1?' story':' stories')+' · '+total+(total===1?' publication':' publications'):'No matching stories. Try another filter.';
    $('reset').hidden=!(platform||query||format.value||storyId());
    for (const btn of $('platforms').children) btn.setAttribute('aria-pressed',String(btn.value===platform));
  }

  async function start() {
    const res=await fetch('api/broadcasts.json',{cache:'no-cache'});
    if (!res.ok) throw Error('Archive unavailable');
    const data=await res.json();
    stories=data.stories;
    const all=stories.flatMap(s=>s.editions);
    for (const label of ['',...new Set(all.map(e=>e.platform))]) {
      const btn=add($('platforms'),'button',label||'All platforms');
      btn.value=label;
      btn.onclick=()=>{platform=label;format.value='';render()};
    }
    for (const kind of [...new Set(all.map(e=>e.format))].sort()) add(format,'option',kind==='Replay'?'Live replays & premieres':kind).value=kind;
    $('sync').textContent='Last synced '+new Date(data.updated).toLocaleString('en-US',{dateStyle:'medium',timeStyle:'short',timeZone:'UTC'})+' UTC';
    for (const [name,stamp] of Object.entries(data.checked)) {
      if (stamp.slice(0,10)!==data.updated.slice(0,10)) add($('sync'),'span',name+' last checked '+date(stamp));
    }
    search.oninput=format.onchange=render;
    window.addEventListener('hashchange',()=>{
      platform='';format.value='';search.value='';render();
      $('count').scrollIntoView({block:'center'});
    });
    render();
  }
  start().catch(()=>{$('count').textContent='Broadcast archive is temporarily unavailable. Please refresh.'});
})();
