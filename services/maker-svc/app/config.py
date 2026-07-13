from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "maker-svc"
    aws_region: str = "us-east-1"

    # Bedrock models by role. Major (strategic) + validator use Sonnet for quality;
    # the high-fan-out worker tiers (Medium/Mini/Nano) use Haiku for speed + cost.
    major_model: str = "us.anthropic.claude-sonnet-4-6"
    worker_model: str = "us.anthropic.claude-haiku-4-5-20251001-v1:0"
    validator_model: str = "us.anthropic.claude-sonnet-4-6"

    # Decomposition caps (demo-safe defaults; overridable per request via config).
    # Full nano run at these caps is ~3 Major, ~6 Medium, ~12 Mini, ~36 Nano ≈ 2-3 min.
    max_major: int = 3
    max_medium_per_major: int = 2
    max_mini_per_medium: int = 2
    max_nano_per_mini: int = 3

    # Bounded parallelism across sibling branches — enough to be fast, low enough to dodge
    # Bedrock throttling on the demo account.
    max_workers: int = 8

    # --- AgentCore Runtime delegation ---
    # When true, POST /v1/maker/decompose proxies to the deployed AgentCore Runtime
    # (InvokeAgentRuntime) instead of running build_graph in-process, so the AgentCore
    # console shows invocations. The runtime itself calls Bedrock. Toggle per request
    # with ?via=agentcore|local. Env: USE_AGENTCORE / AGENTCORE_RUNTIME_ARN / AGENTCORE_QUALIFIER.
    use_agentcore: bool = False
    agentcore_runtime_arn: str = (
        "arn:aws:bedrock-agentcore:us-east-1:630766082694:runtime/maker_engine-c0xuIyD3dz"
    )
    agentcore_qualifier: str = "DEFAULT"
    agentcore_read_timeout: int = 900  # seconds; a deep decomposition can run minutes inside the runtime

    log_level: str = "INFO"


settings = Settings()
