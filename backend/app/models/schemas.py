from pydantic import BaseModel, Field
from typing import Any, Literal, Optional


class JoinRequest(BaseModel):
    left_id: str = Field(pattern=r"^[0-9a-f]{12}$")
    right_id: str = Field(pattern=r"^[0-9a-f]{12}$")
    left_key: str
    right_key: str
    how: Literal["left", "inner"] = "left"
    name: str = Field(default="Joined dataset", min_length=1, max_length=120)


class ModelJoin(BaseModel):
    right_id: str = Field(pattern=r"^[0-9a-f]{12}$")
    left_key: str
    right_key: str
    how: Literal["left", "inner"] = "left"


class ModelRequest(BaseModel):
    left_id: str = Field(pattern=r"^[0-9a-f]{12}$")
    joins: list[ModelJoin] = Field(min_length=1)
    name: str = Field(default="Joined dataset", min_length=1, max_length=120)


class UploadResponse(BaseModel):
    dataset_id: str
    filename: str
    rows: int
    columns: int
    column_names: list[str]
    dtypes: dict[str, str]
    preview: list[dict[str, Any]]


class CleaningReport(BaseModel):
    missing_values: dict[str, int]
    missing_percent: dict[str, float]
    duplicate_rows: int
    constant_columns: list[str]
    high_cardinality_columns: list[str]
    inferred_datetime_columns: list[str]
    memory_usage_mb: float
    suggested_actions: list[str]


class ColumnStats(BaseModel):
    name: str
    dtype: str
    stats: dict[str, Any]
    chart: Optional[dict[str, Any]] = None
    ai_insight: Optional[str] = None


class CustomAnalysis(BaseModel):
    title: str
    type: str  # "univariate", "bivariate", "multivariate"
    columns: list[str]
    plot_type: str
    chart: Optional[dict[str, Any]] = None
    ai_insight: Optional[str] = None
    reasoning: Optional[str] = None


class EDAResponse(BaseModel):
    dataset_id: str
    summary: dict[str, Any]
    numerical_columns: list[ColumnStats]
    categorical_columns: list[ColumnStats]
    correlation: Optional[dict[str, Any]] = None
    correlation_insight: Optional[str] = None
    custom_analyses: Optional[list[CustomAnalysis]] = []


class ChatRequest(BaseModel):
    dataset_id: str
    message: str
    session_id: Optional[str] = Field(default="default", max_length=128)
    top_k: int = Field(default=5, ge=1, le=15)


class OperationEvidence(BaseModel):
    status: Literal["verified", "interpreted", "contextual", "unresolved"]
    dataset_id: str
    operation: Optional[dict[str, Any]] = None
    rows_considered: Optional[int] = None
    engine: Optional[str] = None
    cache_hit: bool = False


class ChatMessage(BaseModel):
    id: str
    role: str  # "user" or "assistant"
    content: str
    timestamp: str
    query_type: Optional[str] = None
    key_findings: Optional[list[str]] = []
    numerical_results: Optional[dict[str, Any]] = None
    table: Optional[dict[str, Any]] = None
    chart: Optional[dict[str, Any]] = None
    warnings: Optional[list[str]] = []
    used_chunks: Optional[list[str]] = []
    evidence: Optional[OperationEvidence] = None


class ChatResponse(BaseModel):
    message_id: str
    dataset_id: str
    answer: str
    query_type: str
    key_findings: list[str] = []
    numerical_results: Optional[dict[str, Any]] = None
    table: Optional[dict[str, Any]] = None
    chart: Optional[dict[str, Any]] = None
    warnings: list[str] = []
    used_chunks: list[str] = []
    evidence: Optional[OperationEvidence] = None


class DatasetStatusResponse(BaseModel):
    dataset_id: str
    status: str  # "uploading" | "processing" | "performing_eda" | "generating_embeddings" | "indexing" | "ready" | "failed"
    indexed: bool
    total_rows: int = 0
    total_columns: int = 0
    details: Optional[str] = None


class ChatSuggestionsResponse(BaseModel):
    dataset_id: str
    suggestions: list[str]
