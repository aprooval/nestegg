  function renderLoanBalance(loan, index) {
    const target = $(`loan-chart-${index}`);
    if (!target) return;
    const recorded = (loan.history || [{date:data.as_of,balance:loan.balance}]).map(p => ({...p,kind:'Recorded'}));
    const forecast = loan.projection.points || [];
    const points = [...recorded, ...forecast.filter(p => p.date > data.as_of).map(p => ({...p,kind:'Projected'}))];
    const width = Math.max(280, target.clientWidth), height = 232;
    const pad = {left:47,right:15,top:27,bottom:35};
    const bottom = height-pad.bottom, plotWidth = width-pad.left-pad.right, plotHeight = bottom-pad.top;
    const first = points[0], last = points[points.length-1];
    const start = parseDate(first.date).getTime(), end = parseDate(last.date).getTime();
    const x = p => pad.left+(parseDate(p.date).getTime()-start)/Math.max(1,end-start)*plotWidth;
    const rawMax = Math.max(1,...points.map(p=>p.balance));
    const magnitude = 10 ** Math.floor(Math.log10(rawMax/4));
    const fraction = rawMax/4/magnitude;
    const step = (fraction<=1?1:fraction<=2?2:fraction<=2.5?2.5:fraction<=5?5:10)*magnitude;
    const maximum = Math.ceil(rawMax/step)*step;
    const y = value => pad.top+(1-value/maximum)*plotHeight;
    const color = /auto/i.test(loan.type) ? 'var(--loan-auto)' : 'var(--loan-student)';
    const path = series => series.map((p,i)=>`${i?'L':'M'}${x(p).toFixed(2)},${y(p.balance).toFixed(2)}`).join(' ');
    const axisMoney = value => value === 0 ? '$0' : value >= 1000 ? `$${Number((value/1000).toFixed(1))}k` : money(value);
    const ticks = Array.from({length:Math.round(maximum/step)+1},(_,i)=>i*step);
    const grid = ticks.map(value=>`<line class="chart-grid" x1="${pad.left}" x2="${width-pad.right}" y1="${y(value)}" y2="${y(value)}"/><text class="chart-tick" x="${pad.left-9}" y="${y(value)+3}" text-anchor="end">${axisMoney(value)}</text>`).join('');
    const totalYears = (end-start)/(365.2425*86400000);
    const yearStep = totalYears>12?4:totalYears>7?3:totalYears>4?2:1;
    const dateTicks = [{date:first.date,edge:'start'}];
    for (let year=parseDate(first.date).getUTCFullYear()+1;year<=parseDate(last.date).getUTCFullYear();year+=yearStep) {
      const tick={date:`${year}-01-01`};
      if(x(tick)>pad.left+55 && x(tick)<width-pad.right-55) dateTicks.push(tick);
    }
    if(last.date!==first.date) dateTicks.push({date:last.date,edge:'end'});
    const labels = dateTicks.map(t=>`<text class="chart-tick" x="${x(t)}" y="${height-10}" text-anchor="${t.edge==='start'?'start':t.edge==='end'?'end':'middle'}">${escapeHTML(t.edge?dateText(t.date,{month:'short',year:'2-digit'}):dateText(t.date,{year:'numeric'}))}</text>`).join('');
    const now = {date:data.as_of,balance:loan.balance}, nowX=x(now);
    const hasForecast = forecast.length>1;
    const title = `${loanLabel(loan)} balance: recorded history from ${dateText(first.date)}, ${money(loan.balance)} at ${dateText(data.as_of)}, ${hasForecast?`projected payoff ${dateText(last.date)}`:'future payments not yet estimated'}.`;
    const presentAnchor = nowX>width-80 ? 'end':'start';
    const presentLabelX = presentAnchor==='end'?nowX-6:nowX+6;
    target.innerHTML=`<svg viewBox="0 0 ${width} ${height}" role="img" tabindex="0" aria-label="${escapeHTML(title)} Use left and right arrows to inspect dates."><title>${escapeHTML(title)}</title><desc>Amount owed in US dollars against calendar dates. Recorded balances are solid. Projected balances use a dashed line of the same color.</desc>${hasForecast?`<rect class="loan-forecast-area" x="${nowX}" y="${pad.top}" width="${Math.max(0,width-pad.right-nowX)}" height="${plotHeight}"/>`:''}${grid}<line class="loan-present-line" x1="${nowX}" x2="${nowX}" y1="${pad.top-3}" y2="${bottom}"/><text class="loan-present-label" x="${presentLabelX}" y="${pad.top-11}" text-anchor="${presentAnchor}">Present</text>${recorded.length>1?`<path class="loan-recorded" d="${path(recorded)}" fill="none" stroke="${color}" stroke-width="2.5"/>`:''}${hasForecast?`<path class="loan-projected" d="${path(forecast)}" fill="none" stroke="${color}" stroke-width="2.5" stroke-dasharray="7 6"/>`:''}<circle class="loan-current-point" cx="${nowX}" cy="${y(loan.balance)}" r="4.5" fill="${color}" stroke="var(--surface)" stroke-width="2"/>${hasForecast?`<circle cx="${x(last)}" cy="${y(0)}" r="3" fill="var(--surface)" stroke="${color}" stroke-width="2"/><text class="loan-zero-label" x="${x(last)-4}" y="${y(0)-9}" text-anchor="end">$0</text>`:''}${labels}<g class="loan-chart-hover" hidden><line y1="${pad.top}" y2="${bottom}" stroke="var(--faint)" stroke-width="1"/><circle r="5" fill="${color}" stroke="var(--surface)" stroke-width="2"/></g><rect x="${pad.left}" y="${pad.top}" width="${plotWidth}" height="${plotHeight}" fill="transparent"/></svg>`;
    const svg = target.querySelector('svg');
    let cursor = recorded.length-1;
    function inspect(which, clientX, clientY) {
      cursor=which;
      const point=points[which], hover=svg.querySelector('.loan-chart-hover');
      hover.removeAttribute('hidden');
      hover.querySelector('line').setAttribute('x1',x(point));hover.querySelector('line').setAttribute('x2',x(point));
      hover.querySelector('circle').setAttribute('cx',x(point));hover.querySelector('circle').setAttribute('cy',y(point.balance));
      tip(`<small>${escapeHTML(loanLabel(loan))} · ${point.kind}</small><strong>${money(point.balance,true)}</strong><br>${dateText(point.date,{month:'short',day:'numeric',year:'numeric'})}`,clientX,clientY);
    }
    function restore() {hideTip();svg.querySelector('.loan-chart-hover').setAttribute('hidden','');}
    svg.addEventListener('pointermove',e=>{
      const rect=svg.getBoundingClientRect(), position=(e.clientX-rect.left)*width/rect.width;
      let closest=0;
      points.forEach((p,i)=>{if(Math.abs(x(p)-position)<Math.abs(x(points[closest])-position))closest=i;});
      inspect(closest,e.clientX,e.clientY);
    });
    svg.addEventListener('pointerleave',restore);svg.addEventListener('blur',restore);
    svg.addEventListener('keydown',e=>{
      if(!['ArrowLeft','ArrowRight','Home','End','Escape'].includes(e.key))return;
      e.preventDefault();
      if(e.key==='Escape'){restore();return;}
      const which=e.key==='Home'?0:e.key==='End'?points.length-1:Math.max(0,Math.min(points.length-1,cursor+(e.key==='ArrowRight'?1:-1)));
      const rect=svg.getBoundingClientRect();inspect(which,rect.left+x(points[which])*rect.width/width,rect.top+y(points[which].balance)*rect.height/height);
    });
  }

  function renderLoanCharts() {data.loans.forEach(renderLoanBalance);}

  function renderLoans() {
    const monthly=data.loans.reduce((sum,l)=>sum+(l.monthly_equivalent||0),0);
    const unknown=data.loans.some(l=>!l.payment_amount);
    $('payment-summary').textContent=`${money(monthly)}/mo${unknown?' known':' equivalent'} in modeled payments`;
    $('loan-charts').innerHTML=data.loans.map((loan,index)=>{
      const p=loan.projection,known=p.status==='projected';
      const paymentLabel=loan.payment_amount?`${money(loan.payment_amount,true)} ${loan.payment_frequency==='biweekly'?'/ 2 weeks':'/ mo'}`:'Payment needed';
      const historyNote=loan.history.length<2?'Earlier recorded balances are not available.':loan.includes_predecessor_history?'Recorded history includes the previous Nelnet account.':'Recorded balances from Monarch.';
      return `<article class="loan-chart-card"><div class="loan-row-heading"><div><h3 class="loan-name">${escapeHTML(loanLabel(loan))}</h3><p class="loan-type-label">${money(loan.balance,true)} at present</p></div><div class="loan-date">${known?dateText(p.payoff_date):'No projection'}<small>${known?`${duration(p.months)} to payoff · estimate`:escapeHTML(p.reason||'More details needed')}</small></div></div><div class="loan-amount-chart" id="loan-chart-${index}"></div><div class="loan-stats"><span><strong>${paymentLabel}</strong></span><span>${loan.apr_percent===null?'APR needed':`<strong>${loan.apr_percent.toFixed(2)}%</strong> ${loan.groups.length>1?'weighted APR':'APR'}`}</span>${known?`<span><strong>${money(p.new_interest)}</strong> future interest</span>`:''}</div><p class="loan-history-note">${escapeHTML(historyNote)}</p></article>`;
    }).join('')||'<p class="empty-state">No visible loans in this snapshot.</p>';
    renderLoanCharts();
    $('projection-notes').innerHTML=`<p>Solid lines show balances recorded in Monarch. Dashed lines show estimates beginning at this snapshot. The two meet at the current recorded balance. Historical values are not reconstructed from today’s rates or payment amounts.</p><p>Monthly payments are assumed to resume next month; biweekly payments begin 14 days after the snapshot. Actual due dates may differ.</p><p>Student-loan interest accrues monthly on principal only, with no future capitalization. Payments clear interest before principal. The total is allocated by initial principal share; freed group allocations target the highest remaining APR.</p><p>Biweekly loans accrue simple interest for 14 days using APR / 365, followed by each payment. An auto-loan balance without separate accrued-interest data is treated as principal.</p><ul>${data.loans.map(l=>`<li><strong>${escapeHTML(loanLabel(l))}:</strong> ${escapeHTML(l.payment_source)}.</li>`).join('')}</ul><p>These are planning estimates, not a servicer repayment schedule. Historical net-worth changes include contributions, withdrawals and changes in account coverage; they are not investment returns.</p>`;
  }
