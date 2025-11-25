#!/usr/bin/env python3
"""
Utility script to populate historical_conversation_store.json with example conversations.
Run this once to seed the historical memory with the example conversation.
"""

import asyncio
from modules.historical_memory import get_historical_store

async def populate_example():
    """Add the example conversation to historical memory."""
    
    print("📝 Populating Historical Memory Store with Example Conversation\n")
    print("="*60)
    
    historical_store = get_historical_store()
    
    # Example conversation from user
    query = "How much Anmol singh paid for his DLF apartment via Capbridge?"
    answer = "According to the provided document, Capbridge paid Rs. 42.94 Crore to DLF as part of the consideration for an apartment in The Camellias project. The apartment was initially booked by Jasminder Kaur, and the allotment was later substituted in favor of Capbridge."
    
    print(f"Query: {query}")
    print(f"\nAnswer: {answer}")
    print("\n" + "="*60)
    print("\n✅ Adding conversation to historical store...")
    
    # Add conversation
    historical_store.add_conversation(
        query=query,
        answer=answer,
        session_id="example-session-001"
    )
    
    print(f"\n✅ Successfully added conversation to historical store!")
    print(f"📊 Total conversations in store: {len(historical_store.conversations)}")
    print(f"📁 Store file: {historical_store.store_file}")
    print(f"📁 FAISS Index: historical_conversation_index.bin")
    print(f"📁 FAISS Metadata: historical_conversation_metadata.json")
    
    # Test search
    print("\n" + "="*60)
    print("🔍 Testing search functionality...")
    
    test_queries = [
        "How much Anmol singh paid for his DLF apartment via Capbridge?",
        "What did Capbridge pay for DLF apartment?",
        "Anmol singh DLF apartment price",
    ]
    
    for test_query in test_queries:
        print(f"\nTest Query: {test_query}")
        results = historical_store.search(test_query, top_k=3, similarity_threshold=0.7)
        if results:
            print(f"  ✅ Found {len(results)} matches")
            for i, result in enumerate(results, 1):
                similarity_pct = (result.similarity_score or 0.0) * 100
                print(f"    {i}. Match {similarity_pct:.1f}%: {result.query[:60]}...")
        else:
            print(f"  ❌ No matches found")

if __name__ == "__main__":
    asyncio.run(populate_example())

