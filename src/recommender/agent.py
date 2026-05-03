import os
import psycopg2
import numpy as np
from sentence_transformers import SentenceTransformer
from dotenv import load_dotenv
from openai import OpenAI

from collaborative import recommend_for_user, load_model
from knowledge_graph import recommend_from_graph, get_book_context, load_graph

load_dotenv()
print("KEY LOADED:", os.getenv("OPENAI_API_KEY")[:20])

DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "database": "bookrec",
    "user": "postgres",
    "password": os.getenv("DB_PASSWORD")
}

client = OpenAI(
    base_url="http://localhost:11434/v1",
    api_key="ollama"
)

embedding_model = SentenceTransformer("all-MiniLM-L6-v2")

def get_connection():
    return psycopg2.connect(**DB_CONFIG)



def semantic_search(query: str, k: int = 10) -> list:
    """Embed a query and find semantically similar books via pgvector."""
    embedding = embedding_model.encode(
        query,
        normalize_embeddings=True,
        convert_to_numpy=True
    )
    vector_str = "[" + ",".join(map(str, embedding.tolist())) + "]"
    
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT book_id, title, author,
                1 - (embedding <=> %s::vector) as similarity
        FROM books
        WHERE embedding IS NOT NULL
        ORDER BY embedding <=> %s::vector
        LIMIT %s
    """, (vector_str, vector_str, k))
    
    results = []
    for row in cur.fetchall():
        results.append({
            "book_id": row[0],
            "title": row[1],
            "author": row[2],
            "score": round(float(row[3]), 4),
            "source": "semantic"
        })
        
    cur.close()
    conn.close()
    return results


def collaborative_search(user_id: str, k: int = 10) -> list:
    """Get collaborative filter recommendations for a user."""
    try:
        recs = recommend_for_user(user_id, k=k)
    except Exception:
        return []
    
    if not recs:
        return []
    
    book_ids = [r["book_id"] for r in recs]
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT book_id, title, author FROM books
        WHERE book_id = ANY(%s)
    """, (book_ids,))
    book_map = {row[0]: (row[1], row[2]) for row in cur.fetchall()}
    cur.close()
    conn.close()
    
    results = []
    for rec in recs:
        title, author = book_map.get(rec["book_id"], ("Unknown", "Unknown"))
        results.append({
            "book_id": rec["book_id"],
            "title": title,
            "author": author,
            "score": rec["score"],
            "source": "collaborative"
        })
    return results

def graph_search(book_id: str, k: int = 10) -> list:
    """Get related books from the knowledge graph."""
    recs = recommend_from_graph(book_id, k=k)
    results = []
    for rec in recs:
        results.append({
            "book_id": rec["book_id"],
            "title": rec["title"],
            "author": rec["author"],
            "score": rec["weight"],
            "relation": rec["relation"],
            "source": "graph"
        })
    return results


def merge_results(semantic: list, collaborative: list,
                  graph: list, k: int = 5) -> list:
    """
    Merge results from all three tools using weighted score fusion.
    Weights: semantic 0.4, collaborative 0.4, graph 0.2
    """
    weights = {"semantic": 0.4, "collaborative": 0.4, "graph": 0.2}
    scores = {}
    meta = {}
    
    for result_list in [semantic, collaborative, graph]:
        for item in result_list:
            bid = item["book_id"]
            source = item["source"]
            weighted = item["score"] * weights[source]
            
            if bid not in scores:
                scores[bid] = 0.0
                meta[bid] = item
                meta[bid]["sources"] = []
                
            scores[bid] += weighted
            meta[bid]["sources"].append(source)
            
    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    
    results = []
    for book_id, combined_score in ranked[:k]:
        entry = meta[book_id].copy()
        entry["combined_score"] = round(combined_score, 4)
        results.append(entry)
        
    return results

def generate_explanation(query: str, book: dict,
                         user_profile: dict = None) -> str:
    """Use the LLM to generate a natural language explanation."""
    sources_str = ", ".join(book.get("sources", ["unknown"]))
    profile_str = ""
    if user_profile:
        profile_str = f"""
The user's stated preferences include:
- Favorite genres: {user_profile.get('genres', [])}
- Reading style: {user_profile.get('axes', {})}
- Loved trops: {user_profile.get('tropes', [])}
"""

    prompt = f"""You are a knowledgeable book recommendation assistant.
    
A user searched for: "{query}"
{profile_str}
You are recommending: "{book['title']}" by {book['author']}

This book was surfaced by: {sources_str}
Combined relevance score: {book['combined_score']}

Write a 2-3 sentence explanation of why this book matches the user's query.
Be specific about themes, writing style, or reader appeal.
Do not mention scores or technical details."""

    response = client.chat.completions.create(
        model = "llama3.1:8b",
        messages = [{"role": "user", "content": prompt}],
        max_tokens = 150,
        temperature = 0.7
    )
    return response.choices[0].message.content.strip()


def recommend(query: str, user_id: str = None,
              seed_book_id: str = None,
              user_profile: dict = None,
              k: int = 5) -> list:
    """
    Main recommendation function - calls all three tools,
    merges results, and generates explanations.
    """
    print(f"\nQuery: '{query}'")
    
    print("   Running semantic search...")
    semantic = semantic_search(query, k=10)

    print("   Running collaborative filter...")
    collaborative = collaborative_search(user_id, k=10) if user_id else []
    
    print("   Running graph search...")
    graph = graph_search(seed_book_id, k=10) if seed_book_id else []
    
    merged = merge_results(semantic, collaborative, graph, k=k)
    print(f"   Merged {len(merged)} recommendations")
    
    print("   Generating explanations...")
    for book in merged:
        book["explanation"] = generate_explanation(
            query, book, user_profile
        )    
        
    return merged

if __name__ == "__main__":
    results = recommend(
        ###query = "a dark psychological thriller with an unreliable narrator",
        ###query = "An epic fantasy with political intrigue",
        ###query = "Science Fiction about Artificial Intelligence",
        ###query = "Literary fiction about grief and loss",
        query = "Cozy mystery novel with a female detective",
        k=5
    )
    
    print("\n" + "="*60)
    print("RECOMMENDATIONS")
    print("="*60)
    for i, book in enumerate(results, 1):
        print(f"\n{i}. {book['title']} by {book['author']}")
        print(f"   Score: {book['combined_score']} "
              f"| Sources: {', '.join(book['sources'])}")
        print(f"   {book['explanation']}")