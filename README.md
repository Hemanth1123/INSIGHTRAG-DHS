# 📊 InsightRAG — AI-Powered Data Analytics Platform

**Explore. Analyze. Visualize. Understand.**

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-Frontend-61DAFB?logo=react)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi)
![Pandas](https://img.shields.io/badge/Pandas-Analytics-150458?logo=pandas)
![Qdrant](https://img.shields.io/badge/Qdrant-Vector_Database-red)
![Plotly](https://img.shields.io/badge/Plotly-Visualization-3F4F75?logo=plotly)
![Gemini](https://img.shields.io/badge/Gemini-Artificial_Intelligence-4285F4)
![Redis](https://img.shields.io/badge/Redis-Caching-DC382D?logo=redis)

**Developed by Nandyala Hemanth Kumar Reddy**

---

## 📖 About the Project

InsightRAG is a full-stack AI-powered data analytics platform that I developed to simplify the process of exploring, analyzing, and understanding complex datasets.

The idea behind this project is to combine traditional data analytics, business intelligence, and artificial intelligence into a single interactive workspace.

Instead of switching between multiple tools or manually writing Python code for every analytical task, users can upload datasets, perform automated Exploratory Data Analysis (EDA), create custom visualizations, connect multiple datasets, and interact with their data using natural language.

InsightRAG combines Retrieval-Augmented Generation (RAG) with deterministic analytical execution to provide meaningful, dataset-grounded insights.

My primary focus while developing this project was analytical accuracy, conversational memory, performance optimization, interactive visualization, and user experience.

---

## 🎯 Project Objectives

- Simplify data analysis for technical and non-technical users.
- Automate repetitive data preprocessing and exploratory analysis.
- Enable natural language interaction with structured datasets.
- Generate accurate numerical answers using deterministic computations.
- Provide interactive visualization capabilities similar to business intelligence tools.
- Maintain conversational context across analytical questions.
- Reduce unnecessary LLM calls and improve response times.
- Make analytical results transparent through execution evidence.

---

## ✨ Key Features

| Feature | Description |
|---|---|
| Automated EDA | Automatically analyze dataset characteristics and statistical patterns |
| Insight RAG | Natural language interaction with uploaded datasets |
| Visual Studio | Create custom graphs using selected rows and columns |
| 73 Visualization Variants | Statistical, business, geographical and advanced charts |
| Multi-Dataset Analysis | Connect related datasets through configurable joins |
| Conversation Memory | Retain previous questions, filters and analytical context |
| Interactive Dashboards | Create, customize and save analytical dashboards |
| Calculation Evidence | Inspect operations, filters, aggregations and source records |
| Real-Time Streaming | Receive AI responses progressively |
| Export System | Export charts and calculated data in multiple formats |
| Intelligent Chart Recommendations | Recommend charts based on dataset characteristics |
| Performance Optimization | Cached calculations, lazy loading and efficient data processing |
| Modern UI/UX | Responsive interface with light and dark themes |

---

## 🧠 Insight RAG

One of the main components of this project is the Insight RAG engine.

Unlike a conventional document-based chatbot, InsightRAG combines semantic retrieval with structured data analysis.

For supported numerical questions, the system performs actual calculations using Pandas rather than relying entirely on an LLM to generate numerical answers.

### Analytical workflow

1. Receive the user's natural language question.
2. Identify the relevant dataset and columns.
3. Retrieve relevant schema and contextual information.
4. Resolve the analytical operation.
5. Execute supported calculations using Pandas.
6. Attach calculation evidence and verification status.
7. Return the analytical result.

Qualitative questions use retrieved context and AI-generated explanations. Unsupported or ambiguous calculations require clarification rather than fabricated numerical results.

### Example questions

- Which department has the highest average salary?
- What is the relationship between salary and employee satisfaction?
- Compare average revenue across different regions.
- Which numerical features have the strongest correlation?
- Identify missing values and potential outliers.
- What are the major patterns present in this dataset?
- Count employees using the same filters as my previous question.

---

## 📊 Visual Studio — Interactive Visualization Builder

I developed Visual Studio to give users greater control over how they explore and visualize their datasets.

The visualization builder allows users to create custom charts without writing code or making unnecessary LLM API calls.

### Visualization capabilities

- Select single or multiple datasets.
- Create relationships between datasets.
- Configure up to eight dataset joins.
- Select specific rows and columns.
- Drag and drop fields into visualization bindings.
- Configure grouping and aggregation.
- Apply numerical, categorical and date filters.
- Customize chart appearance.
- Generate interactive visualization previews.
- Inspect the underlying calculation evidence.
- Add visualizations to custom dashboards.

### Supported visualizations

InsightRAG includes 73 visualization variants across eight major categories.

| Category | Example visualizations |
|---|---|
| Comparison | Bar, grouped bar, stacked bar and horizontal bar charts |
| Distribution | Histogram, box plot, violin plot and density plot |
| Relationships | Scatter plot, bubble chart and correlation heatmap |
| Time Series | Line chart, area chart and forecasting |
| Business Analytics | Waterfall, funnel, Sankey, treemap and radar charts |
| Geographical | Geographical scatter and choropleth maps |
| Model Diagnostics | ROC curve, confusion matrix and SHAP visualizations |
| Advanced | 3D visualizations and parallel coordinates |

Model diagnostic charts require appropriate measurements in the uploaded dataset. Forecasts currently use linear projections.

---

## 🔗 Multi-Dataset Analysis

InsightRAG supports working with multiple related datasets within the same analytical workspace.

Users can establish relationships between datasets using matching columns and perform analysis on the resulting data model.

The system validates join relationships and requires explicit consent for supported row-expanding joins to reduce unintended duplication.

Original uploaded datasets remain unchanged during analysis.

---

## 📈 Interactive Dashboard

The dashboard provides a centralized environment for monitoring and exploring analytical results.

Features include:

- Up to 64 visualizations per dashboard.
- Draggable and resizable chart layouts.
- Shared dashboard filters.
- Cross-chart filtering.
- Interactive chart tooltips.
- Fullscreen visualizations.
- Saved dashboard configurations.
- Dataset-level and chart-level analysis.

### Export formats

| Format | Supported |
|---|---|
| PNG | Yes |
| SVG | Yes |
| PDF | Yes |
| CSV | Yes |
| Excel | Yes |
| Interactive HTML | Yes |
| JSON configuration | Yes |

---

## 🔍 Automated Exploratory Data Analysis

The EDA engine helps users understand the structure, quality and statistical characteristics of uploaded datasets.

The analysis includes:

- Dataset overview and dimensions.
- Missing value analysis.
- Duplicate detection.
- Descriptive statistics.
- Numerical and categorical feature analysis.
- Constant feature detection.
- High-cardinality feature detection.
- Correlation analysis.
- Feature distributions.
- Outlier detection.
- Target feature analysis where available.
- AI-powered interpretation of analytical results.

---

## 🧠 Conversational Memory

I implemented a persistent conversation memory system to improve contextual understanding during extended analytical conversations.

The system maintains recent messages, previous analytical operations, selected datasets, filters and historical outcomes.

For example:

**User:** What is the average revenue by region?

**User:** What about North?

**User:** Count the records using the same filters.

The system uses the previous analytical context to resolve supported follow-up questions without requiring the user to repeat the complete instruction.

Conversation records are scoped to individual workspaces. The default retention period is 30 days of inactivity, with up to 100 retained turns.

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    A[User] --> B[React Analytics Workspace]
    B --> C[FastAPI Backend]

    C --> D[Dataset Management]
    C --> E[Automated EDA]
    C --> F[Insight RAG]
    C --> G[Visual Studio]

    D --> H[Parquet Storage]
    E --> I[Pandas and NumPy]
    G --> I

    F --> J[Context and Schema Retrieval]
    J --> K[Qdrant Vector Database]
    J --> L[Analytical Execution]
    J --> M[Gemini or OpenRouter]

    L --> I
    L --> N[Calculation Evidence]

    F --> O[Conversation Memory]
    O --> P[SQLite or Redis]

    N --> Q[Analytical Results]
    M --> Q
    I --> Q

    Q --> R[Interactive Dashboard]
    R --> S[Visualization and Export]
```

---

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Frontend | React, Tailwind CSS, Vite |
| UI Components | Lucide Icons, Motion, Inter |
| Backend | Python, FastAPI, Uvicorn |
| Data Processing | Pandas, NumPy |
| Visualization | Plotly, Matplotlib, Seaborn |
| Artificial Intelligence | Gemini AI, OpenRouter |
| Semantic Retrieval | Qdrant, Sentence Embeddings |
| Storage | Parquet, SQLite |
| Caching | Redis, Upstash Redis |
| Export | jsPDF, openpyxl |
| Testing | Pytest, Browser Integration Tests |
| Version Control | Git, GitHub |

---

## ⚡ Performance Optimization

Performance was an important consideration during the development of InsightRAG.

The application implements:

- Deterministic analytical execution for supported numerical queries.
- Cached dataset frames and analytical results.
- Reduced unnecessary LLM calls.
- Persistent conversation state.
- Asynchronous contextual retrieval.
- Streaming AI responses.
- Lazy loading of visualization libraries.
- Virtualized dataset previews.
- Debounced filtering.
- Dataset fingerprinting to avoid repeated processing.

Manual visualization, filtering, joining and export operations use zero LLM calls.

### Before and after optimization

| Analytical Operation | Before | After |
|---|---:|---:|
| Average revenue by region | 352 ms | 35 ms |
| Contextual follow-up query | 579 ms | 53 ms |
| Total revenue | 355 ms | 39 ms |
| Repeated total revenue query | 357 ms | 21 ms |

### Visualization benchmarks

| Operation | Median latency | P95 latency |
|---|---:|---:|
| New filtered calculation | 26 ms | 40 ms |
| Repeated chart query | 10 ms | 17 ms |
| Dataset preview | 12 ms | 18 ms |
| Cached chat calculation | 29 ms | 36 ms |
| Uncached chat calculation | 59 ms | 82 ms |

These benchmarks were recorded using a synthetic 100,000-row dataset in a local testing environment with SQLite and Parquet.

Actual performance depends on hardware, dataset complexity, hosting infrastructure and external AI providers.

The complex-query latency target remains unverified under sustained live-provider load.

---

## 🧪 Testing and Verification

The recorded development tests include:

- 129 passing backend tests.
- Browser rendering of all 73 visualization variants.
- Multi-dataset import and join testing.
- Column and row selection testing.
- Filtering and aggregation testing.
- Dashboard persistence testing.
- Conversation memory testing.
- Cross-chart interaction testing.
- Workspace isolation testing.
- Verification of all seven export formats.
- Responsive interface testing.

---

## 📂 Project Structure

```text
InsightRAG/
│
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   ├── components/
│   │   ├── context/
│   │   ├── pages/
│   │   ├── utils/
│   │   ├── App.jsx
│   │   └── index.css
│   ├── package.json
│   └── package-lock.json
│
├── backend/
│   ├── app/
│   │   ├── models/
│   │   ├── routers/
│   │   ├── services/
│   │   ├── config.py
│   │   └── main.py
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── benchmark_chat.py
│   └── test_visual_studio.py
│
├── .env.example
├── run.bat
└── README.md
```

---

## 🚀 Getting Started

### Prerequisites

- Python 3.11 or above
- Node.js
- npm
- Git
- AI provider API key for AI-powered features

### Installation — Windows

Open PowerShell inside the project directory.

```powershell
python -m venv venv

.\venv\Scripts\python.exe -m pip install -r backend\requirements.txt

npm.cmd --prefix frontend ci

if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
}
```

### Environment configuration

Configure the required values using the `.env.example` file.

The application supports configuration for:

- Gemini API
- OpenRouter API
- Qdrant
- Upstash Redis
- Dataset storage
- Server configuration
- Conversation memory
- Model selection

Never commit actual API keys or private credentials to GitHub.

### Run the application

```powershell
.\run.bat
```

Open the application at:

http://localhost:5173

### Run tests

```powershell
.\venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt

Push-Location backend

..\venv\Scripts\python.exe -m pytest -q

..\venv\Scripts\python.exe benchmark_chat.py

Pop-Location

npm.cmd --prefix frontend run build
```

---

## 📸 Application Screenshots

Screenshots to be added:

- Dataset import workspace
- Automated EDA dashboard
- Insight RAG conversational interface
- Visual Studio chart builder
- Multi-dataset relationship manager
- Interactive custom dashboards
- Calculation evidence panel

---

## 🔐 Data Privacy and Security

InsightRAG uses workspace-scoped dataset access, conversation records and cached analytical results.

The application preserves original uploaded datasets and performs analytical operations without modifying the source files.

API keys and credentials are managed through environment variables.

Browser workspaces are currently anonymous and do not automatically synchronize across devices.

---

## ⚠️ Current Limitations

- Complex analytical operations depend on the capabilities of the current query execution engine.
- External AI provider latency can affect qualitative responses.
- Advanced visualizations require compatible dataset fields.
- Model diagnostic charts require existing model measurements.
- Geographical visualizations may require external map assets.
- Statistical relationships do not independently establish causation.
- Production-scale distributed performance requires further benchmarking.

---

## 🔮 Future Enhancements

I plan to continue improving InsightRAG with:

- Advanced autonomous analytical agents.
- More sophisticated semantic query verification.
- Predictive analytics and AutoML integration.
- Advanced time-series forecasting.
- Automated business intelligence reports.
- Dataset version management.
- Full user authentication and cross-device synchronization.
- Collaborative analytics workspaces.
- Cloud deployment and distributed processing.
- Expanded analytical query coverage.

---

## 💡 What I Learned

Developing InsightRAG helped me gain practical experience in:

- Full-stack application development.
- Artificial Intelligence and Large Language Models.
- Retrieval-Augmented Generation.
- Data science and statistical analysis.
- Vector database integration.
- Conversational memory architecture.
- Interactive data visualization.
- API development and integration.
- Performance optimization.
- Software testing and system design.

This project represents my interest in building intelligent applications that solve practical data analysis problems.

---

## 🤝 Contributing

Suggestions, feedback, bug reports and contributions are welcome.

If you would like to contribute, fork the repository, create a feature branch, commit your changes and submit a pull request.

---

## 👨‍💻 Developer

**Nandyala Hemanth Kumar Reddy**

Developer of InsightRAG

Interested in Artificial Intelligence, Machine Learning, Data Analytics, Generative AI and Full-Stack Development.

---

## ⭐ Support

If you find this project interesting or useful, consider giving the repository a star.

Your feedback and suggestions are always welcome.

---

**InsightRAG**

*Turning raw data into meaningful intelligence.*

Designed and developed by Hemanth.
