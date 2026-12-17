# ERI-G05 human check, rows R101–R200: step-by-step guide for the annotator

Each row of your sheet shows two records that someone combined into one. For each row you decide **whether the two records describe the same real-world thing**.

| Sheet | Rows | Time to plan for | Save your filled copy as |
|---|---|---|---|
| `R20b.csv` | R101–R120 (20 rows) | 60–80 minutes | `R20b_labelled.csv` |
| `R80b.csv` | R121–R200 (80 rows) | 4–5 hours, split over several sittings | `R80b_labelled.csv` |

On the 80-row sheet, save after each sitting and stop when you are tired: a tired pass is worth less than a later one.

The label definitions are the same as in `INSTRUCTIONS.md` and `LABELS.md`. This guide adds the procedure around them. The section [What this guide adds](#what-this-guide-adds) lists every point that is new.

## What this task is about

You need no background in databases. This is all you need to know:

- **A record** is like an index card in a large public catalogue of things (Wikidata). Each card is meant to describe **exactly one thing in the world**: one person, one building, one company, one book, one species, one web page.
- **"Entity"** is the technical word for that one thing. Where this guide or the formal definitions say "entity", read "one thing in the world".
- **A merge** is when an editor decides two cards are about the same thing and combines them into one card.
- Some merges are right (the two cards really were about one thing). Some are wrong (they were about two things, and the combined card now mixes them up).
- **Your job:** you see the two cards as they were just before the merge, and you say whether they were about the same thing. You are not judging the editor, and you don't need to guess what happened afterwards.

## 1. The one rule that matters most

**Every label must be your own decision.** No AI tool may propose, check or explain a label, and no AI tool may look anything up for you. That includes chatbots, AI search, the assistant built into Excel, Edge, Chrome or Windows, and "summarise this page" buttons.

The benchmark's labels were made by AI models. This check exists to see whether a person, working without AI, reaches the same answers. A label an AI proposed cannot show that.

If an AI tool did touch a row, don't hide it: write `AI used` at the start of `notes` and `yes` in `exposure` for that row. The row is then scored separately from the others.

## 2. Before you start

1. Close any chatbot tab and turn off any AI side panel in your browser and in Excel.
2. Open your sheet (`scale/human_check/R20b.csv` or `R80b.csv`) in Excel.
3. Save it straight away under the name in the table above, in the same folder (file type "CSV UTF-8"). Work only in that copy.
4. Select all cells and turn on **Wrap Text**. Widen `record_1` and `record_2` to about 60 characters each, so a whole record is readable.
5. Keep this guide and `LABELS.md` open. Open no other file in this folder or the repository: other files hold earlier labels.

## 3. Rules while you label

| Rule | Why |
|---|---|
| Work alone. Don't discuss rows with anyone until you have finished | A second opinion makes the label no longer yours alone |
| No AI tools (section 1) | See section 1 |
| No search engine. Don't search for a name, an identifier or anything else from a row | Search results show what happened to the records later |
| No Wikidata and no Wikipedia. Don't open either site | They show the outcome of the merge |
| Outside links: only those in `links_1` and `links_2`, at most 2 per row | Keeps every row to the same evidence |
| Open no other file in the folder or repository | They hold earlier labels |
| About 3–4 minutes a row. At about 8 minutes without a decision, answer `cannot tell` | Keeps effort even across rows |

You **may** use what you already know (for example, you recognise a town or a painter). You **may** use a plain translation tool or dictionary for a word or a label in a language you don't read, as long as it is not a chatbot. Translate single labels or short phrases, not a whole record.

## 4. How to read a record

`record_1` and `record_2` are the two records as they were just before the merge. Internal identifiers were removed. A record can have these parts:

| Part | What it is | How to use it |
|---|---|---|
| `Label` | The record's name | A matching name is weak evidence: two people or two villages can share one |
| `Other labels` | The name in other languages or scripts | Different scripts for one name are normal |
| `Description` | A short phrase saying what the thing is | Often the fastest way to see what the record is about |
| `Also known as` | Aliases | An alias that fits a different thing hints at a mixed record |
| `Wikipedia/Wikimedia pages` | Page names linked to the record | Read the names; **don't open the pages** |
| `Statements` | Facts: `instance of` (the kind of thing), dates, places, people, and so on | The main evidence. Start with `instance of` |
| `Identifiers` | The record's ID in outside catalogues and databases | The same ID in both records is strong evidence for `same`; two different IDs of one scheme are evidence for `different` |

- A record may have only a label and one statement. That is a sparse record, not a suspicious one.
- Now and then an identifier value makes no sense, for example an ID shown as an unrelated person's name. That is a display fault. Ignore that value and don't count it as a sign of a mixed record.

`links_1` and `links_2` list web addresses for some identifiers. Several rows have no links at all; decide those from the records alone.

## 5. What to do for each row

1. **Read `record_1` on its own.** Say to yourself, in a few words, what one thing it is about ("a Welsh district council, 1974–1996"). If you can't, because its facts point to two things, remember that.
2. **Read `record_2` on its own** the same way.
3. **Compare the two.** Use the checklist in section 6. Look for facts that can't both hold for one thing, and for strong identifiers that are shared or that conflict.
4. **Decide whether you need a link.** Most rows can be decided from the records. Open a link only when one fact would settle the row, and open at most two. A dead link counts as one of the two; don't search for a replacement.
5. **If a page you open shows a Wikidata ID or link, or tells you what happened to the records later,** don't use that, and write `yes` in `exposure`. Other sites have their own numbers that look like Q123; that alone is not exposure. When unsure, write `yes`.
6. **Choose the label** (section 7), then fill `error_type`, `notes` and `exposure` (section 8).
7. **Move on.** You may go back and change an earlier row until you hand the file in.

## 6. What to compare

| Kind of thing | Compare |
|---|---|
| Person | Birth and death dates, occupation, country, works, library identifiers (VIAF, ISNI and the like) |
| Place | Kind of place, country, the region it is in, coordinates, population |
| Organisation | Kind, country, founding and closing dates, registry numbers, what it does |
| Work (book, painting, film, game) | Creator, date, size or length, collection and inventory number, edition or platform |
| Plant or animal group | Rank (species, genus, family), parent group, the author of the name |
| Category or disambiguation page | The topic or the name it covers, and whether one is broader than the other |
| Anything | `instance of`: are they the same kind of thing at all? |

Small differences a typing slip explains (a year one off, slightly different coordinates) don't make two things. Differences that can't both be true (born 1890 and born 1952; in Peru and in Poland) do.

## 7. The four labels

### 7.1 The idea in plain words

Each record should be about exactly one thing. Ask two questions, in this order:

1. **Is each record clean?** A clean record is about one thing only. A **mixed** record carries facts from two things: for example it is named and described as one thing but holds a date, a catalogue number or a linked page name that belongs to another.
2. **Is the thing in record 1 the very same thing as the thing in record 2?** "The very same" is strict. Related to it, part of it, housed in it or named after it does not count.

| What you found | Label |
|---|---|
| Both records are clean, and they are about the very same thing | `same` |
| Both records are clean, and they are about two separate things | `different` |
| At least one record is mixed, **or** the two things are closely tied and the records share facts that belong to only one of them | `partial conflation` |
| The records and two links don't let you answer the two questions | `cannot tell` |

In short: `same` is one thing, `different` is two things kept cleanly apart, and `partial conflation` is two things that the records have already started to blur.

### 7.2 One case shown five ways (made up, not from your sheet)

Record 1 is the same each time: **"Skerry Point Lighthouse"**, a lighthouse in Norway, built 1869, 28 m high, national lighthouse register no. 412.

| Record 2 | Label | Why |
|---|---|---|
| "Skerry Point fyr", a lighthouse in Norway, same coordinates, register no. 412, no other facts | `same` | One lighthouse. The name is in another language and the record is thinner, but nothing conflicts and the register number matches |
| "Skerry Point Lighthouse", a lighthouse in Canada, built 1921, Canadian list no. 87 | `different`, `homonym` | Two lighthouses that share a name. Each record is clean |
| "Skerry Point Lighthouse Museum", a museum, founded 1994, with opening hours and a museum registry number | `different`, `class` | A museum is not a lighthouse, even when it sits inside one. Each record holds only its own facts |
| "Skerry Point Lighthouse Museum", a museum, founded 1994, that **also** carries "built 1869", "height 28 m" and register no. 412 | `partial conflation`, `class` | Record 2 is mixed: it is the museum, but it holds the lighthouse's facts and number |
| "Skerry Point light station", the whole site (tower, keeper's house, boathouse) with three street addresses, founded 1850, **and** register no. 412 | `partial conflation`, `class` | The tower is one part of the site. They are two things, but the tower's own register number sits on both records |

Rows 3 and 4 show the boundary: the same two things are `different` while each record keeps to its own facts, and `partial conflation` once one record carries the other's facts.

### 7.3 Signs for each label

**`same`**
- Different languages, scripts or spellings of one name.
- One record is thin (a name and a type) and nothing in it contradicts the other.
- A small difference that a typing slip explains (a year one off, slightly different coordinates).
- The same number in a strong outside catalogue (ISNI, DOI, a registry number), with nothing else in conflict.

**`different`**
- Hard facts that can't both be true of one thing: births decades apart, two countries, two museums' inventory numbers.
- Different kinds of thing: a person and a family name, a city and its football club, a book and its film.
- Two **different** numbers in the same catalogue (two ISNIs, two VIAF numbers). One thing normally has one number per catalogue.
- For lists and category pages: one covers a broader topic and the other a narrower one ("Rivers of France" and "Rivers of Brittany").

**`partial conflation`**
- One record's name and description fit one thing, but one of its strong facts (a date, a catalogue number, a linked page name) fits another.
- Two tied things (part and whole, a building and the organisation in it, a company and its brand) where a fact or strong identifier of one appears on the other's record.

### 7.4 Mistakes that are easy to make

| Mistake | What to do |
|---|---|
| "The names match, so it is `same`" | Names are weak evidence. Check the kind of thing, the dates and the catalogue numbers before deciding |
| "They are closely related, so it is `same`" | Related is not the same. A part is not the whole, a building is not the organisation in it, and a narrow list is not the broad list. Choose `different` or `partial conflation` (rows 3–5 above) |
| Ignoring one fact that doesn't fit | A catalogue number, date or linked page name that clearly belongs to something else is the sign of a mixed record: `partial conflation`. Only two things may be ignored: a slip a typo explains, and a display fault (section 4) |
| Skipping the `Identifiers` part | Compare the numbers catalogue by catalogue. The same number in both records points to `same`. Different numbers in the same catalogue point to two things |
| Deciding without reading a label in another language | Translate it first (section 3). The translation often shows that one record is broader or narrower than the other |
| Calling a thin record `cannot tell` | Thin but consistent is `same`. Use `cannot tell` only when something points to two things and you can't settle it |
| One weak shared link makes it `partial conflation` | A shared photo category or an old Freebase ID alone is not enough. Look for facts that clearly belong to the other thing |

### 7.5 The formal definitions

These four definitions are the rule. They are copied from `INSTRUCTIONS.md` and are the ones the AI raters were given. "Entity" means one thing in the world.

- `same`: both records describe one entity, even if details differ or one record is sparse.
- `different`: they describe two distinct entities.
- `partial conflation`: one record already mixes two entities, or the two overlap only in part (for example a building and the organisation housed in it, described across both records).
- `cannot tell`: the evidence doesn't settle it. Sparse but consistent records are `same` when nothing points to two entities.

The test for the hard choice between `different` and `partial conflation`:

> If you could give each record one clear thing, and the two things are separate, it is `different`. If at least one record can't be given one clear thing, or the two records share facts that belong to only one of them, it is `partial conflation`.

`LABELS.md` has more cases, including categories, disambiguation pages, editions and scholarly articles. Read it once before you start.

### 7.6 Tricky cases (real rows, already labelled)

These rows come from the sheets R021–R120. On each one, all three model passes gave the label shown. Read them before you label; if you have not labelled R021–R120 yourself, don't label those sheets after reading this.

**A. Looks like two things, but is `same`**

| What the two records show | Label | The clue |
|---|---|---|
| "Bacillota" and "Firmicutes", both "phylum of bacteria". Same two images, same Commons category, same parent group. One is also typed "synonym" | `same` | A rename. When only the name differs and everything else matches, it is one thing under an old and a new name |
| Village "Kekeran", one record "located in: Bali", the other "located in: Mengwi". Coordinates differ by 0.01 | `same` | A place inside a bigger place is not a conflict. Mengwi is in Bali |
| "Steadroy Benjamin", politician, positions held include Attorney General. "Steadroy Cutie Olivero Benjamin", occupation attorney general | `same` | One record simply lists more: more names, more roles. Nothing in one is impossible for the other |
| An organisation with inception 1926, and one with inception 1985 whose English page title is exactly the first record's name | `same` | An organisation can have two founding dates (founded, re-founded). A person cannot have two births. Weigh a conflicting date by whether one thing could honestly have both |
| "LOOP Juices Inc.", a corporation whose official name is "Mission LOOP". "LOOP Mission", with the company's website and social accounts | `same` | A legal name and a trading name are two names of one company |

**B. Looks like one thing, but is `different`**

| What the two records show | Label | The clue |
|---|---|---|
| "Category:Cacatuinae", a Wikimedia category. "Cacatuinae", a subfamily of cockatoos | `different`, `class` | A page about a thing is not the thing. The same goes for a list or an index page |
| "Sukin", a Wikimedia disambiguation page. "Sukin", a family name | `different`, `class` | A disambiguation page lists everything called Sukin. The family name is one of those things |
| Category "Heads of government". Category "Heads of government by country" | `different`, `homonym` | One list is broader than the other. Two category pages are `same` only when they cover the same topic |
| "barnadråp", a Swedish legal term for a mother killing her newborn, typed as a kind of neonaticide. "infanticide", the general concept | `different`, `homonym` | A narrow concept and the general concept it falls under are two things |
| "Concerto delle Dame di Ferrara", a musical group in Baroque music. "Concerto delle donne", a choir with an encyclopedia entry. ISNI, VIAF, GND and Library of Congress numbers all differ | `different`, `homonym` | Near-identical names, but four catalogues each give the two a different number. One thing normally has one number per catalogue |

**C. `different` or `partial conflation`?**

The question is always: does one record hold a fact that belongs to the other thing?

| What the two records show | Label | The clue |
|---|---|---|
| "Þorri", a figure of Norse mythology. "Þorri", an Icelandic male given name. Each record has only its own facts | `different`, `class` | Two kinds of thing, kept cleanly apart |
| A cathedral building (architect, built 1302). The archive and library housed in it. The **building's** record also carries the archive's catalogue number | `partial conflation`, `class` | Two tied things, and one record holds the other's identifier |
| A record named and dated as an EU directive of 2011, whose official document number is that of a 2021 directive. The other record is the 2021 directive | `partial conflation`, `homonym` | The first record is mixed: its name and date are one directive, its number is another |
| "Achim von Arnim", the Romantic poet, with dates, works and family. A thin "Achim von Arnim" with the poet's Wikiquote page, but a library number that belongs to a 20th-century jurist of the same name | `partial conflation`, `homonym` | The thin record is mixed: one fact points to the poet, another to someone else |
| "Bargasa", an ancient city, which also lists "Piginda" as an alias and links a page titled "Piginda". "Piginda", described as a district that is "part of: Bargasa" | `partial conflation`, `homonym` | Part and whole, and the whole's record already carries the part's name and page. Without those two facts it would be `different` |

**Three questions for when you are stuck**

1. **Could one thing honestly have both facts?** An old and a new name, a town and its region, two jobs, a founding and a re-founding. If yes, lean `same`.
2. **Is one of them a page, a list or a name, and the other the thing itself?** If yes, `different`, `class`.
3. **You are sure there are two things. Does either record hold a fact that belongs to the other?** If yes, `partial conflation`. If no, `different`.

## 8. How to fill the four columns

| Column | Allowed values | When |
|---|---|---|
| `label` | `same`, `different`, `partial conflation`, `cannot tell` (lower case, spelled exactly) | Every row |
| `error_type` | `class` or `homonym` | Only for `different` and `partial conflation`. Leave it empty otherwise |
| `notes` | One line naming the fact that decided it | Required for every label except `same` |
| `exposure` | `yes` or `no` | Every row |

- `class`: the two are different **kinds** of thing (a person and a family name, a place and its government, a work and a character, a thing and a page about it).
- `homonym`: the same kind of thing, but different **individuals** (two people, two villages, two paintings with one name).
- Quick test: if both would get the same answer to "what kind of thing is this?", it is `homonym`; otherwise `class`.

### Three filled rows (made-up examples, not from your sheet)

| What the records show | `label` | `error_type` | `notes` | `exposure` |
|---|---|---|---|---|
| Two records for a chemist, one with only a name and "instance of: human", the other with dates and works; same ISNI in both | `same` | | | `no` |
| Two painters with one name; one born 1842 in Lyon, the other born 1911 in Quebec; different library IDs | `different` | `homonym` | birth 1842 Lyon vs 1911 Quebec; different library IDs | `no` |
| A record for a castle that also carries the founding date, staff count and website of the museum inside it; the second record is the museum | `partial conflation` | `class` | castle record holds the museum's founding date, staff and website | `no` |

## 9. Questions that come up

| Situation | What to do |
|---|---|
| A record is in a script or language I can't read | Translate the label or a short phrase with a plain translation tool. If the row still can't be decided, `cannot tell` |
| A link is dead or asks me to log in | It counts as one of your two. Don't search for another copy |
| The row has no links | Decide from the records alone |
| I recognise the thing from my own knowledge | Use it, and say so in `notes` ("own knowledge: …"). Don't look anything up to confirm it |
| Both records are very thin | If nothing points to two things, `same`. If something does (two different descriptions, say), `cannot tell` |
| I'm torn between `different` and `partial conflation` | Pick the closer one and give the reason in `notes`. Don't use `cannot tell` for this |
| I broke a rule by accident (opened Wikipedia, used a search) | Keep the row, write what happened in `notes`, and put `yes` in `exposure` |
| I want to check my answers against something | Don't. There is nothing to check against until you hand in the file |

## 10. Before you hand it in

- [ ] Every row has a `label`, spelled exactly as in section 8.
- [ ] `error_type` is filled for every `different` and `partial conflation`, and empty for the rest.
- [ ] `notes` is filled for every label except `same`.
- [ ] `exposure` is `yes` or `no` on every row.
- [ ] The file is saved in `scale/human_check/` under the name in the table at the top, type "CSV UTF-8", with the same nine columns.

Then tell the lead it is done, and say how long it took.

## What this guide adds

The label definitions, the link rule and the time limit are unchanged from `INSTRUCTIONS.md`. New in this guide:

- AI tools are ruled out in every form, and a row an AI touched is marked and scored separately (section 1).
- A plain translation tool is allowed for labels and short phrases (sections 3 and 9).
- Your own prior knowledge is allowed and goes in `notes` (sections 3 and 9).
- An identifier value that makes no sense is a display fault and is ignored (section 4).
- An accidental rule break is recorded with `exposure` = `yes`, not hidden (section 9).
- The procedure, the comparison checklist, the filled examples and the hand-in checklist (sections 2, 5, 6, 8 and 10).
- A plain-language background ("What this task is about") and a plain-language explanation of `same`, `different` and `partial conflation` (sections 7.1–7.4). These were added on 11 Dec 2026, after the first pass over R101–R120 had been scored. They restate the rules in `INSTRUCTIONS.md` and `LABELS.md`. One point is spelled out more than before: a part and its whole count as two tied things, which is this guide's reading of "overlap only in part". The examples are made up; none is a row from any sheet. The R121–R200 sheet was drawn after these sections were written.
- Section 7.6, added on 14 Dec 2026: tricky cases taken from rows of R021–R120 on which all three model passes agree, with the benchmark's label. No item in them appears in R121–R200. An annotator who reads them has been calibrated on the benchmark's labels for those rows, which a report of the check should say.
