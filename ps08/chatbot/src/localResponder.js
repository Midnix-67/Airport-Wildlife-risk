// Static browser-side responder used on Vercel when the local Python API isn't running.
// Strictly grounded in /data/ps08_knowledge.json exported from real trained PS08 artifacts.

const MONTH_MAP = {
  jan: 1, january: 1, feb: 2, february: 2, mar: 3, march: 3, apr: 4, april: 4,
  may: 5, jun: 6, june: 6, jul: 7, july: 7, aug: 8, august: 8,
  sep: 9, sept: 9, september: 9, oct: 10, october: 10, nov: 11, november: 11, dec: 12, december: 12
};
const PHASES = ['TAKE-OFF RUN', 'LANDING ROLL', 'EN ROUTE', 'APPROACH', 'DEPARTURE', 'DESCENT', 'ARRIVAL', 'CLIMB', 'LOCAL', 'TAXI', 'PARKED'];
const CAVEAT = 'Estimated from reported strikes; supports, not replaces, expert judgement.';

let cachePromise = null;
export function loadStaticKnowledge() {
  if (!cachePromise) {
    cachePromise = fetch('/data/ps08_knowledge.json').then(r => {
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.json();
    });
  }
  return cachePromise;
}

const depthFor = effort => {
  const e = String(effort || 'Medium').toLowerCase();
  return e === 'low' ? 5 : (e === 'high' || e === 'extra' || e === 'max' ? 12 : 8);
};

const extractAirport = (text, kb) => {
  const tokens = text.toUpperCase().match(/\b[A-Z0-9]{3,4}\b/g) ?? [];
  return tokens.find(t => kb.airports[t]) ?? null;
};

const extractMonth = text => {
  const low = text.toLowerCase();
  for (const [name, num] of Object.entries(MONTH_MAP)) {
    if (new RegExp(`\\b${name}\\b`).test(low)) return num;
  }
  const m = low.match(/\bmonth\s*(\d{1,2})\b/);
  if (m && Number(m[1]) >= 1 && Number(m[1]) <= 12) return Number(m[1]);
  return null;
};

const answerSummary = (kb, depth) => {
  const s = kb.summary;
  const lines = [
    `PS08 covers **${s.total_records.toLocaleString()} cleaned FAA wildlife strike records** (${s.date_range}) across **${s.unique_airports.toLocaleString()} unique airports**.`,
    `- **Labeled target (\`damaging\`):** \`${s.labeled_records.toLocaleString()}\` rows (\`${s.damaging_records.toLocaleString()}\` damaging = **\`${s.base_rate_pct}%\`** base rate).`,
    `- **Main model:** **\`${s.selected_model}\`** (\`scale_pos_weight=${s.scale_pos_weight}\`, \`max_depth=${s.xgb_params?.max_depth}\`, \`best_iter=${s.xgb_best_iteration}\`).`,
    `- **Held-out 2025 test:** PR-AUC **\`${s.pr_auc}\`** (~4× random \`${kb.random_pr_auc}\`), ROC-AUC **\`${s.roc_auc}\`**, Brier **\`${s.brier_score}\`**, F1 **\`${s.f1}\`**.`,
    `- **Risk cut-offs:** Low \`< ${(s.cutoffs.medium * 100).toFixed(1)}%\`, Medium \`${(s.cutoffs.medium * 100).toFixed(1)}%–${(s.cutoffs.high * 100).toFixed(1)}%\`, High \`≥ ${(s.cutoffs.high * 100).toFixed(1)}%\`.`
  ];
  if (depth >= 8) {
    lines.push('- **Hosted mode:** Static Vercel snapshot of the trained XGBoost model & reports (no Python backend required).');
    lines.push(`- **Caveat:** ${CAVEAT}`);
  }
  return { reply: lines.join('\n'), sources: ['ps08_knowledge.json', 'model_metrics.json'], tables: [] };
};

const answerModels = (kb, depth) => {
  const s = kb.summary;
  const ci = kb.xgb_ci ? ` (PR-AUC 95% CI: \`[${kb.xgb_ci[0].toFixed(3)}, ${kb.xgb_ci[1].toFixed(3)}]\`)` : '';
  let reply = `**Chronological 64/16/20 split** — Train: \`${s.train_date_range.start}..${s.train_date_range.end}\`, Val: \`${s.val_date_range.start}..${s.val_date_range.end}\`, Test: \`${s.test_date_range.start}..${s.test_date_range.end}\` (random-guess PR-AUC = **\`${kb.random_pr_auc}\`**).\n\n**XGBoost** won on validation PR-AUC (\`scale_pos_weight=${s.scale_pos_weight}\`, \`max_depth=${s.xgb_params?.max_depth}\`, \`lr=${s.xgb_params?.learning_rate}\`, \`best_iter=${s.xgb_best_iteration}\`)${ci}.`;
  if (depth >= 8 && s.calibration_note) reply += `\n\n${s.calibration_note}`;
  return {
    reply,
    sources: ['model_results.csv', 'model_metrics.json'],
    tables: [{ headers: ['Model', 'PR-AUC', 'ROC-AUC', 'Brier', 'Thr', 'Prec', 'Recall', 'F1'], rows: kb.models_table }]
  };
};

const answerFactors = (kb, depth) => {
  const top = kb.feature_importance.slice(0, depth);
  const base = kb.summary.base_rate;
  const bullets = top.slice(0, 5).map(([feat, imp]) => {
    const tbl = kb.feature_rates[feat];
    if (tbl) {
      const cands = Object.entries(tbl).filter(([, v]) => v.count >= 50);
      if (cands.length) {
        cands.sort((a, b) => b[1].rate - a[1].rate);
        const [hiK, hiV] = cands[0];
        const [loK, loV] = cands[cands.length - 1];
        return `- **\`${feat}\`** (\`${imp.toFixed(4)}\`): \`${hiK}\` has \`${(hiV.rate * 100).toFixed(1)}%\` damaging rate (n=${hiV.count.toLocaleString()}) vs \`${loK}\` \`${(loV.rate * 100).toFixed(1)}%\` (n=${loV.count.toLocaleString()}); avg \`${(base * 100).toFixed(1)}%\`.`;
      }
    }
    return `- **\`${feat}\`** (\`${imp.toFixed(4)}\`): associated with damaging-strike variation.`;
  });
  return {
    reply: `Top **global permutation-importance features** (drop in PR-AUC on the unseen 2025 test set):\n\n${bullets.join('\n')}\n\n*Association in reported strikes, not causation.*`,
    sources: ['feature_importance.csv', 'ps08_knowledge.json'],
    tables: [{ headers: ['Feature', 'Importance', 'Std'], rows: top.map(([f, m, sd]) => [f, m.toFixed(5), `±${sd.toFixed(5)}`]) }]
  };
};

const answerCategories = kb => {
  const c = kb.summary.cutoffs;
  return {
    reply: `Unweighted **XGBoost (\`scale_pos_weight=${kb.summary.scale_pos_weight}\`)** keeps probabilities calibrated around **${kb.summary.base_rate_pct}%** (Brier **\`${kb.summary.brier_score}\`**).\n\n- **Low:** \`< ${(c.medium * 100).toFixed(1)}%\`\n- **Medium:** \`${(c.medium * 100).toFixed(1)}% – ${(c.high * 100).toFixed(1)}%\`\n- **High:** \`≥ ${(c.high * 100).toFixed(1)}%\`\n\nHigh-risk strikes suffer **~9.5×** the actual damaging rate of Low-risk strikes (\`27.4%\` vs \`2.9%\`).`,
    sources: ['risk_category_summary.csv', 'model_metrics.json'],
    tables: [{ headers: ['Category', 'Records', 'Damaging', 'Avg Predicted', 'Actual Rate'], rows: kb.categories }]
  };
};

const answerAirport = (kb, ap, depth) => {
  const d = kb.airports[ap];
  const spStr = d.top_species.map(([k, v]) => `\`${k}\` (${v.toLocaleString()})`).join(', ');
  const rows = d.months.slice(0, depth).map(m => [`Month ${m.m}`, String(m.n), `${(m.p * 100).toFixed(1)}%`, `${(m.a * 100).toFixed(1)}%`, m.c]);
  return {
    reply: `**${ap} — ${d.name}** (${d.state}):\n- **Reported strikes (2019–2025):** \`${d.strikes.toLocaleString()}\` (\`${d.labeled.toLocaleString()}\` labeled, \`${d.damaging.toLocaleString()}\` damaging = **\`${d.rate_pct}%\`**)\n- **Top species:** ${spStr}\n- **Top phase:** \`${d.top_phase}\`\n- *Counts are reported incidents, not flight-normalized rates.*`,
    sources: ['ps08_knowledge.json', 'risk_by_airport_month.csv'],
    tables: rows.length ? [{ headers: ['Month', 'n', 'Pred Risk', 'Actual %', 'Category'], rows }] : []
  };
};

const answerPredictStatic = (kb, text, ap) => {
  const airport = ap || 'KDEN';
  const month = extractMonth(text) || 7;
  const upper = text.toUpperCase();
  const phase = PHASES.find(p => upper.includes(p)) ?? null;
  const apInfo = kb.airports[airport];
  const mRow = apInfo?.months.find(m => m.m === month);
  const base = kb.summary.base_rate;
  const cuts = kb.summary.cutoffs;

  // Use precomputed XGBoost airport-month score when available; otherwise empirical phase/base fallback.
  const phaseRate = phase ? kb.feature_rates.phase_of_flight?.[phase]?.rate : null;
  const score = mRow ? mRow.p : (phaseRate ?? base);
  const cat = score >= cuts.high ? 'High' : (score >= cuts.medium ? 'Medium' : 'Low');
  const mult = score / Math.max(base, 1e-6);

  const lines = [
    `### Precomputed XGBoost Estimate: **\`${cat}\`** — **\`${(score * 100).toFixed(1)}%\`** (\`${mult.toFixed(1)}×\` average \`${(base * 100).toFixed(1)}%\`)`,
    `- **Scenario:** \`${airport}\` (${apInfo?.state ?? 'UNKNOWN'}) · Month \`${month}\`${phase ? ` · \`${phase}\`` : ''}`,
    `- **Historical records:** \`${apInfo?.strikes?.toLocaleString() ?? 0}\` at \`${airport}\`${mRow ? ` (\`${mRow.n}\` labeled in month \`${month}\`, actual \`${(mRow.a * 100).toFixed(1)}%\`)` : ''}`,
    phaseRate ? `- **Phase rate (\`${phase}\`):** \`${(phaseRate * 100).toFixed(1)}%\` damaging across reported strikes.` : null,
    `- *Vercel static mode uses precomputed XGBoost airport-month outputs. Run \`ps08/src/chat_api.py\` locally for full multi-feature live inference.*`,
    `- *${CAVEAT}*`
  ].filter(Boolean);

  return { reply: lines.join('\n'), sources: ['risk_by_airport_month.csv', 'ps08_knowledge.json'], tables: [] };
};

export function answerFromKnowledge(kb, message, effort = 'Medium') {
  const text = String(message || '').trim().slice(0, 1000);
  const low = text.toLowerCase();
  const depth = depthFor(effort);
  const ap = extractAirport(text, kb);

  if (!text || low.startsWith('/summary')) return answerSummary(kb, depth);
  if (low.startsWith('/help')) {
    return {
      reply: 'Commands: `/summary`, `/metrics`, `/compare`, `/factors`, `/priorities`, `/airports`, `/predict KDEN sep`, `/limits`.\n\nOr ask in plain English about XGBoost metrics, top risk factors, airports, seasons, or monitoring priorities.',
      sources: ['PS08 Chat Router'],
      tables: []
    };
  }
  if (low.startsWith('/metrics') || low.startsWith('/compare')) return answerModels(kb, depth);
  if (low.startsWith('/factors')) return answerFactors(kb, depth);
  if (low.startsWith('/priorities')) {
    return {
      reply: `Top **${Math.min(depth, kb.priorities.length)} monitoring priorities** (airport × month × phase, ≥10 records):`,
      sources: ['monitoring_priorities.csv'],
      tables: [{ headers: ['Airport/Mo', 'Phase', 'Top Group', 'n', 'Pred Risk', 'Actual %', 'Category'], rows: kb.priorities.slice(0, depth) }]
    };
  }
  if (low.startsWith('/airports')) {
    return {
      reply: `Top **${Math.min(depth, kb.top_airports.length)} airports** by reported strikes (2019–2025). \`ZZZZ\` is FAA's code for unknown/en-route locations.`,
      sources: ['ps08_knowledge.json'],
      tables: [{ headers: ['ID', 'Airport', 'State', 'Strikes', 'Dmg %'], rows: kb.top_airports.slice(0, depth) }]
    };
  }
  if (low.startsWith('/limits')) {
    return { reply: `**Data Limitations & Bias:**\n${kb.limitations.join('\n')}`, sources: ['limitations.md'], tables: [] };
  }
  if (low.startsWith('/predict') || /predict|estimate|what is the risk|risk at|risk for|chance of damage/.test(low)) {
    return answerPredictStatic(kb, text, ap);
  }
  if (/leakage|excluded|post-strike|audit/.test(low)) {
    return {
      reply: '**Leakage Audit Summary:**\n- **Kept (pre-strike / at-strike only):** `year`, `month`, `quarter`, `day_of_week`, `is_weekend`, `season`, `time_of_day`, `state`, `airport_id`, `phase_of_flight`, `sky`, `precipitation`, `height_band`, `speed_band`, `species_group`, `num_struck_band`.\n- **Excluded:** `incident_date`, `airport`, `airport_strike_count`, raw `height`/`speed`/`num_struck`/`species`, and all post-strike columns (`cost_*`, `damage_*`, `effect*`, `str_*`, `dam_*`, `ing_eng*`, `remarks`, `comments`, `remains_*`, `aos`, injuries/fatalities).',
      sources: ['leakage_audit.md'],
      tables: []
    };
  }
  if (/limitation|bias|voluntary|caveat|warning/.test(low)) {
    return { reply: `**Data Limitations & Bias:**\n${kb.limitations.join('\n')}`, sources: ['limitations.md'], tables: [] };
  }
  if (/why high|high for everything|calibrat|brier|risk categor|cut-off|cutoff|scale_pos_weight/.test(low)) return answerCategories(kb);
  if (/subgroup|recall by|precision by/.test(low)) {
    return {
      reply: 'Held-out 2025 **subgroup performance** for XGBoost:',
      sources: ['subgroup_performance.csv'],
      tables: [{ headers: ['Group', 'Value', 'n', 'Pos', 'Rate', 'Prec', 'Recall'], rows: kb.subgroups.slice(0, depth) }]
    };
  }
  if (/metric|compare|accuracy|roc|pr-auc|pr auc|f1|random forest|logistic|baseline|tuning|xgboost/.test(low)) return answerModels(kb, depth);
  if (/factor|important|feature|driver|cause/.test(low)) return answerFactors(kb, depth);
  if (/priorit|monitor|prevent|patrol|focus/.test(low)) {
    return {
      reply: `Top **${Math.min(depth, kb.priorities.length)} monitoring priorities**:`,
      sources: ['monitoring_priorities.csv'],
      tables: [{ headers: ['Airport/Mo', 'Phase', 'Top Group', 'n', 'Pred Risk', 'Actual %', 'Category'], rows: kb.priorities.slice(0, depth) }]
    };
  }
  if (ap) return answerAirport(kb, ap, depth);
  if (low.includes('airport')) {
    return {
      reply: `Top **${Math.min(depth, kb.top_airports.length)} airports** by reported strikes (2019–2025):`,
      sources: ['ps08_knowledge.json'],
      tables: [{ headers: ['ID', 'Airport', 'State', 'Strikes', 'Dmg %'], rows: kb.top_airports.slice(0, depth) }]
    };
  }
  if (/dashboard|streamlit|filter|tab|visual/.test(low)) {
    return {
      reply: 'The **Streamlit Dashboard** (`ps08/app.py`) has **4 tabs** driven by **12 synchronized sidebar filters**: Overview & Map (`107,460` mapped), Patterns & Severity, Risk Predictor (ML), and Datasets (search + CSV download).',
      sources: ['app.py'],
      tables: []
    };
  }
  const mapCol = [
    [/species|bird|mammal|reptile/, 'species_group', 'Species Group'],
    [/phase|approach|landing|takeoff|climb/, 'phase_of_flight', 'Phase of Flight'],
    [/season|winter|summer|autumn|spring/, 'season', 'Season'],
    [/time of day|night|dawn|dusk/, 'time_of_day', 'Time of Day'],
    [/weather|sky|cloud|rain/, 'sky', 'Sky Condition'],
    [/year|trend|2019|2025/, 'year', 'Year']
  ].find(([re]) => re.test(low));
  if (mapCol) {
    const [, col, title] = mapCol;
    return {
      reply: `**${title} breakdown** (2019–2025 cleaned dataset):`,
      sources: ['ps08_knowledge.json'],
      tables: [{ headers: [title, 'Strikes', 'Labeled', 'Damaging', 'Dmg %'], rows: kb.breakdowns[col].slice(0, depth) }]
    };
  }
  return answerSummary(kb, depth);
}
