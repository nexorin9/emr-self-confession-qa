# EMR Self-Confession QA Reporter

**EMR Self-Confession QA Reporter** — A quality control tool that lets electronic medical records "speak for themselves"

*When the medical record self-reports: where it confuses itself, where it contradicts itself, where it's uncertain*

---

## Background and Pain Points

Electronic medical record (EMR) quality control is an important part of hospital management. Traditional quality control methods typically rely on:

- **Rule engines**: Hard checks (time inversion, missing required fields, logical conflicts, etc.)
- **Manual sampling**: Time-consuming with limited coverage
- **Template matching**: Can only detect known types of problems

However, **soft issues** (such as contradictions in diagnosis changes, inconsistent wording, vague descriptions, etc.) are often difficult to detect by traditional methods. While these issues don't directly trigger rule alarms, they may reflect:

- Unclear clinical reasoning
- Non-standardized medical record documentation
- Potential medical dispute risks

**This tool's positioning**: As a supplement to traditional quality control, with the role of "coordinator, explainer, and clarifier," using LLM to let EMRs "self-report" their confusion, contradictions, and uncertainties in the first person, helping quality control personnel discover soft issues that rule engines cannot capture.

> **Design Philosophy**: Not "AI declares you guilty," but "the medical record self-reports its confusion, quality control personnel assist in judgment"

### Core Features

- **Self-confession quality control**: LLM generates medical record "self-statements" to discover uncertainties that traditional rules cannot capture
- **Rule engine backup**: Hard quality issues (time inversion, logical conflicts) are first detected by deterministic rules
- **Multi-dimensional reports**: Confusion points, contradictions, and uncertainties presented in categories
- **Hybrid tech stack**: Python (data processing + LLM) + TypeScript/Node.js (CLI)
- **Chinese B-end style**: Aligned with domestic hospital IT and quality control department usage habits

### Technical Architecture

#### Data Flow Architecture (ASCII)

```
Input Data (EMR Modification History JSONL)
    ↓
Data Loader (loader.py)
    ↓
Semantic Node Extractor (extractor.py)
    ↓
    ├→ Rule Engine Backup (rule_engine.py) → Hard Issues
    └→ LLM Self-Confession Generator (llm_generator.py) → Soft Issues
    ↓
Report Generator (reporter.py)
    ↓
Output (Markdown / JSON / HTML / PDF Report)
```

#### Module Relationship Diagram (Mermaid)

```mermaid
flowchart TB
    subgraph Input["Input Layer"]
        A[EMR Modification History JSONL]
    end

    subgraph Process["Processing Layer"]
        B[Data Loader<br/>loader.py]
        C[Semantic Node Extractor<br/>extractor.py]
        D[Rule Engine<br/>rule_engine.py]
        E[LLM Self-Confession Generator<br/>llm_generator.py]
        F[Report Generator<br/>reporter.py]
    end

    subgraph Output["Output Layer"]
        G[Markdown Report]
        H[JSON Report]
        I[HTML Report]
        J[PDF Report]
    end

    A --> B
    B --> C
    C --> D
    C --> E
    D --> F
    E --> F
    F --> G
    F --> H
    F --> I
    F --> J

    style D fill:#ffcccc
    style E fill:#ccffcc
```

#### Core Module Description

| Module | File | Function |
|--------|------|----------|
| Data Models | `src/models.py` | Define data structures for EMR records, modification history, semantic nodes, self-confession reports |
| Data Loader | `src/loader.py` | Read EMR modification history in JSONL format, support batch loading |
| Semantic Node Extractor | `src/extractor.py` | Extract diagnosis, medication, surgery, time and other semantic nodes from modification history |
| Rule Engine | `src/rule_engine.py` | Detect hard issues (time inversion, logical conflicts, missing key fields) |
| LLM Generator | `src/llm_generator.py` | Call LLM API to generate medical record "self-confession" content |
| Report Generator | `src/reporter.py` | Integrate rule engine and LLM results to generate readable reports |
| CLI Entry | `src/cli.py` / `cli/src/index.ts` | Command-line interaction interface |

#### Tech Stack

- **Python**: Data processing, LLM calls, rule engine, API service
- **TypeScript/Node.js**: Cross-platform CLI interface
- **Pydantic**: Data validation
- **OpenAI / Anthropic**: LLM-driven self-confession generation

### Installation

#### Prerequisites

- Python 3.10+
- Node.js 18+ (for CLI)
- LLM API key (OpenAI or Anthropic)

#### Python Dependencies

```bash
# Clone the project
cd emr-self-confession-qa

# Install Python dependencies (development mode)
pip install -e .

# Or install runtime dependencies only
pip install openai anthropic pydantic python-dotenv tqdm rich
```

#### Node.js CLI

```bash
# Enter CLI directory
cd cli

# Install dependencies
npm install

# Compile TypeScript
npm run build
```

### Quick Start

#### 1. Configure Environment Variables

```bash
# Copy environment variable template
cp .env.example .env

# Edit .env, fill in your API Key
nano .env
```

`.env` file example:

```env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-xxxxx
OPENAI_MODEL=gpt-4o-mini
MAX_CONCURRENT=3
LOG_LEVEL=INFO
```

#### 2. Prepare Data

EMR modification history data should be in JSONL format, one EMR record per line:

```json
{"emr_id": "EMR20240115001", "patient_id": "P001", "admission_time": "2024-01-15T08:30:00", "department": "Cardiology", "modifications": [...]}
```

Sample data is located at `data/sample_emr_history.jsonl`, containing 5 desensitized EMRs.

#### 3. Run Analysis

**Python CLI**

```bash
# Single EMR analysis (Markdown output)
python -m src.cli --input data/sample_emr_history.jsonl --output report.md

# JSON format output
python -m src.cli --input data/sample_emr_history.jsonl --format json --output report.json

# Export to HTML format (requires: pip install markdown)
python -m src.cli --input data/sample_emr_history.jsonl --export html --output report.html

# Export to PDF format (requires: pip install weasyprint markdown)
python -m src.cli --input data/sample_emr_history.jsonl --export pdf --output report.pdf

# Specify analysis depth
python -m src.cli --input data/sample_emr_history.jsonl --style all

# DRY-RUN mode (no API calls, only generate prompts)
python -m src.cli --input data/sample_emr_history.jsonl --dry-run
```

**Node.js CLI**

```bash
# Analyze EMR
node dist/index.js analyze --input data/sample_emr_history.jsonl --output ./reports

# Generate batch reports
node dist/index.js report --input data/sample_emr_history.jsonl --output ./reports

# Specify output format
node dist/index.js report --input data/sample_emr_history.jsonl --format json --output ./reports

# Show detailed debug info
node dist/index.js analyze --input data/sample_emr_history.jsonl --verbose
```

#### FastAPI Web Service

```bash
# Enter api directory
cd api

# Install API dependencies
pip install -r requirements.txt

# Start API service (default port 8000)
uvicorn main:app --reload --host 0.0.0.0 --port 8000

# Or run directly with Python
python main.py
```

**API Documentation** (access after starting service):
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

**API Call Example**:

```bash
# Health check
curl http://localhost:8000/health

# Analyze EMR
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "record": {
      "record_id": "EMR20240115001",
      "patient_id": "P001",
      "admission_time": "2024-01-15T08:30:00",
      "department": "Cardiology",
      "diagnosis_list": ["Coronary atherosclerotic heart disease"],
      "modification_history": [
        {
          "version": 1,
          "timestamp": "2024-01-15T09:00:00",
          "modifier": "Zhang San",
          "content": "Create EMR",
          "modification_type": "create"
        }
      ]
    },
    "provider": "openai",
    "model": "gpt-4o-mini"
  }'
```

### Environment Configuration

Create a `.env` file:

```env
OPENAI_API_KEY=your_api_key_here
# Or use Claude
ANTHROPIC_API_KEY=your_api_key_here
LLM_PROVIDER=openai  # or anthropic
```

### Sample Output

#### EMR Self-Confession Report Example

The following is a complete report excerpt generated from sample data `data/sample_emr_history.jsonl`:

**EMR20240115001 Report (Cardiology)**:

```markdown
# EMR Number: EMR20240115001

_Report Generated: 2026-04-01 20:58:01_

## My Confusion

**Confusion Point 1** (Confidence: 30%)
_Associated Node: Admission Record: Chief Complaint 'Chest tightness and palpitations for 3 days', Present Illness 'Chest tightness without obvious cause 3 days ago, accompanied by palpitations, no chest pain'_
> [DRY-RUN MODE] This is a simulated self-confession output. With a real API key configured, actual LLM self-confession content will be generated.

**Confusion Point 2** (Confidence: 30%)
_Associated Node: Modified Past History: Added 'Denies diabetes history', added 'Father has coronary heart disease history'_
> [DRY-RUN MODE] This is a simulated self-confession output...

**Confusion Point 3** (Confidence: 30%)
_Associated Node: First Course Record: Diagnosis 'Coronary atherosclerotic heart disease Unstable angina Cardiac function Level II'_
> [DRY-RUN MODE] This is a simulated self-confession output...

**Confusion Point 4** (Confidence: 30%)
_Associated Node: Modified Diagnosis: 'Unstable angina' changed to 'Acute coronary syndrome', added 'cardiac enlargement' description_
> [DRY-RUN MODE] This is a simulated self-confession output...

**Confusion Point 5** (Confidence: 30%)
_Associated Node: Admission Record: Chief Complaint 'Chest tightness and palpitations for 3 days', Present Illness..._
> [DRY-RUN MODE] This is a simulated self-confession output...

## Rule Engine Detection Results

The following issues were automatically detected by the rule engine:

- [Missing Key Field] Diagnosis list is empty
```

> **Note**: Due to DRY-RUN mode, LLM self-confession content is simulated output. With a real API key configured, actual LLM self-confession content will be generated.

#### Sample Data Description

`data/sample_emr_history.jsonl` contains 5 desensitized EMRs covering the following scenarios:

| EMR Number | Department | Characteristics |
|-------------|------------|-----------------|
| EMR20240115001 | Cardiology | Diagnosis modification (Unstable angina → Acute coronary syndrome) |
| EMR20240116002 | Endocrinology | Medication adjustment (insulin dosage correction, hypoglycemic events) |
| EMR20240118003 | Neurology | Time correction (admission time correction, course time clerical errors) |
| EMR20240120004 | Respiratory | Rush documentation (added 1/24 course record) |
| EMR20240122005 | Gastroenterology | Blood transfusion cancellation, diagnosis correction (Gastric ulcer? → Benign gastric angle ulcer) |

Full sample reports are located in the `output_sample/` directory.

### Applicable Scenarios

| Scenario | Description |
|----------|-------------|
| **Quality Control Department** | Discover soft issues that traditional rules cannot capture (inconsistent diagnosis descriptions, unclear modification logic, etc.) |
| **IT Department** | EMR modification history traceability and analysis, generate visualization reports |
| **Medical Insurance Office** | Identify possible over-treatment or under-treatment traces |
| **Grade Review Preparation** | Systematic self-inspection of EMR quality, generate rectification checklist |
| **Teaching and Training** | Used as反面教材 for medical record writing standards |

### Project Structure

```
emr-self-confession-qa/
├── src/                        # Python source code
│   ├── __init__.py
│   ├── models.py               # Data models (Pydantic)
│   ├── loader.py               # Data loader (JSONL)
│   ├── extractor.py            # Semantic node extractor
│   ├── rule_engine.py          # Rule engine (hard issue detection)
│   ├── llm_generator.py        # LLM self-confession generator
│   ├── reporter.py             # Report generator
│   ├── cli.py                  # Python CLI entry
│   ├── cli_client.py           # CLI invocation wrapper
│   └── prompts/                # Prompt templates
│       ├── __init__.py
│       └── self_confession_prompt.py
├── api/                        # FastAPI Web service
│   ├── __init__.py
│   ├── main.py                 # API main entry
│   └── requirements.txt        # API dependencies
├── cli/                        # TypeScript/Node.js CLI
│   ├── src/
│   │   ├── index.ts            # Main entry
│   │   ├── commands/           # Subcommands
│   │   │   ├── analyze.ts      # Analyze command
│   │   │   └── report.ts       # Report command
│   │   └── utils/              # Utility functions
│   │       └── file.ts
│   ├── README.md               # CLI usage instructions
│   ├── package.json
│   └── tsconfig.json
├── data/                       # Sample data
│   ├── sample_emr_history.jsonl # 5 desensitized EMRs
│   └── README.md
├── output_sample/               # Sample output (test results)
├── tests/                      # Tests
│   ├── test_models.py
│   ├── test_extractor.py
│   ├── test_rule_engine.py
│   ├── test_reporter.py
│   ├── test_llm_generator.py
│   └── test_integration.py
├── .env.example                # Environment variable template
├── .gitignore
├── pyproject.toml
├── Makefile
└── README.md
```

### Notes

- The self-confession content generated by this tool is LLM inference, **for reference only**, and cannot replace human judgment
- Please ensure you have obtained relevant data usage authorization before use
- It is recommended to comprehensively analyze by combining rule engine results and LLM self-confessions
- DRY-RUN mode can verify the process without consuming API quotas

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
