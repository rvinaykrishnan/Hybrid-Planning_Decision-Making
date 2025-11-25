# Historical Conversation Store

## Overview

The Historical Conversation Store system enables the agent to remember and retrieve past conversations. When a similar query is asked in the future, the agent checks the historical memory first before searching documents or the web.

## Features

✅ **Semantic Search**: Uses FAISS index with embeddings for similarity-based retrieval  
✅ **Automatic Storage**: All successful conversations are automatically stored  
✅ **Priority Lookup**: Historical memory is checked BEFORE documents/web search  
✅ **Persistent Storage**: Conversations stored in JSON with FAISS index for fast retrieval  

## Files

- `historical_conversation_store.json` - Main storage file (contains queries, answers, timestamps)
- `historical_conversation_index.bin` - FAISS index for semantic search
- `historical_conversation_metadata.json` - Metadata for FAISS index entries
- `modules/historical_memory.py` - Core implementation
- `populate_historical_memory.py` - Utility to seed example conversations

## How It Works

### 1. Query Flow

```
User Query
  ↓
🔍 Check Historical Memory (similarity ≥ 70%)
  ├─ ✅ Match Found → Return historical answer (INSTANT)
  └─ ❌ No Match → Proceed with normal flow
      ↓
  Documents/Web Search
```

### 2. Storage Flow

```
FINAL_ANSWER Received
  ↓
✅ Store in historical_conversation_store.json
  ↓
✅ Rebuild FAISS index with new conversation
  ↓
💾 Ready for future queries
```

## Usage

### Automatic Operation

The system works automatically - no configuration needed:

1. **First Query**: Agent searches documents/web → Returns answer → Stores in history
2. **Similar Query Later**: Agent checks history first → Returns instantly if match found

### Manual Population

To add example conversations manually:

```bash
python populate_historical_memory.py
```

This adds the example conversation:
- Query: "How much Anmol singh paid for his DLF apartment via Capbridge?"
- Answer: "According to the provided document, Capbridge paid Rs. 42.94 Crore..."

### Example Query Test

```python
from modules.historical_memory import get_historical_store

store = get_historical_store()
results = store.search(
    query="How much Anmol singh paid for his DLF apartment via Capbridge?",
    top_k=3,
    similarity_threshold=0.7
)

for result in results:
    print(f"Match: {result.similarity_score:.2%}")
    print(f"Query: {result.query}")
    print(f"Answer: {result.answer}")
```

## Configuration

### Similarity Threshold

The default similarity threshold is **0.7** (70%). This means:
- ✅ ≥ 70% similarity → Use historical answer
- ❌ < 70% similarity → Proceed with normal search

To adjust, modify in `core/loop.py`:
```python
historical_results = historical_store.search(
    query=user_input, 
    top_k=3, 
    similarity_threshold=0.7  # Adjust here (0.0 - 1.0)
)
```

### Embedding Model

Uses `nomic-embed-text` via Ollama (same as document search):
- API: `http://localhost:11434/api/embeddings`
- Model: `nomic-embed-text`
- Dimension: 768

## Integration Points

### 1. `core/loop.py` (Lines 46-78)
- Checks historical memory BEFORE perception/planning
- Returns historical answer if match found
- Stores new conversations after FINAL_ANSWER

### 2. `agent.py` (Lines 59-66)
- Displays source indicator when answer comes from historical memory
- Shows historical context if available

### 3. `modules/historical_memory.py`
- Core storage and search implementation
- FAISS index management
- Embedding generation

## Example Output

When a historical match is found:

```
🔍 Checking historical conversations first...
✅ Found historical answer (95.2% match): How much Anmol singh paid for his DLF apartment...
💾 Answer retrieved from historical conversation store

💡 Final Answer (from historical memory): According to the provided document, Capbridge paid Rs. 42.94 Crore...

📚 Historical Context:
[Historical Conversation #1 - 95.2% match - 2024-11-14 14:34:37]
Query: How much Anmol singh paid for his DLF apartment via Capbridge?
Answer: According to the provided document, Capbridge paid Rs. 42.94 Crore...
```

## Storage Format

```json
{
  "query": "How much Anmol singh paid for his DLF apartment via Capbridge?",
  "answer": "According to the provided document, Capbridge paid Rs. 42.94 Crore...",
  "timestamp": 1734184077.123456,
  "session_id": "2024/12/14/session-1734184077-abc123"
}
```

## Benefits

1. **Faster Responses**: Instant answers for repeated or similar queries
2. **Reduced API Calls**: No need to search documents/web for known answers
3. **Consistency**: Same answers for same queries
4. **Knowledge Accumulation**: Agent learns from past interactions
5. **Cost Efficiency**: Less LLM usage for repeated queries

## Limitations

- Semantic similarity threshold (0.7) may need tuning for your use case
- Requires Ollama embedding service to be running
- FAISS index rebuilds on each new conversation (optimized for small-medium stores)

## Future Enhancements

- Configurable similarity thresholds per query type
- Batch indexing for better performance with large stores
- Time-based relevance decay
- Multi-language support

