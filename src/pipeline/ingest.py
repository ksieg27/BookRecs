import os
import uuid
import pandas as pd
import psycopg2
from psycopg2.extras import execute_batch
from dotenv import load_dotenv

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

def load_books(filepath: str, limit: int = 20000):
    """Load books from BookCrossing CSV into the database."""
    print(f"Loading books from {filepath}...")
    
    df = pd.read_csv(
        filepath,
        sep=";",
        encoding="latin-1",
        on_bad_lines="skip",
        low_memory=False
    )
    
    # Rename columns for consistency
    df.columns = ["isbn", "title", "author", "year", "publisher",
                  "img_s", "img_m", "img_l"]
    
    # Clean up
    df = df[["isbn", "title", "author", "year"]].dropna(subset=["title"])
    df["year"] = pd.to_numeric(df["year"], errors="coerce").fillna(0).astype(int)
    df = df.head(limit)  # start with a manageable subset
    
    conn = get_connection()
    cur = conn.cursor()
    
    inserted = 0
    skipped = 0
    
    for _, row in df.iterrows():
        try:
            cur.execute("""
                INSERT INTO books (book_id, isbn, title, author, published_year)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (isbn) DO NOTHING
            """, (
                str(uuid.uuid4()),
                row["isbn"],
                row["title"],
                row["author"],
                row["year"] if row["year"] > 0 else None
            ))
            inserted += 1
        except Exception as e:
            skipped += 1
            
    conn.commit()
    cur.close()
    conn.close()
    print(f"Books loaded: {inserted} inserted, {skipped} skipped")
    
def load_ratings(filepath: str, limit: int = 100000):
    """Load ratings from BookCrossing CSV into interaction_events."""
    print(f"Loading ratings from {filepath}...")
    
    df = pd.read_csv(
        filepath,
        sep=";",
        encoding="latin-1",
        on_bad_lines="skip",
        low_memory=False
    )
    
    df.columns = ["user_id_raw", "isbn", "rating"]
    df = df[df["rating"] > 0] # drop implicit zero ratings for now
    df = df.head(limit)
    
    conn = get_connection()
    cur = conn.cursor()
    
    # Get book_id lookup by ISBN
    cur.execute("SELECT isbn, book_id FROM books")
    isbn_to_id = {row[0]: row[1] for row in cur.fetchall()}
    
    # Get or create users
    unique_users = df["user_id_raw"].unique()
    print(f"Creating {len(unique_users)} users...")
    
    user_map = {}
    for raw_id in unique_users:
        user_uuid = str(uuid.uuid4())
        try:
            cur.execute("""
                INSERT INTO users (user_id) VALUES (%s)
                RETURNING user_id
            """, (user_uuid,))
            user_map[raw_id] = user_uuid
        except Exception:
            pass
    
    conn.commit()
    
    # Insert ratings as interaction events
    print("Inserting rating events...")
    inserted = 0
    skipped = 0
    
    for _, row in df.iterrows():
        book_id = isbn_to_id.get(row["isbn"])
        user_id = user_map.get(row["user_id_raw"])
        
        if not book_id or not user_id:
            skipped += 1
            continue
        
        # Normalize rating 1-10 to signal strength -1.0 to 1.0
        signal = (row["rating"] - 5.5) / 4.5
        
        try:
            cur.execute("""
                INSERT INTO interaction_events
                    (event_id, user_id, book_id, event_type, signal_strength)
                VALUES (%s, %s, %s, %s, %s)
            """, (
                str(uuid.uuid4()),
                user_id,
                book_id,
                "explicit_rating",
                round(signal, 4)
            ))
            inserted += 1
        except Exception:
            skipped += 1
    
    conn.commit()
    cur.close()
    conn.close()
    print(f"Ratings loaded: {inserted} inserted, {skipped} skipped")
    
if __name__ == "__main__":
    load_books("data/BX-Books.csv")
    load_ratings("data/BX-Book-Ratings.csv")
    print("Ingestion complete.  Books have been nommed.")