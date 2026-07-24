from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "council-svc"

    aws_region: str = "us-east-1"

    # DynamoDB — decision reports (idempotency store). PK=company_id, SK=proposal_id.
    dynamo_table: str = "council-decisions"
    dynamo_endpoint_url: str | None = None  # set for dynamodb-local; unset -> real AWS
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None
    aws_session_token: str | None = None  # required when creds are temporary (SSO/STS)
    bootstrap_resources: bool = True  # create the table on startup if missing

    # Council members (real Bedrock models) + the main judge (Opus 4.6).
    judge_model: str = "us.anthropic.claude-opus-4-6-v1"
    member_max_tokens: int = 600
    judge_max_tokens: int = 800

    k_default: int = 2  # of 3 members
    min_members: int = 3
    min_vendors: int = 2

    log_level: str = "INFO"


settings = Settings()
