"use strict";
(() => {
  const data = JSON.parse(document.getElementById("report-data").textContent);
  const $ = id => document.getElementById(id);
  const money = value => new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0
  }).format(value);
  const compact = value => Math.abs(value) >= 1e9 ? `$${(value/1e9).toFixed(1)}b` : Math.abs(value) >= 1e6 ? `$${(value/1e6).toFixed(1)}m` : `$${(value/1000).toFixed(0)}k`;
  const percent = value => `${(100*value).toFixed(1)}%`;
  const text = (id, value) => {
    $(id).textContent = value;
  };
  const element = (tag, content, parent) => {
    const el = document.createElement(tag);
    if (content !== null) el.textContent = content;
    if (parent) parent.append(el);
    return el;
  };
  const svgElement = (tag, attrs, parent) => {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, v));
    if (parent) parent.append(el);
    return el;
  };
  let selected = data.cases[0];
  data.cases.forEach(c => {
    const option = element("option", c.label, $("case"));
    option.value = c.id;
  });
  text("subtitle", `Snapshot ${data.portfolio.as_of || "not dated"} · Single · California · All amounts in today's dollars`);
  text("provisional", data.provisional.join(" "));

  function table(id, headers, rows) {
    const host = $(id);
    host.replaceChildren();
    const head = element("thead", null, host),
      tr = element("tr", null, head);
    headers.forEach(h => {
      const th = element("th", h, tr);
      th.scope = "col";
    });
    const body = element("tbody", null, host);
    rows.forEach(row => {
      const tr = element("tr", null, body);
      row.cells.forEach(v => element("td", v, tr));
      if (row.id) {
        tr.dataset.case = row.id;
        tr.tabIndex = 0;
        tr.setAttribute("aria-label", `Show ${row.cells[0]}`);
        const choose = () => {
          $("case").value = row.id;
          render(row.id);
        };
        tr.addEventListener("click", choose);
        tr.addEventListener("keydown", e => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            choose();
          }
        });
      }
    });
  }

  function chart(hostId, readoutId, ages, bands, lines, retirementAge, label) {
    const host = $(hostId);
    host.replaceChildren();
    const width = Math.max(300, Math.round(host.getBoundingClientRect().width));
    const height = hostId === "wealth-chart" && width > 700 ? 330 : 260;
    const left = 58,
      right = 16,
      top = 25,
      bottom = 34;
    const maximum = Math.max(1, ...bands.flat(), ...lines.flatMap(l => l.values)) * 1.08;
    const x = a => left + (a - ages[0]) / (ages.at(-1) - ages[0] || 1) * (width - left - right);
    const y = v => top + (1 - v / maximum) * (height - top - bottom);
    const svg = svgElement("svg", {
      viewBox: `0 0 ${width} ${height}`,
      role: "img",
      tabindex: 0,
      "aria-label": `${label}. Use left and right arrow keys to inspect ages.`
    }, host);
    const title = svgElement("title", {}, svg);
    title.textContent = label;
    for (let tick = 0; tick <= 4; tick++) {
      const value = maximum * tick / 4;
      svgElement("line", {
        x1: left,
        y1: y(value),
        x2: width - right,
        y2: y(value),
        class: "grid"
      }, svg);
      const t = svgElement("text", {
        x: left - 9,
        y: y(value) + 4,
        "text-anchor": "end"
      }, svg);
      t.textContent = compact(value);
    }
    const ticks = [...new Set([ages[0], ...ages.filter(a => a % (width < 500 ? 20 : 10) === 0 && a > ages[0] + 3 && a < ages.at(-1) - 3), ages.at(-1)])];
    ticks.forEach(age => {
      const t = svgElement("text", {
        x: x(age),
        y: height - 8,
        "text-anchor": "middle"
      }, svg);
      t.textContent = age;
    });
    const path = values => values.map((v, i) => `${i?"L":"M"}${x(ages[i]).toFixed(2)},${y(v).toFixed(2)}`).join(" ");
    const area = (low, high, cls) => {
      const points = [...high.map((v, i) => `${x(ages[i])},${y(v)}`), ...low.map((_, i) => {
        const j = low.length - 1 - i;
        return `${x(ages[j])},${y(low[j])}`;
      })];
      svgElement("path", {
        d: `M${points.join(" L")} Z`,
        class: cls
      }, svg);
    };
    if (bands.length === 5) {
      area(bands[0], bands[4], "band95");
      area(bands[1], bands[3], "band50");
    }
    if (bands.length === 3) area(bands[0], bands[2], "band95");
    lines.forEach(line => svgElement("path", {
      d: path(line.values),
      class: line.class
    }, svg));
    if (retirementAge >= ages[0] && retirementAge <= ages.at(-1)) {
      svgElement("line", {
        x1: x(retirementAge),
        x2: x(retirementAge),
        y1: top,
        y2: height - bottom,
        class: "retire-line"
      }, svg);
      const t = svgElement("text", {
        x: x(retirementAge) + 5,
        y: top - 7
      }, svg);
      t.textContent = `Retire ${retirementAge}`;
    }
    const cursor = svgElement("line", {
      x1: left,
      x2: left,
      y1: top,
      y2: height - bottom,
      class: "cursor"
    }, svg);
    let position = Math.max(0, ages.indexOf(retirementAge));

    function inspect(index) {
      position = Math.max(0, Math.min(ages.length - 1, index));
      cursor.setAttribute("x1", x(ages[position]));
      cursor.setAttribute("x2", x(ages[position]));
      text(readoutId, `Age ${ages[position]} · ${lines.map(l=>`${l.label} ${money(l.values[position])}`).join(" · ")}`);
    }
    svg.addEventListener("pointermove", e => {
      const rect = svg.getBoundingClientRect();
      const vx = (e.clientX - rect.left) / rect.width * width;
      inspect(Math.round((vx - left) / (width - left - right) * (ages.length - 1)));
    });
    svg.addEventListener("keydown", e => {
      const moves = {
        ArrowLeft: position - 1,
        ArrowRight: position + 1,
        Home: 0,
        End: ages.length - 1
      };
      if (e.key in moves) {
        e.preventDefault();
        inspect(moves[e.key]);
      }
    });
    inspect(position);
  }
  const caseRows = group => data.cases.filter(c => c.group === group).map(c => ({
    id: c.id,
    cells: [c.label, percent(c.summary.success), percent(c.summary.full_budget_success), compact(c.summary.terminal_median)]
  }));
  table("contributions", ["Plan", "Plan success", "Full budget", "Median ending assets"], caseRows("contributions"));
  table("assumptions", ["Assumption", "Plan success", "Full budget", "Median ending assets"], caseRows("assumptions"));
  table("blocks", ["Sampling", "Plan success", "Full budget", "Median ending assets"], caseRows("blocks"));
  table("stress", ["Sequence", "Adjusted plan", "Essential spending", "Ending assets"], data.cases.filter(c => c.group === "stress").map(c => ({
    id: c.id,
    cells: [c.label, c.summary.success ? "Funded" : "Shortfall", c.summary.essential_success ? "Funded" : "Shortfall", compact(c.summary.terminal_median)]
  })));
  table("accounts", ["Account", "Treatment", "Balance", "Classification source"], data.portfolio.sources.map(s => ({
    cells: [s.name, s.bucket.replaceAll("_", " "), money(s.amount), s.classification_source || "Account type"]
  })));
  text("excluded", `Bank cash excluded: ${money(data.portfolio.cash_excluded)} · Liabilities: ${money(data.portfolio.liabilities)}. Debt is paid outside the contribution plan; it is not subtracted a second time from investments.`);
  data.assumptions.forEach(a => element("li", a, $("model-assumptions")));
  text("calibration", `${data.calibration.start}–${data.calibration.end} · ${data.calibration.observations} aligned complete years · retrieved ${data.calibration.retrieved}. ${data.calibration.caveats} ${data.calibration.exclusions}`);
  const references = [
    ["NYU Stern · Historical total returns", data.calibration.returns_url],
    ["BLS · CPI data", "https://www.bls.gov/cpi/data.htm"],
    ["Vanguard · Target-date methodology", "https://workplace.vanguard.com/content/dam/inst/iig-transformation/insights/pdf/2022/Vanguards-approach-to-target-date-funds.pdf"],
    ["IRS · 2027 contribution limits", "https://www.irs.gov/irb/2026-48_irb"],
    ["IRS · 2027 HSA limits", "https://www.irs.gov/pub/irs-drop/rp-26-24.pdf"],
    ["IRS · 2027 federal adjustments", "https://www.irs.gov/pub/irs-drop/rp-26-35.pdf"],
    ["IRS · RMD and distribution rules", "https://www.irs.gov/publications/p590b"],
    ["CMS · Medicare income surcharges, 2026 baseline", "https://www.cms.gov/newsroom/fact-sheets/2026-medicare-parts-b-premiums-deductibles"],
    ["FTB · California HSA treatment", "https://www.ftb.ca.gov/forms/2024/2024-1005-publication.pdf"],
    ["KFF · Medicare healthcare and care costs", "https://www.kff.org/medicare/key-facts-about-health-care-affordability-for-people-with-medicare/"],
    ["HHS · Long-term care risks", "https://aspe.hhs.gov/sites/default/files/documents/08b8b7825f7bc12d2c79261fd7641c88/ltss-risks-financing-2022.pdf"]
  ];
  references.forEach(([label, url]) => {
    const li = element("li", null, $("references"));
    const a = element("a", label, li);
    a.href = url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
  });
  text("reproducibility", `Model ${data.model_version} · NumPy ${data.numpy_version} · Calibration SHA-256 ${data.calibration.sha256} · Request SHA-256 ${data.request_sha256}`);
  const d = data.diagnostics;
  text("diagnostics", `${d.start}–${d.end}: stocks mean ${percent(d.series.stocks.mean)} nominal arithmetic; geometric ${percent(d.series.stocks.geometric)}; standard deviation ${(100*d.series.stocks.sigma).toFixed(1)} percentage points; annual losses ${percent(d.series.stocks.loss_frequency)}; annual losses ≥20% ${percent(d.stock_loss_20_frequency)}. Inflation mean ${percent(d.series.inflation.mean)}, observed range ${percent(d.series.inflation.minimum)} to ${percent(d.series.inflation.maximum)}. No ±25% clipping. Observed extrema are not future bounds. Annual loss frequency differs from peak-to-trough drawdowns.`);

  function render(id) {
    selected = data.cases.find(c => c.id === id);
    const c = selected,
      s = c.scenario,
      r = c.summary;
    text("path-count", c.stress ? "1 historical illustration" : `${c.paths.toLocaleString()} paths · seed ${s.seed}`);
    text("success", c.stress ? (r.success ? "Funded" : "Shortfall") : percent(r.success));
    text("sampling", c.stress ? "Illustrative sequence, not a probability" : `95% MC interval ${percent(r.sampling_interval[0])}–${percent(r.sampling_interval[1])}`);
    text("essential-success", c.stress ? (r.essential_success ? "Funded" : "Shortfall") : percent(r.essential_success));
    text("horizon-label", `Through age ${r.horizon}`);
    text("full-success", c.stress ? (r.full_budget_success ? "Funded" : "Shortfall") : percent(r.full_budget_success));
    text("retirement-assets", compact(r.retirement_median));
    chart("wealth-chart", "wealth-readout", c.ages, c.wealth, [{
      values: c.wealth[2],
      class: "median",
      label: "Median"
    }], s.retirement_age, "Invested assets in real dollars");
    const start = s.retirement_age - s.current_age,
      ages = c.ages.slice(start, -1);
    chart("spending-chart", "spending-readout", ages, c.spending.map(a => a.slice(start)), [{
      values: c.spending[1].slice(start),
      class: "median",
      label: "Funded median"
    }, {
      values: c.desired.slice(start),
      class: "budget",
      label: "Original budget"
    }, {
      values: c.essential.slice(start),
      class: "floor",
      label: "Essential"
    }], s.retirement_age, "Retirement spending in real dollars");
    $("longevity").replaceChildren();
    c.horizons.forEach(h => {
      const row = element("div", null, $("longevity"));
      row.className = "bar-row";
      element("span", `Age ${h.horizon}`, row);
      const track = element("div", null, row);
      track.className = "bar-track";
      const fill = element("div", null, track);
      fill.className = "bar-fill";
      fill.style.width = `${100*h.success}%`;
      element("span", c.stress ? (h.success ? "Funded" : "Short") : percent(h.success), row);
    });
    $("cuts").replaceChildren();
    [
      [percent(r.cut_probability), "Paths with discretionary cuts"],
      [r.mean_cut_years.toFixed(1), "Mean years with cuts"],
      [percent(r.median_max_discretionary_cut), "Median largest discretionary cut"],
      [compact(r.median_retirement_tax), "Median retirement tax + surcharges"],
      [r.median_failure_age === null ? "None" : r.median_failure_age.toFixed(0), "Median first shortfall age, failed paths"],
      [compact(r.terminal_p10), "10th percentile ending assets"]
    ].forEach(([v, k]) => {
      const card = element("div", null, $("cuts"));
      element("strong", v, card);
      element("span", k, card);
    });
    const settings = [
      ["Current age / retirement / horizon", `${s.current_age} / ${s.retirement_age} / ${s.horizon}`],
      ["Annual spending, including healthcare", money(s.annual_spending)],
      ["Monthly taxable contributions", money(s.monthly_taxable)],
      ["Match-eligible gross salary", money(s.salary)],
      ["Employer match / employer HSA", `${percent(s.employer_match)} / ${money(s.employer_hsa)}`],
      ["HSA eligible while working until 65", s.hsa_eligible ? "Yes" : "No"],
      ["Spending policy / essential share", `${s.spending_policy} / ${percent(s.essential_fraction)}`],
      ["Annual ordinary healthcare / real growth", `${money(s.healthcare)} / ${percent(s.healthcare_real_growth)}`],
      ["Assumed HSA-qualified healthcare", percent(s.hsa_qualified_fraction)],
      ["Annual Social Security / claiming age", `${money(s.social_security)} / ${s.social_security_age}`],
      ["Unresolved balances assigned to", s.unknown_tax],
      ["Starting taxable / CA HSA basis", `${percent(s.taxable_basis_fraction)} / ${percent(s.hsa_ca_basis_fraction)}`],
      ["Annual fee / stock dividend / bond income", `${percent(s.annual_fee)} / ${percent(s.equity_dividend_yield)} / ${percent(s.bond_income_yield)}`],
      ["Historical block length", `${s.block_years} years`],
      ["Extraordinary expenses", s.expenses.length ? s.expenses.map(e => `${e.label}: ${money(e.amount)}/year at age ${e.age} for ${e.years} years`).join("; ") : "None"]
    ];
    $("settings").replaceChildren();
    settings.forEach(([k, v]) => {
      element("dt", k, $("settings"));
      element("dd", v, $("settings"));
    });
    document.querySelectorAll("tr[data-case]").forEach(row => row.classList.toggle("selected", row.dataset.case === id));
  }
  $("case").addEventListener("change", e => render(e.target.value));
  let viewportWidth = innerWidth;
  window.addEventListener("resize", () => {
    if (innerWidth !== viewportWidth) {
      viewportWidth = innerWidth;
      render(selected.id);
    }
  });
  $("theme").addEventListener("click", () => {
    const dark = document.documentElement.dataset.theme === "dark" || (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme:dark)").matches);
    document.documentElement.dataset.theme = dark ? "light" : "dark";
  });
  $("print").addEventListener("click", () => window.print());
  let openBeforePrint = [];
  window.addEventListener("beforeprint", () => {
    openBeforePrint = [...document.querySelectorAll("details[open]")];
    document.querySelectorAll("details").forEach(d => d.open = true);
  });
  window.addEventListener("afterprint", () => document.querySelectorAll("details").forEach(d => d.open = openBeforePrint.includes(d)));
  render(selected.id);
})();
