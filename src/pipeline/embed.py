import os
import psycopg2
import numpy as np
from sentence_transformers import SentenceTransformer
from dotenv import load_dotenv
from tqdm import tqdm

load_dotenv()

DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "database": "bookrec",
    "user": "postgres",
    "password": os.getenv("DB_PASSWORD")
}

def get_connection():
    return psycopg2.connect(**DB_CONFIG)

def build_book_text(title: str, author: str) -> str:
    """Build a text representation of a book for embedding."""
    author = author or "Unknown Author"
    return f"{title} by {author}"

def run_embedding_pipeline(batch_size: int = 256):
    """Generate and store embeddings for all books without one."""
    print("Loading model...")
    model = SentenceTransformer("all-MiniLM-L6-v2")
    print(f"Model loaded. Running on: {model.device}")
    
    conn = get_connection()
    cur = conn.cursor()
    
    # Fetch books that don't have embeddings yet
    cur.execute("""
        SELECT book_id, title, author
        FROM books
        WHERE embedding IS NULL
        """)
    books = cur.fetchall()
    print(f"Books to embed: {len(books)}")
    
    if not books:
        print("All books already have embeddings.")
        return
    
    # Process in batches
    total_updated = 0
    
    for i in tqdm(range(0, len(books), batch_size), desc="Embedding batches"):
        batch = books[i : 1 + batch_size]
        
        book_ids = [row[0] for row in batch]
        texts = [build_book_text(row[1], row[2]) for row in batch]
        
        # Generate embeddings -- runs on GPU automatically if available
        embeddings = model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True
        )
        
        # Store back to database
        for book_id, embedding in zip(book_ids, embeddings):
            cur.execute("""
                UPDATE books
                SET embedding = %s::vector
                WHERE book_id = %s
            """, (
                "[" + ",".join(map(str, embedding.tolist())) + "]",
                book_id
            ))
            
        conn.commit()
        total_updated += len(batch)
        
    cur.close()
    conn.close()
    print(f"Embedding complete. {total_updated} books updated.")
    
if __name__ == "__main__":
    run_embedding_pipeline()