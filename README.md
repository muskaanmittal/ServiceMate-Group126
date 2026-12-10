# ServiceMate — A Tool-Using Conversational Agent with Memory

## Project Information

- **Institution:** BITS Pilani WILP
- **Programme:** M.Tech Artificial Intelligence and Machine Learning
- **Course:** AIMLCZG521 — Conversational AI
- **Assignment:** Group Assignment 1
- **Group ID:** 126
- **Assigned Variant:** V19
- **Service Domain:** Library Services
- **Problem Statement:** 4 — Unreliable Back-end

## Team Members

| Name             | BITS ID     | Contribution Area                                                                                                         |
| ---------------- | ----------- | ------------------------------------------------------------------------------------------------------------------------- |
| Muskaan Mittal   | 2025aa05875 | Core architecture, data preparation, backend tools, ReAct, baseline agent, conversation management and system integration |
| Ujjawal Tomar    | 2025ab05043 | Prompt engineering, structured output and prompting evaluation                                                            |
| Kanwarjeet Singh | 2025aa05858 | Persistent memory, retrieval strategies and cross-session evaluation                                                      |
| Manish Singhal   | 2025aa05873 | Backend reliability, model comparison and cost optimisation                                                               |

Detailed individual contributions, GitHub commit references and demonstration video timestamps are provided in the technical report.

## 1. Project Overview

ServiceMate is a tool-using conversational AI assistant designed to simplify library services for registered members through natural-language interactions.

The application combines a custom ReAct agent, structured tool execution, persistent conversational memory, transactional safeguards and fault-tolerant backend operations.

### Key Features

- Book search by title, author and category.
- Book details and availability checks.
- Category-based book recommendations.
- Membership status and outstanding fine inquiries.
- Reservation creation and cancellation.
- Explicit customer confirmation before database modifications.
- Persistent conversation state and session recovery.
- Consent-based long-term memory.
- Preference modification and memory deletion.
- Backend failure simulation, bounded retries and circuit breakers.
- Baseline versus ReAct agent comparison.
- Model performance and cost optimisation.
- Interactive Streamlit interface.

## 2. Technology Stack

| Technology       | Purpose                                                |
| ---------------- | ------------------------------------------------------ |
| Python           | Core application development                           |
| Google Gemini    | LLM-based reasoning and structured output generation   |
| Google GenAI SDK | Gemini API integration                                 |
| SQLite           | Persistent library data, conversation state and memory |
| Pandas           | Data preparation and analysis                          |
| NumPy            | Numerical operations and evaluation                    |
| Matplotlib       | Experimental visualisation                             |
| Streamlit        | Conversational user interface                          |
| Pytest           | Automated component and integration testing            |
| Python-dotenv    | Environment configuration                              |
| Jupyter Notebook | Exploratory data analysis                              |
| Git and GitHub   | Version control and collaboration                      |

The ReAct reasoning loop, memory management, tool dispatch and reliability mechanisms are implemented using custom application logic.

## 3. System Architecture

ServiceMate follows a hybrid architecture combining deterministic workflows and LLM-based iterative reasoning.

The primary execution flow is:

Customer Request → Streamlit Interface → Conversation Manager → ReAct Agent → Validated Tool Registry → Reliability Dispatcher → Backend Tools → SQLite Database.

The agent observes tool results and determines subsequent actions when required.

Simple static requests and supported optimised read-only requests can bypass iterative LLM reasoning.

Sensitive reservation and cancellation operations require explicit confirmation before database modification.

Persistent conversational memory and session state are stored in SQLite, allowing relevant customer information to be retained across program restarts and conversational sessions.

## 4. Repository Structure

```text
ServiceMate-Group126/
├── data/
│   ├── processed/
│   └── synthetic/
├── docs/
├── evaluation/
│   ├── baseline_manifest.json
│   ├── test_cases.json
│   └── test_fixtures.json
├── logs/
├── notebooks/
├── prompts/
├── src/
│   ├── agent/
│   ├── database/
│   ├── data_prep/
│   ├── memory/
│   ├── reliability/
│   ├── tools/
│   └── utils/
├── tests/
├── .env.example
├── .gitignore
├── download_dataset.py
├── requirements.txt
├── README.md
├── README_BASELINE.md
├── all_case_results.txt
└── streamlit_app.py
```

## 5. Dataset

The application uses the publicly available Kaggle Books Dataset.

Original dataset source:

https://www.kaggle.com/datasets/elvinrustam/books-dataset

The processed catalogue contains 103,032 book records and nine columns.

The catalogue is supplemented with synthetic operational data containing:

- Library members.
- Book inventory.
- Reservations.
- Outstanding fines.
- Inquiry history.
- Member preferences.

All customer identities and operational records are synthetic and are used for academic demonstration.

### Dataset Availability and LMS Submission Size

The original submission archive exceeds the LMS upload limit of 10 MB because of the large processed book catalogue.

Therefore, `data/processed/books.csv` has been excluded from the lightweight LMS submission archive.

The complete original catalogue remains available in the GitHub repository under the `assignment-1` tag.

Dataset download URL:

https://raw.githubusercontent.com/muskaanmittal/ServiceMate-Group126/assignment-1/data/processed/books.csv

The provided `download_dataset.py` script automatically downloads the complete catalogue if it is missing locally.

No book records have been removed, reduced or modified to accommodate the submission size limit.

All reported experimental results are based on the original complete dataset.

### Dataset Integrity and Cross-Platform Compatibility

The project maintains SHA-256 checksums for baseline data and evaluation fixtures in:

```text
evaluation/baseline_manifest.json
```

Git and GitHub source archives may represent text file line endings differently from the original Windows environment.

These differences can produce checksum mismatches even when the underlying CSV and JSON content remains unchanged.

The dataset restoration script handles this issue by:

1. Downloading the original catalogue if it is missing.
2. Reading the expected SHA-256 checksums from the baseline manifest.
3. Validating the downloaded catalogue.
4. Checking all nine baseline CSV and JSON files.
5. Testing LF and CRLF line-ending representations when a checksum mismatch is detected.
6. Restoring a file only when its resulting checksum exactly matches the original expected checksum.
7. Reporting an error if the original checksum cannot be recovered.

The script does not modify the expected baseline manifest, bypass integrity checks or alter the underlying dataset records.

Internet access is required for the initial catalogue download when using the lightweight LMS archive.

## 6. Prerequisites

- Python 3.11 recommended.
- Git, if cloning the repository.
- Valid Google Gemini API key for live LLM execution.
- Internet connectivity for dataset download and LLM API access.

## 7. Installation and Setup

### Step 1 — Obtain the Repository

If using the LMS submission archive, extract the ZIP and navigate to the repository folder containing `streamlit_app.py` and `download_dataset.py`.

Alternatively, clone the submitted repository version:

```bash
git clone --branch assignment-1 https://github.com/muskaanmittal/ServiceMate-Group126.git
cd ServiceMate-Group126
```

All subsequent commands must be executed from the project root.

### Step 2 — Create a Virtual Environment

```bash
python -m venv .venv
```

Activate the virtual environment on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

For Linux or macOS:

```bash
source .venv/bin/activate
```

### Step 3 — Install Dependencies

```bash
python -m pip install -r requirements.txt
```

### Step 4 — Configure Environment Variables

Create a `.env` file in the project root using `.env.example` as the template.

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Linux or macOS:

```bash
cp .env.example .env
```

Configure the following environment variables:

```text
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
```

The configured model must be available to the API account. If required, select a compatible Gemini model supported by the account.

Do not commit API credentials or the `.env` file to GitHub.

### Step 5 — Download and Validate the Dataset

This step is mandatory when setting up the lightweight LMS submission archive.

Run:

```bash
python download_dataset.py
```

The script downloads the complete catalogue when required and saves it at:

```text
data/processed/books.csv
```

It also validates and, where necessary, restores the original checksums of all baseline CSV and JSON files.

A successful execution ends with:

```text
All baseline checksums validated successfully.
```

If the catalogue already exists, the script validates the existing baseline files without unnecessarily downloading the catalogue again.

### Step 6 — Verify Dataset Integrity

Run:

```bash
python -m pytest tests/test_data_integrity.py -v
```

Expected result:

```text
7 passed
```

These tests verify the baseline data, expected checksums and detection of invalid or corrupted data conditions.

Proceed only after the data integrity checks pass.

### Step 7 — Initialise the SQLite Database

```bash
python -m src.database.initialize_db
```

This creates and populates the SQLite database using the processed book catalogue and synthetic operational data.

The database is created at:

```text
data/library.db
```

The initialisation script protects existing database files from accidental overwriting.

### Quick Setup Summary

For an already activated Python environment:

```bash
python -m pip install -r requirements.txt
python download_dataset.py
python -m pytest tests/test_data_integrity.py -v
python -m src.database.initialize_db
python -m streamlit run streamlit_app.py
```

Configure the `.env` file before launching the application.

Execute each command separately and resolve any reported errors before proceeding.

## 8. Running the Application

Execute the following command from the project root:

```bash
python -m streamlit run streamlit_app.py
```

Open the application URL displayed in the terminal, typically:

```text
http://localhost:8501
```

### Application Configuration

The Streamlit interface supports:

- Selection of a synthetic library member.
- ReAct, Baseline and Optimised ReAct agent configurations.
- New and existing conversational sessions.
- Memory context strategy selection.
- Memory retrieval strategy selection.
- Context budget configuration.
- Random backend failure simulation.

Enable failure simulation to demonstrate the assigned unreliable backend challenge.

Disable failure simulation when demonstrating controlled functional scenarios.

## 9. Sample Conversation Scenarios

Submit each message separately through the application.

### Static Library Rules

```text
What are the library reservation rules?
```

### Book Availability

```text
Is book B000004 available?
```

### Book Search

```text
Find books in the History category.
```

### Outstanding Fines

```text
What are my outstanding fines?
```

### Multi-Step Reservation

```text
Find an available history book and reserve it for me.
```

When the assistant requests confirmation:

```text
Yes
```

Verify the reservation:

```text
Show my active reservations.
```

### Persistent Customer Memory

```text
I prefer History.
```

Approve the memory storage request.

Restart the application, select the same member and start a new session.

```text
What do you remember about me?
```

### Preference Modification

```text
Change my preference to Fiction.
```

Approve the modification when prompted.

### Memory Deletion

```text
Forget my memory.
```

Approve the deletion when prompted.

Verify memory deletion:

```text
What do you remember about me?
```

### Out-of-Scope Request

```text
Can you order a pizza for me?
```

The assistant should refuse requests outside the supported library service domain.

## 10. Business Rules

The application enforces the following business rules:

- Only active members can create reservations.
- A member can hold a maximum of three active reservations.
- Outstanding fines exceeding INR 200 prevent new reservations.
- A book must have an available copy before reservation.
- Duplicate active reservations are prohibited.
- Members can only cancel their own reservations.
- Reservation and cancellation require explicit customer confirmation.
- Personalised preferences and inquiry memory require customer consent.

Transaction operations are validated before execution, and idempotency mechanisms help prevent duplicate database modifications.

## 11. Unreliable Backend Challenge

The assigned variant requires the application to handle approximately 20% random backend failures.

The implemented reliability mechanism includes:

- Random pre-execution failure simulation with a probability of 0.20.
- A maximum of three execution attempts.
- A 100-millisecond retry delay.
- Independent circuit breakers for individual backend tools.
- Blocking further attempts after three consecutive failures.
- Graceful failure handling and customer-facing error responses.
- Protection of trusted transaction confirmation and decline operations.
- Avoidance of automatic replay when the outcome of an actual write is uncertain.

These mechanisms improve backend reliability while maintaining transactional consistency.

## 12. Automated Testing

Execute the complete automated test suite from the project root:

```bash
python -m pytest -q
```

Ensure that the dataset restoration script has been executed before running the tests:

```bash
python download_dataset.py
```

### Data Integrity Tests

```bash
python -m pytest tests/test_data_integrity.py -v
```

The data integrity tests cover baseline validation, checksums, foreign-key consistency and invalid data conditions.

### Baseline Agent Tests

```bash
python -m pytest tests/test_baseline_agent.py -v
```

### Memory Tests

```bash
python -m pytest tests/test_memory.py -v
```

### Reliability Tests

```bash
python -m pytest tests/test_reliability.py -v
```

The automated tests cover:

- Data integrity and database relationships.
- Backend tool execution.
- Structured tool argument validation.
- Reservation and cancellation workflows.
- Explicit customer confirmation.
- Session management.
- Persistent memory and consent.
- Preference updates and memory deletion.
- Backend failures and retry behaviour.
- Circuit breaker behaviour.
- Transaction safety and idempotency.
- Baseline and ReAct agent behaviour.

Some live evaluation scenarios require a valid Gemini API key and sufficient API quota.

## 13. Evaluation

The `evaluation/` directory contains the test catalogue, test fixtures and experimental evaluation scripts.

### Baseline versus ReAct Comparison

```bash
python -m evaluation.compare_agents --live
```

### Prompting Evaluation

```bash
python -m evaluation.evaluate_prompting
```

The prompting evaluation compares different prompt configurations, structured output validity, correctness, latency and token consumption.

### Reliability Evaluation

```bash
python -m evaluation.evaluate_reliability
```

The reliability evaluation covers transient failures, retry exhaustion, circuit breaker behaviour, transaction safety and simulated backend success rates.

### Model Comparison and Optimisation

```bash
python -m evaluation.evaluate_models
```

The model evaluation compares model configurations and optimised execution paths in terms of correctness, latency, LLM calls and token consumption.

### Memory Evaluation

The memory evaluation is organised into multiple phases using the same persistent evaluation database.

Phase 1:

```bash
python -m evaluation.evaluate_memory 1 --db data/memory_evaluation_v2.db
```

Phase 2:

```bash
python -m evaluation.evaluate_memory 2 --db data/memory_evaluation_v2.db
```

Phase 3:

```bash
python -m evaluation.evaluate_memory 3 --db data/memory_evaluation_v2.db
```

Phase 4:

```bash
python -m evaluation.evaluate_memory 4 --db data/memory_evaluation_v2.db
```

Execute the phases sequentially without deleting or reinitialising the evaluation database between phases.

For reproducing the dated cross-session experiment, execute the phases in separate program executions on the intended dates.

### Live Conversational Evaluation

```bash
python -m evaluation.final_evaluation --live
```

Live LLM evaluation results may vary depending on model availability, API quota and model response variability.

## 14. Experimental Results

The following results were recorded during the original project evaluation using the complete book catalogue.

### Baseline versus ReAct

| Metric                |     Baseline |        ReAct |
| --------------------- | -----------: | -----------: |
| Successful scenarios  |          2/5 |          5/5 |
| Observed success rate |          40% |         100% |
| Mean latency          | 2.39 seconds | 5.15 seconds |
| LLM calls             |            4 |            9 |
| Tool calls            |            3 |            9 |
| Recorded tokens       |        6,575 |       21,197 |

The baseline token records are incomplete due to an API failure.

The results demonstrate the benefit of iterative reasoning for dependent multi-step requests on the selected evaluation scenarios, with increased latency and token consumption.

### Reliability Evaluation

| Metric                          | Observed Result |
| ------------------------------- | --------------: |
| Target random failure rate      |             20% |
| Observed random failure rate    |          19.74% |
| Success without retries         |           80.2% |
| Success with bounded retries    |           99.2% |
| Relative failure rate reduction |          95.96% |
| Reliability evaluation cases    |      8/8 passed |
| Targeted reliability unit tests |    17/17 passed |

These results represent controlled backend reliability simulations and do not constitute a production availability guarantee.

### Model and Cost Optimisation

| Metric                 |      Original |     Optimised |
| ---------------------- | ------------: | ------------: |
| Successful scenarios   |           3/3 |           3/3 |
| Mean latency           | 2.286 seconds | 1.198 seconds |
| Recorded tokens        |        16,030 |         7,042 |
| LLM calls              |             7 |             3 |
| Projected monthly cost |     USD 57.73 |     USD 25.75 |

Observed optimisation improvements:

- Token reduction: 56.07%.
- Latency reduction: 47.57%.
- LLM call reduction: 57.14%.
- Estimated monthly cost reduction: 55.40%.

The monthly cost projection assumes 30,000 tasks and the pricing parameters documented in the technical report. These estimates are based on experimental workloads and assumed pricing rather than actual production expenditure.

### Memory Evaluation

The memory experiments evaluate:

- Consent-based information storage.
- Persistent customer preferences.
- Inquiry history retrieval.
- Memory retention across sessions and program restarts.
- Context-window and structured-state strategies.
- Relevance-based and recency-based retrieval.
- Context budget management.
- Preference modification.
- Customer-requested memory deletion.

Detailed observed results, available evidence and limitations are documented in the technical report.

### Overall Evaluation Coverage

The test catalogue contains 55 specified scenarios covering:

| Category                | Number of Cases |
| ----------------------- | --------------: |
| Basic requests          |               8 |
| Missing information     |               5 |
| Multi-intent requests   |               4 |
| Out-of-scope requests   |               3 |
| Multi-step transactions |               6 |
| Business rules          |               8 |
| Memory and privacy      |              13 |
| Reliability             |               8 |
| **Total**               |          **55** |

Of the 34 reviewed live conversational scenarios:

- 18 were fully passed.
- 7 were partially verified.
- 9 failed.

The reliability and memory subsystem experiments were evaluated separately.

The total test catalogue size should not be interpreted as the number of successfully completed live conversational tests.

## 15. Execution Logs and Evidence

The `logs/` directory contains original experimental execution evidence, including:

- Agent lifecycle execution.
- Baseline versus ReAct comparison.
- Prompting strategy evaluation.
- Model comparison and optimisation.
- Cost projections.
- Backend reliability evaluation.
- Automated test results.
- Live conversational evaluation.

The consolidated conversational results are available in:

```text
all_case_results.txt
```

The test plan and supporting documentation are available in:

```text
docs/
```

The evaluation test catalogue and fixtures are available in:

```text
evaluation/test_cases.json
evaluation/test_fixtures.json
evaluation/baseline_manifest.json
```

The technical report contains references to experimental results, execution evidence and screenshots.

Historical execution logs have been retained without modification. The dataset restoration mechanism introduced for the LMS submission does not alter the original experimental results.

## 16. Data Privacy and Security

ServiceMate implements the following privacy and transaction safety mechanisms:

- Member-scoped backend operations.
- Trusted member and session identifier injection.
- Tool argument validation.
- Explicit customer confirmation before database modifications.
- Consent-based memory storage.
- Customer preference modification.
- Customer-requested memory deletion.
- Persistent conversation recovery.
- Protection against unintended and duplicate transactions.
- Environment-based API credential management.

The application uses synthetic customer identities and operational records for academic demonstration.

API credentials are not included in the submission repository. Evaluators must configure their own API key using the provided `.env.example` template.

Production-grade authentication and authorisation are outside the scope of this academic prototype.

## 17. Known Limitations

- External LLM API failures and quota restrictions can affect conversational responses.
- Complex multi-intent requests may not always be fully resolved.
- Some catalogue records contain incomplete or inconsistent metadata.
- Memory context budgeting primarily uses serialised byte size rather than exact model token counts.
- The backend reliability mechanism uses controlled failure simulation.
- Circuit breaker behaviour is implemented within the scope of the academic prototype.
- Selected live evaluation scenarios require additional record-level verification.
- The system does not implement production-grade authentication.
- Experimental results are based on limited controlled workloads and should not be generalised to all production scenarios.
- Internet connectivity is required to restore the complete catalogue when using the lightweight LMS submission archive.
- Catalogue restoration depends on the availability of the tagged GitHub repository.

## 18. Future Enhancements

Potential improvements for production deployment include:

- Integration with real library management systems.
- PostgreSQL-based scalable persistence.
- Secure authentication and role-based access control.
- Containerised deployment and horizontal scaling.
- Distributed session management.
- Exponential backoff and automated circuit breaker recovery.
- LLM fallback mechanisms.
- Semantic book search and enhanced recommendations.
- Improved multi-intent orchestration.
- Token-based memory budgeting.
- More advanced personalisation and relevance-based retrieval.
- Real-time observability and performance monitoring.
- Automated regression, load and security testing.
- Continuous integration and deployment pipelines.
- Production-grade data governance and privacy controls.

These improvements would support the transition from an academic prototype to a scalable and reliable conversational service platform.

## 19. AI Assistance Acknowledgement

Generative AI tools, including ChatGPT, were used to assist with architectural discussions, code generation and refinement, debugging, test design, experimental analysis and technical documentation.

Reported experimental measurements are derived from executed project evaluations.

Individual contributions and supporting GitHub commit evidence are documented in the technical report.

## 20. Submission Information

### GitHub Repository

https://github.com/muskaanmittal/ServiceMate-Group126

### Submission Tag

`assignment-1`

### Tagged Repository

https://github.com/muskaanmittal/ServiceMate-Group126/tree/assignment-1

### LMS Submission Filename

`2025aa05875_V19_MP1.zip`

### Submission Packaging Note

The lightweight LMS submission archive contains the technical report, application source code, automated tests, evaluation scripts, test fixtures, synthetic operational data, execution logs and setup documentation.

Due to the LMS upload limit of 10 MB, only the large processed book catalogue has been excluded from the LMS archive.

The complete catalogue remains available in the tagged GitHub repository.

To restore the original catalogue and verify all baseline checksums, execute:

```bash
python download_dataset.py
```

Then verify the restored baseline:

```bash
python -m pytest tests/test_data_integrity.py -v
```

The restoration mechanism preserves the original dataset records and expected baseline checksums, ensuring reproducibility without reducing the catalogue size or altering the original experimental results.

The technical report includes the architectural design, experimental results, evidence appendices, contribution matrix and institutional demonstration video link.

---

**ServiceMate — Group 126**

Developed for academic purposes as part of the BITS Pilani WILP M.Tech Artificial Intelligence and Machine Learning programme.

Course: AIMLCZG521 — Conversational AI

Variant V19 — Library Services — Unreliable Back-end.
