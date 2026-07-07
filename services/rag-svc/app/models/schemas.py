from typing import Literal

from pydantic import BaseModel, Field

Role = Literal["CompanyAdmin", "Executive", "TeamLead", "Contributor"]
DocumentCategory = Literal[
    "Category_I_Selection_Of_Product_Service",
    "Category_II_Management_Personnel_Dev",
    "Category_III_Develop_Products_Services",
    "Category_IV_Develop_Your_Business_Plan",
    "Category_V_Attract_Your_Capital",
    "Category_VI_Rapid_Market_Penetration",
    "Category_VII_Continuing_Growth_Health",
]
ChunkStrategy = Literal["naive", "semantic"]


class TenantContext(BaseModel):
    company_id: str
    user_id: str
    user_role: Role
    correlation_id: str


# ---- ingest ----
class IngestPayload(BaseModel):
    title: str
    content: str
    document_category: DocumentCategory = "Category_IV_Develop_Your_Business_Plan"


class IngestMetadata(BaseModel):
    workspace_id: str = "default"
    acl_restricted_roles: list[Role] = Field(default_factory=list)


class IngestRequest(BaseModel):
    source_type: Literal["text_block"] = "text_block"
    payload: IngestPayload
    metadata: IngestMetadata = Field(default_factory=IngestMetadata)


class IngestResult(BaseModel):
    status: Literal["ingested"] = "ingested"
    correlation_id: str
    source_title: str
    parser: str
    embedding_model: str
    chars_parsed: int
    chunks_indexed: int
    naive_chunks: int
    semantic_chunks: int
    ingest_ms: int


# ---- query ----
class SearchParams(BaseModel):
    max_context_chunks: int = 5
    similarity_threshold: float = 0.0


class ContextOverrides(BaseModel):
    active_workspace_id: str | None = None


class QueryRequest(BaseModel):
    query_string: str
    search_parameters: SearchParams = Field(default_factory=SearchParams)
    context_overrides: ContextOverrides | None = None


class RetrievedChunk(BaseModel):
    chunk_id: str
    similarity_score: float
    chunk_strategy: str
    document_category: str
    source_title: str
    text_content: str


class QueryResult(BaseModel):
    retrieval_status: Literal["success"] = "success"
    correlation_id: str
    query: str
    answer: str
    answer_model: str
    embedding_model: str
    num_chunks: int
    retrieval_ms: int
    answer_ms: int
    chunks: list[RetrievedChunk]
