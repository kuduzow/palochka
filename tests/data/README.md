# Real-sentence fixtures

Short sentences extracted from PDFs in the **NEB Chechen library** (books from
the National Library of the Chechen Republic). The PDFs have ABBYY FineReader
text layers in which the palochka is usually rendered as the digit `1`.

Each record in `real_sentences.jsonl`:

| field | meaning |
|---|---|
| `id` | book prefix, page, case number |
| `source` | book title (short) |
| `page` | PDF page number |
| `gold` | reference sentence with the real palochka `ӏ` (U+04CF) |
| `corrupted` | the same sentence where every palochka is randomly replaced by `1`, `I` or `l` |
| `substitutions` | the sequence of replacements, in order |

The sentences were chosen to contain real numbers (years, dates, quantities,
ranges such as `2-2,5`) and, where possible, Latin script (Roman numerals such
as `XXI`). Four sentences had obvious OCR whitespace splits fixed
(`ш арахь` → `шарахь`, `Хӏннца` → `Хӏинца`, `К хузахь` → `Кхузахь`,
`хи лла` → `хилла`); the rest is verbatim OCR text, including minor OCR
artifacts. This is intentional: it tests the normaliser on realistic dirty
input, not on a cleaned-up sample.

Sources:

| prefix | book |
|---|---|
| `0155` | Оживление мёртвого (на чеченском языке) |
| `2899` | Ц1ен-берд (2005) |
| `1095` | Вайн амалш (2003) |
| `3075` | Нохчийн г1иллакхех (2016) |

The excerpts are short (one sentence each) and are used only as test fixtures.
The books remain under their respective rights.
