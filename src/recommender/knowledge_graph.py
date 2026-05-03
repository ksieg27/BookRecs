import os
import psycopg2
import networkx as nx
import pickle
from dotenv import load_dotenv
from collections import defaultdict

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

def build_knowledge_graph():
    """
    Build a graph where nodes are books and edges represent relationships:
    - same_author: two books by the same author
    - co_rated: two books rated by the same user (frequently read together)
    """
    print("Building knowledge graph...")
    G = nx.Graph()
    
    conn = get_connection()
    cur = conn.cursor()
    
    cur.execute("SELECT book_id, title, author, published_year FROM books")
    books = cur.fetchall()
    
    for book_id, title, author, year in books:
        G.add_node(book_id, title=title, author=author, year=year)
        
    print(f"Added {G.number_of_nodes()} book nodes")
    
    author_books = defaultdict(list)
    for book_id, title, author, year in books:
        if author:
            author_books[author.strip().lower()].append(book_id)
            
    same_author_edges = 0
    for author, book_ids in author_books.items():
        if len(book_ids) > 1:
            for i in range(len(book_ids)):
                for j in range(i + 1, len(book_ids)):
                    G.add_edge(book_ids[i], book_ids[j], relation="same_author", weight=1.0)
                    same_author_edges += 1
    
    print(f"Added {same_author_edges} same_author edges")
    
    cur.execute("""
                SELECT a.book_id, b.book_id, COUNT(*) as co_count
                FROM interaction_events a
                JOIN interaction_events b
                    ON a.user_id = b.user_id
                    AND a.book_id < b.book_id
                WHERE a.signal_strength > 0
                AND b.signal_strength > 0
                GROUP BY a.book_id, b.book_id
                HAVING COUNT(*) >= 2
                """)
    
    co_rated = cur.fetchall()
    
    for book_a, book_b, count in co_rated:
        if G.has_node(book_a) and G.has_node(book_b):
            if G.has_edge(book_a, book_b):
                G[book_a][book_b]["weight"] += min(count * 0.1, 1.0)
            else:
                G.add_edge(book_a, book_b,
                           relation="co_rated",
                           weight=min(count * 0.1, 1.0))
    
    print(f"Added co_rated edges.  Total edges: {G.number_of_edges()}")
    
    cur.close()
    conn.close()
    
    return G

def save_graph(G, path="src/recommender/knowledge_graph.pkl"):
    with open(path, "wb") as f:
        pickle.dump(G, f)
    print(f"Graph saved to {path}")
    
def load_graph(path="src/recommender/knowledge_graph.pkl"):
    with open(path, "rb") as f:
        return pickle.load(f)
    
def recommend_from_graph(book_id: str, k: int = 10, path="src/recommender/knowledge_graph.pkl"):
    """
    Find related books via graph traversal from a seed book.
    Returns neighbors sorted by edge weight.
    """
    G = load_graph(path)
    
    if book_id not in G:
        print(f"Book {book_id} not in graph.")
        return []
    
    neighbors = []
    for neighbor in G.neighbors(book_id):
        edge_data = G[book_id][neighbor]
        neighbors.append({
            "book_id": neighbor,
            "relation": edge_data.get("relation", "unknown"),
            "weight": round(edge_data.get("weight", 0.0), 4),
            "title": G.nodes[neighbor].get("title", ""),
            "author": G.nodes[neighbor].get("author", "")
        })
        
    neighbors.sort(key=lambda x: x["weight"], reverse=True)
    return neighbors[:k]

def get_book_context(book_id: str,
                     path="src/recommender/knowledge_graph.pkl"):
    """
    Get structured context about a book from the graph -
    useful for LLM explanation generation.
    """
    G = load_graph(path)
    
    if book_id not in G:
        return {}
    
    node = G.nodes[book_id]
    neighbors = G.neighbors(book_id)
    
    same_author = []
    co_rated = []
    
    for n in neighbors:
        edge = G[book_id][n]
        if edge.get("relation") == "same_author":
            same_author.append(G.nodes[n].get("title", ""))
        elif edge.get("relation") == "co_rated":
            co_rated.append(G.nodes[n].get("title", ""))
            
    return {
        "title": node.get("title"),
        "author": node.get("author"),
        "year": node.get("year"),
        "same_author_books": same_author[:5],
        "frequently_read_with": co_rated[:5]
    }
    
if __name__ == "__main__":
    G = build_knowledge_graph()
    save_graph(G)
    
    print(f"\nGraph summary:")
    print(f"   Nodes: {G.number_of_nodes()}")
    print(f"   Edges: {G.number_of_edges()}")
    
    test_book = list(G.nodes())[0]
    test_title = G.nodes[test_book].get("title")
    print(f"\nReommcenations from graph for: '{test_title}'")
    recs = recommend_from_graph(test_book)
    for r in recs:
        print(f"   {r['title']} by {r['author']} "
              f"{r['relation']}] weight={r['weight']}")
        
    print(f"\nContext for '{test_title}':")
    ctx = get_book_context(test_book)
    for k, v in ctx.items():
        print(f"   {k}: {v}")