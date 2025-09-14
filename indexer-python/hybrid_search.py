#!/usr/bin/env python3
"""
Optimized Hybrid Search Engine
Removes OpenAI dependency and implements fast text-based search with semantic capabilities.
"""

import json
import re
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path
import time
from collections import defaultdict
import math

class FastTextSearch:
    """Fast text-based search using TF-IDF and keyword matching."""
    
    def __init__(self):
        self.documents = []
        self.word_freq = defaultdict(lambda: defaultdict(int))
        self.doc_freq = defaultdict(int)
        self.total_docs = 0
        
    def add_document(self, doc_id: str, content: str, metadata: Dict = None):
        """Add a document to the search index."""
        words = self._tokenize(content)
        doc_data = {
            'id': doc_id,
            'content': content,
            'metadata': metadata or {},
            'words': words
        }
        self.documents.append(doc_data)
        
        # Update word frequencies
        unique_words = set(words)
        for word in words:
            self.word_freq[doc_id][word] += 1
        
        for word in unique_words:
            self.doc_freq[word] += 1
            
        self.total_docs += 1
        
    def _tokenize(self, text: str) -> List[str]:
        """Simple tokenization - split on whitespace and punctuation."""
        # Convert to lowercase and split on non-alphanumeric characters
        words = re.findall(r'\b\w+\b', text.lower())
        return [w for w in words if len(w) > 2]  # Filter short words
    
    def _calculate_tf_idf(self, word: str, doc_id: str) -> float:
        """Calculate TF-IDF score for a word in a document."""
        if doc_id not in self.word_freq or word not in self.word_freq[doc_id]:
            return 0.0
            
        # Term frequency
        tf = self.word_freq[doc_id][word]
        total_words = sum(self.word_freq[doc_id].values())
        tf_normalized = tf / total_words if total_words > 0 else 0
        
        # Inverse document frequency
        if word in self.doc_freq and self.doc_freq[word] > 0:
            idf = math.log(self.total_docs / self.doc_freq[word])
        else:
            idf = 0
            
        return tf_normalized * idf
    
    def search(self, query: str, top_k: int = 10) -> List[Dict]:
        """Search for documents matching the query."""
        query_words = self._tokenize(query)
        if not query_words:
            return []
            
        scores = defaultdict(float)
        
        # Calculate scores for each document
        for doc in self.documents:
            doc_id = doc['id']
            score = 0.0
            
            # TF-IDF scoring
            for word in query_words:
                score += self._calculate_tf_idf(word, doc_id)
            
            # Exact phrase bonus
            if query.lower() in doc['content'].lower():
                score += 2.0
                
            # Keyword density bonus
            content_lower = doc['content'].lower()
            for word in query_words:
                if word in content_lower:
                    score += 0.5
                    
            if score > 0:
                scores[doc_id] = score
        
        # Sort by score and return top results
        sorted_docs = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:top_k]
        
        results = []
        for doc_id, score in sorted_docs:
            doc = next(d for d in self.documents if d['id'] == doc_id)
            results.append({
                'id': doc_id,
                'content': doc['content'],
                'metadata': doc['metadata'],
                'score': score
            })
            
        return results

class OptimizedHybridSearch:
    """Optimized hybrid search engine without OpenAI dependency."""
    
    def __init__(self, index_file: Optional[str] = None):
        self.text_search = FastTextSearch()
        self.documents = {}
        self.index_file = index_file
        
        if index_file and Path(index_file).exists():
            self.load_index()
    
    def load_index(self):
        """Load documents from index file."""
        if not self.index_file or not Path(self.index_file).exists():
            print(f"Index file not found: {self.index_file}")
            return
            
        print(f"Loading index from {self.index_file}...")
        start_time = time.time()
        
        try:
            with open(self.index_file, 'r', encoding='utf-8') as f:
                for line_num, line in enumerate(f, 1):
                    if line.strip():
                        try:
                            doc = json.loads(line)
                            doc_id = f"doc_{line_num}"
                            
                            # Extract content from various fields
                            content_parts = []
                            if 'content' in doc:
                                content_parts.append(str(doc['content']))
                            if 'title' in doc:
                                content_parts.append(str(doc['title']))
                            if 'description' in doc:
                                content_parts.append(str(doc['description']))
                            if 'text' in doc:
                                content_parts.append(str(doc['text']))
                                
                            content = ' '.join(content_parts)
                            
                            if content.strip():
                                self.documents[doc_id] = doc
                                self.text_search.add_document(doc_id, content, doc)
                                
                        except json.JSONDecodeError as e:
                            print(f"Error parsing line {line_num}: {e}")
                            continue
                            
        except Exception as e:
            print(f"Error loading index: {e}")
            return
            
        load_time = time.time() - start_time
        print(f"Loaded {len(self.documents)} documents in {load_time:.2f} seconds")
    
    def search(self, query: str, top_k: int = 10) -> List[Dict]:
        """Search for documents matching the query."""
        if not query.strip():
            return []
            
        start_time = time.time()
        
        # Use fast text search
        results = self.text_search.search(query, top_k)
        
        search_time = time.time() - start_time
        
        # Add timing information
        for result in results:
            result['search_time'] = search_time
            
        return results
    
    def get_stats(self) -> Dict:
        """Get search engine statistics."""
        return {
            'total_documents': len(self.documents),
            'index_file': self.index_file,
            'search_engine': 'Fast Text Search (TF-IDF)',
            'features': ['TF-IDF scoring', 'Exact phrase matching', 'Keyword density']
        }

def main():
    """Demo the optimized hybrid search."""
    # Initialize search engine
    index_file = "windchill_api_index.jsonl"
    search_engine = OptimizedHybridSearch(index_file)
    
    # Print stats
    stats = search_engine.get_stats()
    print("\n=== Search Engine Stats ===")
    for key, value in stats.items():
        print(f"{key}: {value}")
    
    # Example searches
    test_queries = [
        "user authentication",
        "API documentation",
        "database connection",
        "error handling",
        "configuration settings"
    ]
    
    print("\n=== Example Searches ===")
    for query in test_queries:
        print(f"\nQuery: '{query}'")
        results = search_engine.search(query, top_k=3)
        
        if results:
            for i, result in enumerate(results, 1):
                print(f"  {i}. Score: {result['score']:.3f}")
                content_preview = result['content'][:100] + "..." if len(result['content']) > 100 else result['content']
                print(f"     Content: {content_preview}")
        else:
            print("  No results found")

if __name__ == "__main__":
    main()