from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "rag-svc"

    # Qdrant (real Titan embeddings → dim 1024). New collection to avoid mixing with hash vectors.
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "st3_rag_bedrock"
    vector_dim: int = 1024

    # AWS Bedrock (embeddings + answer synthesis). Creds come from the ambient AWS_* env.
    aws_region: str = "us-east-1"
    titan_model: str = "amazon.titan-embed-text-v2:0"
    answer_model: str = "us.anthropic.claude-haiku-4-5-20251001-v1:0"  # Claude Haiku 4.5
    answer_max_tokens: int = 700

    # Chunking
    naive_words: int = 220
    naive_overlap: int = 40
    semantic_max_words: int = 300
    semantic_threshold: float = 0.55

    embed_concurrency: int = 8

    log_level: str = "INFO"


settings = Settings()
