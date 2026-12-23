(() => {
  const area = document.getElementById('on-air');
  const grid = document.getElementById('air-grid');
  function add(parent, tag, label, style = '') {
    const node = document.createElement(tag);
    node.className = style;
    node.textContent = label;
    parent.append(node);
    return node;
  }

  function videoId(url) {
    if (!['www.youtube.com','youtube.com'].includes(url.hostname)) return '';
    const id = url.searchParams.get('v') || url.pathname.split('/shorts/')[1] || '';
    return /^[\w-]{11}$/.test(id) ? id : '';
  }

  function display(entry, featured) {
    const {story, edition, video} = entry;
    const card = add(grid, 'article', '', featured ? 'featured' : 'latest');
    const date = new Date(edition.date).toLocaleDateString('en-US', {
      month:'short', day:'numeric', year:'numeric', timeZone:'UTC'
    });
    const meta = add(card, 'div', '', 'air-meta');
    add(meta, 'span', featured ? 'Featured' : 'Latest', 'eyebrow');
    add(meta, 'span', date, 'air-date');
    if (video) {
      const frame = add(card, 'iframe', '', 'air-screen');
      frame.title = edition.title;
      frame.allowFullscreen = true;
      frame.allow = 'encrypted-media; picture-in-picture; fullscreen';
      frame.referrerPolicy = 'strict-origin-when-cross-origin';
      frame.src = 'https://www.youtube-nocookie.com/embed/' + video + '?rel=0';
    } else {
      const poster = add(card, 'a', '', 'air-screen');
      poster.href = edition.url;
      if (story.thumbnail?.startsWith('https://')) {
        const img = add(poster, 'img', '');
        img.src = story.thumbnail;
        img.alt = '';
      }
      add(poster, 'span', '▶ Watch on '+edition.platform+' ↗');
    }
    const title = add(card, 'h2', '');
    add(title, 'a', edition.title).href = edition.url;
    const links = add(card, 'div', '', 'air-links');
    add(links, 'a', edition.platform+' ↗').href = edition.url;
    const record = story.links.find(([,path])=>path.startsWith("case.html?")) || story.links.find(([,path])=>/^(case|article|hoax)\.html\?/.test(path));
    if (record) add(links,'a',record[0]+' →').href = record[1];
    add(links, 'a', 'Story details →').href = 'broadcasts.html#story='+encodeURIComponent(story.id);
  }

  async function load() {
    const response = await fetch('api/broadcasts.json', {cache:'no-cache'});
    if (!response.ok) throw Error('Feed unavailable');
    const {stories} = await response.json();
    window.homeBroadcasts = stories;
    const entries = [];
    for (const story of stories) {
      for (const edition of story.editions) {
        let url;
        try { url = new URL(edition.url); } catch { continue; }
        if (url.protocol !== 'https:' || !Number.isFinite(Date.parse(edition.date))) continue;
        entries.push({story, edition, video:videoId(url)});
      }
    }
    entries.sort((a,b)=>Date.parse(b.edition.date)-Date.parse(a.edition.date));
    const latest = entries[0];
    if (!latest) throw Error('No broadcasts');
    const candidates = entries.filter(e=>e.video && e.story.id!==latest.story.id);
    const featured = candidates.find(e=>e.video===area.dataset.feature)
      || candidates.find(e=>e.story.links.length && e.edition.format!=='Short') || candidates[0];
    grid.replaceChildren();
    if (featured) display(featured,true);
    display(latest,false);
  }

  load().catch(()=>{
    grid.replaceChildren();
    add(grid,'a','Open the broadcast archive →').href='broadcasts.html';
  });
})();
