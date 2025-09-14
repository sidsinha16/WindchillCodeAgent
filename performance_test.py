#!/usr/bin/env python3
"""
Performance Test for Optimized Hybrid Search Engine
Tests the performance improvements after removing OpenAI dependency.
"""

import time
import sys
from pathlib import Path

# Add the indexer-python directory to the path
sys.path.append(str(Path(__file__).parent / "indexer-python"))

from hybrid_search import OptimizedHybridSearch

def test_initialization_speed():
    """Test how fast the search engine initializes."""
    print("=== Testing Initialization Speed ===")
    
    index_file = "windchill_api_index.jsonl"
    if not Path(index_file).exists():
        print(f"Warning: Index file {index_file} not found. Using empty index.")
        index_file = None
    
    start_time = time.time()
    search_engine = OptimizedHybridSearch(index_file)
    init_time = time.time() - start_time
    
    print(f"Initialization time: {init_time:.2f} seconds")
    
    stats = search_engine.get_stats()
    print(f"Documents loaded: {stats['total_documents']}")
    print(f"Search engine: {stats['search_engine']}")
    
    return search_engine, init_time

def test_search_performance(search_engine, num_queries=20):
    """Test search performance with multiple queries."""
    print(f"\n=== Testing Search Performance ({num_queries} queries) ===")
    
    test_queries = [
        "user authentication login",
        "API documentation endpoint",
        "database connection configuration",
        "error handling exception",
        "security authorization",
        "data validation input",
        "file upload download",
        "email notification system",
        "cache management redis",
        "logging debug information",
        "performance optimization",
        "backup restore procedure",
        "monitoring health check",
        "deployment configuration",
        "testing unit integration",
        "documentation API reference",
        "troubleshooting error codes",
        "installation setup guide",
        "migration database schema",
        "maintenance scheduled tasks"
    ]
    
    # Ensure we have enough queries
    while len(test_queries) < num_queries:
        test_queries.extend(test_queries[:num_queries - len(test_queries)])
    
    test_queries = test_queries[:num_queries]
    
    search_times = []
    total_results = 0
    
    print("Running search tests...")
    for i, query in enumerate(test_queries, 1):
        start_time = time.time()
        results = search_engine.search(query, top_k=5)
        search_time = time.time() - start_time
        
        search_times.append(search_time)
        total_results += len(results)
        
        if i <= 5:  # Show details for first 5 queries
            print(f"  Query {i}: '{query}' - {search_time*1000:.1f}ms, {len(results)} results")
        elif i == 6:
            print("  ...")
    
    # Calculate statistics
    avg_time = sum(search_times) / len(search_times)
    min_time = min(search_times)
    max_time = max(search_times)
    
    print(f"\nSearch Performance Results:")
    print(f"  Average search time: {avg_time*1000:.1f}ms")
    print(f"  Fastest search: {min_time*1000:.1f}ms")
    print(f"  Slowest search: {max_time*1000:.1f}ms")
    print(f"  Total results found: {total_results}")
    print(f"  Average results per query: {total_results/num_queries:.1f}")
    
    return avg_time, search_times

def test_search_quality(search_engine):
    """Test the quality of search results."""
    print("\n=== Testing Search Quality ===")
    
    quality_tests = [
        {
            "query": "authentication",
            "expected_keywords": ["auth", "login", "user", "password", "token"]
        },
        {
            "query": "API documentation",
            "expected_keywords": ["api", "doc", "endpoint", "reference", "guide"]
        },
        {
            "query": "database connection",
            "expected_keywords": ["database", "db", "connection", "connect", "sql"]
        }
    ]
    
    quality_scores = []
    
    for test in quality_tests:
        query = test["query"]
        expected_keywords = test["expected_keywords"]
        
        results = search_engine.search(query, top_k=5)
        
        if not results:
            print(f"  Query '{query}': No results found")
            quality_scores.append(0)
            continue
        
        # Check if results contain expected keywords
        relevant_results = 0
        for result in results:
            content_lower = result['content'].lower()
            if any(keyword in content_lower for keyword in expected_keywords):
                relevant_results += 1
        
        relevance_score = relevant_results / len(results) if results else 0
        quality_scores.append(relevance_score)
        
        print(f"  Query '{query}': {len(results)} results, {relevant_results} relevant ({relevance_score:.1%})")
        
        # Show top result
        if results:
            top_result = results[0]
            content_preview = top_result['content'][:100] + "..." if len(top_result['content']) > 100 else top_result['content']
            print(f"    Top result (score {top_result['score']:.3f}): {content_preview}")
    
    avg_quality = sum(quality_scores) / len(quality_scores) if quality_scores else 0
    print(f"\nOverall search quality: {avg_quality:.1%}")
    
    return avg_quality

def main():
    """Run comprehensive performance tests."""
    print("Optimized Hybrid Search Engine - Performance Test")
    print("=" * 50)
    
    # Test 1: Initialization Speed
    search_engine, init_time = test_initialization_speed()
    
    # Test 2: Search Performance
    avg_search_time, search_times = test_search_performance(search_engine)
    
    # Test 3: Search Quality
    quality_score = test_search_quality(search_engine)
    
    # Summary
    print("\n" + "=" * 50)
    print("PERFORMANCE TEST SUMMARY")
    print("=" * 50)
    
    stats = search_engine.get_stats()
    print(f"Search Engine: {stats['search_engine']}")
    print(f"Documents Indexed: {stats['total_documents']}")
    print(f"Initialization Time: {init_time:.2f} seconds")
    print(f"Average Search Time: {avg_search_time*1000:.1f}ms")
    print(f"Search Quality Score: {quality_score:.1%}")
    
    # Performance benchmarks
    print("\nPerformance Benchmarks:")
    if init_time < 20:
        print(f"  ✓ Fast initialization: {init_time:.1f}s (target: <20s)")
    else:
        print(f"  ⚠ Slow initialization: {init_time:.1f}s (target: <20s)")
    
    if avg_search_time < 0.5:  # 500ms
        print(f"  ✓ Fast search: {avg_search_time*1000:.1f}ms (target: <500ms)")
    else:
        print(f"  ⚠ Slow search: {avg_search_time*1000:.1f}ms (target: <500ms)")
    
    if quality_score > 0.7:  # 70%
        print(f"  ✓ Good search quality: {quality_score:.1%} (target: >70%)")
    else:
        print(f"  ⚠ Poor search quality: {quality_score:.1%} (target: >70%)")
    
    print("\nOptimization Features:")
    for feature in stats['features']:
        print(f"  • {feature}")
    
    print("\n✓ Performance test completed successfully!")

if __name__ == "__main__":
    main()