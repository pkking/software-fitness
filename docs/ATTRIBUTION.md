# Attribution and source licensing

This project derives original engineering criteria and evaluation heuristics from
published works. It does not redistribute those works.

## Authorized P0 source

- **Clean Code: A Handbook of Agile Software Craftsmanship**, Robert C. Martin,
  1st edition, Prentice Hall (Pearson Education), 2008 (copyright 2009),
  ISBN-13 978-0-13-235088-4.

## Authorized P1 quality-assurance sources

- **Software Engineering at Google: Lessons Learned from Programming Over Time**,
  Titus Winters, Tom Manshreck, and Hyrum Wright (curated), 1st edition,
  O'Reilly Media, March 2020, ISBN 978-1-492-08279-8 (copyright 2020 Google, LLC)
  — primary source for the quality-assurance dimension (ticket #33).
- **How Google Tests Software**, James A. Whittaker, Jason Arbon, and Jeff
  Carollo, 1st edition, Addison-Wesley Professional (Pearson Education), March
  2012, ISBN-13 978-0-321-80302-3 / ISBN-10 0-321-80302-7 (copyright 2012
  Pearson Education) — supporting source for the quality-assurance dimension
  (ticket #33).

The same paraphrase-only boundary below applies to these sources: only public
bibliographic facts, chapter/section titles as citation identifiers, and
original paraphrases/derived criteria are carried; no body text, listings,
figures, tables, or excerpts are redistributed. The project is not affiliated
with or endorsed by the authors or publishers.

## Boundary

- This repository carries only public bibliographic facts, chapter/section
  titles as citation identifiers, and **original paraphrases**, derived
  criteria, heuristics, examples, and evaluator code.
- It never carries book body text, code listings, figures, tables, or excerpts
  of any length. Criteria records contain no verbatim `quote` field.
- Contributors asserting source-grounded claims must hold an authorized copy of
  the named edition. The repository stores no copy and provides no access
  mechanism.
- The repository's MIT license covers only original repository content, never
  the source work.
- This project is not affiliated with or endorsed by the author or publisher.

## Authorized P1 performance sources

- **Systems Performance: Enterprise and the Cloud**, Brendan Gregg, 2nd
  edition, Addison-Wesley (Pearson Education), 2021 (copyright 2021; published
  December 2020), ISBN-13 978-0-13-682015-4, ISBN-10 0-13-682015-8. Primary
  source for P1 performance criteria under #10 and the #17 paraphrase-only
  boundary. Edition, section headings, and page numbers verified against the
  publisher sample table of contents.
- **Computer Systems: A Programmer's Perspective**, Randal E. Bryant and David
  R. O'Hallaron, 3rd edition, Pearson, published 2015 (copyright 2016),
  ISBN-13 978-0-13-409266-9, ISBN-10 0-13-409266-X. Supporting source for
  hardware/software interaction context; verified against the CMU CS:APP 3e
  author site and publisher/catalog records. No automated criterion claims are
  derived from it in P1 (microarchitectural locality is declared unsupported).

## Optional supporting source

- *Code Complete: A Practical Handbook of Software Construction*, Steve
  McConnell, 2nd edition, Microsoft Press, 2004-06-09, publisher 960 pp.
  (library records xxxvii + 914 numbered pp.), ISBN-13 978-0-7356-1967-8
  (ISBN-10 0-7356-1967-0, LCCN 2004049981). Optional supporting source, not
  required for P0 criteria and not cited in any P1 code-quality v0.1.0
  criterion. Bibliographic facts verified against Microsoft Press Store and
  WorldCat records on 2026-12-26; section/page identifiers must be verified
  before any citation is added.

## P1 code-quality dimension (ticket #29)

The P1 code-quality extension re-verifies and cites the authorized P0 source,
*Clean Code: A Handbook of Agile Software Craftsmanship*, Robert C. Martin,
1st edition, Prentice Hall (Pearson Education), 2008 (copyright 2009),
ISBN-13 978-0-13-235088-4. Verified section/page identifiers used in P1
criteria: Ch. 7 "Error Handling" / "Use Exceptions Rather Than Return Codes",
p. 104 (related: "Don't Return Null", p. 110; "Don't Pass Null", p. 111);
Ch. 10 "Classes" / "Classes Should Be Small!", p. 136 (related: "Cohesion",
p. 140; "Organizing for Change", p. 147); Ch. 1 "Clean Code" / "The Boy Scout
Rule", p. 14. The same paraphrase-only boundary applies: no body text, code
listings, figures, tables, or excerpts of any length; no quote field.

## Authorized P1 evolvability sources (ticket #31)

- **Refactoring: Improving the Design of Existing Code**, Martin Fowler with
  Kent Beck (contributions), 2nd edition, Addison-Wesley (Pearson), 2018
  (copyright 2019), 448 pp., print ISBN-13 978-0-13-475759-9. Primary source
  for the P1 evolvability dimension. Bibliographic facts and chapter/section
  page identifiers verified against publisher catalogue/table-of-contents
  material; only original paraphrases and derived criteria are stored.
- **Domain-Driven Design: Tackling Complexity in the Heart of Software**,
  Eric Evans, 1st edition, Addison-Wesley (Pearson), 2003 (copyright 2004),
  560 pp., ISBN-13 978-0-321-12521-7. Supporting source for the P1
  evolvability dimension, used only where domain boundaries are justified.
  Bibliographic facts and chapter/section page identifiers verified against
  publisher catalogue/sample-pages table-of-contents material; only original
  paraphrases and derived criteria are stored.

The same licensing boundary as the P0 source applies: no body text, code
listings, figures, tables, or excerpts of any length; no quote field;
contributors asserting source-grounded claims must hold an authorized copy of
the named edition; the repository's MIT license covers only original content.

## Authorized P1 architecture-fitness sources (ticket #30)

- **Software Architecture in Practice**, Len Bass, Paul Clements, and Rick
  Kazman, 4th edition, Addison-Wesley Professional (Pearson), 2021 (copyright
  2022), ISBN-13 978-0-13-688609-9 (print), 978-0-13-688567-2 (eText). Primary
  source for the P1 architecture-fitness dimension under #12 and the #17
  paraphrase-only boundary. Edition and chapter/section identifiers verified
  against publisher catalogue/table-of-contents material; page numbers are
  unverified (`page: null`, `page_verification: unverified`).
- **Designing Data-Intensive Applications: The Big Ideas Behind Reliable,
  Scalable, and Maintainable Systems**, Martin Kleppmann and Chris Riccomini,
  2nd edition, O'Reilly Media, 2026, ISBN-13 978-1-0981-1906-5 (print),
  978-1-0981-1905-8 (digital). Supporting source for the architecture
  trade-off evidence principle; the 2nd edition was selected over the 2017
  first edition (Martin Kleppmann, ISBN 978-1-4493-7332-0) for its direct
  treatment of data-system architecture trade-offs and nonfunctional
  requirements. Edition and chapter/section identifiers verified against
  publisher table-of-contents material; page numbers are unverified.

The same licensing boundary as the P0 source applies: no body text, code
listings, figures, tables, or excerpts of any length; no quote field;
contributors asserting source-grounded claims must hold an authorized copy of
the named edition; the repository's MIT license covers only original content.

## Authorized P1 usability sources (ticket #32)

- **Don't Make Me Think, Revisited: A Common Sense Approach to Web Usability**,
  Steve Krug, 3rd edition, New Riders (Pearson Education), 2014 (copyright
  2014), 216 pp., print ISBN-13 978-0-321-96551-6 (ISBN-10 0-321-96551-5).
  Primary source for the P1 usability dimension under #14 and the #17
  paraphrase-only boundary. Edition, chapter/section headings, and verified
  page identifiers were checked against publisher table-of-contents/product
  material and library catalogue records; unverified section pages are marked
  `page unverified` rather than guessed. Only original paraphrases and derived
  criteria are stored.
- **The Design of Everyday Things: Revised and Expanded Edition**, Don Norman,
  Revised and Expanded edition, Basic Books, 2013 (copyright 2013), 368 pp.,
  ISBN-13 978-0-465-05065-9. Supporting source for the P1 usability dimension,
  used for the discoverability/feedback principle with GUI-only physical
  affordance/constraint aspects declared non-applicable to a text CLI.
  Bibliographic facts and chapter/section headings were verified against
  publisher/author table-of-contents material and catalogue records; section
  page is recorded as unverified. Only original paraphrases and derived
  criteria are stored.
