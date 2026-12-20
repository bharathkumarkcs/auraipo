# Aura IPO: a user guide told as one working day

This guide walks you through every tab of Aura IPO by following one real piece of work from start to finish.
You do not need to know anything about the product before you start.

> **What Aura is, in one line.** Aura reads an IPO offer document, shows every number with the page it came
> from, works out the ratios exactly, tests the bank's investment rules, and builds the Excel working and the
> note for you. **Aura reads. Code calculates and checks. People decide and approve.** Aura never makes the
> investment decision, and everything it builds is a draft for review, not investment advice.

---

## The task

It is Monday morning. Your lead sends you a message:

> "Tonbo Imaging India Limited has opened its IPO. Please prepare the appraisal: pull the key financials from
> the RHP with page references, check it against our investment policy, and send me the Excel working and the
> draft note by Wednesday. Flag anything that does not add up."

Before Aura, that meant two days of reading a 554-page PDF, copying numbers into Excel and checking each
policy clause by hand. Here is how you do it in Aura.

### What you will need

| What | Where to get it |
|---|---|
| The Tonbo RHP (554 pages, 9 MB) | `aura-ipo-dataset\tonbo\Tonbo_RHP_2026-10_BSE.pdf` (the dataset folder that comes with Aura). You can also download it from the BSE link in [Where the sample files come from](#where-the-sample-files-come-from). |
| Optional extra Tonbo files | Same folder: the price band advert `Tonbo_Price_Band_Ad_JM.pdf`, the abridged prospectus `Tonbo_Abridged_Prospectus_2026-10_SEBI.pdf`, the draft RHP `Tonbo_DRHP_2025-12_NSE.pdf`, and the exchange filing `Tonbo_Reg30_Intimation_2026-11-18_NSE.pdf`. |
| The bank's own figures (holdings and exposure percentages) | From your treasury or risk team. Aura cannot know these. For practice, see [Numbers and checks](#7-numbers-and-checks-ratios-and-the-banks-rules). |
| A peer company's share price (optional) | Any public market website, for example the NSE or BSE quote page of a listed peer. |

**Rules for files:** PDF only, up to 50 MB each, public filings only. Never upload a confidential bank document.

### Opening Aura

Start Aura with **start.bat** (Windows) or **./start.sh** (macOS, Linux), then open **http://127.0.0.1:8000/app/**. You can also use the online demo link.

- There is no sign-in. The first time you open the link, Aura gives your browser its own **private workspace**,
  and the name at the bottom left reads **Guest analyst**.
- Nobody else can see your deals or uploads, even on the same link. A colleague who opens the link gets their
  own empty desk.
- The same browser keeps your workspace for 30 days. If you clear your cookies or switch browser, you start
  again with an empty desk.

The menu on the left has two groups:

- **Work** holds the eight steps of the job, in order: Home, Deals, Upload document, Review facts, Facts that
  disagree, Numbers and checks, Things to fix and Download. Below them is the Sample deal.
- **Advanced** holds History and audit, Quality scorecard, Licences, Privacy and Terms of use.

Every page has a round **?** next to its title. Press it for a short note on what the page is for.


### Other Tonbo files you may have

If you have the full Tonbo case package (anchor intimation letter, NSE issue information, post-anchor
parameters, rating rationale, price band advertisements), put those PDFs in `aura-ipo-dataset\tonbo\` as well
and upload each one in **Upload document** with its matching type (for example *Anchor allocation letter*,
*Exchange issue information*, *Rating rationale*, *Price band advertisement*). Aura reads them next to the RHP
and raises a clash in **Facts that disagree** whenever two files give different values for the same fact.
Scanned advertisements go through text recognition, which takes a few minutes per file.

---

## 1. Sample deal: look at a finished review first (5 minutes)

**What it is.** A read-only example of a finished review, built from made-up data. You cannot change anything
on it.

**What you can do.** Look through its documents, the facts read from them, the numbers worked out, and the
"Ready for final files?" steps. Every list can be searched, sorted and paged.

**Story.** Before touching Tonbo, you open **Sample deal** to see what "done" looks like. Note the four parts:
facts with pages, numbers, bank checks and readiness. You will build the same four for Tonbo.

**Upload:** nothing.

---

## 2. Deals: start the Tonbo deal

**What it is.** The list of every IPO you are reviewing. A **deal** is one IPO, and everything you upload,
check or build belongs to a deal.

**What you can do**

- Start a new deal with **New deal**.
- Search, sort by any column, and page through the list (10 rows per page by default; change it with
  **Rows per page**).
- Click a row to open it. The opened row shows three things:
  - **Progress:** a ring and five steps. The steps are deal created, offer document uploaded, facts checked,
    disagreements settled, and bank rules checked.
  - **Key facts:** the company, template, status, bank rule set, who created it and when.
  - **What to do next:** in plain words.
- In the opened row you can also:
  - press **Work on this deal**, so every page shows this deal;
  - press **Change settings** to switch between the main board and SME template, or pick a different bank rule
    set;
  - press **Verify history** to confirm nobody has changed the deal's record behind the scenes.

**Steps**

1. Press **New deal**.
2. Enter a deal name, for example `Tonbo IPO appraisal`, and the company `Tonbo Imaging India Limited`. Choose
   **Main board IPO**.
3. Save. The deal appears in the list and becomes your **current deal**; the box at the top of every page shows
   its name.
4. Click the row. The progress ring shows **1/5** and "What to do next" asks you to upload the offer document.
   Press the orange button at the bottom right.

**Upload:** nothing yet.

---

## 3. Upload document: give Aura the RHP

**What it is.** Where the deal's documents go. Aura reads every page, finds the facts and notes the page of
each one.

**What you can do**

- Add a PDF and say what it is: RHP, DRHP, price band advert, anchor allocation, exchange filing, rating
  rationale or other. You can also let Aura work it out from the file.
- Set **Who may see it** (Internal, Confidential or Restricted) and add a **Source note**, for example the
  website you downloaded it from.
- Watch the reading progress. A long RHP takes about a minute.
- See every document in the deal with its type, page count, reading status and number of facts found.

**Steps**

1. Open **Upload document**. Check that the box at the top shows your Tonbo deal.
2. Choose `Tonbo_RHP_2026-10_BSE.pdf` from `aura-ipo-dataset\tonbo\`.
3. Set **Document type** to **Red herring prospectus (RHP)**. Write a source note such as `BSE website,
   RHP dated 10 Oct 2026`.
4. Upload and wait for **Reading** to finish. The document row then shows the page count (554) and how many
   facts were found.
5. Optional: upload `Tonbo_Price_Band_Ad_JM.pdf` as **Price band advert**, so the price band from the advert is
   on file next to the RHP. If the two give different values for the same fact, the clash shows up in **Facts
   that disagree**.

**If something goes wrong:** a non-PDF file, a file over 50 MB, or a scanned page that cannot be read is
reported in plain words. Unreadable pages also appear in **Things to fix**.

---

## 4. Review facts: check what Aura read, page by page

**What it is.** The heart of the job: every fact Aura read, with its value, its period and the page it came
from. Nothing is used in the numbers until a person accepts it.

**What you can do**

- Filter by status: **All**, **To review**, **Accepted** and **Not in document**. You can also search by fact
  name, section or value.
- Sort any column and page through the facts. Tonbo has about 440 facts, 10 per page by default.
- Open a fact to see three columns:
  - **The value:** the value as printed and the page it is printed on.
  - **Key facts:** the period, the statement it belongs to, the file and page, and who stands behind it.
  - **What to do next:** with three buttons:
    - **Use this value** accepts the reading.
    - **Reject and correct** lets you type the right value and say why (at least 10 letters).
    - **Not in document** is for when the RHP does not give the fact, or it does not apply.
- Press **Show page 92** (bottom right of an opened fact) to see the actual page with the value marked.
- If Aura found the same fact on several pages, **All readings Aura found** lists them all, and you can pick
  another one with **Use this one**.
- Two more tabs on the same page:
  - **Page viewer** opens any page of any uploaded document.
  - **Market data** saves outside data such as a peer's share price, with its source and date.

**Steps**

1. Open **Review facts**. Press **To review**.
2. Open the first fact, for example **Cash and bank balances, as at 31 Mar 2024: 856.74 million, page 92**.
3. Press **Show page 92**, find 856.74 on the page, then press **Use this value**.
4. If the page shows a different number, press **Reject and correct**. Type the printed value, keep the unit,
   and write why, for example `Audited balance sheet on page 92 shows 865.74`.
5. Work through the list. Start with the main lines your lead cares about:
   - revenue from operations;
   - profit after tax;
   - net worth;
   - borrowings;
   - cash flow from operations;
   - contingent liabilities;
   - the price band and the number of shares.
6. Optional, on the **Market data** tab: save a peer's share price with the **Source name**, a **Link to the
   source** and **When it was taken**. Aura marks old prices, so nobody relies on stale data.

**Tip.** Each accepted value carries its page into the Excel and the note, so your lead can check any number in
seconds.

---

## 5. Facts that disagree: settle the conflicts

**What it is.** Sometimes an RHP prints two different values for the same fact. For example, profit after tax
may read 420.15 in the audited statements but 418.90 in the summary on page 48. Aura never picks one for you; it
lists the clash here.

**What you can do**

- See each clash with the fact, its section, what differs (the value, rounding, the period, and so on), and how
  many readings there are.
- Open one to see:
  - **Key facts** about the clash;
  - **Which value is right?**, with each reading, its page and the table it came from;
  - **What to do next**, with a box for **Your reason**.
- Pick one value, write why (at least 10 letters) and press **Save my choice**. The other readings are kept for
  the record.

**Steps**

1. Open **Facts that disagree**. If it says **No facts disagree**, Tonbo read the same way everywhere: move on.
2. Otherwise, open each clash. Look at each page, choose the value from the audited table, and write the reason,
   for example `Page 333 is the audited restated statement; page 48 is a rounded summary`.
3. Want to see how this page works before you have a real clash? Press **Try example data**. A yellow bar
   reminds you the data is made up; press **Back to live data** when done.

---

## 6. Things to fix: one list of everything that is not right

**What it is.** One list of every open problem in the deal:
- facts that are missing;
- pages that could not be read;
- facts that disagree;
- numbers that cannot be worked out;
- bank checks that fail or need a person.

**What you can do**

- Filter by **Open only**, **Open and fixed** or **Fixed only**, by severity and by kind. You can also search.
- Open an item to see what it means and a link to the page that fixes it, such as Review facts, Facts that
  disagree, or Numbers and checks.
- Close an item with **Close this item** once it is handled, and write a short reason.

**Steps**

1. Open **Things to fix** and filter **Open only**.
2. For each item, follow its link, fix it, then come back and close it with a reason.

Your lead will read this list as "what is still open"; an empty list is the goal.

---

## 7. Numbers and checks: ratios and the bank's rules

**What it is.** Aura works out the key numbers exactly from the facts **you accepted**, then tests the bank's
investment rules. Examples of the numbers are market capitalisation after the issue, price to earnings, return
on net worth and debt to equity.

**What you can do**

- **Numbers tab**
  - Choose the price to use: **Lowest price**, **Highest price** or **Final price** of the band. Then press
    **Work out numbers**.
  - Each number shows its formula, its value, and the facts and pages it used.
  - A number that needs a missing fact says **Waiting for a fact** and names the fact.
  - Turn on **Show Indian digit grouping** to see amounts like 1,23,456.
- **Bank checks tab**
  - Press **Run checks**. Each bank rule gets a result (pass, fail or needs a person) and a reason, with the
    rule's exact words and where the rule comes from.
  - After a later run, **Rules changed since previous run** shows what moved.
- **The bank's own figures**
  - Some rules compare the IPO with the bank's own position, for example the bank's holding in the company or
    its capital market exposure as a percentage of Tier 1 capital.
  - Enter those percentages under **Enter the bank's figures**, with an **As on date** and where they come from.

**Steps**

1. Open **Numbers and checks**, choose **Highest price** (the usual basis for an appraisal) and press **Work out
   numbers**.
2. Open each number and confirm the facts it used look right. If one says **Waiting for a fact**, go back to
   Review facts and accept that fact.
3. Open **Enter the bank's figures**. Type the percentages from your treasury team, with the as-on date and a
   source note.
   - **For practice:** type any made-up number, for example `1.5`, and write `PRACTICE VALUE, not real` in the
     source note.
4. Press **Run checks** and read each result. Until the bank's policy owner approves the rule set, every result
   is marked for a person to review. That is expected: the checks support your judgement, they do not replace it.
5. If you later change a fact, the numbers that use it are marked **Needs re-review**. Press the button to work
   out only those again.

---

## 8. Download: build the files your lead asked for

**What it is.** Where Aura builds the outputs from everything you accepted:

- the **Excel working**, with every number and its page;
- the **note**, as Word and PDF;
- the **exception report**, listing what is still open;
- the **audit trail**, listing every action.

**What you can do**

- See **Ready for the final copy?**: which steps are done and which are still open.
- Build each file as a draft and download it. Each file shows its version, state and a fingerprint (SHA-256),
  so anyone can confirm the file was not changed. **Excel and note agree** confirms both use the same numbers.
- Preview the note. Every line is labelled as a verified fact, a system calculation, AI-drafted text (which a
  person must check) or a reviewer judgement.
- **Sign-offs:** the maker sends the draft, the checker signs it and the approver approves it, or sends it back
  with **Send back**.

**Steps**

1. Open **Download** and read **Ready for the final copy?**.
2. Build the Excel working and the note, and download them. Open the Excel and check that two or three numbers
   match their pages.
3. Send them to your lead as the **draft**.

**Good to know.** One person cannot be both maker and checker, or checker and approver, on the same deal. That
is the bank's four-eyes rule. In a private guest workspace you are the only person, so you can build and
download the drafts, but the checker and approver sign-offs need a separate signed-in reviewer. The AI account
never signs or approves anything.

---

## 9. Home: your starting point every day

**What it is.** A one-page summary for the current deal:
- how many deals you have;
- how many facts are still to review;
- how many facts disagree;
- how many things are open to fix.

You can also upload the offer document straight from here.

**Story.** On Tuesday morning you open **Home**. It says 12 facts still to review and 1 thing to fix, so you
know exactly where to pick up.

---

## 10. Advanced tabs

### History and audit

**What it is.** Every action on the deal, in order: who did it, when, what changed and why. The record cannot be
edited without it showing.

**What you can do**

- Read **All actions**.
- **Compare two versions** of the deal to see what changed.
- **Look back in time** to see the deal as it was at an earlier version.
- Confirm the record is intact with **Record untouched**.

**When you use it.** When your lead asks "who changed the PAT figure and why?", the answer is here.

### Quality scorecard

**What it is.** How well Aura's reading scores against answers checked by hand, by document and by statement
(balance sheet, profit and loss, cash flow). It shows pages read, scanned pages, unreadable pages, facts found
and time taken.

**When you use it.** To judge how much to trust the first reading of a new kind of document.

### Licences, Privacy, Terms of use

These list the open-source licences used, what data Aura keeps and where, and the rules for using it.

---

## Wednesday: the hand-over

You send your lead:

1. the **Excel working** and the **draft note** from Download;
2. the **exception report**, listing anything still open, with your comments;
3. a one-line summary, for example: "All 440 facts checked against their pages, 1 clash settled (PAT, page 333
   used), 2 bank checks need your view."

Your lead can open any number, see its page, and read the history of every change. The investment decision
stays with your lead and the committee; Aura only did the reading, the arithmetic and the rule checks.

---

## Practice with other documents

Once Tonbo is done, try a second deal to see how Aura copes with a different company. Each file is a public draft
offer document (DRHP); upload it as **Draft red herring prospectus (DRHP)**.

| Company | Board | File | Pages | Good for practising |
|---|---|---|---|---|
| Hunger Pangs | Main board | Download (link below), not in the dataset folder | 404 | A smaller document; part-year figures |
| Chandrani Pearls | SME | `aura-ipo-dataset\more\chandrani_pearls\ChandraniPearls_DRHP_NSE_Emerge.pdf` | 531 | The **SME IPO** template |
| Pennar EBS | Main board | Download (link below), not in the dataset folder | 462 | An older layout |
| Muthoot Fincorp | Main board (NBFC) | Download (link below), not in the dataset folder | 603 | A finance company's statements |

Paths start at the `aura-ipo-dataset` folder that comes with Aura. Hunger Pangs, Pennar EBS and Muthoot Fincorp are not included, to keep the download under 50 MB; get them from the links below.

---

## Where the sample files come from

The files are public filings. If you do not have the dataset folder, download them here:

| File | Download link |
|---|---|
| Tonbo RHP | https://beta.bseindia.com/corporates/download/303183/IPO%20Open/RedHerringProspectus_20261013114855.pdf |
| Tonbo price band advert | https://live.jmfl.com/od/UploadedFiles/1ACACE31-A0DB-415D-B763-B1A5992D36D6.pdf |
| Tonbo abridged prospectus | https://www.sebi.gov.in/sebi_data/commondocs/oct-2026/Tonbo%20Imaging%20India%20Limited-Abridged%20Prospectus_p.pdf |
| Tonbo draft RHP | https://nsearchives.nseindia.com/corporate/Registration_23122025090249_DRHP.pdf |
| Hunger Pangs DRHP | https://www.sebi.gov.in/sebi_data/attachdocs/oct-2026/1792579400603.pdf |
| Chandrani Pearls DRHP | https://nsearchives.nseindia.com/emerge/corporates/content/Registration_29092026235039_ChandraniPearlsDRHP.pdf |
| Pennar EBS DRHP | https://www.sebi.gov.in/sebi_data/attachdocs/1427701205509.pdf |
| Muthoot Fincorp DRHP | https://www.sebi.gov.in/sebi_data/attachdocs/dec-2026/1796896380285.pdf |

---

## Quick answers

| Question | Answer |
|---|---|
| I see "You are looking at example data". | You pressed **Try example data**. Press **Back to live data** in the yellow bar. |
| A page says "Choose a deal first". | Open **Deals**, click your deal, and press **Work on this deal**. |
| My deals are gone. | You are in a different browser, or your cookies were cleared, so you have a new private workspace. Go back to the browser you used before. |
| A number says "Waiting for a fact". | Accept or enter that fact in **Review facts**, then work out the numbers again. |
| Can Aura approve the deal? | No. Aura reads, calculates and checks. People accept facts, settle clashes and approve. |
| Can colleagues see my work? | Not on the shared link: each browser has a private workspace. To work as a team, use the signed-in setup. |
