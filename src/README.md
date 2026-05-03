# 📚 BookRecs — Hybrid Intelligent Book Recommendation System

A full-stack AI-powered book recommendation engine combining semantic search,
collaborative filtering, and a knowledge graph — orchestrated by a local LLM
that generates natural language explanations for every recommendation.

Built as a Master's capstone project at the University of Louisville.

---

## System Overview

BookRecs uses three retrieval tools fused by a LangChain-style agent:

| Tool | Technology | What it does |
|---|---|---|
| Semantic search | sentence-transformers + pgvector | Finds books semantically similar to a natural language query |
| Collaborative filter | TruncatedSVD (scikit-learn) | Recommends based on users with similar taste |
| Knowledge graph | NetworkX | Surfaces related books via author and co-rating relationships |

Results from all three tools are merged using weighted score fusion and passed
to a local LLM (Ollama / llama3.1:8b) which generates a natural language
explanation for each recommendation.

---

## Project Structure

```
book-recommender/
├── data/                        # BookCrossing CSV files (not committed)
│   ├── BX-Books.csv
│   ├── BX-Book-Ratings.csv
│   └── BX-Users.csv
├── src/
│   ├── pipeline/
│   │   ├── ingest.py            # Loads BookCrossing data into PostgreSQL
│   │   └── embed.py             # Generates and stores book embeddings
│   ├── recommender/
│   │   ├── agent.py             # LLM orchestration + tool fusion
│   │   ├── collaborative.py     # SVD collaborative filter
│   │   └── knowledge_graph.py   # NetworkX knowledge graph
│   └── api/
│       └── main.py              # FastAPI REST backend
├── src/frontend/
│   ├── index.html               # Onboarding UI and search interface
│   ├── styles.css               # Stylesheet
│   └── app.js                   # Frontend logic
├── .env                         # Environment variables (never commit)
├── .gitignore
└── requirements.txt
```

---

## Requirements

### System
- Windows 10/11 (64-bit)
- Python 3.13+
- PostgreSQL 18 with pgvector extension
- NVIDIA GPU with CUDA 12.8+ (recommended — CPU fallback works)
- Ollama with llama3.1:8b pulled

### Python packages
All dependencies are listed in `requirements.txt`. Install with:
```bash
pip install -r requirements.txt
```

Key packages:
- `torch` — GPU-accelerated tensor operations
- `sentence-transformers` — book embedding generation
- `faiss-cpu` — vector similarity search
- `scikit-learn` — SVD matrix factorization
- `networkx` — knowledge graph
- `psycopg2-binary` + `pgvector` — PostgreSQL with vector support
- `fastapi` + `uvicorn` — REST API server
- `openai` — Ollama-compatible client

---

## Setup Instructions

### 1 — Clone the repository
```bash
git clone https://github.com/yourusername/book-recommender.git
cd book-recommender
```

### 2 — Create and activate a virtual environment
```bash
python -m venv .venv
.venv\Scripts\activate      # Windows
source .venv/bin/activate   # macOS / Linux
```

### 3 — Install dependencies
```bash
pip install -r requirements.txt
```

### 4 — Configure environment variables
Create a `.env` file in the project root:
```bash
DB_PASSWORD=your_postgres_password
DATABASE_URL=postgresql://postgres:your_postgres_password@localhost:5432/bookrec
OPENAI_API_KEY=your_openai_key_if_using_openai  # optional if using Ollama
```

### 5 — Set up PostgreSQL
Make sure PostgreSQL 18 is running, then create the database and enable pgvector:
```powershell
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -c "CREATE DATABASE bookrec;"
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -d bookrec -c "CREATE EXTENSION IF NOT EXISTS vector;"
```

Then run the schema setup SQL found in `docs/schema.sql` via pgAdmin or psql.

### 6 — Download the BookCrossing dataset
Download `BX-CSV-Dump.zip` from:
https://grouplens.org/datasets/book-crossing/

Extract the three CSV files into the `data/` folder.

### 7 — Run the data pipeline
```bash
# Ingest books and ratings
python src/pipeline/ingest.py

# Generate and store embeddings (uses GPU if available)
python src/pipeline/embed.py
```

### 8 — Train the collaborative filter
```bash
cd src/recommender
python collaborative.py
```

### 9 — Build the knowledge graph
```bash
python knowledge_graph.py
```

### 10 — Start Ollama
Make sure Ollama is running with the required model:
```bash
ollama pull llama3.1:8b
ollama serve
```

### 11 — Start the API server
From the project root:
```bash
uvicorn src.api.main:app --reload --port 8000
```

### 12 — Open the frontend
```bash
start src/frontend/index.html
```

---

## API Reference

The API runs at `http://localhost:8000`. Interactive documentation is available
at `http://localhost:8000/docs`.

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/onboard` | Create a new user profile from onboarding data |
| POST | `/recommend` | Get book recommendations for a query |
| POST | `/event` | Log a user interaction event |
| GET | `/profile/{user_id}` | Retrieve a user's preference profile |
| GET | `/books/search?q=` | Semantic book search |

### Example — recommend request
```bash
curl -X POST http://localhost:8000/recommend \
  -H "Content-Type: application/json" \
  -d '{"query": "dark psychological thriller with an unreliable narrator", "k": 5}'
```

### Example — recommend response
```json
[
  {
    "title": "Gone Girl",
    "author": "Gillian Flynn",
    "combined_score": 0.3821,
    "sources": ["semantic", "collaborative"],
    "explanation": "This gripping psychological thriller masterfully employs
      an unreliable narrator to keep readers constantly questioning what is real..."
  }
]
```

---

## How It Works

### Cold start
New users complete a three-step onboarding flow — selecting genres, adjusting
reading style axes, and rating five seed books. This creates an explicit
preference profile stored in PostgreSQL.

### Recommendation pipeline
1. The user's query is embedded using `all-MiniLM-L6-v2`
2. Semantic search finds the top-10 most similar books via pgvector cosine similarity
3. If a user ID is present, the collaborative filter returns top-10 recommendations
   based on latent factors from the SVD model
4. If a seed book is provided, the knowledge graph returns related books via
   same-author and co-rating edges
5. Results are merged using weighted score fusion (semantic 0.4, collaborative 0.4, graph 0.2)
6. The top-k results are passed to llama3.1:8b which generates a 2-3 sentence
   explanation for each recommendation

### Profile learning
Every user interaction (save, dismiss) is logged as an event with a signal
strength. A decay-weighted recompute blends explicit and implicit signals into
a composite embedding that improves recommendations over time.

---

## Dataset

This project uses the **BookCrossing dataset** collected by Cai-Nicolas Ziegler:

> Ziegler, C.N., McNee, S.M., Konstan, J.A., Lausen, G. (2005).
> Improving Recommendation Lists Through Topic Diversification.
> WWW '05, Chiba, Japan.

The dataset contains 278,858 anonymized users, 271,379 books, and 1,149,780
ratings. This project uses a 20,000-book subset with 40,608 explicit ratings.

Book metadata is supplemented via the OpenLibrary API.

---

## Evaluation

Offline evaluation metrics on a held-out test set:

| Metric | Semantic only | Collaborative only | Hybrid |
|---|---|---|---|
| Precision@5 | — | — | — |
| Recall@5 | — | — | — |
| NDCG@10 | — | — | — |

*Fill in with your actual evaluation results before submission.*

---

## Known Limitations

- Prototype scale — 20,000 books from a dataset collected in 2004
- No live user base — collaborative filter trained on simulated BookCrossing data
- Knowledge graph limited to author and co-rating relations — no full ontology
- No authentication layer — user IDs are not protected in the prototype
- LLM explanations depend on Ollama being running locally

---

## Security Notes

- Never commit the `.env` file — it is listed in `.gitignore`
- User interaction logs are behavioral data — treat as sensitive
- LLM API calls use only book metadata and user IDs — no PII is sent

---

## License

MIT License — see `LICENSE` for details.

---

## Author

**Kyle Siegrist**
Master of Science in Computer Science
University of Louisville
