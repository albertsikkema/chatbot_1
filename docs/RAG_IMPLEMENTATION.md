# RAG (Retrieval Augmented Generation) Implementation

## Table of Contents

- [What is RAG?](#what-is-rag)
- [Architecture Overview](#architecture-overview)
- [How It Works](#how-it-works)
- [Configuration](#configuration)
- [Usage Examples](#usage-examples)
- [Security & Privacy](#security--privacy)
- [Performance & Cost Management](#performance--cost-management)
- [Future Enhancements](#future-enhancements)
- [Troubleshooting](#troubleshooting)

---

## What is RAG?

**RAG (Retrieval Augmented Generation)** combines document retrieval with LLM generation to provide more accurate, context-aware responses. Instead of relying solely on the LLM's training data, the system searches your personal documents and uses that context to generate better answers.

### Key Benefits

- ✅ **Accurate**: Uses YOUR data, not just training data
- ✅ **Current**: Works with documents created minutes ago
- ✅ **Private**: Each user only sees their documents
- ✅ **Cost-Effective**: Budget limits prevent runaway costs
- ✅ **Robust**: Graceful degradation if search fails
- ✅ **Transparent**: Relevance scores show confidence
- ✅ **Traceable**: Document IDs allow verification

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    RAG Architecture                         │
└─────────────────────────────────────────────────────────────┘

┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│   User       │────▶│  FastAPI     │────▶│ PydanticAI   │
│              │     │  Backend     │     │  Agent       │
└──────────────┘     └──────────────┘     └──────┬───────┘
                                                  │
                     ┌────────────────────────────┘
                     │
                     ▼
            ┌─────────────────┐
            │ search_documents│  (Tool Function)
            │     Tool        │
            └────────┬────────┘
                     │
        ┌────────────┴────────────┐
        │                         │
        ▼                         ▼
┌───────────────┐         ┌──────────────┐
│ SearchService │         │  Meilisearch │
│               │────────▶│  (Vector DB) │
└───────────────┘         └──────────────┘
```

### Components

1. **FastAPI Backend** - REST API for document management and chat
2. **PydanticAI Agent** - LLM orchestration with tool calling
3. **SearchService** - Document indexing and retrieval logic
4. **Meilisearch** - Vector database for hybrid search
5. **OpenAI GPT-4o** - Language model for generation

---

## How It Works

### Phase 1: Document Indexing

Users create documents that get indexed for search:

```bash
POST /documents
{
  "title": "Python Best Practices",
  "content": "Always use type hints for better code quality...",
  "doc_type": "note"
}
```

**What happens:**

1. Document stored in Meilisearch with `user_id` filter
2. If `OPENAI_API_KEY` is set, creates vector embeddings via OpenAI
3. Document becomes searchable via hybrid search (keyword + semantic)

**Code:** `backend/services/search/service.py:43-69`

---

### Phase 2: Intelligent Retrieval

When a user asks a question, the LLM decides if it needs to search documents:

```bash
POST /chat
{
  "prompt": "What did I write about Python type hints?"
}
```

**LLM Decision Process:**

1. **System Prompt** informs the agent about the search tool:
   ```
   "You have access to a search tool that can retrieve relevant documents
   from the user's personal knowledge base. Use it when the user asks about
   information that might be in their documents."
   ```

2. **LLM Reasoning**: "The user is asking about their notes → I should search!"

3. **Tool Invocation**: PydanticAI calls `search_documents(query="Python type hints")`

**Code:** `backend/services/chat/agent.py:56-86`

---

### Phase 3: Hybrid Search

The search tool executes a sophisticated search:

```python
# Hybrid search: 70% semantic, 30% keyword
results = await search(
    user_id=user_id,          # Security: only user's documents
    query=query,
    limit=5,                  # Configurable via RAG_DOCUMENT_LIMIT
    semantic_ratio=0.7,       # Favor semantic over keyword
)
```

**Search Types:**

- **Semantic Search**: Understands meaning (e.g., "automobile" matches "car")
- **Keyword Search**: Exact phrase matching
- **Hybrid**: Best of both worlds (70/30 ratio)

**Code:** `backend/services/search/service.py:71-111`

---

### Phase 4: Context Formatting

Search results are formatted for optimal LLM consumption:

```
Relevant documents:

[1] Python Best Practices (ID: abc123, Relevance: 0.92)
Always use type hints for better code quality. Type hints help catch bugs
early, improve IDE autocomplete, and make code more maintainable...

[2] Python Style Guide (ID: def456, Relevance: 0.78)
According to PEP 484, type hints should be used for function signatures...
```

**Features:**

- ✅ Document IDs for reference and citation
- ✅ Relevance scores (0.0-1.0) for confidence
- ✅ Budget management (max 8000 chars total by default)
- ✅ Per-document truncation (max 2500 chars by default)

**Code:** `backend/services/search/service.py:113-184`

---

### Phase 5: Response Generation

The LLM receives:

1. User's original question
2. Retrieved document context (formatted above)
3. Conversation history

And generates a response like:

```
Based on your notes, you wrote that type hints help catch bugs early,
improve IDE autocomplete, and make code more maintainable. You also
mentioned that PEP 484 recommends using them for function signatures.

Would you like more details from your Python Best Practices note (ID: abc123)?
```

**Code:** `backend/services/chat/service.py:416-459`

---

## Configuration

### Environment Variables

```bash
# RAG Settings
RAG_DOCUMENT_LIMIT=5          # Max documents to retrieve (1-20)
RAG_MAX_CHARS=10000           # Total character budget (1000-50000)
RAG_MAX_CONTENT_PER_DOC=2500  # Per-document character limit (500-10000)

# Meilisearch Connection
MEILISEARCH_URL=http://localhost:7700
MEILISEARCH_MASTER_KEY=your_master_key_here

# OpenAI Configuration
OPENAI_API_KEY=sk-...                    # Required for semantic search
OPENAI_MODEL=gpt-4o                      # LLM model
EMBEDDING_MODEL=text-embedding-3-small   # Embedding model
```

### Configuration Files

**Settings Definition:** `backend/core/config.py:85-98`

```python
class Settings(BaseSettings):
    # RAG Configuration
    rag_document_limit: int = Field(default=5, ge=1, le=20)
    rag_max_chars: int = Field(default=10000, ge=1000, le=50000)
    rag_max_content_per_doc: int = Field(default=2500, ge=500, le=10000)
```

---

## Usage Examples

### Example 1: Index a Document

```bash
curl -X POST http://localhost:8000/documents \
  -H "Authorization: Bearer <your_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Deployment Checklist",
    "content": "Before deploying: 1) Run tests 2) Check env vars 3) Backup DB",
    "doc_type": "note"
  }'
```

**Response:**
```json
{
  "id": "abc-123-def-456",
  "title": "Deployment Checklist",
  "doc_type": "note"
}
```

---

### Example 2: Search Documents Directly

```bash
curl -X POST http://localhost:8000/documents/search \
  -H "Authorization: Bearer <your_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "deployment",
    "limit": 5,
    "semantic_ratio": 0.7
  }'
```

**Response:**
```json
{
  "results": [
    {
      "id": "abc-123-def-456",
      "title": "Deployment Checklist",
      "content": "Before deploying: 1) Run tests...",
      "_rankingScore": 0.92
    }
  ]
}
```

---

### Example 3: Chat with RAG

```bash
curl -X POST http://localhost:8000/chat \
  -H "Authorization: Bearer <your_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "What should I check before deploying?"
  }'
```

**Behind the Scenes:**

1. PydanticAI agent sees the question
2. Decides to use `search_documents` tool
3. Executes: `search_documents(query="deployment checklist")`
4. Meilisearch finds relevant document
5. Returns formatted context to agent
6. GPT-4 generates response using context

**Response:**
```json
{
  "response": "Based on your deployment checklist, you should: 1) Run tests, 2) Check environment variables, and 3) Backup the database before deploying.",
  "session_id": "696f76788c82c5c6d6d6a405",
  "usage": {
    "input_tokens": 2156,
    "output_tokens": 42,
    "total_tokens": 2198
  }
}
```

---

### Example 4: List Your Documents

```bash
curl -X GET "http://localhost:8000/documents?limit=10&offset=0" \
  -H "Authorization: Bearer <your_token>"
```

**Response:**
```json
{
  "documents": [
    {
      "id": "abc-123-def-456",
      "title": "Deployment Checklist",
      "type": "note",
      "created_at": 1705755600.0
    }
  ]
}
```

---

### Example 5: Delete a Document

```bash
curl -X DELETE http://localhost:8000/documents/abc-123-def-456 \
  -H "Authorization: Bearer <your_token>"
```

**Response:**
```json
{
  "status": "deleted"
}
```

---

## Security & Privacy

### User Scoping

**Every search is automatically filtered by `user_id`:**

```python
# backend/services/search/service.py:92
filters = [f"user_id = '{self._sanitize_filter_value(user_id)}'"]
```

This ensures:
- ✅ Users can ONLY search their own documents
- ✅ No cross-user data leakage
- ✅ Automatic enforcement at the database level

### Filter Injection Prevention

```python
@staticmethod
def _sanitize_filter_value(value: str) -> str:
    """Prevent Meilisearch filter injection by escaping single quotes."""
    return value.replace("'", "''")
```

Similar to SQL parameterization, this prevents malicious filter manipulation.

### Authentication Required

All document endpoints require authentication:

```python
@router.post("")
async def create_document(
    current_user: Annotated[User, Depends(get_current_user)],  # Required
    ...
):
```

### No Document Sharing (Currently)

- Documents are **private by default**
- No cross-user visibility
- No public/shared documents (yet - see [Future Enhancements](#future-enhancements))

---

## Performance & Cost Management

### Budget Limits

RAG costs can add up quickly. We implement three layers of control:

#### 1. Document Limit
```python
rag_document_limit: int = 5  # Max 5 documents per search
```

**Impact**: Fewer documents = lower token usage

#### 2. Total Character Budget
```python
rag_max_chars: int = 10000  # Max 10,000 characters total
```

**Cost Calculation**:
- 10,000 chars ≈ 2,500 tokens
- At $2.50 per 1M input tokens (GPT-4o)
- = **$0.00625 per search**

#### 3. Per-Document Limit
```python
rag_max_content_per_doc: int = 2500  # Max 2,500 chars per document
```

**Benefit**: Prevents one huge document from consuming entire budget

### Budget Enforcement

```python
# backend/services/search/service.py:167-172
if available <= 100:  # Stop if we're out of budget
    logger.debug(
        f"Reached character budget ({max_total_chars}), "
        f"included {i - 1}/{len(results)} documents"
    )
    break
```

---

### Tuning for Your Use Case

**Short, precise answers** (minimize cost):
```bash
RAG_DOCUMENT_LIMIT=3
RAG_MAX_CHARS=4000
RAG_MAX_CONTENT_PER_DOC=1500
```

**Long, detailed answers** (maximize context):
```bash
RAG_DOCUMENT_LIMIT=10
RAG_MAX_CHARS=15000
RAG_MAX_CONTENT_PER_DOC=5000
```

**Research/analysis** (comprehensive):
```bash
RAG_DOCUMENT_LIMIT=20
RAG_MAX_CHARS=30000
RAG_MAX_CONTENT_PER_DOC=10000
```

---

### Semantic Search vs. Keyword-Only

**With OpenAI API Key** (Hybrid Search):
- ✅ Semantic understanding
- ✅ Better relevance
- ✅ Handles synonyms and concepts
- ❌ Requires OpenAI API key
- ❌ Slightly higher cost (embeddings)

**Without OpenAI API Key** (Keyword Only):
- ✅ No additional API costs
- ✅ Fast exact matching
- ✅ Works offline
- ❌ No semantic understanding
- ❌ Requires exact keywords

**Recommendation**: Use hybrid search (with OpenAI) for production. The embedding cost is negligible compared to the quality improvement.

---

### Graceful Degradation

If Meilisearch fails, the chat continues without context:

```python
# backend/services/chat/agent.py:72-86
try:
    search_service = get_search_service()
    return await search_service.search_for_context(...)
except Exception as e:
    logger.warning(f"Document search failed: {type(e).__name__}")
    return ""  # Agent continues without search results
```

**User Experience**:
- ❌ Old approach: Entire chat fails
- ✅ New approach: Chat works, just without document context

---

## Future Enhancements

### 1. Public/Shared Documents

**Current State**: All documents are private (user-scoped only)

**Future**: Allow documents to be shared across users

#### Option A: Simple Global Documents

Add an `is_public` flag:

```python
document = {
    "id": doc_id,
    "user_id": user_id,
    "is_public": True,  # NEW: Anyone can search this
    "title": title,
    "content": content,
}
```

**Search logic**:
```python
# Search user's private docs OR public docs
filter_query = f"user_id = '{user_id}' OR is_public = true"
```

**Use Cases**:
- Company policies
- Public documentation
- Shared knowledge base

---

#### Option B: Organization-Wide Documents

Add `organization_id` for multi-tenancy:

```python
document = {
    "id": doc_id,
    "user_id": user_id,
    "organization_id": "acme-corp",  # NEW
    "visibility": "organization",     # private, organization, public
    "title": title,
    "content": content,
}
```

**Search logic**:
```python
# User's docs OR org docs OR public docs
filters = [
    f"user_id = '{user_id}'",
    f"(organization_id = '{user_org_id}' AND visibility = 'organization')",
    "visibility = 'public'",
]
combined = " OR ".join(f"({f})" for f in filters)
```

**Use Cases**:
- Company internal documentation
- Department knowledge bases
- Team wikis

---

#### Option C: Fine-Grained Sharing

Share with specific users or groups:

```python
document = {
    "id": doc_id,
    "user_id": user_id,
    "visibility": "shared",
    "shared_with_users": ["alice@example.com", "bob@example.com"],
    "shared_with_groups": ["admins", "developers"],
    "title": title,
    "content": content,
}
```

**Use Cases**:
- Share document with specific colleagues
- Role-based access (admins only)
- Project-based sharing

---

### 2. Document Chunking

**Current**: Documents truncated at 2500 characters

**Future**: Chunk large documents and retrieve most relevant chunks

```python
# Instead of truncating:
truncated = content[:2500] + "..."

# Split into chunks and search:
chunks = split_document(content, chunk_size=500, overlap=50)
relevant_chunks = search_chunks(query, chunks, top_k=3)
```

**Benefits**:
- Better relevance for long documents
- Retrieve exactly the right section
- More efficient token usage

---

### 3. Document Types & Filters

**Current**: Generic `doc_type` field

**Future**: Rich document metadata and filtering

```python
document = {
    # ... existing fields ...
    "doc_type": "code",
    "language": "python",           # NEW: Programming language
    "tags": ["authentication", "security"],  # NEW: Tags
    "project": "backend-api",       # NEW: Project association
    "created_by": "alice@example.com",
    "last_modified": "2026-01-20T10:30:00Z",
}
```

**Search with filters**:
```bash
POST /documents/search
{
  "query": "authentication",
  "doc_type": "code",
  "language": "python",
  "tags": ["security"]
}
```

---

### 4. Conversation-Aware Search

**Current**: Each search is independent

**Future**: Use conversation history to improve search

```python
# Build query from conversation context
conversation_summary = summarize_last_n_messages(messages, n=5)
enhanced_query = f"{user_query} Context: {conversation_summary}"

results = await search(
    user_id=user_id,
    query=enhanced_query,  # More context = better search
)
```

---

### 5. Search Analytics

Track what users search for to improve document organization:

```python
class SearchAnalytics(Document):
    user_id: str
    query: str
    results_count: int
    clicked_document_id: str | None
    timestamp: datetime

    class Settings:
        name = "search_analytics"
```

**Use Cases**:
- Identify knowledge gaps
- Improve document titles/content
- Suggest related searches

---

## Troubleshooting

### Issue: Search returns no results

**Symptoms**: Documents exist but search returns empty results

**Possible Causes**:

1. **Meilisearch not running**
   ```bash
   # Check if Meilisearch is running
   docker ps | grep meilisearch

   # Start Meilisearch
   docker-compose up -d meilisearch
   ```

2. **Index not created**
   ```bash
   # Check logs for index creation
   docker logs meilisearch | grep "index"

   # Restart backend to trigger re-initialization
   make run
   ```

3. **Wrong user_id filter**
   - Ensure you're authenticated as the user who created the document
   - Check document ownership: `GET /documents`

4. **Meilisearch master key mismatch**
   ```bash
   # Ensure MEILISEARCH_MASTER_KEY matches docker-compose.yml
   echo $MEILISEARCH_MASTER_KEY
   ```

---

### Issue: Semantic search not working

**Symptoms**: Only exact keyword matches work, no semantic understanding

**Cause**: Missing OpenAI API key or embeddings not configured

**Solution**:

1. **Set OpenAI API key**:
   ```bash
   # In .env
   OPENAI_API_KEY=sk-...
   EMBEDDING_MODEL=text-embedding-3-small
   ```

2. **Restart backend** to re-initialize Meilisearch index with embedder:
   ```bash
   make run
   ```

3. **Verify embedder configuration**:
   ```bash
   # Check backend logs for:
   # "Configured Meilisearch embedder: openAi"
   ```

---

### Issue: "Index already exists" error

**Symptoms**: Meilisearch logs show ERROR about duplicate index

**Cause**: Old implementation tried to create index without checking existence

**Solution**: Already fixed in `backend/services/search/client.py:30-40`

If still occurring:
```bash
# Delete and recreate index
curl -X DELETE http://localhost:7700/indexes/documents \
  -H "Authorization: Bearer $MEILISEARCH_MASTER_KEY"

# Restart backend to recreate
make run
```

---

### Issue: Chat agent doesn't use search tool

**Symptoms**: User asks about documents but agent doesn't search

**Possible Causes**:

1. **Question not clear enough**
   - ❌ Bad: "Tell me about it"
   - ✅ Good: "What did I write about deployment?"

2. **Agent not aware of documents**
   - Check system prompt includes search tool description
   - Verify tool is registered: `backend/services/chat/agent.py:56`

3. **OpenAI API error**
   - Check logs for OpenAI errors
   - Verify `OPENAI_API_KEY` is valid

---

### Issue: High token usage / costs

**Symptoms**: Unexpectedly high OpenAI bills

**Solution**: Reduce RAG budgets

```bash
# In .env
RAG_DOCUMENT_LIMIT=3       # Fewer documents
RAG_MAX_CHARS=5000         # Less total content
RAG_MAX_CONTENT_PER_DOC=1500  # Smaller per-doc limit
```

**Monitor usage**:
```bash
# Check token usage per request
GET /chat/usage
```

---

### Issue: Meilisearch connection refused

**Symptoms**: `MeilisearchCommunicationError: Connection refused`

**Solution**:

1. **Check Meilisearch is running**:
   ```bash
   docker ps | grep meilisearch
   ```

2. **Check URL configuration**:
   ```bash
   # Should match docker-compose.yml
   echo $MEILISEARCH_URL  # Should be http://localhost:7700
   ```

3. **Check firewall/network**:
   ```bash
   curl http://localhost:7700/health
   # Should return: {"status":"available"}
   ```

---

### Debug Mode

Enable detailed logging:

```bash
# In .env
LOG_LEVEL=DEBUG
```

Then check logs for:
- Search queries executed
- Documents retrieved
- Character budgets consumed
- Tool invocations

---

## Summary

RAG in this application provides:

✅ **Secure**: User-scoped documents with filter injection prevention
✅ **Smart**: Hybrid search (semantic + keyword) for best results
✅ **Scalable**: Budget limits and graceful degradation
✅ **Transparent**: Relevance scores and document IDs
✅ **Configurable**: Tune for your cost/quality tradeoff
✅ **Production-Ready**: Error handling, logging, and monitoring

The system is designed to be **secure by default**, **cost-effective**, and **easy to extend** with future enhancements like document sharing and advanced search features.

---

## Related Documentation

- [Chat API Documentation](./GET_EXISTING_CHAT_ID.md)
- [Architecture Overview](../CLAUDE.md#architecture)
- [API Reference](../api_tools/)
- [Configuration Guide](../.env.example)

---

**Last Updated**: 2026-01-20
**Version**: 1.0
**Maintainer**: Backend Team
