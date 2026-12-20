import Image from "next/image";
import Link from "next/link";
import { landingResults } from "../lib/landing-data";

const pains = [
  ["book", "A huge RHP to read by hand"], ["sheet", "Numbers copied into Excel by hand"],
  ["rules", "Policy limits in a long PDF"], ["clock", "A deadline before bidding closes"],
  ["page", "No page reference when a number is questioned"], ["split", "Different sources disagree"],
];
const steps = [
  ["Upload RHP", "A red herring prospectus is the offer document."],
  ["AI reads", "Every value keeps its page and location box."],
  ["Code calculates", "Decimal arithmetic keeps money exact."],
  ["Policy is tested", "Code checks limits and raises doubts."],
  ["Outputs are drafted", "Excel working, Word note, exception report and audit trail."],
  ["People review", "The maker corrects; a separate checker approves."],
];
const trust = [
  ["People decide", "AI never decides, recommends or approves."],
  ["Pages stay attached", "Every extracted number cites its source page."],
  ["Numbers are checked", "Code finds an AI value on the cited page before it is shown."],
  ["Disagreements stay visible", "Conflicts are flagged, never silently chosen."],
  ["History can be verified", "The audit trail is hash-chained, so changes are detectable."],
  ["Two roles, two steps", "A maker prepares and corrects. A separate checker signs off."],
];
const gallery = [
  ["deal-room", "Upload document", "Deal room"], ["evidence-map", "Review cited values", "Evidence map"],
  ["calculations", "Excel working and policy checks", "Calculations"], ["outputs", "Word IC note", "Outputs"],
  ["exceptions", "Exception report", "Exceptions"], ["audit", "Audit trail", "Audit"],
];
const checklist = [
  ["Table validation", "/evidence-map/"], ["Valuation calculation", "/calculations/"],
  ["Policy-limit check", "/calculations/"], ["Source conflict", "/conflict-court/"],
  ["Reviewer override", "/evidence-map/"],
  ["Verified facts, system calculations and reviewer judgement kept separate", "/outputs/"],
];

export default function LandingPage() {
  const { unseen, baseline, tonbo } = landingResults();
  const tryUrl = process.env.NEXT_PUBLIC_SNAPSHOT_MODE === "true"
    ? "/tonbo-demo/" : process.env.NEXT_PUBLIC_APP_URL ?? "/app/";
  const scorecard = [
    ["Read the offer document", `${tonbo.matched}/${tonbo.rows} Tonbo scorer rows matched. This is a development document.`, "Development case"],
    ["Calculate exactly", `${tonbo.formulasCorrect}/${tonbo.formulasTotal} formula tests passed (${tonbo.formulaRate}; denominator ${tonbo.formulasTotal}).`, "Tested"],
    ["Trace every value", `${tonbo.onPage}/${tonbo.found} found Tonbo values have an excerpt on the cited page (${tonbo.traceRate}; denominator ${tonbo.found}).`, "Measured"],
    ["Check policy limits", "Public-pack boundary tests exist. The bank has not approved the policy pack.", "Needs a person"],
    ["Fill the note", `${tonbo.noteFilled}/${tonbo.noteTotal} Tonbo sections filled (${tonbo.noteRate}; denominator ${tonbo.noteTotal}). The overall target was not met.`, "Below target"],
    ["Save drafting time", "No timed manual comparison yet. Needs a person.", "Not measured"],
    ["Support review", "Scripted maker and checker steps passed. Usability with a real person is untested.", "Needs a person"],
  ];
  return <div className="landing">
    <a className="landing-skip" href="#main">Skip to content</a>
    <header className="landing-header"><Link className="landing-brand" href="/" aria-label="AURA-IPO home"><Image src="/brand/aura-logo.png" width={48} height={48} alt="AURA-IPO logo" /><span>AURA-IPO</span></Link><nav aria-label="Main navigation"><a href="#how-it-works">How it works</a><a href="#results">Results</a><a href="#outputs">Outputs</a><a className="landing-header-cta" href={tryUrl}>Try it</a></nav></header>
    <main id="main">
      <section className="landing-hero"><div className="landing-wrap landing-hero-grid"><div><p className="landing-eyebrow">Built for AUreka 2026, Use Case 2</p><h1>AURA-IPO: from a 500-page offer document to a reviewed IPO note, with every number traced to its page.</h1><p className="landing-lead">AI reads. Code calculates and checks the policy. People approve.</p><div className="landing-actions"><a className="landing-button" href={tryUrl}>Try it <span aria-hidden="true">→</span></a><a className="landing-button landing-button-quiet" href="#how-it-works">See how it works</a></div><p className="landing-small">IPO means initial public offering. This desk helps people prepare and review; it does not make the investment decision.</p></div><div className="landing-hero-art"><Image src="/illustrations/analyst-hero.webp" width={1752} height={897} priority alt="Analyst reads an offer document while cited figures become a clean note; a reviewer checks nearby" /></div></div></section>
      <section className="landing-section" aria-labelledby="pain"><div className="landing-wrap"><p className="landing-kicker">The problem today</p><h2 id="pain">The problem</h2><p className="landing-intro">An IPO note means reading, copying and cross-checking under a deadline.</p><div className="landing-pain-grid">{pains.map(([icon, text]) => <article className="landing-pain" key={text}><svg className="landing-pain-art" role="img" aria-label={`Analyst facing this problem: ${text}`} viewBox="0 0 120 96"><use href={`/illustrations/pain-scenes.svg#${icon}`} /></svg><h3>{text}</h3></article>)}</div></div></section>
      <section className="landing-section landing-section-tint" id="how-it-works" aria-labelledby="how"><div className="landing-wrap"><p className="landing-kicker">A traceable path</p><h2 id="how">How it works</h2><p className="landing-intro">Each step leaves evidence for the next person.</p><ol className="landing-flow">{steps.map(([title, detail], i) => <li key={title}><span className="landing-flow-count">{String(i + 1).padStart(2, "0")}</span><h3>{title}</h3><p>{detail}</p></li>)}</ol></div></section>
      <section className="landing-section" aria-labelledby="trust"><div className="landing-wrap"><p className="landing-kicker">Built for review</p><h2 id="trust">Why you can trust it</h2><div className="landing-trust-grid">{trust.map(([title, detail]) => <article className="landing-trust" key={title}><span aria-hidden="true">✓</span><div><h3>{title}</h3><p>{detail}</p></div></article>)}</div></div></section>
      <section className="landing-section landing-section-tint" id="results" aria-labelledby="results-heading"><div className="landing-wrap"><p className="landing-kicker">Measured, with limits</p><h2 id="results-heading">Results</h2><p className="landing-intro">Tonbo is a reference case (development document). Rules were built with sight of it. Answer keys: AI review, not a bank person.</p><div className="landing-score-grid">{scorecard.map(([title, detail, status], i) => <article className="landing-score" key={title}><span className="landing-score-number">{i + 1}</span><div><h3>{title}</h3><p>{detail}</p><span className="landing-status">{status}</span></div></article>)}</div><div className="landing-unseen"><div><p className="landing-kicker">Fresh unseen set · scored once</p><h3>On {unseen.documents} new documents, scored once</h3><p><strong>{unseen.recall}</strong> recall ({unseen.correct}/{unseen.rows} keyed rows); <strong>{unseen.precision}</strong> precision ({unseen.correct}/{unseen.shown} shown values). The recall target was not met. Answer keys: AI review, not a bank person.</p><p className="landing-small">These are keyed fields, not every field. The set had no scanned document.</p></div><a href="/scorecard/">Full scorecard →</a></div><div className="landing-chart"><div><h3>Same documents, same keys</h3><p>Fresh unseen W6. A naive regex and float reader versus AURA. A row is correct when its value and cited page match.</p></div><div className="landing-bars" role="img" aria-label={`Naive reader ${baseline.naive}, ${baseline.naiveCorrect} of ${baseline.rows} rows; AURA ${baseline.aura}, ${baseline.auraCorrect} of ${baseline.rows} rows`}><div><span>Naive reader</span><svg className="landing-bar-svg" viewBox="0 0 100 16" preserveAspectRatio="none" aria-hidden="true"><rect width="100" height="16"/><rect width={parseFloat(baseline.naive)} height="16"/></svg><strong>{baseline.naive} <small>({baseline.naiveCorrect}/{baseline.rows})</small></strong></div><div><span>AURA reader</span><svg className="landing-bar-svg" viewBox="0 0 100 16" preserveAspectRatio="none" aria-hidden="true"><rect width="100" height="16"/><rect width={parseFloat(baseline.aura)} height="16"/></svg><strong>{baseline.aura} <small>({baseline.auraCorrect}/{baseline.rows})</small></strong></div></div></div></div></section>
      <section className="landing-section" id="outputs" aria-labelledby="outputs-heading"><div className="landing-wrap"><p className="landing-kicker">What the reviewer gets</p><h2 id="outputs-heading">Outputs</h2><p className="landing-intro">Excel working, Word investment committee note, exception report and audit trail. Screenshots use synthetic demo data.</p><div className="landing-gallery">{gallery.map(([slug, caption, title]) => <a className="landing-gallery-card" href={`#preview-${slug}`} key={slug}><Image src={`/walkthrough/${slug}.webp`} width={900} height={560} alt={`${title} screenshot: ${caption}`} /><span><strong>{title}</strong><small>{caption}</small></span></a>)}</div>{gallery.map(([slug, caption, title]) => <div className="landing-lightbox" id={`preview-${slug}`} key={slug} role="dialog" aria-label={`${title} screenshot`}><a href="#outputs" aria-label="Close screenshot">×</a><Image src={`/walkthrough/${slug}.webp`} width={1200} height={750} alt={`${title} screenshot: ${caption}`} /></div>)}</div></section>
      <section className="landing-section landing-section-tint" aria-labelledby="checklist"><div className="landing-wrap"><p className="landing-kicker">Walk the demo</p><h2 id="checklist">Demo checklist</h2><ul className="landing-checklist">{checklist.map(([title, href]) => <li key={title}><span aria-hidden="true">✓</span><a href={href}>{title} ↗</a></li>)}</ul></div></section>
      <section className="landing-section landing-tech" aria-labelledby="tech"><div className="landing-wrap"><h2 id="tech">Tech and safety</h2><p>Python · FastAPI · Decimal money · PostgreSQL or SQLite · Next.js · permissive licences only</p><p>No confidential bank data in this public build. Public policy checks still need bank approval.</p></div></section>
    </main><footer className="landing-footer"><div className="landing-wrap"><div className="landing-footer-top"><strong>AURA-IPO</strong><a href={tryUrl}>Try it →</a></div><p>Draft for review, not investment advice.</p><p>Prototype built for the AUreka hackathon; not a product of, and not approved by, AU Small Finance Bank.</p><p>Team: Rahul · Ashish · Parul · AURA-IPO integration team · <a href="https://github.com/bharathkcs/aura-ipo">Repository</a> · <a href="/licences/">Licences</a></p></div></footer>
  </div>;
}
