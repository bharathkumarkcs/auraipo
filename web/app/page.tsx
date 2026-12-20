import Image from "next/image";
import Link from "next/link";
import type { ReactNode } from "react";
import { Icon, type IconName } from "../components/icons";
import { Showcase } from "../components/landing/Showcase";
import { Steps } from "../components/landing/Steps";


const facts: { word: string; text: string; icon: IconName; hue: string }[] = [
  { word: "Cited", text: "Every figure links to its page in the offer document", icon: "link", hue: "purple" },
  { word: "Exact", text: "Money is calculated in decimal arithmetic, never floats", icon: "table", hue: "teal" },
  { word: "Tested", text: "Investment policy limits run as code on every deal", icon: "shield", hue: "sky" },
  { word: "Signed", text: "A maker prepares. A separate checker approves", icon: "users", hue: "orange" },
];

const today = [
  "Hundreds of pages read by hand before bidding closes",
  "Figures retyped into a spreadsheet, one cell at a time",
  "Policy limits buried in a long PDF",
  "No page to point to when a number is questioned",
  "Sources that disagree, settled quietly",
];
const withAura = [
  "The offer document read for you, every value kept on its page",
  "A working built by code, exact to the last decimal",
  "Policy checks that run themselves and raise doubts",
  "One click from any number to its source page",
  "Disagreements shown side by side for a person to decide",
];

const pillars: { title: string; text: string; icon: IconName }[] = [
  { title: "AI reads", text: "Lifts values and keeps the page they came from.", icon: "book" },
  { title: "Code calculates", text: "Exact arithmetic and policy rules, the same every time.", icon: "table" },
  { title: "People approve", text: "A maker and a separate checker own every decision.", icon: "users" },
];

const faqs: [string, string][] = [
  ["Does AURA-IPO make the investment decision?", "No. It prepares and checks the working. It never recommends, approves or sets a verdict. A maker prepares the note and a separate checker signs it off."],
  ["Where does each number come from?", "Every extracted value keeps the page and position it was read from. Before a value is shown, code confirms it actually appears on the cited page."],
  ["What happens when two parts of the document disagree?", "Both values are shown side by side with their pages. Nothing is chosen silently: a reviewer picks one and records why."],
  ["Is the arithmetic exact?", "Yes. Money and ratios use decimal arithmetic end to end, so a working can be recalculated by hand and match to the last digit."],
  ["Can changes be traced afterwards?", "Every action is written to a hash-chained audit trail, so any later edit to the history is detectable."],
  ["What data is in this public build?", "Only public offer documents and clearly labelled synthetic samples. No confidential bank data is included."],
];

function Bento({ icon, hue, title, text, wide, children }: { icon: IconName; hue: string; title: string; text: string; wide?: boolean; children: ReactNode }) {
  return (
    <li className={`bt hue-${hue}${wide ? " wide" : ""}`}>
      <div className="bt-art" aria-hidden="true">{children}</div>
      <div className="bt-tx"><span className="bt-ic"><Icon name={icon} size={16} /></span><h3>{title}</h3><p>{text}</p></div>
    </li>
  );
}

function ArtRead() {
  const rows: [string, string][] = [["Revenue, FY25", "p. 214"], ["Profit after tax", "p. 231"], ["Net worth", "p. 236"]];
  return (
    <div className="ba-read">
      <div className="ba-page">{Array.from({ length: 6 }, (_, k) => <i key={k} />)}<b /></div>
      <ul>{rows.map(([n, p], k) => <li key={n} className={`k${k}`}><span>{n}</span><em>{p}</em></li>)}</ul>
    </div>
  );
}
function ArtCalc() {
  return <div className="ba-calc"><code>EPS = PAT ÷ shares</code><code>P/E = 412.00 ÷ 18.40</code><b>22.39×</b></div>;
}
function ArtPolicy() {
  const rules: [string, boolean][] = [["Track record", true], ["Exposure cap", true], ["Pledged shares", false]];
  return <ul className="ba-policy">{rules.map(([n, ok], k) => <li key={n} className={`${ok ? "ok" : "warn"} k${k}`}><Icon name={ok ? "check" : "alert"} size={12} />{n}</li>)}</ul>;
}
function ArtConflict() {
  return <div className="ba-conflict"><span>₹ 812.40 Cr<em>p. 188</em></span><b>≠</b><span>₹ 806.90 Cr<em>p. 236</em></span></div>;
}
function ArtPapers() {
  const docs: [string, string][] = [["Excel working", "teal"], ["Committee note", "sky"], ["Exception report", "orange"], ["Audit trail", "purple"]];
  return <div className="ba-papers">{docs.map(([n, hue], k) => <span key={n} className={`hue-${hue} k${k}`}><Icon name="file" size={16} />{n}</span>)}</div>;
}
function ArtChain() {
  return <div className="ba-chain">{[0, 1, 2, 3].map((k) => <span key={k} className={`k${k}`}><Icon name="lock" size={14} /></span>)}</div>;
}

export default function LandingPage() {
  const tryUrl = process.env.NEXT_PUBLIC_SNAPSHOT_MODE === "true"
    ? "/tonbo-demo/" : process.env.NEXT_PUBLIC_APP_URL ?? "/app/";
  return <div className="lp">
    <div className="lp-aurora" aria-hidden="true"><span className="a1" /><span className="a2" /><span className="a3" /></div>
    <a className="lp-skip" href="#main">Skip to content</a>
    <header className="lp-nav"><div className="lp-in">
      <Link className="lp-brand" href="/" aria-label="AURA-IPO home"><span className="lp-mark"><Image src="/brand/aura-logo.png" width={30} height={30} alt="" /></span><span>AURA-IPO</span></Link>
      <nav aria-label="Main navigation" className="lp-links"><a href="#why">Why AURA</a><a href="#features">What it does</a><a href="#how">How it works</a><a href="#faq">FAQ</a></nav>
      <span className="lp-grow" />
      <a className="lp-go sm" href={tryUrl}>Open the desk <Icon name="arrowRight" size={15} /></a>
    </div></header>

    <main id="main">
      <section className="lp-hero" id="top"><div className="lp-in lp-hero-grid">
        <div className="lp-hero-copy">
          <p className="lp-over"><span className="lp-over-dot" aria-hidden="true" />AI-assisted IPO appraisal desk</p>
          <h1>From a 500-page offer document to a reviewed IPO note, <span className="lp-hl">every number traced to its page.</span></h1>
          <p className="lp-lead">AURA-IPO reads the prospectus, works out the valuation exactly, tests your investment policy and drafts the committee note, so analysts spend their time judging, not retyping.</p>
          <div className="lp-cta">
            <a className="lp-go" href={tryUrl}>Open the desk <Icon name="arrowRight" size={16} /></a>
            <a className="lp-ghost" href="#how">See how it works</a>
          </div>
          <ul className="lp-ticks">
            <li><Icon name="check" size={14} />Page cited for every value</li>
            <li><Icon name="check" size={14} />Maker and checker sign-off</li>
            <li><Icon name="check" size={14} />AI never decides</li>
          </ul>
        </div>
        <Showcase />
      </div>
      <div className="lp-in"><ul className="lp-facts">{facts.map((f) => (
        <li key={f.word} className={`hue-${f.hue}`}><span className="lp-fact-ic"><Icon name={f.icon} size={20} /></span><span><b>{f.word}</b><span>{f.text}</span></span></li>
      ))}</ul></div></section>

      <div className="lp-dark">
        <section className="lp-sec" id="why" aria-labelledby="why-h"><div className="lp-in">
          <div className="lp-head"><p className="lp-kicker">Why AURA</p><h2 className="lp-h" id="why-h">An IPO note shouldn&apos;t take a week of copying</h2><p className="lp-sub">Bidding windows are short. The work that fills them is mostly reading, retyping and cross-checking. AURA-IPO takes that part over and leaves the judgement with your team.</p></div>
          <div className="lp-compare">
            <div className="lp-col before"><p className="lp-col-h"><Icon name="clock" size={16} />Today</p><ul>{today.map((t, k) => <li key={t} className={`k${k}`}><Icon name="xCircle" size={16} />{t}</li>)}</ul></div>
            <span className="lp-compare-arrow" aria-hidden="true"><Icon name="arrowRight" size={22} /></span>
            <div className="lp-col after"><p className="lp-col-h"><Icon name="sparkles" size={16} />With AURA-IPO</p><ul>{withAura.map((t, k) => <li key={t} className={`k${k}`}><Icon name="check" size={16} />{t}</li>)}</ul></div>
          </div>
          <ol className="lp-pillars">{pillars.map((p, k) => (
            <li key={p.title} className={`k${k}`}><span className="lp-pillar-ic"><Icon name={p.icon} size={22} /></span><b>{p.title}</b><span>{p.text}</span></li>
          ))}</ol>
        </div></section>
      </div>

      <section className="lp-sec lp-tint" id="features" aria-labelledby="features-h"><div className="lp-in">
        <div className="lp-head"><p className="lp-kicker">What it does</p><h2 className="lp-h" id="features-h">One desk for the whole appraisal</h2><p className="lp-sub">Each step leaves evidence for the next person, from the first page read to the final sign-off.</p></div>
        <ul className="lp-bento">
          <Bento wide icon="book" hue="purple" title="Reads the prospectus, cites the page" text="Text and tables are read across every page. Each value keeps its page and position, and code confirms it is really there."><ArtRead /></Bento>
          <Bento icon="table" hue="teal" title="Calculates exactly" text="Ratios and valuations in decimal arithmetic, reproducible by hand."><ArtCalc /></Bento>
          <Bento icon="shield" hue="sky" title="Tests policy as code" text="Limits are checked on every deal. Uncertain cases become doubts for a person."><ArtPolicy /></Bento>
          <Bento icon="split" hue="orange" title="Shows disagreements" text="When sources differ, both stay visible until a reviewer decides."><ArtConflict /></Bento>
          <Bento icon="lock" hue="pink" title="Keeps a tamper-evident trail" text="A hash-chained history makes any later change detectable."><ArtChain /></Bento>
          <Bento wide icon="file" hue="violet" title="Drafts the review papers" text="A spreadsheet working, a committee note in Word and an exception report, filled from cited facts. Judgement sections are left for people."><ArtPapers /></Bento>
        </ul>
      </div></section>

      <section className="lp-sec" id="how" aria-labelledby="how-h"><div className="lp-in">
        <div className="lp-head"><p className="lp-kicker">How it works</p><h2 className="lp-h" id="how-h">Six steps, one traceable path</h2></div>
        <Steps />
      </div></section>

      <section className="lp-sec lp-tint" id="faq" aria-labelledby="faq-h"><div className="lp-in lp-faq-grid">
        <div className="lp-head left"><p className="lp-kicker">FAQ</p><h2 className="lp-h" id="faq-h">Questions, answered</h2><p className="lp-sub">The short version of what reviewers ask first.</p></div>
        <div className="lp-faq">{faqs.map(([q, a]) => (
          <details key={q}><summary><span>{q}</span><span className="lp-plus" aria-hidden="true" /></summary><p>{a}</p></details>
        ))}</div>
      </div></section>

      <section className="lp-sec lp-final"><div className="lp-in">
        <div className="lp-band">
          <div><h2>See a deal go from prospectus to signed note.</h2><p>Open the desk with a sample offer document and follow every number back to its page.</p></div>
          <a className="lp-go light" href={tryUrl}>Open the desk <Icon name="arrowRight" size={16} /></a>
        </div>
      </div></section>
    </main>

    <footer className="lp-foot"><div className="lp-in">
      <div className="lp-foot-top">
        <span className="lp-brand"><span className="lp-mark"><Image src="/brand/aura-logo.png" width={30} height={30} alt="AURA-IPO logo" /></span><span>AURA-IPO</span></span>
        <nav aria-label="Footer"><a href="https://github.com/bharathkumarkcs/auraipo" target="_blank" rel="noopener noreferrer">GitHub</a><a href="/licences/">Licences</a><a href="/privacy/">Privacy</a><a href="/terms/">Terms</a></nav>
      </div>
      <p className="lp-built"><Icon name="award" size={15} />Built for the AUreka Hackathon 2026</p>
      <p>Draft for review, not investment advice.</p>
    </div></footer>
  </div>;
}
