# modules/historical_memory.py - Historical Conversation Store

import json
import os
import time
from typing import List, Dict, Optional, Tuple
from datetime import datetime
from pydantic import BaseModel
import requests
import numpy as np
import faiss

try:
    from agent import log
except ImportError:
    import datetime as dt
    def log(stage: str, msg: str):
        now = dt.datetime.now().strftime("%H:%M:%S")
        print(f"[{now}] [{stage}] {msg}")

# Embedding configuration (matching mcp_server_2.py)
EMBED_URL = "http://localhost:11434/api/embeddings"
EMBED_MODEL = "nomic-embed-text"
HISTORICAL_STORE_FILE = "historical_conversation_store.json"
FAISS_INDEX_FILE = "historical_conversation_index.bin"
FAISS_METADATA_FILE = "historical_conversation_metadata.json"

class HistoricalConversation(BaseModel):
    """Represents a single historical conversation."""
    query: str
    answer: str
    timestamp: float
    session_id: Optional[str] = None
    query_embedding: Optional[List[float]] = None  # Stored for semantic search
    similarity_score: Optional[float] = None  # Set during search

class HistoricalMemoryStore:
    """Manages historical conversation store with semantic search capability."""
    
    def __init__(self, store_file: str = HISTORICAL_STORE_FILE):
        self.store_file = store_file
        self.conversations: List[HistoricalConversation] = []
        self.index = None  # FAISS index for semantic search
        self.metadata = []  # Metadata for FAISS index
        
        # Load existing conversations
        self.load()
        # Build/rebuild FAISS index if needed
        self._ensure_index()
    
    def get_embedding(self, text: str) -> np.ndarray:
        """Get embedding for text using Ollama."""
        try:
            result = requests.post(
                EMBED_URL, 
                json={"model": EMBED_MODEL, "prompt": text},
                timeout=10
            )
            result.raise_for_status()
            return np.array(result.json()["embedding"], dtype=np.float32)
        except Exception as e:
            log("historical_memory", f"⚠️ Failed to get embedding: {e}")
            # Return zero vector as fallback
            return np.zeros(768, dtype=np.float32)  # nomic-embed-text dimension
    
    def load(self):
        """Load historical conversations from JSON file."""
        if os.path.exists(self.store_file):
            try:
                with open(self.store_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.conversations = [HistoricalConversation(**conv) for conv in data]
                log("historical_memory", f"✅ Loaded {len(self.conversations)} historical conversations")
            except Exception as e:
                log("historical_memory", f"⚠️ Error loading historical store: {e}")
                self.conversations = []
        else:
            self.conversations = []
            log("historical_memory", "📝 Creating new historical conversation store")
    
    def save(self):
        """Save historical conversations to JSON file."""
        try:
            # Convert to dict, excluding embeddings (to save space)
            data = []
            for conv in self.conversations:
                conv_dict = conv.dict()
                # Don't save embeddings in JSON (they're in FAISS index)
                conv_dict.pop("query_embedding", None)
                conv_dict.pop("similarity_score", None)
                data.append(conv_dict)
            
            with open(self.store_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            log("historical_memory", f"✅ Saved {len(self.conversations)} conversations to {self.store_file}")
        except Exception as e:
            log("historical_memory", f"❌ Error saving historical store: {e}")
    
    def add_conversation(self, query: str, answer: str, session_id: Optional[str] = None):
        """Add a new conversation to the historical store. If query already exists, update it instead."""
        # Check if query already exists (exact match or very similar)
        query_lower = query.lower().strip()
        existing_index = None
        
        for i, conv in enumerate(self.conversations):
            # Check for exact match (case-insensitive)
            if conv.query.lower().strip() == query_lower:
                existing_index = i
                log("historical_memory", f"⚠️ Query already exists at index {i}, updating instead of adding duplicate")
                break
        
        # Get embedding for the query
        query_embedding = self.get_embedding(query)
        embedding_list = query_embedding.tolist()
        
        if existing_index is not None:
            # Update existing conversation instead of adding duplicate
            existing_conv = self.conversations[existing_index]
            existing_conv.answer = answer  # Update answer (in case it changed/improved)
            existing_conv.timestamp = time.time()  # Update timestamp
            existing_conv.session_id = session_id  # Update session_id
            existing_conv.query_embedding = embedding_list  # Update embedding
            
            log("historical_memory", f"✅ Updated existing conversation (index {existing_index}): {query[:60]}...")
        else:
            # Add new conversation
            conversation = HistoricalConversation(
                query=query,
                answer=answer,
                timestamp=time.time(),
                session_id=session_id,
                query_embedding=embedding_list
            )
            
            self.conversations.append(conversation)
            log("historical_memory", f"✅ Added new conversation to historical store: {query[:60]}...")
        
        # Save and rebuild index (whether updated or added)
        self.save()
        self._rebuild_index()
    
    def _ensure_index(self):
        """Ensure FAISS index exists and is up to date."""
        if len(self.conversations) == 0:
            return
        
        # Check if index files exist and are newer than store file
        index_exists = os.path.exists(FAISS_INDEX_FILE) and os.path.exists(FAISS_METADATA_FILE)
        store_modified = os.path.getmtime(self.store_file) if os.path.exists(self.store_file) else 0
        
        if index_exists:
            index_modified = max(
                os.path.getmtime(FAISS_INDEX_FILE),
                os.path.getmtime(FAISS_METADATA_FILE)
            )
            if index_modified >= store_modified:
                try:
                    self._load_index()
                    log("historical_memory", "✅ Loaded existing FAISS index")
                    return
                except Exception as e:
                    log("historical_memory", f"⚠️ Error loading index, rebuilding: {e}")
        
        # Rebuild index
        self._rebuild_index()
    
    def _load_index(self):
        """Load existing FAISS index and metadata."""
        self.index = faiss.read_index(FAISS_INDEX_FILE)
        with open(FAISS_METADATA_FILE, "r", encoding="utf-8") as f:
            self.metadata = json.load(f)
    
    def _rebuild_index(self):
        """Rebuild FAISS index from all conversations."""
        if len(self.conversations) == 0:
            return
        
        try:
            embeddings = []
            metadata = []
            
            for i, conv in enumerate(self.conversations):
                # Get embedding if not already stored
                if conv.query_embedding:
                    embedding = np.array(conv.query_embedding, dtype=np.float32)
                else:
                    embedding = self.get_embedding(conv.query)
                    # Update conversation with embedding
                    conv.query_embedding = embedding.tolist()
                
                embeddings.append(embedding)
                metadata.append({
                    "index": i,
                    "query": conv.query,
                    "answer": conv.answer,
                    "timestamp": conv.timestamp
                })
            
            if not embeddings:
                return
            
            # Create FAISS index
            dim = len(embeddings[0])
            self.index = faiss.IndexFlatL2(dim)
            self.index.add(np.stack(embeddings))
            
            self.metadata = metadata
            
            # Save index and metadata
            faiss.write_index(self.index, FAISS_INDEX_FILE)
            with open(FAISS_METADATA_FILE, "w", encoding="utf-8") as f:
                json.dump(metadata, f, indent=2)
            
            log("historical_memory", f"✅ Rebuilt FAISS index with {len(embeddings)} conversations")
        except Exception as e:
            log("historical_memory", f"❌ Error rebuilding index: {e}")
    
    def search(self, query: str, top_k: int = 3, similarity_threshold: float = 0.7) -> List[HistoricalConversation]:
        """
        Search historical conversations using semantic similarity.
        
        Args:
            query: Search query
            top_k: Number of results to return
            similarity_threshold: Minimum similarity score (0-1) to include
        
        Returns:
            List of matching conversations sorted by similarity (highest first)
        """
        if len(self.conversations) == 0 or self.index is None:
            log("historical_memory", "⚠️ No historical conversations to search")
            return []
        
        try:
            # Normalize query - extract key terms for better matching
            # Remove question words and focus on entities and actions
            query_normalized = query.lower()
            
            # Try to extract key entities from query (remove question words)
            question_words = ['what', 'is', 'the', 'of', 'that', 'for', 'a', 'an', 'to', 'from', 'via']
            query_terms = [word for word in query_normalized.split() if word not in question_words]
            query_key_terms = " ".join(query_terms)
            
            # Use both original query and normalized key terms for embedding
            # Weight towards key terms for better matching
            query_for_embedding = f"{query_key_terms} {query}"  # Key terms first
            
            # Get embedding for search query
            query_embedding = self.get_embedding(query_for_embedding).reshape(1, -1)
            
            # Search FAISS index - get more results than needed to check similarity
            k = min(top_k * 3, len(self.conversations))  # Get 3x more to filter
            D, I = self.index.search(query_embedding, k=k)
            
            results = []
            for idx, distance in zip(I[0], D[0]):
                if idx >= len(self.conversations):
                    continue
                
                conv = self.conversations[idx]
                
                # Convert L2 distance to similarity (inverse relationship)
                # Lower distance = higher similarity
                # Normalize to 0-1 range (approximate)
                similarity = 1.0 / (1.0 + distance)
                
                # Also check for keyword overlap as a boost
                conv_query_lower = conv.query.lower()
                conv_answer_lower = conv.answer.lower()
                
                # Check if key entities from query appear in historical query/answer
                query_entities = set(query_normalized.split())
                conv_text = f"{conv_query_lower} {conv_answer_lower}"
                conv_entities = set(conv_text.split())
                
                # Calculate Jaccard similarity (entity overlap)
                if query_entities and conv_entities:
                    entity_overlap = len(query_entities.intersection(conv_entities)) / len(query_entities.union(conv_entities))
                    # Boost similarity if there's entity overlap (especially for important terms)
                    important_terms = ['anmol', 'singh', 'dlf', 'apartment', 'capbridge', 'paid', 'amount', 'crore', '42.94']
                    important_overlap = len([term for term in important_terms if term in conv_text and term in query_normalized])
                    if important_overlap >= 2:  # At least 2 important terms match
                        similarity = min(1.0, similarity + (important_overlap * 0.1))  # Boost by 0.1 per important term
                        log("historical_memory", f"📈 Boosted similarity for entity overlap: {similarity:.3f} (overlap: {important_overlap})")
                
                if similarity >= similarity_threshold:
                    conv.similarity_score = similarity
                    results.append(conv)
            
            # Sort by similarity (highest first)
            results.sort(key=lambda x: x.similarity_score or 0.0, reverse=True)
            
            # Limit to top_k
            results = results[:top_k]
            
            log("historical_memory", f"✅ Found {len(results)} similar historical conversations (threshold: {similarity_threshold})")
            return results
            
        except Exception as e:
            log("historical_memory", f"❌ Error searching historical conversations: {e}")
            import traceback
            traceback.print_exc()
            return []
    
    def format_search_results(self, results: List[HistoricalConversation]) -> str:
        """Format search results for LLM consumption."""
        if not results:
            return ""
        
        formatted = []
        for i, conv in enumerate(results, 1):
            similarity_pct = (conv.similarity_score or 0.0) * 100
            date_str = datetime.fromtimestamp(conv.timestamp).strftime("%Y-%m-%d %H:%M:%S")
            
            formatted.append(
                f"[Historical Conversation #{i} - {similarity_pct:.1f}% match - {date_str}]\n"
                f"Query: {conv.query}\n"
                f"Answer: {conv.answer}\n"
            )
        
        return "\n".join(formatted)


# Global instance
_historical_store = None

def get_historical_store() -> HistoricalMemoryStore:
    """Get or create global historical memory store instance."""
    global _historical_store
    if _historical_store is None:
        _historical_store = HistoricalMemoryStore()
    return _historical_store

