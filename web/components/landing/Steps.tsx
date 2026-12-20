"use client";
/** "How it works": six steps that advance by themselves while on screen, each with a small animated scene. */
import { Icon, type IconName } from "../icons";
import { useAutoAdvance } from "./motion";

const STEP_MS = 4500;

interface Step { title: string; text: string; icon: IconName }
const STEPS: Step[] = [
  { title: "Upload the offer document", text: "Drop in the red herring prospectus, the document a company files before its IPO.", icon: "upload" },
  { title: "AI reads every page", text: "Values are lifted from text and tables, each one keeping its page and position.", icon: "book" },
  { title: "Code does the maths", text: "Ratios and valuations are worked out in exact decimal arithmetic, never by the AI.", icon: "table" },
  { title: "Policy is tested", text: "Investment limits run as code. Anything uncertain is raised as a doubt.", icon: "shield" },
  { title: "Papers are drafted", text: "An Excel working, a Word committee note, an exception report and an audit trail.", icon: "file" },
  { title: "People review and sign", text: "A maker corrects and prepares. A separate checker approves.", icon: "users" },
];

function SceneUpload() {
  return (
    <div className="hs hs-upload">
      <div className="hs-tray"><Icon name="upload" size={24} /><span>Drop the RHP here</span></div>
      <div className="hs-file"><Icon name="file" size={16} /><span>Sample_Industries_RHP.pdf</span><em>512 pages</em></div>
      <span className="hs-prog"><span /></span>
    </div>
  );
}

function SceneRead() {
  const pages = ["p. 3", "p. 88", "p. 188", "p. 214", "p. 231", "p. 236"];
  return (
    <div className="hs hs-read">
      <div className="hs-doc" aria-hidden="true">{Array.from({ length: 7 }, (_, k) => <i key={k} />)}<b /></div>
      <ul>{pages.map((p, k) => <li key={p} className={`k${k}`}><Icon name="link" size={11} />{p}</li>)}</ul>
    </div>
  );
}

function SceneCalc() {
  return (
    <div className="hs hs-calc">
      <span className="hs-chip">412.00</span><span className="hs-op">÷</span><span className="hs-chip">18.40</span><span className="hs-op">=</span>
      <span className="hs-out">22.39×</span>
      <p>Price to earnings · decimal, no rounding drift</p>
    </div>
  );
}

function ScenePolicy() {
  const rules: [string, string][] = [["Profit track record", "ok"], ["Exposure cap", "ok"], ["Pledged shares", "warn"]];
  return (
    <ul className="hs hs-policy">
      {rules.map(([name, tone], k) => (
        <li key={name} className={`tone-${tone} k${k}`}>
          <Icon name={tone === "ok" ? "check" : "alert"} size={14} />{name}<em>{tone === "ok" ? "Within limit" : "Doubt raised"}</em>
        </li>
      ))}
    </ul>
  );
}

function SceneDraft() {
  const docs: [string, string][] = [["Excel working", "teal"], ["Committee note", "sky"], ["Exception report", "orange"], ["Audit trail", "purple"]];
  return (
    <div className="hs hs-draft">
      {docs.map(([name, hue], k) => (
        <span key={name} className={`hs-doc-card hue-${hue} k${k}`}><Icon name="file" size={18} />{name}</span>
      ))}
    </div>
  );
}

function SceneSign() {
  return (
    <div className="hs hs-sign">
      <span className="hs-person"><Icon name="edit" size={18} /><b>Maker</b><em>Prepares and corrects</em></span>
      <span className="hs-arrow" aria-hidden="true"><Icon name="arrowRight" size={18} /></span>
      <span className="hs-person checker"><Icon name="check" size={18} /><b>Checker</b><em>Approves separately</em></span>
    </div>
  );
}

const SCENES = [SceneUpload, SceneRead, SceneCalc, ScenePolicy, SceneDraft, SceneSign];

export function Steps() {
  const { ref, active, setActive, playing, holdProps } = useAutoAdvance<HTMLDivElement>(STEPS.length, STEP_MS);
  const Scene = SCENES[active];
  return (
    <div className="lp-steps-grid" ref={ref} {...holdProps}>
      <ol className="lp-steps">
        {STEPS.map((s, i) => (
          <li key={s.title}>
            <button type="button" className={`lp-step ${active === i ? "on" : ""} ${i < active ? "done" : ""}`} aria-pressed={active === i} onClick={() => setActive(i)}>
              <span className="lp-step-ic"><Icon name={s.icon} size={18} /></span>
              <span className="lp-step-tx"><span className="lp-step-n">Step {i + 1}</span><b>{s.title}</b><span>{s.text}</span></span>
              {active === i && playing && <span key={active} className="lp-step-timer" aria-hidden="true" />}
            </button>
          </li>
        ))}
      </ol>
      <div className="lp-stage" aria-hidden="true">
        <span className="lp-stage-label">Step {active + 1} of {STEPS.length}</span>
        <Scene key={active} />
      </div>
    </div>
  );
}
