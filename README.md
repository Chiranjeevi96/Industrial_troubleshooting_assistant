# AI Industrial Troubleshooting Assistant

A Streamlit app that helps maintenance, robotics and automation engineers find possible causes and diagnostic checks for industrial machine faults.

> **Status:** v3 complete. The app answers an error code from a short list of verified fault records and from the full text of the manufacturer's troubleshooting manual. It can also search the manual by a fault description in the engineer's own words, using hybrid search measured against 30 test questions. LLM-written answers come next; see the roadmap below.

## The problem

When a machine stops, the information needed to fix it is usually spread across equipment manuals, alarm lists and old maintenance records. Finding the right page takes time, especially when no experienced engineer is around.

## What it does

- Takes the manufacturer, equipment type, controller model (optional), error code, operating conditions (optional) and a fault description
- Needs the manufacturer and equipment type, plus an error code, a fault description or both, and lists whatever is missing before searching
- Matches the error code while ignoring capital letters and extra spaces, and narrows the results by controller model when one is given
- Shows a matching fault record as a card with its possible cause, what to check, the recommended action and the manual page it came from
- Shows the manufacturer's own text for the code, with the manual title, revision and page, even when there is no fault record for it
- Searches the manual by the fault description and shows the three closest sections, ranked, each with its page, leaving out any section already shown for the error code
- Keeps description results to the entered equipment, so a question about one manufacturer never gets another manufacturer's manual
- Says clearly when nothing matches

## Data

### Fault records

`data/fault_records.csv` holds five faults from ABB's *Operating manual - Trouble shooting, IRC5* (document 3HAC020738-001, Revision K), each a short summary in my own words with the page it came from:

| Error code | Fault | Manual page |
| --- | --- | --- |
| 71058 | Lost communication with I/O unit | 315 |
| 20010 | Emergency stop state | 103 |
| 20252 | Motor temperature high, DRV1 | 122 |
| 50204 | Motion supervision | 290 |
| 38213 | Battery charge low | 172 |

### Manuals

`data/manuals.csv` lists the manuals the app reads, with their document ID and revision. The PDFs themselves are not in this repository because they are copyrighted. The ABB manual can be downloaded from [ABB's library](https://library.e.abb.com/public/e6617595547fc6c2c1257cc5004451bd/Operating%20manual_Trouble%20shooting_3HAC020738-001_revK_en.pdf) and saved as `data/manuals/ABB_IRC5_Troubleshooting_3HAC020738-001_RevK.pdf`.

A build step reads each manual, checks it is the listed revision, removes page headers, footers and copyright lines, and splits it into one section per event message or numbered heading. For the ABB IRC5 manual that gives 3,521 event messages and 40 numbered sections, saved to `data/processed/manual_sections.jsonl`. A second build step turns each event message into a vector for search by meaning. Both files are kept out of Git because they are built from the manual's text.

### Test questions

`evaluation/test_questions.csv` holds 30 fault descriptions written in the words an engineer might use on the shop floor, each with the event code that answers it. Where the manual has more than one fitting event, the others are listed as also accepted. A test checks that no question contains its event's title word for word, so the search cannot score by simply matching the title back.

## How it works

`app.py` only draws the screen. The logic lives in the `troubleshooter` package, so it can be tested without starting the app:

- `knowledge_base.py` loads and checks the fault records
- `search.py` checks the inputs, matches fault records and manual sections by error code, and filters description results to the entered equipment
- `manual_reader.py` reads a manual page by page with its printed page numbers and checks its revision
- `sections.py` splits the pages into event messages and numbered sections
- `manual_store.py` runs the build for every listed manual and saves or loads the sections
- `formatting.py` turns the extracted text back into readable paragraphs and steps
- `keyword_search.py` ranks sections by the words they share with the description (BM25, with stemming so "stopped" also finds "stop")
- `vector_search.py` builds and saves a vector for each section with the `BAAI/bge-small-en-v1.5` model and ranks sections by meaning
- `hybrid_search.py` merges the two rankings with reciprocal rank fusion, so a section that both searches rank high comes first
- `evaluation.py` runs every search method on the test questions and reports how often the right section comes back

Error codes are matched exactly, because a code is either right or wrong. Search by meaning is only used for descriptions, where the engineer's words rarely match the manual's.

```text
Industrial_troubleshooting_assistant/
├── app.py
├── troubleshooter/
│   ├── evaluation.py
│   ├── formatting.py
│   ├── hybrid_search.py
│   ├── keyword_search.py
│   ├── knowledge_base.py
│   ├── manual_reader.py
│   ├── manual_store.py
│   ├── search.py
│   ├── sections.py
│   └── vector_search.py
├── data/
│   ├── fault_records.csv
│   └── manuals.csv
├── evaluation/
│   └── test_questions.csv
├── tests/
├── pyproject.toml
└── requirements.txt
```

## Getting started

Requires Python 3.14. The commands below are for Windows PowerShell, run from the project folder. If `python --version` shows a different version, create the virtual environment with the full path to a Python 3.14 `python.exe` instead.

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

Download the manual into `data/manuals/` (see [Manuals](#manuals)), then build the sections and their vectors, and start the app:

```powershell
python -m troubleshooter.manual_store
python -m troubleshooter.vector_search
streamlit run app.py
```

The first vector build downloads the embedding model from Hugging Face and then takes a minute or two on a laptop CPU. The app opens in the browser at `http://localhost:8501`. Without the manual it still runs on the fault records alone, and without the vectors it still answers error codes; in both cases it shows which build step is missing. The first search by description takes a few seconds while the model loads.

To run the tests:

```powershell
pytest -v
```

The tests cover the fault records, the search, the manual reader, the section splitter, the build steps, the text formatting, the three search methods, the scoring and the screen itself through Streamlit's `AppTest`. Tests that need the ABB manual or the built files skip automatically on a machine where those files are missing.

## Evaluation

To compare the search methods on the 30 test questions:

```powershell
python -m troubleshooter.evaluation
```

It always runs keyword search. Vector and hybrid search run for each model whose vectors have been built. To include the second model, build its vectors first with `python -m troubleshooter.vector_search sentence-transformers/all-MiniLM-L6-v2`.

Results on the ABB IRC5 manual (3,521 event messages):

| Method | Hit@1 | Hit@3 | Hit@5 | MRR |
| --- | --- | --- | --- | --- |
| Keyword search (BM25) | 47% | 73% | 73% | 0.58 |
| Vector search, bge-small | 43% | 63% | 70% | 0.53 |
| **Hybrid, BM25 + bge-small** | **57%** | 67% | 70% | **0.62** |
| Vector search, MiniLM | 33% | 60% | 70% | 0.47 |
| Hybrid, BM25 + MiniLM | 43% | 63% | 73% | 0.55 |

- **Hit@k** is the share of questions where the right section is in the top k results.
- **MRR** (mean reciprocal rank) scores each question 1 for a right answer in first place, 1/2 in second place and so on, and 0 if it is not in the top 5, then averages the scores.

What the results show:

- Hybrid search with bge-small puts the right section first most often and has the best MRR, so the app uses it for descriptions.
- Vector search alone does not beat keyword search on this manual. The manual's text is short and full of exact technical terms that keyword search matches well.
- With 30 questions, one question is worth 3.3 points, so differences of one to three questions may be chance. The fusion settings were left at their standard values rather than tuned on these questions, so the results are not fitted to the test.
- Five questions are missed by every method. These show where the search needs to improve.

## Known limits

- **Different words for the same thing.** For "one of the I/O boards is not talking to the controller", the manual's answer is 71058, *Lost communication with I/O unit*. No method finds it: "board" never matches "unit", and the words "pendant" and "stopped" pull emergency stop messages to the top instead. A better embedding model, a reranker or an LLM that can say "these sections do not match" could help.
- **Every word in the description counts.** Notes or unrelated text typed into the description change the results, because keyword search scores every word. Describe only the fault.
- **Closest is not the same as correct.** Description results are the closest manual sections, not a diagnosis. Compare each one with what the machine shows before acting on it.
- **One manual so far.** Only the ABB IRC5 troubleshooting manual, Revision K, is loaded, and the fault records cover the same controller. Questions about other equipment find nothing yet.

## Roadmap

| Version | Scope | Status |
| --- | --- | --- |
| v1 | Structured fault list, input form, case-insensitive error code search | Done |
| v2 | Read the ABB IRC5 troubleshooting manual, split it into sections tagged with manual, revision and page, and show the manual text for an error code | Done |
| v3 | Search by fault description: keyword, vector and hybrid search compared on 30 test questions, with hybrid search in the app | Done |
| v4 | LLM-written answers that cite the manual page | Planned |
| v5 | Maintenance report and final clean-up | Planned |

## Safety note

The assistant suggests *possible* causes and checks, not confirmed diagnoses. Always verify findings against the manufacturer's documentation for the exact model and software version, and follow site safety procedures before working on any equipment.

## Tech stack

Python 3.14, Streamlit 1.67, pandas 3.1, NumPy 2.5, pypdf 7.4, bm25s 0.3 with PyStemmer, sentence-transformers 6.3 (`BAAI/bge-small-en-v1.5`), pytest 9.2

## License

MIT, see [LICENSE](LICENSE).
