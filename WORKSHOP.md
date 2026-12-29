# Word workshop

From this checkout, run `python -m workshop` (tested with Python 3.12).
Open http://127.0.0.1:8765 and keep the terminal running. Stop with Ctrl+C.
Use that numeric host, since the server checks both Host and Origin.
The default engine needs only Python's standard library and a modern browser.
For optional neural ordering install CPU PyTorch and TensorBoard in the same
Python environment. The original CLI also imports TensorBoard.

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

## Bring a collection

Import UTF-8 TXT (one word per line), CSV with lowercase headers or a JSON
array of objects using the same keys. Only word is required. File-level
defaults fill missing fields. Use gloss or meaning. Example synthetic CSV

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

Each matching row contributes its collection weight divided by its collection's
matching row count to character counts. Longer words contribute more transitions.
For each free position sample after the last two characters, skipping directly
to one-character context 24% of the time. Back off to shorter contexts when
necessary. Weights influence probabilities without guaranteeing per-word
representation. Length and positions of required fragments are sampled from
compatible layouts. There is no learned end token in the proposal engine.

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
It does not specify a final quota. The optional upstream makemore MLP trains
from scratch on 128 weighted row draws for 60 CPU updates of 24 examples.
It reorders the same proposals by average next-token log probability including
the end token before diversity selection. Scores are in-sample spelling
preferences. No checkpoints are read or written. Keep the seed, data order,
settings and software environment fixed for repeatability.

## Limits and privacy

* 16 collections including demos, 512,000 bytes per file, 5,000 selected rows,
  128 distinct matching source and fragment letters, 4 MB JSON request cap.
* Up to 48 results of 1–24 letters, 1,800 attempts or four times the requested
  count in unique proposals, whichever comes first. Partial or empty batches
  can reflect search limits even when solutions exist.
* Loopback only. No external resources, analytics, database or application logs.
  Imports and bookmarks live in tab memory until reload. The local process
  receives selected records to filter and generate. Use on a trusted machine.
  Exports include words, spelling evidence, settings, filter values and source
  names but omit raw rows. Keep original files to reproduce a recipe.
  Exported batches are for review, with no automatic project restore.

## Verification

Run `python -m unittest -v`. The neural case skips without optional dependencies.
For the browser smoke test start the server separately, install Playwright
and run `CHROMIUM=/usr/bin/chromium TEST_MLP=1 python browser_smoke.py`.
Omit TEST_MLP without neural dependencies. Omit CHROMIUM for Playwright's browser.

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
