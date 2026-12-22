# AI Industrial Troubleshooting Assistant

A Streamlit app that helps maintenance, robotics and automation engineers find possible causes and diagnostic checks for industrial machine faults.

> **Status:** v2 complete. The app answers an error code from two sources: a short list of verified fault records, and the full text of the manufacturer's troubleshooting manual, read and split into sections by code. Search by meaning (RAG) and LLM-written answers come next; see the roadmap below.

## The problem

When a machine stops, the information needed to fix it is usually spread across equipment manuals, alarm lists and old maintenance records. Finding the right page takes time, especially when no experienced engineer is around.

## What it does

- Takes the manufacturer, equipment type, controller model (optional), error code, operating conditions (optional) and a fault description (optional)
- Lists any required field that is empty before searching
- Matches the error code while ignoring capital letters and extra spaces, and narrows the results by controller model when one is given
- Shows a matching fault record as a card with its possible cause, what to check, the recommended action and the manual page it came from
- Shows the manufacturer's own text for the code, with the manual title, revision and page, even when there is no fault record for it
- Says clearly when neither source has the code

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

A build step reads each manual, checks it is the listed revision, removes page headers, footers and copyright lines, and splits it into one section per event message or numbered heading. For the ABB IRC5 manual that gives 3,521 event messages and 40 numbered sections, saved to `data/processed/manual_sections.jsonl`. That file is also kept out of Git because it contains the manual's text.

## How it works

`app.py` only draws the screen. The logic lives in the `troubleshooter` package, so it can be tested without starting the app:

- `knowledge_base.py` loads and checks the fault records
- `search.py` checks the required inputs and matches fault records and manual sections by error code
- `manual_reader.py` reads a manual page by page with its printed page numbers and checks its revision
- `sections.py` splits the pages into event messages and numbered sections
- `manual_store.py` runs the build for every listed manual and saves or loads the sections
- `formatting.py` turns the extracted text back into readable paragraphs and steps

```text
Industrial_troubleshooting_assistant/
├── app.py
├── troubleshooter/
│   ├── formatting.py
│   ├── knowledge_base.py
│   ├── manual_reader.py
│   ├── manual_store.py
│   ├── search.py
│   └── sections.py
├── data/
│   ├── fault_records.csv
│   └── manuals.csv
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

Download the manual into `data/manuals/` (see [Manuals](#manuals)), then build the sections and start the app:

```powershell
python -m troubleshooter.manual_store
streamlit run app.py
```

The app opens in the browser at `http://localhost:8501`. Without the manual it still runs on the fault records alone and shows how to build the manual sections.

To run the tests:

```powershell
pytest -v
```

The tests cover the fault records, the search, the manual reader, the section splitter, the build step, the text formatting and the screen itself through Streamlit's `AppTest`. Tests that need the ABB manual or the built sections skip automatically on a machine where those files are missing.

## Roadmap

| Version | Scope | Status |
| --- | --- | --- |
| v1 | Structured fault list, input form, case-insensitive error code search | Done |
| v2 | Read the ABB IRC5 troubleshooting manual, split it into sections tagged with manual, revision and page, and show the manual text for an error code | Done |
| v3 | Hybrid search: exact match on error codes plus vector search on the fault description, measured against a set of test questions | Planned |
| v4 | LLM-written answers that cite the manual page | Planned |
| v5 | Maintenance report and final clean-up | Planned |

## Safety note

The assistant suggests *possible* causes and checks, not confirmed diagnoses. Always verify findings against the manufacturer's documentation for the exact model and software version, and follow site safety procedures before working on any equipment.

## Tech stack

Python 3.14, Streamlit 1.67, pandas 3.1, pypdf 7.4, pytest 9.2

## License

MIT, see [LICENSE](LICENSE).
