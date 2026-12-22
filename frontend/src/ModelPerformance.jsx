import React, { useEffect, useState } from 'react'
import { PageLink } from './AppNavigation.jsx'
import ScreenTabs from './ScreenTabs.jsx'
import './HowItWorks.css'
import './ModelPerformance.css'

// The result of the river flood model the app uses, how it was obtained, and its limits. River numbers come from
// /api/models/performance (recorded held-out test results); the totals only add up its per-river counts.
const pct = v => `${Math.round(v * 100)}%`
const f2 = v => v.toFixed(2)
const SERIES = [['model', 'AI model'], ['rain_rule', 'Simple rain rule']]

function Stat({ value, label, note }) {
  return <div className="mp-stat"><strong>{value}</strong><span>{label}</span>{note && <small>{note}</small>}</div>
}

// Grouped bars: F1 on the 2016–2021 test years, AI model vs the best single 3-day rain rule, per river.
export function F1Chart({ rivers }) {
  const [hover, setHover] = useState(null)
  const row = 34, left = 112, right = 44, width = 520, top = 8, height = top + rivers.length * row + 22
  const x = v => left + v * (width - left - right)
  const bar = (v, y) => { const w = Math.max(x(v) - left, 0), h = 11, r = Math.min(4, w); return `M${left} ${y}h${w - r}a${r} ${r} 0 0 1 ${r} ${r}v${h - 2 * r}a${r} ${r} 0 0 1 -${r} ${r}h-${w - r}z` }
  return <figure className="mp-chart">
    <figcaption><span className="mp-legend">{SERIES.map(([k, name]) => <span key={k} className={`mp-key mp-${k}`}>{name}</span>)}</span> Score for each river: 1 is perfect, higher is better</figcaption>
    <div className="mp-chart-box">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={'Score per river, AI model then simple rain rule: ' + rivers.map(r => `${r.river} ${f2(r.model.f1)} and ${f2(r.rain_rule.f1)}`).join('; ')}>
        {[0, .25, .5, .75, 1].map(t => <g key={t}><line x1={x(t)} x2={x(t)} y1={top - 4} y2={height - 20} className="mp-grid" /><text x={x(t)} y={height - 6} className="mp-tick" textAnchor="middle">{t}</text></g>)}
        {rivers.map((r, i) => { const y = top + i * row
          return <g key={r.id} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
            <rect x="0" y={y - 3} width={width} height={row - 2} className="mp-hit" />
            <text x={left - 8} y={y + 10} textAnchor="end" className="mp-label">{r.river}</text>
            <text x={left - 8} y={y + 22} textAnchor="end" className="mp-sub">{r.served ? r.place : 'rain rule used'}</text>
            <path d={bar(r.model.f1, y)} className="mp-bar mp-model" />
            <path d={bar(r.rain_rule.f1, y + 13)} className="mp-bar mp-rain_rule" />
            <text x={x(r.model.f1) + 4} y={y + 9} className="mp-value">{f2(r.model.f1)}</text>
            <text x={x(r.rain_rule.f1) + 4} y={y + 22} className="mp-value">{f2(r.rain_rule.f1)}</text>
          </g> })}
      </svg>
      {hover !== null && <div className="mp-tooltip" style={{ top: `${((top + hover * row + row) / height) * 100}%` }} role="status">
        <strong>{rivers[hover].river} at {rivers[hover].place}</strong>
        {SERIES.map(([k, name]) => <span key={k}><i className={`mp-dot mp-${k}`} />{name}: score {f2(rivers[hover][k].f1)} · caught {rivers[hover][k].tp} · false alarms {rivers[hover][k].fp}</span>)}
      </div>}
    </div>
  </figure>
}

const total = (rivers, who, cell) => rivers.reduce((sum, r) => sum + r[who][cell], 0)

export default function ModelPerformance({ navigate }) {
  const [state, setState] = useState({ status: 'loading', data: null })
  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/models/performance', { signal: controller.signal }).then(r => r.ok ? r.json() : Promise.reject(Error()))
      .then(data => setState({ status: 'ready', data }), () => { if (!controller.signal.aborted) setState({ status: 'error', data: null }) })
    return () => controller.abort()
  }, [])
  if (state.status !== 'ready') return <section className="panel"><p role={state.status === 'error' ? 'alert' : 'status'}>{state.status === 'error' ? 'Model results are unavailable right now. Nothing is shown instead of them.' : 'Loading the recorded test results…'}</p></section>
  const rf = state.data.river_flood, s = rf.summary, rivers = rf.rivers
  const [caught, missed, alarms, ruleCaught, ruleAlarms] = [['model', 'tp'], ['model', 'fn'], ['model', 'fp'], ['rain_rule', 'tp'], ['rain_rule', 'fp']].map(([who, cell]) => total(rivers, who, cell))
  const days = caught + missed, train = rf.train_years.join('–'), test = rf.test_years.join('–')
  return <div className="how model-performance">
    <ScreenTabs mode="always" label="Model performance" tabs={[
      { id: 'result', label: 'Result', content: <section className="panel" aria-labelledby="mp-result">
        <h2 id="mp-result">Can AI warn of a river flood 3 days ahead?</h2>
        <p>We tested the AI model on {test}, years it had never seen, against a simple rain rule ("warn when 3-day rain is above a limit").</p>
        <div className="mp-result">
          <div className="mp-stats">
            <Stat value={`${caught} of ${days}`} label={`flood days caught (${pct(caught / days)})`} note={`Rain rule: ${ruleCaught} (${pct(ruleCaught / days)})`} />
            <Stat value={alarms} label="false-alarm days" note={`Rain rule: ${ruleAlarms}`} />
            <Stat value={`${s.beat_rain_rule} of ${s.rivers}`} label="rivers where AI scored better" note="The rain rule is used where it did not" />
          </div>
          <F1Chart rivers={rivers} />
        </div>
        <p className="muted">Flood day: the river goes above its 2-year flood level within the next 3 days. The score (F1) combines floods caught and false alarms.</p>
      </section> },
      { id: 'method', label: 'How we got it', content: <section className="panel" aria-labelledby="mp-method">
        <h2 id="mp-method">How we got this result</h2>
        <ol className="mp-steps">
          <li><strong>Collect</strong> Daily rain over the land that drains into each river (ERA5), and daily river flow (Copernicus GloFAS), for {s.rivers} Karnataka rivers.</li>
          <li><strong>Train</strong> A logistic regression model learns from {train} which rain leads to a flood. Its inputs are rain over 1, 3, 5, 10 and 30 days, the wettest area, and the season.</li>
          <li><strong>Test</strong> The model predicts every day of {test}. These years were not used in training.</li>
          <li><strong>Compare</strong> The rain rule is tested on the same days. The app uses the AI only on rivers where it scored better.</li>
        </ol>
        <div className="mp-timeline" aria-label={`Training years ${train}, test years ${test}`}>
          <span className="mp-train">Training {train}</span><span className="mp-test">Test {test}</span>
        </div>
      </section> },
      { id: 'limits', label: 'Limits', content: <section className="panel" aria-labelledby="mp-limits">
        <h2 id="mp-limits">What it cannot do yet</h2>
        <ul className="how-steps">
          <li>It missed {missed} of {days} flood days, so it supports official warnings and never replaces them.</li>
          <li>"Flood" here means high river flow computed by GloFAS. Measured river gauge data for Karnataka were not available to us.</li>
          <li>All {s.documented_floods} documented floods in the test years were flagged 1–4 days ahead, but the rain rule flagged them too.</li>
          <li>It covers {s.rivers} rivers only. The rest of the state uses a rule-based risk map, not AI.</li>
        </ul>
        <h3>Rule-based risk map, checked on three past floods</h3>
        <div className="how-table"><table>
          <thead><tr><th>Flood</th><th>Flooded areas it marked High or Severe</th><th>Using rain alone</th></tr></thead>
          <tbody>
            <tr><td>Kodagu and Hassan, Aug 2018</td><td className="num">5 of 15</td><td className="num">1 of 15</td></tr>
            <tr><td>North Karnataka, Aug 2019</td><td className="num">15 of 58</td><td className="num">6 of 58</td></tr>
            <tr><td>Bengaluru Urban, Sep 2022</td><td className="num">2 of 3</td><td className="num">0 of 3</td></tr>
          </tbody>
        </table></div>
        <p className="muted">The map rules were improved using these same floods, so this is not an independent test. It also marked areas outside the listed districts. <a href="/FLOOD_METHOD.md" target="_blank" rel="noopener noreferrer">Full method</a> · <PageLink to="/how-it-works" navigate={navigate}>How FloodPulse works</PageLink></p>
      </section> },
    ]} />
  </div>
}
