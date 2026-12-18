# ─────────────────────────────────────────────────────────────────────────────
# MODULE  : src/core/vector_store.py
# PURPOSE : ChromaDB wrapper for semantic memory storage and kNN retrieval.
# ROLE    : Core persistence layer 1 of 2 (semantic/vector side).
# TOUCHED : When changing collection schema, embedding dimensions, or ChromaDB
#           client initialization. Do NOT call directly from scripts — use
#           the orchestrator or export_memories.py for external access.
# ─────────────────────────────────────────────────────────────────────────────
"""
Vector store implementation using ChromaDB

Provides semantic memory storage and retrieval using vector embeddings.
"""

import asyncio
import ast
import hashlib
import json
from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone
from pathlib import Path

from src.models.memory import (
    InjectionPolicy,
    Memory,
    MemoryMetadata,
    RetentionPolicy,
    TYPE_DECAY_RATES,
)
from src.models.query import SearchResult, SearchFilters
from src.core.embeddings import get_embedding_service
from src.utils.config import get_config
from src.utils.logger import get_logger
from src.utils.validators import validate_memory_content, validate_limit

logger = get_logger(__name__)


def _parse_system_metadata(metadata: Dict[str, Any], custom_metadata: Dict[str, Any]) -> Dict[str, Any]:
    """Recover system_metadata from ChromaDB storage (JSON string or nested dict)."""
    raw = metadata.get("system_metadata")
    if raw is None:
        raw = custom_metadata.pop("system_metadata", None)
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return {}


def _matches_search_filters(memory: Memory, filters: Optional[SearchFilters]) -> bool:
    """Apply the documented metadata filter contract to one reconstructed memory."""
    if filters is None:
        return True

    metadata = memory.metadata

    def enum_value(value: Any) -> Any:
        return getattr(value, "value", value)

    exact_values = {
        "memory_type": enum_value(metadata.memory_type),
        "domain": enum_value(metadata.domain),
        "category": metadata.category,
        "source": enum_value(metadata.source),
        "project": metadata.project or "",
        "workspace": metadata.workspace or "",
        "file_path": metadata.file_path or "",
        "session_id": str(metadata.session_id) if metadata.session_id else "",
    }
    for name in exact_values:
        expected = getattr(filters, name, None)
        if expected is not None and str(exact_values[name]) != str(expected):
            return False

    if filters.min_score is not None and metadata.score < filters.min_score:
        return False
    if filters.max_score is not None and metadata.score > filters.max_score:
        return False

    if filters.tags:
        available_tags = {str(tag).strip() for tag in (metadata.tags or [])}
        requested_tags = {str(tag).strip() for tag in filters.tags}
        if not requested_tags.issubset(available_tags):
            return False

    if filters.related_entities:
        available_entities = {str(entity_id) for entity_id in memory.related_entities}
        requested_entities = {str(entity_id) for entity_id in filters.related_entities}
        if not requested_entities.issubset(available_entities):
            return False

    def utc_naive(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    created_at = utc_naive(metadata.created_at)
    if filters.start_date is not None and created_at < utc_naive(filters.start_date):
        return False
    if filters.end_date is not None and created_at > utc_naive(filters.end_date):
        return False

    return True


class VectorStore:
    """
    Vector store for semantic memory using ChromaDB
    
    Stores memories with their vector embeddings and provides
    similarity-based search capabilities.
    """
    
    def __init__(self, collection_name: Optional[str] = None, persist_directory: Optional[str] = None):
        """
        Initialize vector store
        
        Args:
            collection_name: Name of the ChromaDB collection
            persist_directory: Directory for persistent storage
        """
        self.config = get_config()
        self.collection_name = collection_name or self.config.elefante.vector_store.collection_name
        self.persist_directory = persist_directory or self.config.elefante.vector_store.persist_directory
        self.distance_metric = self.config.elefante.vector_store.distance_metric
        
        self._client = None
        self._collection = None
        self._embedding_service = get_embedding_service()
        
        logger.info(
            "initializing_vector_store",
            collection=self.collection_name,
            persist_dir=self.persist_directory
        )
    
    def _initialize_client(self):
        """Initialize ChromaDB client (lazy loading)"""
        if self._client is not None:
            return
        
        try:
            import chromadb
            from chromadb.config import Settings
            
            # Create persist directory if it doesn't exist
            Path(self.persist_directory).mkdir(parents=True, exist_ok=True)
            
            # Initialize client with persistent storage
            self._client = chromadb.PersistentClient(
                path=self.persist_directory,
                settings=Settings(
                    anonymized_telemetry=self.config.elefante.anonymized_telemetry,
                    allow_reset=True
                )
            )
            
            # Get or create collection
            self._collection = self._client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": self.distance_metric}
            )
            
            logger.info(
                "chromadb_initialized",
                collection=self.collection_name,
                count=self._collection.count()
            )
            
        except ImportError:
            logger.error("chromadb_not_installed")
            raise ImportError(
                "chromadb not installed. "
                "Install with: pip install chromadb"
            )
        except Exception as e:
            logger.error("failed_to_initialize_chromadb", error=str(e))
            raise

    @staticmethod
    def _matches_filters(memory: Memory, filters: Optional[SearchFilters]) -> bool:
        """Evaluate filters after Chroma reconstructs its primitive metadata."""
        return _matches_search_filters(memory, filters)
    
    async def add_memory(self, memory: Memory) -> str:
        """
        Add a memory to the vector store
        
        Args:
            memory: Memory object to store
            
        Returns:
            Memory ID as string
        """
        self._initialize_client()
        
        # Validate content
        validate_memory_content(memory.content)
        
        # Generate embedding if not provided
        if memory.embedding is None:
            logger.debug("generating_embedding", memory_id=str(memory.id))
            memory.embedding = await self._embedding_service.generate_embedding(memory.content)
        
        # Prepare metadata for ChromaDB
        metadata = {
            # Core Identity
            "created_at": memory.metadata.created_at.isoformat(),
            "created_by": memory.metadata.created_by,
            
            # Classification
            "domain": memory.metadata.domain.value if hasattr(memory.metadata.domain, 'value') else str(memory.metadata.domain),
            "category": memory.metadata.category,
            "memory_type": memory.metadata.memory_type.value if hasattr(memory.metadata.memory_type, 'value') else str(memory.metadata.memory_type),
            
            # Semantic Metadata
            "score": memory.metadata.score,
            "confidence": memory.metadata.confidence,
            "tags": ",".join(memory.metadata.tags) if memory.metadata.tags else "",
            "keywords": ",".join(memory.metadata.keywords) if memory.metadata.keywords else "",
            
            # Relationships (IDs only, graph stores full relationships)
            "status": memory.metadata.status.value if hasattr(memory.metadata.status, 'value') else str(memory.metadata.status),
            "relationship_type": memory.metadata.relationship_type.value if getattr(memory.metadata, "relationship_type", None) else "",
            "parent_id": str(memory.metadata.parent_id) if memory.metadata.parent_id else "",
            "related_memory_ids": ",".join(str(x) for x in (memory.metadata.related_memory_ids or [])),
            "related_entities": ",".join(str(x) for x in (memory.related_entities or [])),
            "conflict_ids": ",".join(str(x) for x in (memory.metadata.conflict_ids or [])),
            "supersedes_id": str(memory.metadata.supersedes_id) if memory.metadata.supersedes_id else "",
            "superseded_by_id": str(memory.metadata.superseded_by_id) if memory.metadata.superseded_by_id else "",
            
            # Source Attribution
            "source": memory.metadata.source.value if hasattr(memory.metadata.source, 'value') else str(memory.metadata.source),
            "source_reliability": memory.metadata.source_reliability,
            "verified": memory.metadata.verified,
            
            # Context Anchoring
            "project": memory.metadata.project or "",
            "workspace": memory.metadata.workspace or "",
            "file_path": memory.metadata.file_path or "",
            "session_id": str(memory.metadata.session_id) if memory.metadata.session_id else "",

            # Governance (stored as primitives for Chroma compatibility)
            "retention_policy": getattr(memory.metadata.retention_policy, "value", memory.metadata.retention_policy),
            "injection_policy": getattr(memory.metadata.injection_policy, "value", memory.metadata.injection_policy),
            "scope": memory.metadata.scope or "",
            "trigger": json.dumps(memory.metadata.trigger or []),
            "user_locked": memory.metadata.user_locked,
            
            # Temporal Intelligence
            "last_accessed": memory.metadata.last_accessed.isoformat(),
            "last_modified": memory.metadata.last_modified.isoformat() if getattr(memory.metadata, "last_modified", None) else datetime.utcnow().isoformat(),
            "access_count": memory.metadata.access_count,
            
            # Quality & Lifecycle
            "version": memory.metadata.version,
            "deprecated": memory.metadata.deprecated,
            "archived": getattr(memory.metadata, "archived", False),
        }
        
        # Extract useful fields from custom_metadata to top level
        cm = memory.metadata.custom_metadata or {}
        metadata["summary"] = cm.get("summary", memory.content[:150])
        # Also preserve title at top level
        metadata["title"] = cm.get("title", "")

        # Cognitive Retrieval fields (Chroma metadata values must be primitives).
        # Store list fields as JSON strings and reconstruct on read.
        concepts = memory.metadata.concepts or cm.get("concepts")
        if isinstance(concepts, list):
            metadata["concepts"] = json.dumps(concepts)
        elif isinstance(concepts, str) and concepts.strip():
            metadata["concepts"] = concepts

        surfaces_when = memory.metadata.surfaces_when or cm.get("surfaces_when")
        if isinstance(surfaces_when, list):
            metadata["surfaces_when"] = json.dumps(surfaces_when)
        elif isinstance(surfaces_when, str) and surfaces_when.strip():
            metadata["surfaces_when"] = surfaces_when

        recall_cues = memory.metadata.recall_cues or cm.get("recall_cues")
        if isinstance(recall_cues, list):
            metadata["recall_cues"] = json.dumps(recall_cues)
        elif isinstance(recall_cues, str) and recall_cues.strip():
            metadata["recall_cues"] = recall_cues

        authority_score = memory.metadata.authority_score
        if authority_score is not None:
            metadata["authority_score"] = float(authority_score)
        
        # Merge custom metadata (flattened for ChromaDB)
        if memory.metadata.custom_metadata:
            for k, v in memory.metadata.custom_metadata.items():
                if k not in metadata: # Don't overwrite core fields
                    # Chroma metadata only permits primitives. Provenance is a
                    # durable structured contract, so JSON—not Python repr—is
                    # required for lossless round-trip and legacy recovery.
                    if k == "elefante_source" and isinstance(v, dict):
                        metadata[k] = json.dumps(v, sort_keys=True)
                    else:
                        metadata[k] = str(v) if not isinstance(v, (str, int, float, bool)) else v
        
        # Persist system_metadata as JSON string (ADV-001: token intelligence roundtrip)
        if memory.metadata.system_metadata:
            metadata["system_metadata"] = json.dumps(memory.metadata.system_metadata)
        
        # Add to collection
        try:
            await asyncio.to_thread(
                self._collection.add,
                ids=[str(memory.id)],
                embeddings=[memory.embedding],
                documents=[memory.content],
                metadatas=[metadata]
            )
            
            # Handle both enum and string types for memory_type
            mem_type = memory.metadata.memory_type
            if hasattr(mem_type, 'value'):
                mem_type = mem_type.value
            
            logger.info(
                "memory_added",
                memory_id=str(memory.id),
                type=mem_type
            )
            
            return str(memory.id)
            
        except Exception as e:
            logger.error("failed_to_add_memory", memory_id=str(memory.id), error=str(e))
            raise
    
    async def search(
        self,
        query: str,
        limit: int = 10,
        filters: Optional[SearchFilters] = None,
        where_override: Optional[Dict[str, Any]] = None,
        min_similarity: Optional[float] = None,
        apply_temporal_decay: bool = True
    ) -> List[SearchResult]:
        """
        Search for similar memories with optional temporal decay
        
        Args:
            query: Search query text
            limit: Maximum number of results
            filters: Optional filters to apply
            min_similarity: Minimum similarity threshold (0-1)
            apply_temporal_decay: Apply temporal strength scoring (default: True)
            
        Returns:
            List of search results with scores
        """
        self._initialize_client()
        
        # Validate inputs
        limit = validate_limit(limit)
        min_similarity = (
            self.config.elefante.orchestrator.min_similarity
            if min_similarity is None
            else min_similarity
        )
        
        # Check if temporal decay is enabled in config
        temporal_enabled = (
            apply_temporal_decay and
            hasattr(self.config.elefante, 'temporal_decay') and
            self.config.elefante.temporal_decay.enabled
        )
        
        # Get more results if temporal decay is enabled (for re-ranking)
        search_limit = limit * 2 if temporal_enabled else limit
        if filters is not None or where_override:
            # Chroma can apply only the primitive portion of SearchFilters in
            # its query. Fetch a bounded candidate window before evaluating
            # tags, dates, relationships, and the remaining fields locally.
            search_limit = max(search_limit, max(limit * 3, 10))
        
        # Deterministic query expansion to improve semantic recall for novel phrasings
        def _expand_query_text(q: str) -> str:
            ql = (q or "").lower()
            expansions: list[str] = []

            # Core concept expansions (no LLM, static, enforceable)
            if any(k in ql for k in ["ide", "editor", "vs code", "vscode", "visual studio code"]):
                expansions += ["editor", "IDE", "VS Code", "Visual Studio Code", "Copilot"]
            if any(k in ql for k in ["indent", "whitespace", "formatting", "tabs", "spaces"]):
                expansions += ["indentation", "spaces", "tabs", "Python formatting", "code style"]
            if any(k in ql for k in ["docstring", "document", "documentation", "args", "returns", "raises"]):
                expansions += ["docstrings", "Google style", "Args", "Returns", "Raises", "function documentation"]
            if any(k in ql for k in ["api", "endpoint", "response", "json", "error"]):
                expansions += ["API response format", "JSON structure", "success boolean", "error field"]
            if any(k in ql for k in ["git", "branch", "workflow", "feature", "pull request", "pr", "main"]):
                expansions += ["feature branch", "feat/", "pull request", "PR", "main branch", "branch naming"]
            if any(k in ql for k in ["test", "pytest", "verify", "commit", "push"]):
                expansions += ["pytest", "pre-commit", "before push", "tests must pass"]
            if any(k in ql for k in ["performance", "latency", "query", "database", "index"]):
                expansions += ["database query performance", "100ms", "index", "optimize query"]
            if any(k in ql for k in ["framework", "rest", "django", "fastapi", "api"]):
                expansions += ["FastAPI", "REST", "Django", "OpenAPI docs"]

            # Merge unique expansions with original query
            if expansions:
                expanded = q + " \n" + " ".join(sorted(set(expansions)))
                return expanded
            return q

        expanded_query = _expand_query_text(query)

        # Generate query embedding
        query_sha256 = hashlib.sha256(query.encode("utf-8")).hexdigest()
        logger.debug(
            "searching_memories",
            query_sha256=query_sha256,
            limit=limit,
            temporal_decay=temporal_enabled,
        )
        query_embedding = await self._embedding_service.generate_embedding(expanded_query)
        
        # Build where clause from filters
        where_clause = self._build_where_clause(filters) if filters else None

        # Allow callers (e.g. federated search) to inject additional metadata filters.
        # ChromaDB filtering is limited; prefer a simple merge over complex boolean operators.
        if where_override:
            if where_clause:
                where_clause = {**where_clause, **where_override}
            else:
                where_clause = where_override
        
        # Perform search
        try:
            results = await asyncio.to_thread(
                self._collection.query,
                query_embeddings=[query_embedding],
                n_results=search_limit,
                where=self._wrap_chroma_where(where_clause),
                include=["documents", "metadatas", "distances"]
            )
            
            # Convert to SearchResult objects
            search_results = []
            current_time = datetime.utcnow()
            
            if results and results['ids'] and len(results['ids'][0]) > 0:
                for i in range(len(results['ids'][0])):
                    memory_id = results['ids'][0][i]
                    content = results['documents'][0][i]
                    metadata_dict = results['metadatas'][0][i]
                    distance = results['distances'][0][i]
                    
                    # Convert distance to similarity score (0-1)
                    # For cosine distance: similarity = 1 - distance
                    similarity = 1.0 - distance
                    
                    # Clamp similarity to [0.0, 1.0] to handle floating-point precision issues
                    similarity = max(0.0, min(1.0, similarity))
                    
                    # Filter by minimum similarity
                    if similarity < min_similarity:
                        continue
                    
                    # Reconstruct memory object
                    memory = self._reconstruct_memory(memory_id, content, metadata_dict)
                    if not self._matches_filters(memory, filters):
                        continue
                    memory.similarity_score = similarity
                    
                    # Apply temporal decay if enabled
                    final_score = similarity
                    if temporal_enabled:
                        # Calculate temporal strength
                        temporal_score = memory.calculate_relevance_score(current_time)
                        
                        # Blend semantic and temporal scores
                        semantic_weight = self.config.elefante.temporal_decay.semantic_weight
                        temporal_weight = self.config.elefante.temporal_decay.temporal_weight
                        final_score = (semantic_weight * similarity) + (temporal_weight * temporal_score)

                        # The temporal model can yield values > 1.0 (due to reinforcement).
                        # Clamp final score to the SearchResult contract.
                        final_score = max(0.0, min(1.0, final_score))
                        
                        # Reinforcement (record_access + persist) is gated by composite
                        # score in the orchestrator. Do NOT increment here — the score
                        # is not yet known at this layer.
                    
                    # Create search result
                    result = SearchResult(
                        memory=memory,
                        score=final_score,
                        source="vector",
                        vector_score=similarity
                    )
                    
                    search_results.append(result)
            
            # Re-sort by final score if temporal decay was applied
            if temporal_enabled:
                search_results.sort(key=lambda x: x.score, reverse=True)
            search_results = search_results[:limit]
            
            logger.info(
                "search_completed",
                query_sha256=query_sha256,
                results_count=len(search_results),
                temporal_decay=temporal_enabled
            )
            
            return search_results
            
        except Exception as e:
            logger.error(
                "search_failed",
                query_sha256=query_sha256,
                error_type=type(e).__name__,
            )
            raise
    
    @staticmethod
    def _wrap_chroma_where(
        where_clause: Optional[Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        """Combine multi-condition where clauses with $and.

        ChromaDB >= 1.x rejects flat multi-key where dicts ("Expected where
        to have exactly one operator"); AND semantics must be wrapped in an
        explicit $and expression. Single-condition clauses stay unwrapped.
        """
        if where_clause and len(where_clause) > 1:
            return {"$and": [{key: value} for key, value in where_clause.items()]}
        return where_clause

    def _build_where_clause(self, filters: SearchFilters) -> Dict[str, Any]:
        """Build ChromaDB where clause from filters"""
        where = {}
        
        if filters.memory_type is not None:
            where["memory_type"] = filters.memory_type
        
        if filters.domain is not None:
            where["domain"] = filters.domain
        
        if filters.category is not None:
            where["category"] = filters.category
        
        if filters.source is not None:
            where["source"] = filters.source
        
        if filters.project is not None:
            where["project"] = filters.project

        if filters.workspace is not None:
            where["workspace"] = filters.workspace
        
        if filters.min_score is not None:
            where["score"] = {"$gte": filters.min_score}
        
        # Note: ChromaDB has limited filtering capabilities
        # Complex filters (tags, dates) may need post-processing
        
        return where if where else None
    
    def _reconstruct_memory(self, memory_id: str, content: str, metadata: Dict[str, Any]) -> Memory:
        """Reconstruct Memory object from ChromaDB data."""
        from src.models.memory import (
            DomainType,
            MemoryStatus,
            MemoryType,
            SourceType,
        )
        from src.models.entity import RelationshipType
        
        # Helper to safely get enum value
        def get_enum_value(enum_class, value, default):
            if not value:
                return default
            try:
                return enum_class(value)
            except (ValueError, KeyError):
                return default
        
        # Identify custom metadata (unknown fields) for restoration
        known_keys = {
            "created_at", "timestamp", "created_by", "domain",
            "category", "memory_type", "subcategory", "score", "importance",
            "confidence", "tags", "keywords", "status", "parent_id",
            "relationship_type", "related_memory_ids", "related_entities", "conflict_ids", "supersedes_id", "superseded_by_id",
            "source", "source_reliability", "verified", "project", "workspace", "file_path",
            "session_id", "last_accessed", "last_modified", "access_count", "version", "deprecated", "archived",
            # Cognitive Retrieval
            "concepts", "surfaces_when", "authority_score",
            # Governance
            "retention_policy", "injection_policy", "scope", "trigger", "user_locked",
            # Token Intelligence
            "system_metadata",
        }
        custom_metadata = {k: v for k, v in metadata.items() if k not in known_keys}

        raw_source = custom_metadata.get("elefante_source")
        if isinstance(raw_source, str) and raw_source.strip():
            try:
                parsed_source = json.loads(raw_source)
            except json.JSONDecodeError:
                try:
                    parsed_source = ast.literal_eval(raw_source)
                except (ValueError, SyntaxError):
                    parsed_source = None
            if isinstance(parsed_source, dict):
                custom_metadata["elefante_source"] = parsed_source

        # Also restore nested custom_metadata if present (stored by VectorStore).
        embedded_custom = metadata.get("custom_metadata")
        if isinstance(embedded_custom, dict):
            # Embedded custom metadata should win over loose/unknown keys.
            custom_metadata = {**custom_metadata, **embedded_custom}
        elif isinstance(embedded_custom, str) and embedded_custom.strip():
            try:
                parsed = __import__("json").loads(embedded_custom)
                if isinstance(parsed, dict):
                    custom_metadata = {**custom_metadata, **parsed}
            except Exception:
                pass
        
        # Helper to parse UUID lists from comma-separated strings
        def parse_uuid_list(value: Any) -> List[UUID]:
            if not value:
                return []
            if isinstance(value, list):
                out: List[UUID] = []
                for item in value:
                    try:
                        out.append(UUID(str(item)))
                    except Exception:
                        continue
                return out
            if isinstance(value, str):
                parts = [p.strip() for p in value.split(",") if p.strip()]
                out: List[UUID] = []
                for p in parts:
                    try:
                        out.append(UUID(p))
                    except Exception:
                        continue
                return out
            return []

        def parse_string_list(value: Any) -> List[str]:
            if value is None:
                return []
            if isinstance(value, list):
                return [str(x).strip() for x in value if str(x).strip()]
            if isinstance(value, str):
                s = value.strip()
                if not s:
                    return []
                # JSON list (preferred)
                if s.startswith("[") and s.endswith("]"):
                    try:
                        parsed = json.loads(s)
                        if isinstance(parsed, list):
                            return [str(x).strip() for x in parsed if str(x).strip()]
                    except Exception:
                        # Python repr list fallback
                        try:
                            parsed = ast.literal_eval(s)
                            if isinstance(parsed, list):
                                return [str(x).strip() for x in parsed if str(x).strip()]
                        except Exception:
                            pass
                # Comma-joined fallback
                if "," in s:
                    return [p.strip() for p in s.split(",") if p.strip()]
                return [s]
            return []

        # Cognitive fields (prefer top-level; fall back to custom_metadata)
        raw_concepts = metadata.get("concepts")
        if raw_concepts is None:
            raw_concepts = custom_metadata.get("concepts")
        concepts = parse_string_list(raw_concepts)

        raw_surfaces = metadata.get("surfaces_when")
        if raw_surfaces is None:
            raw_surfaces = custom_metadata.get("surfaces_when")
        surfaces_when = parse_string_list(raw_surfaces)

        raw_recall_cues = metadata.get("recall_cues")
        if raw_recall_cues is None:
            raw_recall_cues = custom_metadata.get("recall_cues")
        recall_cues = parse_string_list(raw_recall_cues)

        raw_authority = metadata.get("authority_score")
        if raw_authority is None:
            raw_authority = custom_metadata.get("authority_score")
        authority_score = 0.5
        if raw_authority is not None and str(raw_authority).strip() != "":
            try:
                authority_score = float(raw_authority)
            except Exception:
                authority_score = 0.5
        authority_score = max(0.0, min(1.0, authority_score))

        # Canonicalize for stable concept-overlap scoring (safe, does not rewrite content).
        try:
            from src.utils.curation import (
                canonicalize_concepts,
                canonicalize_recall_cues,
                canonicalize_surfaces_when,
            )

            concepts = canonicalize_concepts(concepts)
            surfaces_when = canonicalize_surfaces_when(surfaces_when)
            recall_cues = canonicalize_recall_cues(recall_cues)
        except Exception:
            pass

        # Parse metadata with backward compatibility
        memory_metadata = MemoryMetadata(
            # Core Identity
            created_at=datetime.fromisoformat(metadata.get("created_at", metadata.get("timestamp", datetime.utcnow().isoformat()))),
            created_by=metadata.get("created_by", "user"),
            
            # Classification
            domain=get_enum_value(DomainType, metadata.get("domain"), DomainType.REFERENCE),
            category=metadata.get("category", "general"),
            memory_type=get_enum_value(MemoryType, metadata.get("memory_type"), MemoryType.CONVERSATION),
            
            # Semantic
            score=int(metadata.get("score", metadata.get("importance", 100))),
            confidence=metadata.get("confidence", 0.7),
            tags=metadata.get("tags", "").split(",") if metadata.get("tags") else [],
            keywords=metadata.get("keywords", "").split(",") if metadata.get("keywords") else [],

            # Cognitive Retrieval
            concepts=concepts,
            surfaces_when=surfaces_when,
            recall_cues=recall_cues,
            authority_score=authority_score,
            
            # Relationships
            status=get_enum_value(MemoryStatus, metadata.get("status"), MemoryStatus.NEW),
            relationship_type=get_enum_value(
                RelationshipType,
                metadata.get("relationship_type"),
                None,
            ),
            parent_id=UUID(metadata["parent_id"]) if metadata.get("parent_id") else None,
            related_memory_ids=parse_uuid_list(metadata.get("related_memory_ids")),
            conflict_ids=parse_uuid_list(metadata.get("conflict_ids")),
            supersedes_id=UUID(metadata["supersedes_id"]) if metadata.get("supersedes_id") else None,
            superseded_by_id=UUID(metadata["superseded_by_id"]) if metadata.get("superseded_by_id") else None,
            
            # Source
            source=get_enum_value(SourceType, metadata.get("source"), SourceType.USER_INPUT),
            source_reliability=metadata.get("source_reliability", 0.9),
            verified=metadata.get("verified", False),
            
            # Context
            project=metadata.get("project") or None,
            workspace=metadata.get("workspace") or None,
            file_path=metadata.get("file_path") or None,
            session_id=UUID(metadata["session_id"]) if metadata.get("session_id") else None,

            # Governance
            retention_policy=get_enum_value(
                RetentionPolicy,
                metadata.get("retention_policy"),
                RetentionPolicy.MANAGED,
            ),
            injection_policy=get_enum_value(
                InjectionPolicy,
                metadata.get("injection_policy"),
                InjectionPolicy.RANKED,
            ),
            scope=metadata.get("scope") or None,
            trigger=parse_string_list(metadata.get("trigger")),
            user_locked=bool(metadata.get("user_locked", False)),
            
            # Temporal
            last_accessed=datetime.fromisoformat(metadata.get("last_accessed", datetime.utcnow().isoformat())),
            last_modified=datetime.fromisoformat(metadata.get("last_modified", datetime.utcnow().isoformat())),
            access_count=metadata.get("access_count", 0),
            
            # Quality
            version=metadata.get("version", 1),
            deprecated=metadata.get("deprecated", False),
            archived=metadata.get("archived", False),
            custom_metadata=custom_metadata,
            system_metadata=_parse_system_metadata(metadata, custom_metadata),
        )

        # Derive decay_rate from memory_type (not stored in ChromaDB — always
        # recompute so old memories get correct half-life on reconstruction).
        raw_mem_type = metadata.get("memory_type", "conversation")
        type_key = str(raw_mem_type).split(".")[-1].lower()
        memory_metadata.decay_rate = TYPE_DECAY_RATES.get(type_key, 0.01)

        # Create memory object
        memory = Memory(
            id=UUID(memory_id),
            content=content,
            metadata=memory_metadata,
            related_entities=parse_uuid_list(metadata.get("related_entities")),
        )

        return memory
    
    async def find_by_title(self, title: str) -> Optional[Memory]:
        """
        Find a memory by its exact semantic title
        
        Args:
            title: The exact semantic title to search for
            
        Returns:
            Memory object if found, None otherwise
        """
        self._initialize_client()
        
        try:
            # Query by metadata title
            result = await asyncio.to_thread(
                self._collection.get,
                where={"title": title},
                include=["documents", "metadatas", "embeddings"],
                limit=1
            )
            
            if result and result['ids'] and len(result['ids']) > 0:
                memory = self._reconstruct_memory(
                    result['ids'][0],
                    result['documents'][0],
                    result['metadatas'][0]
                )
                # Handle embeddings check safely (numpy array safe)
                embeddings = result.get('embeddings')
                if embeddings is not None and len(embeddings) > 0:
                    memory.embedding = embeddings[0]
                else:
                    memory.embedding = None
                return memory
                
            return None
            
        except Exception as e:
            logger.error(f"failed_to_find_by_title: {e}")
            return None
    async def get_memory(self, memory_id: UUID) -> Optional[Memory]:
        """
        Get a specific memory by ID
        
        Args:
            memory_id: Memory UUID
            
        Returns:
            Memory object or None if not found
        """
        self._initialize_client()
        
        try:
            result = await asyncio.to_thread(
                self._collection.get,
                ids=[str(memory_id)],
                include=["documents", "metadatas", "embeddings"]
            )
            
            if result and result['ids'] and len(result['ids']) > 0:
                memory = self._reconstruct_memory(
                    result['ids'][0],
                    result['documents'][0],
                    result['metadatas'][0]
                )
                
                # Handle embeddings check safely (numpy array safe)
                embeddings = result.get('embeddings')
                if embeddings is not None and len(embeddings) > 0:
                    memory.embedding = embeddings[0]
                else:
                    memory.embedding = None
                    
                return memory
            
            return None
            
        except Exception as e:
            logger.error("failed_to_get_memory", memory_id=str(memory_id), error=str(e))
            return None

    async def get_by_id(self, memory_id: UUID) -> Optional[Memory]:
        return await self.get_memory(memory_id)
    
    async def update_memory(self, memory_id: UUID, updates: Dict[str, Any]) -> bool:
        """
        Update a memory's metadata or content
        
        Args:
            memory_id: Memory UUID
            updates: Dictionary of fields to update
            
        Returns:
            True if successful, False otherwise
        """
        self._initialize_client()
        
        try:
            # Get existing memory
            memory = await self.get_memory(memory_id)
            if not memory:
                logger.warning("memory_not_found_for_update", memory_id=str(memory_id))
                return False
            
            # Update fields
            if "content" in updates:
                memory.content = updates["content"]
                # Regenerate embedding
                memory.embedding = await self._embedding_service.generate_embedding(memory.content)
            
            if "score" in updates:
                memory.metadata.score = updates["score"]
            
            if "tags" in updates:
                memory.metadata.tags = updates["tags"]

            if "status" in updates:
                memory.metadata.status = updates["status"]

            if "deprecated" in updates:
                memory.metadata.deprecated = bool(updates["deprecated"])

            if "archived" in updates:
                memory.metadata.archived = bool(updates["archived"])

            if "retention_policy" in updates:
                memory.metadata.retention_policy = updates["retention_policy"]

            if "injection_policy" in updates:
                memory.metadata.injection_policy = updates["injection_policy"]

            if "scope" in updates:
                memory.metadata.scope = updates["scope"]

            if "trigger" in updates:
                memory.metadata.trigger = updates["trigger"]

            if "recall_cues" in updates:
                memory.metadata.recall_cues = updates["recall_cues"]

            if "user_locked" in updates:
                memory.metadata.user_locked = bool(updates["user_locked"])

            if "relationship_type" in updates:
                memory.metadata.relationship_type = updates["relationship_type"]

            if "supersedes_id" in updates:
                memory.metadata.supersedes_id = updates["supersedes_id"]

            if "superseded_by_id" in updates:
                memory.metadata.superseded_by_id = updates["superseded_by_id"]

            if "custom_metadata" in updates and isinstance(updates["custom_metadata"], dict):
                memory.metadata.custom_metadata = updates["custom_metadata"]
            
            # Update temporal fields
            if "last_accessed" in updates:
                memory.metadata.last_accessed = updates["last_accessed"]

            if "last_modified" in updates:
                memory.metadata.last_modified = updates["last_modified"]
            
            if "access_count" in updates:
                memory.metadata.access_count = updates["access_count"]
            
            # Delete old and add updated
            await self.delete_memory(memory_id)
            await self.add_memory(memory)
            
            logger.info("memory_updated", memory_id=str(memory_id))
            return True
            
        except Exception as e:
            logger.error("failed_to_update_memory", memory_id=str(memory_id), error=str(e))
            return False

    async def replace_memory(self, memory: Memory) -> bool:
        """Replace an existing memory record by ID.

        This is a full rewrite (delete + add) to ensure metadata changes persist.
        """
        self._initialize_client()
        try:
            await self.delete_memory(memory.id)
            await self.add_memory(memory)
            return True
        except Exception as e:
            logger.error("failed_to_replace_memory", memory_id=str(memory.id), error=str(e))
            return False
    
    async def update_memory_access(self, memory: Memory) -> bool:
        """
        Update memory access tracking (lightweight update for temporal decay).
        Persists last_accessed, access_count AND the recomputed behavioral score
        so the stored score stays in sync with actual vitality.
        """
        # Recompute score before persisting so it reflects current vitality.
        memory.metadata.score = min(100, max(0, round(memory.calculate_relevance_score() * 100)))
        return await self.update_memory(
            memory.id,
            {
                "last_accessed": memory.metadata.last_accessed,
                "access_count": memory.metadata.access_count,
                "score": memory.metadata.score,
            }
        )
    
    async def delete_memory(self, memory_id: UUID) -> bool:
        """
        Delete a memory from the vector store
        
        Args:
            memory_id: Memory UUID
            
        Returns:
            True if successful, False otherwise
        """
        self._initialize_client()
        
        try:
            await asyncio.to_thread(
                self._collection.delete,
                ids=[str(memory_id)]
            )
            
            logger.info("memory_deleted", memory_id=str(memory_id))
            return True
            
        except Exception as e:
            logger.error("failed_to_delete_memory", memory_id=str(memory_id), error=str(e))
            return False
    
    async def get_stats(self) -> Dict[str, Any]:
        """
        Get vector store statistics
        
        Returns:
            Dictionary with statistics
        """
        self._initialize_client()
        
        try:
            count = await asyncio.to_thread(self._collection.count)
            
            return {
                "collection_name": self.collection_name,
                "total_memories": count,
                "persist_directory": self.persist_directory,
                "distance_metric": self.distance_metric,
                "embedding_dimension": self._embedding_service.get_embedding_dimension()
            }
            
        except Exception as e:
            logger.error("failed_to_get_stats", error=str(e))
            return {}
    
    async def get_all(
        self,
        limit: int = 100,
        offset: int = 0,
        filters: Optional[SearchFilters] = None
    ) -> List[Memory]:
        """
        Retrieve all memories without semantic search filtering
        
        This method bypasses semantic search and returns memories directly
        from ChromaDB. Useful for database inspection, debugging, or when
        you need a complete memory dump.
        
        Args:
            limit: Maximum number of memories to return
            offset: Number of memories to skip (for pagination)
            filters: Optional filters to apply
            
        Returns:
            List of Memory objects
        """
        self._initialize_client()
        
        try:
            # Build where clause from filters if provided
            where_clause = self._build_where_clause(filters) if filters else None
            
            # Get all IDs first to support pagination
            all_results = await asyncio.to_thread(
                self._collection.get,
                where=self._wrap_chroma_where(where_clause),
                include=["documents", "metadatas"]
            )
            
            if not all_results or not all_results['ids']:
                logger.info("no_memories_found")
                return []
            
            # Reconstruct and apply the complete filter contract before
            # pagination. Chroma's where clause does not cover tags, dates,
            # relationships, or every SearchFilters field.
            memories = []
            for i, memory_id in enumerate(all_results['ids']):
                memory = self._reconstruct_memory(
                    memory_id,
                    all_results['documents'][i],
                    all_results['metadatas'][i],
                )
                if self._matches_filters(memory, filters):
                    memories.append(memory)

            total_count = len(memories)
            start_idx = offset
            end_idx = min(offset + limit, total_count)
            
            if start_idx >= total_count:
                logger.info("offset_exceeds_total", offset=offset, total=total_count)
                return []
            
            memories = memories[start_idx:end_idx]
            
            logger.info(
                "retrieved_all_memories",
                count=len(memories),
                total=total_count,
                offset=offset,
                limit=limit
            )
            
            return memories
            
        except Exception as e:
            logger.error("failed_to_get_all_memories", error=str(e))
            raise
    
    async def clear(self) -> bool:
        """
        Clear all memories from the vector store
        
        WARNING: This deletes all data!
        
        Returns:
            True if successful
        """
        self._initialize_client()
        
        try:
            # Delete collection and recreate
            await asyncio.to_thread(self._client.delete_collection, self.collection_name)
            self._collection = await asyncio.to_thread(
                self._client.create_collection,
                name=self.collection_name,
                metadata={"hnsw:space": self.distance_metric}
            )
            
            logger.warning("vector_store_cleared", collection=self.collection_name)
            return True
            
        except Exception as e:
            logger.error("failed_to_clear_vector_store", error=str(e))
            return False
    
    def __repr__(self) -> str:
        return f"VectorStore(collection={self.collection_name}, persist_dir={self.persist_directory})"


# Global vector store instance
_vector_store: Optional[VectorStore] = None


def get_vector_store() -> VectorStore:
    """
    Get global vector store instance
    
    Returns:
        VectorStore: Global vector store
    """
    global _vector_store
    if _vector_store is None:
        store_type = get_config().elefante.vector_store.type
        if store_type == "sqlite":
            from src.core.sqlite_vector_store import SQLiteVectorStore

            _vector_store = SQLiteVectorStore()
        elif store_type == "chromadb":
            _vector_store = VectorStore()
        else:
            raise ValueError(f"Unsupported vector store type: {store_type}")
    return _vector_store


def reset_vector_store():
    """Reset global vector store (useful for testing)"""
    global _vector_store
    _vector_store = None
