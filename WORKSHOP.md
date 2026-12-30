# Word workshop

From this checkout, run `python -m workshop` (tested with Python 3.12).
Open http://127.0.0.1:8765 and keep the terminal running. Stop with Ctrl+C.
Use that numeric host, since the server checks both Host and Origin.
The default engine needs only Python's standard library and a modern browser.
For optional neural sampling and reranking install CPU PyTorch and TensorBoard in the same
Python environment. The original CLI also imports TensorBoard.

## Keep a local project

1. **New** starts a fresh tab state with four demo collections. Import one or
   more files and uncheck any collections you want to leave out of generation.
2. **Recipes** lets you name the current selection, source weights, filters,
   seed and rules. Applying a recipe leaves other collections unchecked.
   A bookmarked word also remembers its own recipe and spelling evidence.
   The current batch is temporary. Bookmark words you want to keep.
3. **Save** asks for a name the first time, then updates that project's
   revision in a SQLite transaction. **Save as** creates an independent copy.
   All collections, including unchecked rows and their weights, belong to the
   project. IDs for collections are unique within a project. Copies keep
   those IDs in a new project namespace. Collection and recipe names are
   unique after NFC normalization within their respective lists. Project
   names also ignore case. A stale revision cannot overwrite a newer save.
   If another tab saved first, use Save as or reopen to discard your edits.
4. After reload or restart use **Open** to select a saved project, then
   **Generate**. There is no autosave, automatic reopening or revision history.
   Syntactically valid but impossible rule combinations can be saved as drafts. Generation
   still checks every rule.
5. **Backup** downloads a portable, plain UTF-8 JSON version 3 snapshot of
   the current work, including unsaved changes and all imported data.
   **Restore** validates its structure, limits and SHA-256 checksum before
   loading an unsaved copy. Give it a new name with Save. The checksum detects
   accidental changes only. Keep an unedited backup on trusted storage.
   Project names and database revisions stay local. Batch and bookmark
   exports omit raw rows and cannot restore a project.

Versions 1 and 2 still open with no advanced rules enabled. After validation
the UI adds temperature 1 and top K 0 to version 1 recipes in memory.
Both versions keep their original generator choice. Only an explicit save updates the database. New backups
require a version 3 reader. Bookmark overlap pairs must be unique and matched
counts cannot exceed collection sizes. These checks do not authenticate
evidence or establish who created a backup.

Storage defaults to `~/.makemore/workshop.sqlite3`. Set `MAKEMORE_HOME` to
an absolute private local directory before starting Python to change it.
For example, `MAKEMORE_HOME="$HOME/word-projects" python -m workshop`.
The app creates the directory and database on first Open, Save or Word library visit. It accepts
no database location from the browser. Project names are database values.
Use one trusted local OS account. Anyone able to access that account or
send local requests directly to its server can access the projects. There
is no encryption or account authentication. No project files are silently
deleted. If storage fails, retain the tab and download a backup.

## Try it

* **Worried** selects eight mock emotion rows each from Coast, Dunes and Vale.
  Inspect matching rows, weight one source more heavily and generate again.
  Open a word to compare its adjacent letter pairs with the filtered collections.
  Shared spellings cannot establish ancestry or meaning.
* **French names** uses a small hand-entered list of familiar given names and
  requires `val` at the start. Clear the hard prefix and put Val under
  Preferences to try softer steering. Results are lowercase.
* **Coast + Dunes** combines invented English-style and Arabic-inspired
  spellings using a six-letter alternating pattern. Switch to your own labeled
  data for a different mix. Presets reset filters and deselect imports.

All three style collections are synthetic exercises. Glosses are invented
labels. The French list illustrates common names without frequency claims.
The workshop does not use names.txt. No generated result is guaranteed to be
new, pronounceable, culturally appropriate or a valid translation.

## Advanced spelling rules

Start with **Worried** and open **Advanced spelling rules**. Try these values
together to invent a name with an English-style or Arabic-inspired spelling.

| Field | Example | Effect |
| --- | --- | --- |
| Starts with one | `sh, kh` | Require one of these beginnings |
| Ends with one | `en, ir` | Require one of these endings |
| Contains at least one | `i, o` | Require either letter anywhere |
| Contains every fragment | `r, a` | Require both, in either order |
| Same letter / consonants / vowels | `1` / `2` / `2` | Forbid doubled letters and runs of three consonants or vowels |
| Soft ranking | `sh:3, ar:2` | Award three points for sh and two for ar |

For the French starting point clear the simple Val prefix, then try
`Val, Vél` with endings `ie, ine`. Leaving Val fixed would exclude Vél.
Use **Banned sequences** above to forbid fragments. Groups combine with
all simple rules and may overlap. The clear button inside the editor resets
only advanced fields. Limits of zero allow unlimited runs.

Each list accepts up to six distinct comma-separated letter fragments,
1–24 letters each, 120 characters total. Matching uses the same lowercase,
NFC and optional folding as the corpus. Only soft fragments take an optional
single weight from 1 to 9 (default 1). No regex syntax is evaluated.
Every generator places hard fragments into compatible slots before drawing
free letters. Alternative placements are sampled, so shorter fragments may
have more chances. Run violations reject the attempt. This bounded search
can miss a valid layout. Tight rules can leave few free letters for a model.

Soft scores count each matched fragment once. Candidates in the valid pool
sort by descending points before diversity filtering. Ties retain MLP
reranking where selected, otherwise proposal order. Click a word to see
the matches. Scores describe spelling alone and do not verify pronunciation
or meaning.

## Reuse a collection

1. Open **Word library** in Source mix. Choose an existing project collection,
   including one added with **+ Import**, or choose **Read SQLite file**.
2. Search by word or romanization and combine exact language, topic and gloss
   selections. The count includes all matching rows, even those below Show more.
   Search ignores case using browser lowercase after NFC. Menu values preserve
   case. These filters select rows to copy. The project's separate meaning
   filter still applies when generating.
3. Optionally **Relabel the copy**. Each nonblank field replaces that label
   across the matching subset. Other fields, including original spellings,
   provenance and romanizations, stay intact. Choose a copy name.
4. **Save to library** immediately stores an independent collection on this
   computer, even if the project is unsaved. Names are unique after NFC and
   case folding. To revise a collection, save a new copy under a different
   name. There is no overwrite or delete action.
5. From any project open **Word library**, search saved collections by name
   and choose **Add to project**. This adds a selected copy with its own
   weight. Save the project to keep it. For a different subset per source,
   repeat with different filters and names. Only the copied rows take part
   in generation and exact-word exclusion.

### Author a fantasy lexicon

1. Click a generated word, then **Author a word**. You can also choose
   **Author** on a bookmark or start from scratch in **Word library**.
   Bookmark the candidate and save its project separately to retain its
   original evidence. The editor copies only the spelling and suggests
   an editable provenance note. No score or rule check transfers.
2. Edit the word and enter its language, topic and intended meaning.
   For example, give an invented Velian word the topic Weather and the
   gloss “worried before a storm”. These are your labels, not verified
   translations. Provenance and notes share one optional field. Each label
   allows 120 characters, the word and optional romanization 40 each.
3. Start empty or choose a saved library collection to extend. The new
   word must be unique within its language after NFC and case folding.
   **Save new collection** immediately stores a permanent named copy.
   Use a new name each time, e.g. Storm and Storm II. Existing collections,
   bookmarks and projects stay intact. Closing the editor discards drafts.
4. Open the new version from **Word library**, search or filter and
   **Add to project**. For this example select Velian and enter worried.
   Exact exclusion applies to the selected sources as usual. Save the
   project to retain this particular subset.

### Transfer the library

Project backups embed project copies and exclude the separate library.
**Back up library** exports all saved collections to versioned UTF-8 JSON.
The limit is 100 collections and 3.8 MB of compact payload. For larger
libraries open each collection and use **Back up full collection**. This
includes every row regardless of preview filters. Each collection allows
5,000 rows and 3.6 MB of compact row JSON.

Use **Restore library** with a trusted, unedited library file up to 3.9 MB.
SHA-256 detects accidental changes and does not authenticate authorship.
Restore assigns fresh IDs and adds copies in one transaction. Optionally
prefix every name to avoid conflicts (60 characters including the space).
A conflict or invalid entry cancels all additions. Each version uses extra
disk space in the same local database as projects. Keep backups private.

### Read a selected SQLite file

Choose a **trusted standalone export** up to 2,000,000 bytes. Close the
database writer first. WAL files, encrypted files, views, triggers, virtual
tables, generated columns and custom indexes are unsupported. Choose a
table and map a text column to word. Map other text columns explicitly or
leave them skipped. Matching standard names are preselected. NULL metadata
becomes empty text. Preview validates the whole mapped table before filtering.
No table joins, SQL input or server file paths are accepted.

The browser sends the complete selected file to the loopback process for
schema inspection and again for extraction. Use a dedicated export containing
only data you intend to share with that process. A separate Python worker
opens the bytes in memory with defensive SQLite settings and query-only
mode. Each call has a four-second timeout, an instruction budget, a 64-entry
schema limit, 64 columns per table and a 65,536-byte SQLite record limit.
The worker checks storage integrity with application CHECK expressions disabled.
It does not provide OS sandboxing. Keep SQLite updated and only use
files you trust. This optional adapter requires Python 3.12+ with SQLite
deserialization and defensive connection options. CSV remains available
on other builds.

## Bring a collection

Import UTF-8 TXT (one word per line), CSV with lowercase headers or a JSON
array of objects using the same keys. Only word is required. Source metadata may use
source or provenance. File-level defaults fill missing fields. Use gloss or meaning. Example synthetic CSV

```csv
word,language,topic,gloss,provenance,romanization
zéla,A,emotion,worried,exercise,zela
merin,B,emotion,worried,exercise,
kalis,C,emotion,worried,exercise,
```

A collection is a file and has one weight. For separate language weights,
import each language separately. Language and topic must match exactly
ignoring case. Meaning searches a whole phrase in gloss or topic, ignoring
case. All active filters apply together. No synonyms or translation lookup.
Zero-match collections do not contribute to sampling.

CSV headers must be unique. Collection names are checked for controls,
trimmed and NFC-normalized before duplicate detection.

Import preserves NFC spellings of 1–40 code points including marks after
letters. Inspect shows original forms even when generation needs conversion.
Generation uses the supplied romanization where enabled and present, then
lowercases and normalizes to NFC. Only explicit accent folding removes
nonzero combining classes after canonical decomposition and requires ASCII.
For example, lowercase İstanbul contains a separate dot. Choose folding
for istanbul or supply and enable a romanization. There is no automatic
transliteration. Matching spellings and rules require letters without
remaining separate marks. Filtered-out rows still undergo the same spelling
transforms for exact exclusion but do not constrain the sampling alphabet.

## How generation works

For n-grams, each matching row contributes its collection weight divided by
its collection's matching row count to character counts. Longer words contribute more transitions.
For each free position sample after the last two characters, skipping directly
to one-character context 24% of the time. Back off to shorter contexts when
necessary. Weights influence probabilities without guaranteeing per-word
representation. All modes sample length and required fragment positions
from compatible layouts. These layouts determine where each word ends.

Hard fragments can overlap. Fixed letters can introduce new characters. The
allowed alphabet restricts sampling without adding unseen transitions.
Blocked sequences are comma or space separated. The exact-length C/V/? mask
uses a,e,i,o,u,y after accent removal as vowels. All other letters count as
consonants. This approximates readability in Latin script only. Diversity is
a greedy minimum Jaccard distance between sets of adjacent letter pairs
within the batch. One-letter words have empty sets with mutual distance zero. Exact-word exclusion
checks every selected row, even those outside filters, in its active spelling.
Only NFC proposals are accepted. If joining letters would require further
normalization, the proposal is discarded before novelty checks, even when
exclusion is off. This keeps length and fragment rules exact in accepted words.

The soft prefix percentage controls attempts, with hard rules taking priority.
It does not specify a final quota. Choose a **Generator** in Preferences.

* **Weighted n-gram draws** is the default. It needs no neural packages.
* **N-grams + MLP reranking** orders the same proposals by average next-token
  log probability including the end token before diversity selection.
* **Sample from makemore MLP** uses the upstream network's next-character
  logits at every free position. Templates set the length and required
  fragments. A favored prefix may also fill slots. A fully fixed proposal
  needs no model draws. Only letters in the sampled training rows can fill
  free positions. An unseen fixed letter uses the model's blank embedding
  in the three-token context. The end token is masked out. Alphabet, pattern
  and blocked sequence checks mask illegal letters before top K truncation.
  K=1 takes the strongest remaining prediction and K=0 keeps all (maximum
  128). Temperature (0.2–2) divides logits before softmax. Try 0.7 for
  stronger preferences or 1.5 to explore. Dead ends discard the proposal.
  No n-gram fallback runs. Try relaxing rules or raising K if results run out.

Both MLP modes train from scratch for 60 CPU updates of 24 examples
drawn from 128 training rows sampled with replacement. Each draw chooses
a matching collection by relative weight and then a uniform matching row.
Sampling mode shows these 128 draw counts in the results and batch export.
A rare collection can be missed. Counts describe the training pool only.
Scores and outputs reflect spelling patterns, with no verified translations
or guarantee of linguistic authenticity. No checkpoints are read or written.
Keep the seed, data order, settings and software environment fixed for repeatability.

## Limits and privacy

* 16 collections including demos, 512,000 bytes per file, 5,000 selected rows,
  128 distinct matching source and fragment letters, 4 MB JSON request cap.
  Browser imports allow 3.6 MB of combined row JSON. Projects allow 100
  named recipes, 500 bookmarks and 3.92 MB (3.9 MB in version 1) of compact JSON in total.
* Up to 48 results of 1–24 letters, 512 attempts for direct MLP sampling
  or 1,800 for n-grams, stopping early at four times the requested
  count in unique proposals. Partial or empty batches
  can reflect search limits even when solutions exist.
* Loopback only. No external resources, analytics or application request logs.
  Selected rows go to the local process for generation. Saving a project or
  backing it up also sends unchecked collections to that same local process.

## Verification

Run `python -m unittest -v`. Neural cases skip without optional dependencies.
For the browser smoke test start the server separately, install Playwright
and run `CHROMIUM=/usr/bin/chromium TEST_MLP=1 python browser_smoke.py`.
Omit TEST_MLP without neural dependencies. Omit CHROMIUM for Playwright's browser.

Run `CHROMIUM=/usr/bin/chromium python browser_projects.py` for the project
smoke test. It starts its own isolated servers with temporary storage and
restarts between desktop and mobile configurations. Add `TEST_MLP=1` to
exercise neural sampling and replay after restart. Both runs check version 1, 2 and 3 restore.

Run `CHROMIUM=/usr/bin/chromium python browser_library.py` to exercise
the synthetic SQLite import, preview, two independent projects and restart.
Run `CHROMIUM=/usr/bin/chromium python browser_lexicon.py` for authorship,
versioning, backup recovery and reuse after restart.
Set `EVIDENCE` to an existing directory for optional Chromium screenshots.

Original CPU baseline from the repository root, using a fresh temporary folder

```bash
tmp=$(mktemp -d)
python -c "import itertools; print(*(''.join(i) for i in itertools.product(['za','li','nu','vo'],['ra','mo','se','tu'],['l','n','x'])),sep='\\n')" > "$tmp/demo.txt"
export OMP_NUM_THREADS=1
args=(-i "$tmp/demo.txt" -o "$tmp/base" --device cpu -n 0 -b 8 --n-layer 1 --n-embd 16)
python makemore.py "${args[@]}" --max-steps 501
python makemore.py "${args[@]}" --sample-only
```

The upstream CLI first evaluates and saves at step 500. Its split expects
at least ten examples for nonempty training data. Existing files are unchanged.
