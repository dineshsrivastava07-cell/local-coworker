"""
Local Coworker - Memory Layer
ChromaDB vector database for semantic memory
"""

import logging
from typing import Optional, Dict, Any, List
from datetime import datetime
import chromadb
from chromadb.config import Settings as ChromaSettings

from core.config import get_settings, ChromaConfig
from core.models import MemoryDocument, MemoryQuery, MemoryResult
from core.exceptions import (
    CollectionNotFoundError,
    EmbeddingError,
    MemoryQueryError,
)
from layers.intelligence.ollama import get_ollama_client

logger = logging.getLogger(__name__)


class ChromaMemory:
    """
    ChromaDB-based semantic memory system
    
    Provides persistent vector storage for:
    - Task history
    - Document knowledge base
    - User preferences
    - Session context
    """
    
    def __init__(self, config: Optional[ChromaConfig] = None):
        self.config = config or get_settings().chroma
        self._client: Optional[chromadb.PersistentClient] = None
        self._collections: Dict[str, chromadb.Collection] = {}
        self._ollama = get_ollama_client()
    
    def _get_client(self) -> chromadb.PersistentClient:
        """Get or create ChromaDB client"""
        if self._client is None:
            self._client = chromadb.PersistentClient(
                path=self.config.persist_directory,
                settings=ChromaSettings(
                    anonymized_telemetry=False,
                    allow_reset=True,
                )
            )
        return self._client
    
    def _get_collection(self, name: str) -> chromadb.Collection:
        """Get or create a collection"""
        if name not in self._collections:
            client = self._get_client()
            self._collections[name] = client.get_or_create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"}
            )
        return self._collections[name]
    
    def _embed_text(self, text: str) -> List[float]:
        """Generate embedding using Ollama"""
        try:
            embeddings = self._ollama.embed_sync(text)
            if embeddings:
                return embeddings[0]
            raise EmbeddingError("No embedding returned")
        except Exception as e:
            logger.error(f"Embedding failed: {e}")
            raise EmbeddingError(f"Failed to generate embedding: {e}")
    
    def _embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts"""
        try:
            return self._ollama.embed_sync(texts)
        except Exception as e:
            logger.error(f"Batch embedding failed: {e}")
            raise EmbeddingError(f"Failed to generate embeddings: {e}")
    
    # ========================================================================
    # Core Operations
    # ========================================================================
    
    def add(
        self,
        content: str,
        collection: str,
        metadata: Optional[Dict[str, Any]] = None,
        doc_id: Optional[str] = None,
    ) -> MemoryDocument:
        """
        Add a document to memory
        
        Args:
            content: Text content to store
            collection: Collection name
            metadata: Optional metadata
            doc_id: Optional document ID (auto-generated if not provided)
        
        Returns:
            MemoryDocument with ID and embedding
        """
        import uuid
        
        doc_id = doc_id or str(uuid.uuid4())
        metadata = metadata or {}
        metadata["created_at"] = datetime.utcnow().isoformat()
        
        # Generate embedding
        embedding = self._embed_text(content)
        
        # Store in collection
        coll = self._get_collection(collection)
        coll.add(
            ids=[doc_id],
            documents=[content],
            embeddings=[embedding],
            metadatas=[metadata],
        )
        
        logger.info(f"Added document {doc_id} to collection {collection}")
        
        return MemoryDocument(
            id=doc_id,
            content=content,
            metadata=metadata,
            collection=collection,
            embedding=embedding,
        )
    
    def add_many(
        self,
        documents: List[Dict[str, Any]],
        collection: str,
    ) -> List[MemoryDocument]:
        """
        Add multiple documents to memory
        
        Args:
            documents: List of {"content": str, "metadata": dict, "id": str (optional)}
            collection: Collection name
        
        Returns:
            List of MemoryDocument objects
        """
        import uuid
        
        ids = []
        contents = []
        metadatas = []
        
        for doc in documents:
            doc_id = doc.get("id") or str(uuid.uuid4())
            content = doc["content"]
            metadata = doc.get("metadata", {})
            metadata["created_at"] = datetime.utcnow().isoformat()
            
            ids.append(doc_id)
            contents.append(content)
            metadatas.append(metadata)
        
        # Generate embeddings in batch
        embeddings = self._embed_texts(contents)
        
        # Store in collection
        coll = self._get_collection(collection)
        coll.add(
            ids=ids,
            documents=contents,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        
        logger.info(f"Added {len(documents)} documents to collection {collection}")
        
        return [
            MemoryDocument(
                id=ids[i],
                content=contents[i],
                metadata=metadatas[i],
                collection=collection,
                embedding=embeddings[i],
            )
            for i in range(len(documents))
        ]
    
    def query(
        self,
        query: str,
        collection: str,
        n_results: int = 5,
        where: Optional[Dict[str, Any]] = None,
        include_embeddings: bool = False,
    ) -> MemoryResult:
        """
        Query memory for similar documents
        
        Args:
            query: Query text
            collection: Collection to search
            n_results: Number of results to return
            where: Optional metadata filter
            include_embeddings: Whether to include embeddings in results
        
        Returns:
            MemoryResult with matching documents
        """
        try:
            coll = self._get_collection(collection)
            
            # Generate query embedding
            query_embedding = self._embed_text(query)
            
            # Query collection
            results = coll.query(
                query_embeddings=[query_embedding],
                n_results=n_results,
                where=where,
                include=["documents", "metadatas", "distances"] + (["embeddings"] if include_embeddings else []),
            )
            
            # Parse results
            documents = []
            distances = results.get("distances", [[]])[0] if results.get("distances") else None
            
            for i, doc_id in enumerate(results["ids"][0]):
                doc = MemoryDocument(
                    id=doc_id,
                    content=results["documents"][0][i] if results.get("documents") else "",
                    metadata=results["metadatas"][0][i] if results.get("metadatas") else {},
                    collection=collection,
                    embedding=results["embeddings"][0][i] if include_embeddings and results.get("embeddings") else None,
                )
                documents.append(doc)
            
            return MemoryResult(
                documents=documents,
                distances=distances,
                total_results=len(documents),
            )
            
        except Exception as e:
            logger.error(f"Memory query failed: {e}")
            raise MemoryQueryError(f"Failed to query memory: {e}")
    
    def get(self, doc_id: str, collection: str) -> Optional[MemoryDocument]:
        """Get a specific document by ID"""
        try:
            coll = self._get_collection(collection)
            results = coll.get(ids=[doc_id], include=["documents", "metadatas"])
            
            if not results["ids"]:
                return None
            
            return MemoryDocument(
                id=doc_id,
                content=results["documents"][0],
                metadata=results["metadatas"][0],
                collection=collection,
            )
        except Exception as e:
            logger.error(f"Failed to get document {doc_id}: {e}")
            return None
    
    def update(
        self,
        doc_id: str,
        collection: str,
        content: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Update a document"""
        try:
            coll = self._get_collection(collection)
            
            update_kwargs = {"ids": [doc_id]}
            
            if content:
                update_kwargs["documents"] = [content]
                update_kwargs["embeddings"] = [self._embed_text(content)]
            
            if metadata:
                metadata["updated_at"] = datetime.utcnow().isoformat()
                update_kwargs["metadatas"] = [metadata]
            
            coll.update(**update_kwargs)
            logger.info(f"Updated document {doc_id} in collection {collection}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to update document {doc_id}: {e}")
            return False
    
    def delete(self, doc_id: str, collection: str) -> bool:
        """Delete a document"""
        try:
            coll = self._get_collection(collection)
            coll.delete(ids=[doc_id])
            logger.info(f"Deleted document {doc_id} from collection {collection}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete document {doc_id}: {e}")
            return False
    
    def delete_collection(self, collection: str) -> bool:
        """Delete an entire collection"""
        try:
            client = self._get_client()
            client.delete_collection(collection)
            if collection in self._collections:
                del self._collections[collection]
            logger.info(f"Deleted collection {collection}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete collection {collection}: {e}")
            return False
    
    def list_collections(self) -> List[str]:
        """List all collections"""
        client = self._get_client()
        return [c.name for c in client.list_collections()]
    
    def collection_count(self, collection: str) -> int:
        """Get document count in a collection"""
        try:
            coll = self._get_collection(collection)
            return coll.count()
        except Exception:
            return 0
    
    # ========================================================================
    # Convenience Methods
    # ========================================================================
    
    def store_task(
        self,
        task_description: str,
        result: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> MemoryDocument:
        """Store a completed task for future reference"""
        metadata = metadata or {}
        metadata["type"] = "task"
        metadata["task"] = task_description
        
        content = f"Task: {task_description}\nResult: {result}"
        return self.add(content, self.config.collection_tasks, metadata)
    
    def store_preference(
        self,
        key: str,
        value: Any,
        description: str = "",
    ) -> MemoryDocument:
        """Store a user preference"""
        content = f"Preference: {key} = {value}"
        if description:
            content += f"\nDescription: {description}"
        
        metadata = {
            "type": "preference",
            "key": key,
            "value": str(value),
        }
        
        # Use key as ID to allow updates
        return self.add(content, self.config.collection_preferences, metadata, doc_id=f"pref_{key}")
    
    def get_preference(self, key: str) -> Optional[Any]:
        """Get a user preference"""
        doc = self.get(f"pref_{key}", self.config.collection_preferences)
        if doc and doc.metadata:
            return doc.metadata.get("value")
        return None
    
    def store_context(self, context: Dict[str, Any]) -> MemoryDocument:
        """Store session context"""
        import json
        content = json.dumps(context, indent=2)
        return self.add(
            content,
            self.config.collection_context,
            {"type": "session_context"},
            doc_id="current_context"
        )
    
    def get_relevant_context(self, query: str, n_results: int = 3) -> List[MemoryDocument]:
        """Get relevant context for a query across all collections"""
        all_docs = []
        
        for collection in [
            self.config.collection_tasks,
            self.config.collection_documents,
            self.config.collection_context,
        ]:
            try:
                result = self.query(query, collection, n_results=n_results)
                all_docs.extend(result.documents)
            except Exception as e:
                logger.warning(f"Failed to query collection {collection}: {e}")
        
        # Sort by relevance (if we had distances, we could sort by those)
        return all_docs[:n_results]


# Singleton instance
_chroma_memory: Optional[ChromaMemory] = None


def get_memory() -> ChromaMemory:
    """Get singleton ChromaMemory instance"""
    global _chroma_memory
    if _chroma_memory is None:
        _chroma_memory = ChromaMemory()
    return _chroma_memory


def reset_memory():
    """Reset memory singleton"""
    global _chroma_memory
    _chroma_memory = None
