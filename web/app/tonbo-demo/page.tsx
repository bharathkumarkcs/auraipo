import Link from "next/link";
import { landingResults } from "../../lib/landing-data";

export default function TonboDemoPage() {
  const { tonbo } = landingResults();
  return <main className="landing landing-demo"><div className="landing-wrap">
    <Link href="/">← AURA-IPO</Link>
    <p className="landing-kicker">Read-only snapshot</p>
    <h1>Tonbo reference case</h1>
    <p className="landing-intro">This development document was used while building the reader. These are measured report results, not a live appraisal. Answer keys: AI review, not a bank person.</p>
    <div className="landing-score-grid">
      <article className="landing-score"><div><h2>Reading</h2><p>{tonbo.matched}/{tonbo.rows} Tonbo scorer rows matched.</p></div></article>
      <article className="landing-score"><div><h2>Page evidence</h2><p>{tonbo.onPage}/{tonbo.found} found values have an excerpt on the cited page.</p></div></article>
      <article className="landing-score"><div><h2>Calculation</h2><p>{tonbo.formulasCorrect}/{tonbo.formulasTotal} formula tests passed. These tests cover the formula set, not only Tonbo.</p></div></article>
      <article className="landing-score"><div><h2>Note fill</h2><p>{tonbo.noteFilled}/{tonbo.noteTotal} sections filled. Human-only sections stay blank.</p></div></article>
    </div>
    <p className="landing-demo-links">Explore the <Link href="/sample-deal/">synthetic sample screens</Link>, or <Link href="/app/">open the working app</Link> when connected to the API.</p>
    <p>Draft for review, not investment advice.</p>
  </div></main>;
}
