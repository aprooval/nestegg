(() => {
  'use strict';
  const data = JSON.parse(document.getElementById('dashboard-data').textContent);
  const $ = id => document.getElementById(id);
  const escapeHTML = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const money = (v, cents = false) => new Intl.NumberFormat('en-US', {style:'currency', currency:'USD', maximumFractionDigits:cents ? 2 : 0, minimumFractionDigits:cents ? 2 : 0}).format(v);
  const signed = v => `${v < 0 ? '−' : '+'}${money(Math.abs(v))}`;
  const share = (value, total) => {const percent=total?value/total*100:0;return percent>0&&percent<.1?'<0.1%':`${percent.toFixed(1)}%`;};
  const parseDate = s => new Date(`${s}T12:00:00Z`);
  const dateText = (s, options = {month:'short', year:'numeric'}) => parseDate(s).toLocaleDateString('en-US', {...options, timeZone:'UTC'});
  const colors = {cash:'var(--cash)', tax_deferred:'var(--deferred)', tax_free:'var(--free)', after_tax:'var(--after)', unclassified:'var(--unknown)'};
  const storage = {get(k, fallback) {return JSON.parse(localStorage.getItem(k)) ?? fallback;}, set(k, v) {localStorage.setItem(k, JSON.stringify(v));}};
  const state = {range:'1Y', assetFilter:null, config:JSON.parse(JSON.stringify(data.config)), liabilityView:'lender'};
  const tooltip = $('chart-tooltip');
  let historyCursor = 0;

  function tip(html, x, y) {
    tooltip.innerHTML = html;
    tooltip.hidden = false;
    const box = tooltip.getBoundingClientRect();
    tooltip.style.left = `${Math.min(Math.max(8, x + 13), innerWidth - box.width - 10)}px`;
    tooltip.style.top = `${Math.min(Math.max(8, y - box.height - 12), innerHeight - box.height - 8)}px`;
  }
  function hideTip() {tooltip.hidden = true;}
  function bindTip(element, html) {
    element.addEventListener('pointermove', e => tip(html, e.clientX, e.clientY));
    element.addEventListener('pointerleave', hideTip);
    element.addEventListener('focus', () => {const r = element.getBoundingClientRect(); tip(html, r.x + r.width / 2, r.y);});
    element.addEventListener('blur', hideTip);
  }
  function pieces(account) {
    const override = state.config.accounts[account.id]?.category;
    if (override) return [{category:override, amount:account.balance, label:account.name}];
    if (account.source_allocations.length) return account.source_allocations;
    return [{category:account.category, amount:account.balance, label:account.name}];
  }
  function assetItems() {
    const totals = Object.fromEntries(Object.keys(data.categories).map(k => [k, 0]));
    data.accounts.filter(a => a.balance > 0).forEach(a => pieces(a).forEach(p => {totals[p.category] += p.amount;}));
    totals.unclassified += data.coverage.asset_gap;
    return Object.keys(data.categories).map(id => ({id, label:data.categories[id], value:totals[id], color:colors[id]}));
  }
  function loanLabel(loan) {
    if (/student/i.test(loan.type)) return 'Nelnet student loans';
    return loan.name.replace(/ Financial Services$/i, ' auto loan').replace(/ \(Manual\)$/i, '');
  }
  function liabilityItems() {
    const items = [];
    const palette = ['var(--debt)', 'var(--auto)', 'var(--cash)', 'var(--after)', 'var(--free)', 'var(--deferred)'];
    let cardIndex = 0;
    data.liabilities.forEach((loan, index) => {
      const color = loan.kind === 'credit_card' ? ['var(--after)','var(--free)'][cardIndex++ % 2] : /auto/i.test(loan.type) ? 'var(--auto)' : /student/i.test(loan.type) ? 'var(--debt)' : palette[index % palette.length];
      if (state.liabilityView === 'loan' && loan.groups.length > 1) {
        loan.groups.forEach((g, i) => items.push({id:`${loan.id}:${i}`, label:`Nelnet · ${g.name}`, value:g.principal + g.interest,
          color:palette[i % palette.length], note:`${(g.apr * 100).toFixed(2)}% APR · includes ${money(g.interest, true)} accrued interest`}));
      } else items.push({id:loan.id, label:loanLabel(loan), value:loan.balance, color});
    });
    if (data.coverage.liability_gap > .005) items.push({id:'unavailable', label:'Other / unavailable', value:data.coverage.liability_gap, color:'var(--unknown)'});
    return items;
  }

  function donut(targetId, legendId, items, total, label, onSelect) {
    const target = $(targetId);
    const circumference = 2 * Math.PI * 66;
    const denominator = items.reduce((s, i) => s + Math.max(0, i.value), 0);
    let offset = 0;
    const marks = items.map((item, index) => {
      const length = denominator ? Math.max(0, item.value) / denominator * circumference : 0;
      const mark = length > 0 ? `<circle class="donut-segment" data-item="${index}" cx="110" cy="94" r="66" fill="none" stroke="${item.color}" stroke-width="22" stroke-dasharray="${length} ${circumference}" stroke-dashoffset="${-offset}" transform="rotate(-90 110 94)" tabindex="0" role="button" aria-label="${escapeHTML(item.label)}: ${money(item.value, true)}"/>` : '';
      offset += length;
      return mark;
    }).join('');
    target.innerHTML = `<svg viewBox="0 0 220 190" role="img" aria-label="${escapeHTML(label)} allocation, total ${money(total, true)}"><circle cx="110" cy="94" r="66" fill="none" stroke="var(--bg)" stroke-width="22"/>${marks}<text class="donut-center-label" x="110" y="78">${escapeHTML(label.toUpperCase())}</text><text class="donut-center-value" x="110" y="104">${money(total)}</text><text class="donut-center-note" x="110" y="123">reported total</text></svg>`;
    $(legendId).innerHTML = items.map((item, index) => `<button class="legend-row ${state.assetFilter === item.id && targetId === 'asset-chart' ? 'active' : ''}" data-item="${index}"><span class="legend-dot" style="background:${item.color}"></span><span class="legend-name">${escapeHTML(item.label)}</span><span class="legend-amount">${money(item.value)}</span><span class="legend-share">${escapeHTML(share(item.value,denominator))}</span></button>`).join('');
    [...target.querySelectorAll('[data-item]'), ...$(legendId).querySelectorAll('[data-item]')].forEach(element => {
      const item = items[Number(element.dataset.item)];
      const detail = `<strong>${escapeHTML(item.label)}</strong><br>${money(item.value, true)} · ${escapeHTML(share(item.value,denominator))}${item.note ? `<small>${escapeHTML(item.note)}</small>` : ''}`;
      bindTip(element, detail);
      const select = () => {
        if (onSelect) onSelect(item);
        else {const r = element.getBoundingClientRect(); tip(detail, r.x + r.width / 2, r.y);}
      };
      element.addEventListener('click', select);
      element.addEventListener('keydown', e => {if (element.tagName.toLowerCase() === 'circle' && ['Enter', ' '].includes(e.key)) {e.preventDefault(); select();}});
    });
  }

  function renderAssets() {
    const items = assetItems();
    donut('asset-chart', 'asset-legend', items, data.totals.assets, 'Assets', item => {
      state.assetFilter = state.assetFilter === item.id ? null : item.id;
      renderAssets(); renderAccounts();
    });
    const unknown = items.find(i => i.id === 'unclassified').value;
    const unavailable = data.coverage.asset_gap;
    const visibleUnknown = Math.max(0, unknown-unavailable);
    if (unknown > .005) {
      const breakdown = [];
      if (visibleUnknown > .005) breakdown.push(`${money(visibleUnknown,true)} visible balances with unconfirmed tax treatment`);
      if (unavailable > .005) breakdown.push(`${money(unavailable,true)} unavailable account balances`);
      $('asset-note').innerHTML = `<strong>${money(unknown,true)} total unclassified</strong><br>${breakdown.join('<br>')}`;
    } else $('asset-note').textContent = 'Select a category to filter accounts.';
  }
  function renderLiabilities() {donut('liability-chart', 'liability-legend', liabilityItems(), data.totals.liabilities, 'Liabilities');}

  function selectedHistory() {
    if (state.range === 'ALL') return data.history;
    const cutoff = parseDate(data.as_of);
    cutoff.setUTCFullYear(cutoff.getUTCFullYear() - (state.range === '1Y' ? 1 : 3));
    const first = data.history.findIndex(r => parseDate(r.date) >= cutoff);
    return data.history.slice(Math.max(0, first - 1));
  }
  function renderHistory() {
    const rows = selectedHistory();
    const first = rows[0], last = rows[rows.length - 1];
    const delta = last.net_worth - first.net_worth;
    $('history-value').textContent = money(last.net_worth);
    $('history-change').textContent = signed(delta);
    $('history-change').classList.toggle('negative', delta < 0);
    $('history-period').textContent = 'change in selected period';
    $('history-dates').textContent = `${dateText(first.date)} — ${dateText(last.date)}`;
    const width = Math.max(300, $('history-chart').clientWidth), height = 239;
    const pad = {left:52, top:12, right:9, bottom:31};
    const plotWidth = width - pad.left - pad.right, plotHeight = height - pad.top - pad.bottom;
    const values = rows.map(r => r.net_worth);
    let min = Math.min(...values), max = Math.max(...values);
    const span = Math.max(1000, max - min);
    const step = 10 ** Math.floor(Math.log10(span / 3));
    min = Math.floor((min - span * .12) / step) * step;
    max = Math.ceil((max + span * .12) / step) * step;
    const startTime = parseDate(first.date).getTime(), endTime = parseDate(last.date).getTime();
    const x = row => pad.left + ((parseDate(row.date).getTime() - startTime) / Math.max(1, endTime - startTime)) * plotWidth;
    const y = value => pad.top + (max - value) / (max - min) * plotHeight;
    const points = rows.map(r => [x(r), y(r.net_worth)]);
    const line = points.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(2)},${p[1].toFixed(2)}`).join(' ');
    const bottom = pad.top + plotHeight;
    const area = `${line} L${points[points.length - 1][0]},${bottom} L${points[0][0]},${bottom} Z`;
    const ticks = Array.from({length:4}, (_, i) => min + (max - min) * i / 3);
    const axisMoney = v => `${v < 0 ? '−' : ''}$${Math.abs(v) >= 1000000 ? (Math.abs(v) / 1000000).toFixed(1) + 'm' : Math.round(Math.abs(v) / 1000) + 'k'}`;
    const grid = ticks.map(v => `<line class="chart-grid" x1="${pad.left}" x2="${width - pad.right}" y1="${y(v)}" y2="${y(v)}"/><text class="chart-tick" x="${pad.left - 10}" y="${y(v) + 3}" text-anchor="end">${axisMoney(v)}</text>`).join('');
    const count = width < 400 ? 4 : 6;
    const indices = [...new Set(Array.from({length:Math.min(count, rows.length)}, (_, i) => Math.round(i * (rows.length - 1) / Math.max(1, Math.min(count, rows.length) - 1))))];
    const labels = indices.map((i, n) => `<text class="chart-tick" x="${x(rows[i])}" y="${height - 4}" text-anchor="${n === 0 ? 'start' : n === indices.length - 1 ? 'end' : 'middle'}">${escapeHTML(dateText(rows[i].date, state.range === '1Y' ? {month:'short'} : {month:'short', year:'2-digit'}))}</text>`).join('');
    $('history-chart').innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Net worth from ${dateText(first.date)} to ${dateText(last.date)}. Use left and right arrows to inspect each snapshot." tabindex="0"><defs><linearGradient id="wealth-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="var(--primary)" stop-opacity=".12"/><stop offset="100%" stop-color="var(--primary)" stop-opacity="0"/></linearGradient></defs>${grid}<path d="${area}" fill="url(#wealth-fill)"/><path class="history-line" d="${line}"/><circle cx="${x(last)}" cy="${y(last.net_worth)}" r="4" fill="var(--primary)" stroke="var(--surface)" stroke-width="2"/><g id="history-hover" hidden><line x1="0" x2="0" y1="${pad.top}" y2="${bottom}" stroke="var(--faint)" stroke-width="1" stroke-dasharray="3 4"/><circle r="5" fill="var(--primary)" stroke="var(--surface)" stroke-width="2"/></g>${labels}<rect x="${pad.left}" y="${pad.top}" width="${plotWidth}" height="${plotHeight}" fill="transparent"/></svg>`;
    const svg = $('history-chart').querySelector('svg');
    function inspect(index, clientX, clientY) {
      historyCursor = index;
      const row = rows[index], hover = $('history-hover');
      hover.removeAttribute('hidden');
      hover.querySelector('line').setAttribute('x1', x(row)); hover.querySelector('line').setAttribute('x2', x(row));
      hover.querySelector('circle').setAttribute('cx', x(row)); hover.querySelector('circle').setAttribute('cy', y(row.net_worth));
      $('history-value').textContent = money(row.net_worth);
      tip(`<small>${dateText(row.date, {month:'long',day:'numeric',year:'numeric'})}</small><strong>${money(row.net_worth, true)}</strong>`, clientX, clientY);
    }
    svg.addEventListener('pointermove', e => {
      const rect = svg.getBoundingClientRect(), position = (e.clientX - rect.left) * width / rect.width;
      let closest = 0;
      rows.forEach((r, i) => {if (Math.abs(x(r) - position) < Math.abs(x(rows[closest]) - position)) closest = i;});
      inspect(closest, e.clientX, e.clientY);
    });
    const restore = () => {hideTip(); $('history-hover').setAttribute('hidden',''); $('history-value').textContent = money(last.net_worth);};
    svg.addEventListener('pointerleave', restore); svg.addEventListener('blur', restore);
    svg.addEventListener('keydown', e => {
      if (!['ArrowLeft','ArrowRight','Home','End','Escape'].includes(e.key)) return;
      e.preventDefault();
      if (e.key === 'Escape') {restore(); return;}
      const index = e.key === 'Home' ? 0 : e.key === 'End' ? rows.length - 1 : Math.max(0, Math.min(rows.length - 1, historyCursor + (e.key === 'ArrowRight' ? 1 : -1)));
      const rect = svg.getBoundingClientRect(); inspect(index, rect.left + x(rows[index]) * rect.width / width, rect.top + y(rows[index].net_worth));
    });
  }

  function duration(months) {
    const rounded = Math.round(months), years = Math.floor(rounded / 12), rest = rounded % 12;
    return `${years ? `${years} yr` : ''}${years && rest ? ' ' : ''}${rest ? `${rest} mo` : ''}` || 'Paid off';
  }
  /*__LOAN_CHARTS__*/

  function accountTable(rows, headingId) {
    const body = rows.map(r => `<tr${r.summary ? ` class="coverage-summary-row" data-summary-kind="${r.summary}"` : ''} data-balance="${r.balance}"><td><span class="account-name">${escapeHTML(r.name)}</span>${r.detail ? `<small>${escapeHTML(r.detail)}</small>` : ''}${r.note ? `<small>${escapeHTML(r.note)}</small>` : ''}</td><td>${escapeHTML(r.institution)}<small>${escapeHTML(r.type)}</small></td><td class="numeric">${money(r.balance,true)}</td></tr>`).join('');
    return `<div class="table-wrap"><table aria-labelledby="${headingId}"><colgroup><col style="width:50%"><col style="width:30%"><col style="width:20%"></colgroup><thead><tr><th scope="col">Account</th><th scope="col">Institution / type</th><th scope="col" class="numeric">Balance</th></tr></thead><tbody>${body}</tbody></table></div>`;
  }

  function renderAccounts() {
    const expanded = new Set([...document.querySelectorAll('.account-group[open]')].map(group => group.dataset.category));
    const assets = [], liabilities = [];
    data.accounts.forEach(account => {
      if (account.balance >= 0) pieces(account).forEach(piece => {
        assets.push({name:account.source_allocations.length && !state.config.accounts[account.id]?.category ? piece.label : account.name,
          detail:account.source_allocations.length && !state.config.accounts[account.id]?.category ? account.name : '',
          institution:account.institution, type:account.type, category:piece.category, balance:piece.amount,
          note:account.source_allocations.length && !state.config.accounts[account.id]?.category
            ? [account.classification_note, piece.note].filter(Boolean).join(' · ')
            : state.config.accounts[account.id]?.category ? 'Report classification override' : account.classification_note});
      });
      else liabilities.push({name:account.name, institution:account.institution, type:account.type,
        balance:account.balance, note:''});
    });
    if (data.coverage.asset_gap>.005) assets.push({
      name:'Unavailable account balances', detail:'Reported asset total less visible account balances; combined summary.',
      institution:data.coverage.institutions.join(', ') || 'Unavailable institutions', type:'Coverage summary',
      category:'unclassified', balance:data.coverage.asset_gap, note:'Account breakdown unavailable through the connector',summary:'unavailable-assets'});
    if (data.coverage.liability_gap>.005) liabilities.push({
      name:'Unavailable liability balances', detail:'Reported liability total less visible account balances; combined summary.',
      institution:data.coverage.institutions.join(', ') || 'Unavailable institutions', type:'Coverage summary',
      balance:-data.coverage.liability_gap,note:'Account breakdown unavailable through the connector',summary:'unavailable-liabilities'});
    const visibleAssets = assets.filter(row => !state.assetFilter || row.category === state.assetFilter);
    $('asset-account-groups').innerHTML = Object.entries(data.categories).map(([category, label]) => {
      const rows = visibleAssets.filter(row => row.category === category);
      if (!rows.length) return '';
      const total = rows.reduce((sum, row) => sum + row.balance, 0);
      const headingId = `account-group-${category}`;
      return `<details class="account-group" data-category="${category}" aria-labelledby="${headingId}"${expanded.has(category) || state.assetFilter === category ? ' open' : ''}><summary class="account-group-heading"><span class="account-group-label" id="${headingId}"><span class="legend-dot" style="background:${colors[category]}"></span>${escapeHTML(label)}</span><span class="group-total" data-group-total="${total}">${money(total,true)}</span></summary>${accountTable(rows, headingId)}</details>`;
    }).join('') || '<p class="empty-state">No asset accounts in this category.</p>';
    $('liability-account-table').innerHTML = liabilities.length ? accountTable(liabilities, 'liability-accounts-title') : '<p class="empty-state">No liabilities.</p>';
    $('asset-accounts-total').textContent = money(visibleAssets.reduce((sum, row) => sum + row.balance, 0), true);
    $('liability-accounts-total').textContent = money(-liabilities.reduce((sum, row) => sum + row.balance, 0), true);
    $('account-filter-label').textContent = state.assetFilter ? data.categories[state.assetFilter] : `${data.accounts.filter(a=>a.balance>=0).length} accounts`;
    $('clear-filter').hidden = !state.assetFilter;
  }

  function renderCoverage() {
    const c = data.coverage;
    const unconfirmed = data.accounts.filter(a=>a.balance>0).flatMap(a => pieces(a).filter(p=>p.category === 'unclassified').map(p => `${a.institution}: ${p.label}, ${money(p.amount,true)}. ${p.note || ''}`));
    $('coverage-strip').hidden = !c.hidden_count && !data.notices.length && !unconfirmed.length;
    $('coverage-summary').textContent = c.hidden_count ? `${c.hidden_count} account details unavailable · reported totals retained · tax sources partly unclassified` : 'Some tax sources need classification. Your reported totals are retained.';
    const link = /^https:\/\/app\.monarchmoney\.com\//.test(c.settings_url) ? `<a href="${escapeHTML(c.settings_url)}" target="_blank" rel="noopener noreferrer">Open Monarch connection settings ↗</a>` : '';
    const hasGap = c.asset_gap > .005 || c.liability_gap > .005;
    const coverageIntro = hasGap
      ? `<div class="coverage-detail"><strong>Totals and account details have different coverage</strong><p>Monarch reports ${money(data.totals.assets,true)} in assets and ${money(data.totals.liabilities,true)} in liabilities. This connection supplies details for ${data.accounts.length} accounts. The unmatched ${money(c.asset_gap,true)} in assets and ${money(c.liability_gap,true)} in liabilities remain unclassified.</p></div>`
      : `<div class="coverage-detail"><strong>All reported balances reconcile</strong><p>The ${data.accounts.length} visible accounts reconcile to Monarch’s ${money(data.totals.assets,true)} in assets and ${money(data.totals.liabilities,true)} in liabilities. No unmatched account balance remains. Unconfirmed tax sources are listed separately below.</p></div>`;
    $('coverage-details').innerHTML = `${coverageIntro}${c.hidden_count ? `<div class="coverage-detail"><strong>${c.hidden_count} accounts withheld by the data provider</strong><p>${escapeHTML(c.institutions.join(', '))}. Accounts visible in the Monarch app can still be unavailable through this connection. Reconnecting through a supported provider can make their details available here.</p><p>${link}</p></div>` : ''}${unconfirmed.length ? `<div class="coverage-detail"><strong>Unconfirmed tax sources</strong><ul>${unconfirmed.map(s=>`<li>${escapeHTML(s)}</li>`).join('')}</ul></div>` : ''}<div class="coverage-detail"><strong>Historical data</strong><p>The chart uses Monarch's reported snapshots, including earlier closed-account history. Changes in connected-account coverage can affect historical values. This is a saved snapshot, not a live account connection.</p></div>${data.notices.map(s=>`<p class="dialog-fine">${escapeHTML(s)}</p>`).join('')}`;
  }

  function openClassifications() {
    $('classification-rows').innerHTML = data.accounts.filter(a=>a.balance>0).map(a => {
      const current = state.config.accounts[a.id]?.category || (a.source_allocations.length ? 'mixed' : a.category);
      return `<label class="classification-row"><div>${escapeHTML(a.name)}<small>${money(a.balance,true)}${a.source_allocations.length ? ' · statement contains multiple tax sources' : ''}</small></div><select data-account="${escapeHTML(a.id)}" aria-label="Category for ${escapeHTML(a.name)}">${a.source_allocations.length ? `<option value="mixed" ${current==='mixed'?'selected':''}>Keep statement split</option>` : ''}${Object.entries(data.categories).map(([id,label])=>`<option value="${id}" ${current===id?'selected':''}>${escapeHTML(label)}</option>`).join('')}</select></label>`;
    }).join('');
    $('classification-dialog').showModal();
  }
  $('save-classifications').addEventListener('click', () => {
    $('classification-rows').querySelectorAll('select').forEach(select => {
      const setting = state.config.accounts[select.dataset.account] ||= {};
      if (select.value === 'mixed') delete setting.category;
      else setting.category = select.value;
    });
    $('classification-dialog').close(); renderAssets(); renderAccounts(); renderCoverage();
  });
  $('reset-classifications').addEventListener('click', () => {state.config=JSON.parse(JSON.stringify(data.config));$('classification-dialog').close();renderAssets();renderAccounts();renderCoverage();});
  $('classify-button').addEventListener('click', openClassifications);
  $('coverage-button').addEventListener('click', () => $('coverage-dialog').showModal());
  document.querySelectorAll('[data-close-dialog]').forEach(b=>b.addEventListener('click', () => $(b.dataset.closeDialog).close()));
  document.querySelectorAll('dialog').forEach(dialog => dialog.addEventListener('click', e => {if (e.target === dialog) {const r=dialog.getBoundingClientRect();if (e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom) dialog.close();}}));
  $('clear-filter').addEventListener('click', () => {state.assetFilter=null;renderAssets();renderAccounts();});
  $('range-controls').querySelectorAll('button').forEach(b=>b.addEventListener('click', () => {state.range=b.dataset.range;historyCursor=0;document.querySelectorAll('[data-range]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));hideTip();renderHistory();}));
  $('liability-view').addEventListener('change', e => {state.liabilityView=e.target.value;renderLiabilities();});
  let printGroups = [];
  window.addEventListener('beforeprint', () => {
    printGroups = [...document.querySelectorAll('.account-group')].map(group => ({group, open:group.open}));
    printGroups.forEach(({group}) => {group.open = true;});
  });
  window.addEventListener('afterprint', () => {printGroups.forEach(({group, open}) => {group.open = open;});});
  $('print-button').addEventListener('click', () => window.print());
  function downloadJSON(value, filename) {
    const href = URL.createObjectURL(new Blob([JSON.stringify(value,null,2)], {type:'application/json'}));
    const a = document.createElement('a'); a.href = href; a.download = filename; a.click();
    setTimeout(() => URL.revokeObjectURL(href), 1000);
  }
  $('download-settings').addEventListener('click', () => downloadJSON(state.config, 'dashboard_config.json'));
  $('download-button').addEventListener('click', () => {
    const accounts = data.accounts.map(account => ({...account,
      category:state.config.accounts[account.id]?.category || (account.source_allocations.length ? 'mixed' : account.category),
      allocations:state.config.accounts[account.id]?.category ? [] : account.source_allocations}));
    downloadJSON({...data, accounts, config:state.config}, `nestegg-${data.as_of}.json`);
  });
  const storedTheme=storage.get('nestegg:theme','light');document.documentElement.dataset.theme=storedTheme;
  $('theme-button').addEventListener('click',()=>{const theme=document.documentElement.dataset.theme==='dark'?'light':'dark';document.documentElement.dataset.theme=theme;storage.set('nestegg:theme',theme);$('theme-button').setAttribute('aria-label',`Switch to ${theme==='dark'?'light':'dark'} theme`);});
  $('snapshot-date').textContent=dateText(data.as_of,{month:'long',day:'numeric',year:'numeric'});
  $('footer-date').textContent=`Prepared ${dateText(data.as_of)} · USD`;
  $('net-worth').textContent=money(data.totals.net_worth);
  $('net-worth-context').textContent='Reported assets, less liabilities';
  $('total-assets').textContent=money(data.totals.assets);
  $('total-liabilities').textContent=money(data.totals.liabilities);
  const cardCount = data.liabilities.filter(l=>l.kind==='credit_card').length;
  $('debt-context').textContent=`${data.loans.length} loans${cardCount ? ` · ${cardCount} credit cards` : ''}${data.coverage.liability_gap>.005?' + other balances':''}`;
  renderHistory();renderAssets();renderLiabilities();renderLoans();renderAccounts();renderCoverage();
  let resizeTimer;window.addEventListener('resize',()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(()=>{hideTip();renderHistory();renderLoanCharts();},100);});
  window.addEventListener('scroll',hideTip,{passive:true});
})();
