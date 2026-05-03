import os
import numpy as np
import psycopg2
import scipy.sparse as sparse
from sklearn.decomposition import TruncatedSVD
from sklearn.preprocessing import normalize
from dotenv import load_dotenv
import pickle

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

def build_ratings_matrix():
    """Load interaction events and build a sparse user-item matrix."""
    print("Loading ratings from database...")
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT e.user_id, e.book_id, e.signal_strength
        FROM interaction_events e
        WHERE e.event_type = 'explicit_rating'
    """)
    rows = cur.fetchall()

    cur.execute("SELECT DISTINCT user_id FROM interaction_events ORDER BY user_id")
    user_ids = [r[0] for r in cur.fetchall()]

    cur.execute("SELECT DISTINCT book_id FROM interaction_events ORDER BY book_id")
    book_ids = [r[0] for r in cur.fetchall()]

    cur.close()
    conn.close()

    user_index = {uid: i for i, uid in enumerate(user_ids)}
    book_index = {bid: i for i, bid in enumerate(book_ids)}

    row_indices, col_indices, values = [], [], []
    for user_id, book_id, signal in rows:
        confidence = max(0.0, 1.0 + float(signal))
        if confidence > 0:
            row_indices.append(user_index[user_id])
            col_indices.append(book_index[book_id])
            values.append(confidence)

    matrix = sparse.csr_matrix(
        (values, (row_indices, col_indices)),
        shape=(len(user_ids), len(book_ids))
    )

    print(f"Matrix shape: {matrix.shape}, non-zero entries: {matrix.nnz}")
    return matrix, user_ids, book_ids, user_index, book_index

def train_svd_model(matrix, n_components: int = 64):
    """Train a TruncatedSVD collaborative filtering model."""
    print(f"Training SVD model with {n_components} components...")

    svd = TruncatedSVD(n_components=n_components, n_iter=20, random_state=27)
    user_factors = svd.fit_transform(matrix)
    item_factors = svd.components_.T

    user_factors = normalize(user_factors)
    item_factors = normalize(item_factors)

    print("SVD training complete.")
    print(f"Explained variance ratio: {svd.explained_variance_ratio_.sum():.3f}")

    return svd, user_factors, item_factors

def save_model(svd, user_factors, item_factors, user_ids, book_ids,
               user_index, book_index,
               path="src/recommender/svd_model.pkl"):
    """Save trained model and index maps to disk."""
    with open(path, "wb") as f:
        pickle.dump({
            "svd": svd,
            "user_factors": user_factors,
            "item_factors": item_factors,
            "user_ids": user_ids,
            "book_ids": book_ids,
            "user_index": user_index,
            "book_index": book_index
        }, f)
    print(f"Model saved to {path}")

def load_model(path="src/recommender/svd_model.pkl"):
    """Load trained model from disk."""
    with open(path, "rb") as f:
        data = pickle.load(f)
    return (data["svd"], data["user_factors"], data["item_factors"],
            data["user_ids"], data["book_ids"],
            data["user_index"], data["book_index"])

def recommend_for_user(user_id: str, k: int = 10,
                       path="src/recommender/svd_model.pkl"):
    """Get top-k book recommendations for a given user_id."""
    svd, user_factors, item_factors, user_ids, book_ids, \
        user_index, book_index = load_model(path)

    if user_id not in user_index:
        print(f"User {user_id} not found in training data.")
        return []

    idx = user_index[user_id]
    user_vec = user_factors[idx]

    scores = item_factors.dot(user_vec)
    top_indices = np.argsort(scores)[::-1][:k]

    results = []
    for item_idx in top_indices:
        results.append({
            "book_id": book_ids[item_idx],
            "score": round(float(scores[item_idx]), 4)
        })

    return results

def recommend_similar_books(book_id: str, k: int = 10,
                            path="src/recommender/svd_model.pkl"):
    """Find books similar to a given book using item factors."""
    svd, user_factors, item_factors, user_ids, book_ids, \
        user_index, book_index = load_model(path)

    if book_id not in book_index:
        print(f"Book {book_id} not found in training data.")
        return []

    idx = book_index[book_id]
    book_vec = item_factors[idx]

    scores = item_factors.dot(book_vec)
    top_indices = np.argsort(scores)[::-1][:k + 1]

    results = []
    for item_idx in top_indices:
        if book_ids[item_idx] == book_id:
            continue
        results.append({
            "book_id": book_ids[item_idx],
            "score": round(float(scores[item_idx]), 4)
        })

    return results[:k]

if __name__ == "__main__":
    matrix, user_ids, book_ids, user_index, book_index = build_ratings_matrix()
    svd, user_factors, item_factors = train_svd_model(matrix)
    save_model(svd, user_factors, item_factors,
               user_ids, book_ids, user_index, book_index)

    test_user = user_ids[0]
    print(f"\nTest recommendations for user {test_user}:")
    recs = recommend_for_user(test_user)
    for r in recs:
        print(r)

    test_book = book_ids[0]
    print(f"\nBooks similar to book {test_book}:")
    similar = recommend_similar_books(test_book)
    for s in similar:
        print(s)