"use client";
/**
 * Hero showcase: an app window that slides by itself every four seconds through five things the desk does.
 * Drawn in code (not screenshots) with synthetic sample values. Pauses on hover or focus; any scene can be
 * picked from the tabs underneath. Each scene's entrance animation restarts when it comes in.
 */
import { Icon, type IconName } from "../icons";
import { useAutoAdvance } from "./motion";

export const SLIDE_MS = 4000;

interface Slide { label: string; icon: IconName; hue: string }
const SLIDES: Slide[] = [
  { label: "Read", icon: "book", hue: "purple" },
  { label: "Calculate", icon: "table", hue: "teal" },
  { label: "Check policy", icon: "shield", hue: "sky" },
  { label: "Resolve", icon: "split", hue: "orange" },
  { label: "Approve", icon: "users", hue: "pink" },
];

const FACTS = [
  { label: "Revenue from operations, FY25", value: "₹ 1,248.60 Cr", page: "p. 214" },
  { label: "Restated profit after tax, FY25", value: "₹ 184.00 Cr", page: "p. 231" },
  { label: "Price band (upper)", value: "₹ 412", page: "p. 3" },
  { label: "Promoter holding, post-issue", value: "61.40%", page: "p. 88" },
];

function SceneRead() {
  return (
    <div className="sx sx-read">
      <div className="sx-page" aria-hidden="true">
        <span className="sx-page-no">RHP · p. 214</span>
        {Array.from({ length: 9 }, (_, k) => <i key={k} className={`sx-ln w${k % 4}`} />)}
        <b className="sx-hit h1" /><b className="sx-hit h2" />
        <span className="sx-scan" />
      </div>
      <ul className="sx-facts">
        {FACTS.map((f, k) => (
          <li key={f.label} className={`k${k}`}>
            <span>{f.label}</span><b>{f.value}</b><em><Icon name="link" size={11} />{f.page}</em>
          </li>
        ))}
      </ul>
    </div>
  );
}

const ROWS = [
  { name: "Upper price band", formula: "from p. 3", value: "₹ 412.00" },
  { name: "EPS, FY25", formula: "PAT ÷ shares", value: "₹ 18.40" },
  { name: "Price to earnings", formula: "412.00 ÷ 18.40", value: "22.39×" },
  { name: "Market cap, post-issue", formula: "10.00 Cr × 412.00", value: "₹ 4,120.00 Cr" },
];

function SceneCalc() {
  return (
    <div className="sx sx-calc">
      <div className="sx-head"><b>Valuation working</b><span className="sx-pill ok"><Icon name="check" size={12} />Exact decimal</span></div>
      <div className="sx-grid">
        <div className="sx-tr sx-th"><span>Line</span><span>Formula</span><span>Value</span></div>
        {ROWS.map((r, k) => (
          <div key={r.name} className={`sx-tr k${k}`}>
            <span>{r.name}</span><code>{r.formula}</code><b>{r.value}</b>
          </div>
        ))}
      </div>
      <p className="sx-foot"><Icon name="table" size={13} />Every cell links back to its source page</p>
    </div>
  );
}

const RULES = [
  { name: "Minimum profit track record", state: "Within limit", tone: "ok", icon: "check" as IconName },
  { name: "Issue size against exposure cap", state: "Within limit", tone: "ok", icon: "check" as IconName },
  { name: "Promoter shares pledged", state: "Needs a reviewer", tone: "warn", icon: "alert" as IconName },
  { name: "Litigation against promoters", state: "Raised as a doubt", tone: "warn", icon: "alert" as IconName },
];

function ScenePolicy() {
  return (
    <div className="sx sx-policy">
      <div className="sx-head"><b>Investment policy checks</b><span className="sx-pill">Sample policy pack</span></div>
      <ul className="sx-rules">
        {RULES.map((r, k) => (
          <li key={r.name} className={`tone-${r.tone} k${k}`}>
            <span className="sx-rule-ic"><Icon name={r.icon} size={13} /></span>
            <span>{r.name}</span>
            <em>{r.state}</em>
          </li>
        ))}
      </ul>
      <p className="sx-foot"><Icon name="shield" size={13} />Rules run as code. People clear the doubts.</p>
    </div>
  );
}

function SceneConflict() {
  return (
    <div className="sx sx-conflict">
      <div className="sx-head"><b>Net worth, FY25</b><span className="sx-pill warn"><Icon name="split" size={12} />Sources disagree</span></div>
      <div className="sx-vs">
        <div className="sx-src s1"><span>Capital structure</span><b>₹ 812.40 Cr</b><em><Icon name="link" size={11} />p. 188</em></div>
        <span className="sx-neq" aria-hidden="true">≠</span>
        <div className="sx-src s2"><span>Restated statements</span><b>₹ 806.90 Cr</b><em><Icon name="link" size={11} />p. 236</em></div>
      </div>
      <p className="sx-note"><Icon name="eye" size={13} />Never picked silently. A reviewer decides and gives a reason.</p>
      <div className="sx-actions"><span className="sx-btn">Keep p. 236</span><span className="sx-ghost">Keep p. 188</span></div>
    </div>
  );
}

const SECTIONS = [
  { name: "Issue summary", fill: 100 },
  { name: "Financial performance", fill: 100 },
  { name: "Valuation", fill: 100 },
  { name: "Risks and policy doubts", fill: 72 },
  { name: "Reviewer judgement", fill: 0 },
];

function SceneApprove() {
  return (
    <div className="sx sx-approve">
      <div className="sx-head"><b>Investment committee note</b><span className="sx-pill"><Icon name="file" size={12} />Draft</span></div>
      <ul className="sx-secs">
        {SECTIONS.map((s, k) => (
          <li key={s.name} className={`k${k}`}>
            <span>{s.name}</span><span className={`sx-bar w${s.fill}`}><span /></span>
          </li>
        ))}
      </ul>
      <div className="sx-sign">
        <span className="sx-stamp ok"><Icon name="edit" size={12} />Maker prepared</span>
        <span className="sx-stamp wait"><Icon name="clock" size={12} />Checker to approve</span>
      </div>
    </div>
  );
}

const SCENES = [SceneRead, SceneCalc, ScenePolicy, SceneConflict, SceneApprove];

export function Showcase() {
  const { ref, active, setActive, playing, holdProps } = useAutoAdvance<HTMLDivElement>(SLIDES.length, SLIDE_MS);
  return (
    <div className="sw-wrap" ref={ref} {...holdProps}>
      <span className="sw-float f1" aria-hidden="true"><Icon name="link" size={13} />Cited to p. 214</span>
      <span className="sw-float f2" aria-hidden="true"><Icon name="check" size={13} />Checker approved</span>
      <div className="sw" role="region" aria-roledescription="carousel" aria-label="What the AURA-IPO desk does">
        <div className="sw-bar" aria-hidden="true">
          <span className="sw-dots"><i /><i /><i /></span>
          <span className="sw-url"><Icon name="lock" size={11} />aura-ipo · Sample Industries Ltd · synthetic sample</span>
        </div>
        <div className="sw-body">
          <div className="sw-side" aria-hidden="true">
            {SLIDES.map((s, i) => <span key={s.label} className={`sw-nav hue-${s.hue} ${active === i ? "on" : ""}`}><Icon name={s.icon} size={15} /></span>)}
          </div>
          <div className="sw-view">
            {SCENES.map((Scene, i) => (
              <div key={i} className={`sw-slide ${active === i ? "on" : ""}`} aria-hidden={active !== i}>
                <Scene />
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="sw-tabs" role="tablist" aria-label="Product scenes">
        {SLIDES.map((s, i) => (
          <button key={s.label} type="button" role="tab" aria-selected={active === i} className={`sw-tab hue-${s.hue} ${active === i ? "on" : ""}`} onClick={() => setActive(i)}>
            <Icon name={s.icon} size={14} /><span>{s.label}</span>
            <span className="sw-prog" aria-hidden="true">{active === i && playing && <span key={active} />}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
