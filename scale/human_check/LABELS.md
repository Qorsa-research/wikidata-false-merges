# ERI-G05 human check: how to choose between the labels

This page explains the four labels in `INSTRUCTIONS.md` in more detail. The four short definitions there are the rule, and they are the same ones the AI raters were given. Everything below is clarification added on 10 Dec 2026, after the first 20 rows were labelled. Some examples echo rows from the first 20, which are already labelled; none is taken from the 80-row sheet, though that sheet has rows of the same general kinds.

## The question
Each row shows two records as they were **just before someone merged them**. Ask: **do these two records describe one real-world thing?**

Judge what each record is about, taken as a whole. Don't judge whether the merge was a sensible edit, and don't guess what happened to the records later.

## Decide in this order
1. **Is each record about one thing?** Read each record on its own. If one of them already mixes facts about two things, go to `partial conflation`.
2. **Are the two things the same?** If both records are clean and describe one thing, the answer is `same`. If they describe two separate things, it is `different`.
3. **Do they only overlap in part?** If the two things are closely tied but not identical, and the records blur the line between them, it is `partial conflation`.
4. **Can't settle it?** Only then `cannot tell`.

## `same`
Both records describe one entity.

Still `same` when:
- one record is sparse (a label and a type, nothing else) and nothing in it contradicts the other;
- the labels are in different languages or scripts, or spelled differently;
- small facts differ in a way a data-entry slip explains (a birth year one off, a slightly different coordinate);
- a strong identifier is shared (the same ISNI, DOI, registry number) and nothing else conflicts.

Not `same` just because the names match. Two people, two villages or two paintings can share a name.

## `different`
Each record is about one thing, and they are two separate things.

Typical signs:
- **Conflicting hard facts** that can't both hold for one thing: different birth dates decades apart, different countries, different inventory numbers in different museums.
- **Different kinds of thing:** a person and a family name, a city and its football club, a book and its film.
- **Different strong identifiers** of the same scheme, where one thing would only have one.

Both records are internally consistent. That is what separates `different` from `partial conflation`.

## `partial conflation`
The two records are not cleanly one thing, and not cleanly two. Use it in two cases.

**Case A: one record already mixes two things.** Before the merge, a record held facts that belong to two entities.
- A record labelled as an Italian journalist that carries the library identifiers and doctoral advisor of a French philosopher with the same name.
- A record typed as a genus whose aliases and identifiers belong to one species.

**Case B: the two things overlap only in part.** They are tied together so closely that the records describe them across both.
- A historic building and the museum housed in it, where one record has the architect and the other has the opening hours, and both carry the same address and website.
- A company and its best-known brand, with founding facts split between the two records.

## The hard boundary: `different` or `partial conflation`?
This is the pair of labels reviewers split on most. Use this test:

> **If you could label each record with one clear thing, and the two things are separate, it is `different`. If at least one record can't be given one clear thing, or the two records share facts that belong to only one of them, it is `partial conflation`.**

| Situation | Label |
|---|---|
| A district council and the district it governs. Each record has only its own facts | `different` (error type `class`) |
| The same two, but the council's record carries the district's area and population, or they share one identifier | `partial conflation` |
| A species and its genus, each with its own rank and identifiers | `different` |
| The same two, but the genus record lists the species name as an alias and reuses its identifier | `partial conflation` |
| Two people with one name, born 40 years apart | `different` (error type `homonym`) |
| Two people with one name, where one record has the other's works or identifiers | `partial conflation` |

A single shared weak identifier (an old Freebase ID, a shared category) does not by itself make a `partial conflation`. Look for facts that clearly belong to the other thing.

## `cannot tell`
The evidence doesn't settle it, after reading both records and at most two of the listed links.

Use it when:
- both records are too thin to compare **and** something points to two things (two different descriptions, say), so `same` is not safe;
- the answer depends on outside knowledge the records and links don't give, such as whether two differently named clubs are one organisation.

Don't use it:
- because a record is sparse. Sparse but consistent is `same`;
- because you are unsure between `different` and `partial conflation`. Pick the closer one and say why in `notes`.

## Special kinds of record
- **Wikimedia categories and disambiguation pages:** these are pages, not real-world things. Two are `same` when they cover the same topic or the same name in different languages. A category for a broader topic and one for a narrower topic are `different`. A disambiguation page and the thing it lists (a given name, a person) are `different`, error type `class`.
- **Editions and versions:** two editions of a work, or two platform versions of a game, are `different` when each record describes one specific edition. An edition and the work in general are `different`, error type `class`.
- **Scholarly articles, genes, catalogue entries:** a shared exact identifier (PubMed ID, DOI, gene ID) with the same title makes them `same`.

## `error_type` (only for `different` and `partial conflation`)
- **`class`:** the two are different **kinds** of thing. Person and family name; building and organisation; work and character; place and its government; a thing and a page about it.
- **`homonym`:** the same kind of thing, but different **individuals**. Two people, two villages, two paintings, two companies with one name.

Quick test: if both would get the same answer to "what kind of thing is this?", it is `homonym`; otherwise `class`.

## `notes`
One line naming the fact that decided it, for example "birth years 1941 and 1978; different library IDs". It is required for every label except `same`.

## `exposure`
Write `yes` if any page you opened showed a Wikidata ID or link, or told you what happened to the records later. Otherwise `no`.
