#!/usr/bin/env python3
"""
Utility script to remove duplicate queries from historical_conversation_store.json
Keeps only the most recent occurrence of each unique query.
"""

import asyncio
from modules.historical_memory import get_historical_store

async def cleanup_duplicates():
    """Remove duplicate queries, keeping only the most recent one."""
    
    print("🧹 Cleaning up duplicate queries in historical conversation store...\n")
    
    historical_store = get_historical_store()
    
    print(f"Current conversations: {len(historical_store.conversations)}\n")
    
    # Track seen queries and keep only the most recent
    seen_queries = {}
    duplicates_removed = 0
    
    for i, conv in enumerate(historical_store.conversations):
        query_key = conv.query.lower().strip()
        
        if query_key in seen_queries:
            # Duplicate found - compare timestamps
            existing_index, existing_timestamp = seen_queries[query_key]
            
            if conv.timestamp > existing_timestamp:
                # Current conversation is newer - remove the old one
                print(f"⚠️  Found duplicate (newer): {conv.query[:60]}...")
                print(f"   Removing older entry at index {existing_index}")
                # Mark old one for removal
                historical_store.conversations[existing_index] = None
                # Keep the new one
                seen_queries[query_key] = (i, conv.timestamp)
                duplicates_removed += 1
            else:
                # Existing conversation is newer - remove current one
                print(f"⚠️  Found duplicate (older): {conv.query[:60]}...")
                print(f"   Removing current entry at index {i}")
                historical_store.conversations[i] = None
                duplicates_removed += 1
        else:
            # First occurrence - keep it
            seen_queries[query_key] = (i, conv.timestamp)
    
    # Remove None entries (marked for deletion)
    historical_store.conversations = [conv for conv in historical_store.conversations if conv is not None]
    
    print(f"\n✅ Cleanup complete!")
    print(f"   Removed: {duplicates_removed} duplicate(s)")
    print(f"   Remaining: {len(historical_store.conversations)} unique conversation(s)")
    
    # Save and rebuild index
    historical_store.save()
    historical_store._rebuild_index()
    
    print(f"\n📋 Remaining conversations:")
    for i, conv in enumerate(historical_store.conversations, 1):
        print(f"   {i}. {conv.query[:60]}... (timestamp: {conv.timestamp})")

if __name__ == "__main__":
    asyncio.run(cleanup_duplicates())

