(() => {
  const root = document.querySelector('#shelf');
  const $ = sel => root.querySelector(sel);
  const el = (tag, text) => {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    return node;
  };
  const host = 'https://' + root.dataset.kind + '.douban.com';
  const query = $('input'), year = $('#year'), rating = $('#rating'), order = $('#order');
  const grid = $('#records'), more = $('#more');
  let group, visible, matches, currentState, records, covers = {}, lastCheck = 0, busy = false;

  // Group failed ISBNs into one lookup. Google's JSONP runs in an isolated frame.
  const lookups = new Map(), pending = new Map();
  let batchTimer;
  function requestBooks() {
    batchTimer = null;
    const batch = new Map(pending);
    pending.clear();
    const keys = [...batch.keys()].map(isbn => 'ISBN:' + isbn).join(',');
    const frame = el('iframe');
    frame.setAttribute('aria-hidden', 'true');
    frame.style.cssText = 'position:absolute;width:0;height:0;border:0;';
    frame.sandbox = 'allow-scripts';
    frame.referrerPolicy = 'no-referrer';
    frame.srcdoc = '<meta name="referrer" content="no-referrer">' +
      '<script>function shelfBooks(data){parent.postMessage(data,"*")}</script>' +
      '<script src="https://books.google.com/books?bibkeys=' + keys + '&amp;jscmd=viewapi&amp;callback=shelfBooks"></script>';
    const timer = setTimeout(() => finish(null), 12000);
    function receive(event) {
      if (event.source === frame.contentWindow) finish(event.data);
    }
    function finish(data) {
      clearTimeout(timer);
      window.removeEventListener('message', receive);
      frame.remove();
      for (const [isbn, resolve] of batch) {
        const entry = data?.['ISBN:' + isbn];
        const valid = url => typeof url === 'string' && (url.startsWith('https://books.google.com/books?') || url.startsWith('https://books.google.com/books/content?'));
        resolve(valid(entry?.thumbnail_url) && valid(entry?.info_url) ? entry : null);
      }
    }
    window.addEventListener('message', receive);
    document.body.append(frame);
  }

  async function extraBookCover(isbn, poster) {
    if (!/^([0-9]{13}|[0-9]{9}[0-9X])$/.test(isbn)) return;
    if (!lookups.has(isbn)) {
      lookups.set(isbn, new Promise(resolve => pending.set(isbn, resolve)));
      if (!batchTimer) batchTimer = setTimeout(requestBooks, 500);
    }
    const entry = await lookups.get(isbn);
    if (!entry || !poster.isConnected) return;
    const img = el('img');
    img.alt = '';
    img.referrerPolicy = 'no-referrer';
    img.onload = () => {
      if (!poster.isConnected || img.naturalWidth < 10) return;
      poster.append(img);
      const source = el('a', 'Google Books');
      source.href = entry.info_url;
      source.target = '_blank';
      source.rel = 'noopener noreferrer';
      source.className = 'google-book';
      poster.closest('article').append(source);
    };
    img.src = entry.thumbnail_url;
  }

  function showCover(poster, item) {
    const info = covers[item.id];
    if (!info) return;
    const sources = [];
    if (info.local) sources.push(root.dataset.base + '/img/shelf/' + root.dataset.kind + '/' + item.id + '.' + info.local);
    if (info.poster) sources.push('https://image.tmdb.org/t/p/w342' + info.poster);
    if (info.isbn) sources.push('https://covers.openlibrary.org/b/isbn/' + info.isbn + '-M.jpg?default=false');
    if (!sources.length) return;
    const img = el('img');
    img.alt = '';
    img.loading = 'lazy';
    img.referrerPolicy = 'no-referrer';
    img.onerror = () => {
      if (sources.length) img.src = sources.shift();
      else {
        img.remove();
        if (info.isbn && poster.isConnected) extraBookCover(info.isbn, poster);
      }
    };
    img.src = sources.shift();
    poster.append(img);
  }

  function card(item) {
    const article = el('article');
    const link = el('a');
    link.href = host + '/subject/' + item.id + '/';
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    const poster = el('div');
    poster.dataset.style = Number(item.id) % 6;
    poster.append(el('small', root.dataset.kind === 'movie' ? 'CINEMA' : 'BOOKS'),
      el('b', item.title.split(' / ')[0]));
    poster.className = 'shelf-cover';
    poster.setAttribute('aria-hidden', 'true');
    showCover(poster, item);
    const title = el('strong', item.title);
    title.title = item.title;
    link.append(poster, title);
    article.append(link);
    const meta = el('div');
    meta.className = 'shelf-meta';
    if (item.rating) {
      const stars = el('span', '★'.repeat(item.rating) + '☆'.repeat(5 - item.rating));
      stars.setAttribute('aria-label', item.rating + ' 星');
      meta.append(stars);
    }
    meta.append(el('time', item.date));
    article.append(meta);
    if (item.comment) {
      const details = el('details');
      details.append(el('summary', '短评'), el('p', item.comment));
      article.append(details);
    }
    return article;
  }

  function append() {
    const batch = matches.slice(visible, visible + 24);
    grid.append(...batch.map(card));
    visible += batch.length;
    more.hidden = visible >= matches.length;
    $('#results').textContent = matches.length ? (group.complete ? '' : '已收录 ' + group.items.length + ' 条 · ') + '显示 ' + visible + ' / ' + matches.length : '没有符合条件的记录';
  }

  function filter() {
    const key = query.value.trim().toLowerCase();
    matches = group.items.filter(i =>
      (i.title + ' ' + i.comment).toLowerCase().includes(key) &&
      i.date.startsWith(year.value) && (!rating.value || i.rating === Number(rating.value)));
    const byDate = (a, b) => (b.date || '9999').localeCompare(a.date || '9999');
    const sorters = {
      recent: byDate,
      old: (a, b) => (a.date || '9999').localeCompare(b.date || '9999'),
      high: (a, b) => b.rating - a.rating || byDate(a, b),
      low: (a, b) => (a.rating || 6) - (b.rating || 6) || byDate(a, b)
    };
    matches.sort(sorters[order.value]);
    $('#clear').hidden = !(query.value || year.value || rating.value || order.selectedIndex);
    grid.replaceChildren();
    visible = 0;
    append();
  }

  function reset() {
    year.value = rating.value = query.value = '';
    order.selectedIndex = 0;
    filter();
  }

  function select(state, data, preserve = false) {
    currentState = state;
    const oldYear = year.value;
    const oldVisible = visible;
    group = data[state];
    for (const btn of $('#states').children) btn.setAttribute('aria-pressed', btn.value === state);
    const years = [...new Set(group.items.map(i => i.date.slice(0, 4)).filter(Boolean))].sort().reverse();
    year.length = 1;
    years.forEach(y => year.add(new Option(y + ' 年', y)));
    year.disabled = !years.length;
    rating.disabled = !group.items.some(i => i.rating);
    order.disabled = !years.length && rating.disabled;
    $('#stamp').textContent = (group.complete ? '' : '仅收录 ' + group.items.length + ' 条公开记录 · ') +
      '数据更新于 ' + group.updated;
    $('#origin').href = host + '/people/Ja50nQiu/' + state;
    if (preserve) {
      year.value = years.includes(oldYear) ? oldYear : '';
      filter();
      while (!more.hidden && visible < oldVisible) append();
    } else reset();
  }

  async function read(url) {
    const response = await fetch(url, { cache: 'no-cache' });
    if (!response.ok) throw Error(response.status);
    return response.json();
  }

  async function refresh() {
    if (busy || document.hidden || Date.now() - lastCheck < 15 * 60 * 1000) return;
    busy = true;
    lastCheck = Date.now();
    try {
      const [data, art] = await Promise.all([
        read(root.dataset.source),
        read(root.dataset.base + '/data/douban/covers.json').catch(() => null)
      ]);
      const nextCovers = art?.[root.dataset.kind] || covers;
      const states = ['collect', 'do', 'wish'];
      if (!states.every(s => Array.isArray(data[s]?.items))) throw Error('missing category');
      if (JSON.stringify([data, nextCovers]) === JSON.stringify([records, covers])) return;
      records = data;
      covers = nextCovers;
      if (root.dataset.kind === 'movie') $('#credits').hidden = !Object.values(covers).some(c => c.poster);
      $('#states').replaceChildren();
      for (const state of states) {
        const part = data[state];
        const btn = el('button', part.label);
        btn.value = state;
        btn.append(el('span', String(part.total ?? part.items.length)));
        btn.onclick = () => select(state, data);
        $('#states').append(btn);
      }
      select(currentState || 'collect', data, Boolean(currentState));
      query.oninput = year.onchange = rating.onchange = order.onchange = filter;
      more.onclick = append;
      $('#clear').onclick = reset;
    } catch {
      if (!records) $('#results').textContent = '暂时无法加载记录，请刷新或在豆瓣查看。';
    } finally {
      busy = false;
    }
  }

  refresh();
  document.addEventListener('visibilitychange', refresh);
  window.setInterval(refresh, 15 * 60 * 1000);
})();
