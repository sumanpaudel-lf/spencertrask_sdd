from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "orchestrator-svc"

    # --- Downstream service base URLs (host-local defaults; override per env) ---
    file_svc_url: str = "http://localhost:8080"
    rag_svc_url: str = "http://localhost:8081"
    council_svc_url: str = "http://localhost:8082"
    maker_svc_url: str = "http://localhost:8083"

    # file-svc admin gate (X-Admin-Key). Unset when file-svc runs with an open gate (dev).
    file_admin_key: str | None = None

    # --- HTTP timeouts (seconds) ---
    # Connect is short; reads are per-service because latencies differ by an order of magnitude:
    # RAG ingest parses+embeds a whole PDF, and a deep MAKER decomposition can run minutes.
    http_connect_timeout: float = 10.0
    file_timeout: float = 120.0
    rag_ingest_timeout: float = 300.0
    rag_query_timeout: float = 120.0
    maker_timeout: float = 900.0
    council_timeout: float = 180.0

    # --- Pipeline defaults (overridable per request) ---
    default_grounding_query: str = (
        "Summarize this venture: the product/service, target market, business model, "
        "traction, key financials (raise, revenue, margins), and the main risks."
    )
    default_grounding_chunks: int = 5
    default_depth: str = "mini"  # MAKER depth; 'mini' keeps a live demo fast (~1 min)
    default_reversibility: str = "type_2"

    # How many top RAG chunks (beyond the synthesized answer) to feed council as grounding.
    grounding_chunk_count: int = 3

    log_level: str = "INFO"


settings = Settings()
