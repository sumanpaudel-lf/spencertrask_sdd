# Notifications System Specification

## 1. Overview

The Notifications System is a fully-featured, multi-tenant notification platform running on AWS. It handles the full lifecycle of transactional and operational notifications — from event ingestion through recipient resolution, template rendering, persistence, real-time delivery, and channel-specific sending (email via SES, Slack/other platforms via AWS Chatbot).

This spec covers **every component** in the architecture:
- Notification Ingest SQS
- Notification Orchestrator (ECS Fargate)
- DynamoDB (source of truth for notification data)
- ElastiCache for Redis (real-time notifications via Pub/Sub)
- Email Delivery SQS
- Email Delivery Worker (ECS Fargate → Amazon SES)
- Slack/Other Platform SQS
- Slack/Other Platform Worker (ECS Fargate → AWS Chatbot)

### Multi-Tenancy Model

- **Tenant**: An isolated organization. All data is scoped by `tenantId`.
- **User**: A person within a tenant. Identified by `tenantId + userId`.
- **Role**: A permission level within a tenant (e.g., `admin`, `member`, `viewer`). Users can have one or more roles.
- **Notification Routing**: Events can target specific users, all users with a given role, all users in a group, or all users in a tenant.

---

## 2. Full Architecture

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              EVENT PRODUCERS                                     │
│                    (Upstream services emit notification events)                   │
└─────────────────────────────────────┬───────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                         NOTIFICATION INGEST SQS                                  │
│                                                                                  │
│  Standard SQS queue. All notification events land here first.                    │
│  DLQ attached (5 retries, 14-day retention).                                     │
└─────────────────────────────────────┬───────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                    NOTIFICATION ORCHESTRATOR (ECS Fargate)                        │
│                                                                                  │
│  Responsibilities:                                                               │
│    • Resolve Recipients (by user, role, group, or tenant-wide)                   │
│    • Apply User Preferences (which channels per user)                            │
│    • Render Templates (Handlebars, tenant-specific or system fallback)            │
│    • Persist Notifications (DynamoDB — source of truth)                           │
│    • Publish Realtime Events (Redis Pub/Sub)                                     │
│    • Route to Channel Queues (Email SQS, Slack SQS, etc.)                        │
│                                                                                  │
└──────┬──────────────────┬──────────────────┬──────────────────┬─────────────────┘
       │                  │                  │                  │
       ▼                  ▼                  ▼                  ▼
┌──────────────┐  ┌──────────────┐  ┌──────────────────┐  ┌──────────────────┐
│   DynamoDB   │  │ ElastiCache  │  │ Email Delivery   │  │ Slack/Platform   │
│              │  │ for Redis    │  │ SQS              │  │ SQS              │
│ • Records   │  │              │  │                  │  │                  │
│ • Templates │  │ Pub/Sub for  │  │ DLQ attached     │  │ DLQ attached     │
│ • Prefs     │  │ realtime     │  │                  │  │                  │
│ • Registry  │  │ notifications│  │                  │  │                  │
│ • Suppress  │  │              │  │                  │  │                  │
└──────────────┘  └──────────────┘  └────────┬─────────┘  └────────┬─────────┘
                                             │                      │
                                             ▼                      ▼
                                    ┌──────────────────┐  ┌──────────────────┐
                                    │ Email Worker     │  │ Slack Worker     │
                                    │ (ECS Fargate)    │  │ (ECS Fargate)    │
                                    │                  │  │                  │
                                    │ Sends via        │  │ Sends via        │
                                    │ Amazon SES       │  │ AWS Chatbot      │
                                    └────────┬─────────┘  └────────┬─────────┘
                                             │                      │
                                             ▼                      ▼
                                    ┌──────────────────┐  ┌──────────────────┐
                                    │   Amazon SES     │  │   AWS Chatbot    │
                                    └──────────────────┘  └──────────────────┘
```

---

## 3. Technology Choices

| Concern | Choice | Rationale |
|---------|--------|-----------|
| Language | TypeScript / Node.js | Strong async/await, mature AWS SDK v3, developer familiarity |
| Data Store | DynamoDB | Serverless, pay-per-request, natural tenant partitioning, TTL support |
| Realtime | ElastiCache for Redis (Pub/Sub) | Low-latency fan-out to connected clients |
| Email | Amazon SES | Native AWS, high deliverability, bounce/complaint feedback |
| Chat/Slack | AWS Chatbot | Managed integration with Slack, Teams, etc. |
| Queues | Amazon SQS | Reliable delivery, DLQ support, visibility timeout retries |
| Containers | ECS Fargate | Serverless containers, no EC2 management |
| Template Engine | Handlebars | Logic-less, conditional blocks, automatic HTML escaping |
| Rate Limiting | In-memory sliding window | No external dependency for rate control |

---

## 4. Component Specifications

### 4.1 Notification Ingest SQS

The entry point for all notification events from upstream services.

**Queue Configuration:**
| Setting | Value |
|---------|-------|
| Type | Standard SQS |
| Visibility Timeout | 60 seconds |
| Message Retention | 4 days |
| Max Message Size | 256 KB |
| Long Poll Wait | 20 seconds |
| DLQ | Attached, maxReceiveCount = 5 |
| DLQ Retention | 14 days |
| Redrive | Supported (replay from DLQ) |

**Message Schema:**
```json
{
  "tenantId": "tenant-abc",
  "eventType": "account_created",
  "source": "auth-service",
  "timestamp": "2024-01-15T10:30:00Z",
  "context": {
    "userId": "user456",
    "userName": "Jane Doe",
    "email": "jane@example.com"
  }
}
```

**Required Fields:**
- `tenantId` — non-empty string identifying the tenant
- `eventType` — non-empty string, must exist in EventTypeRegistry
- `source` — non-empty string identifying the producing service
- `timestamp` — ISO 8601 format
- `context` — non-empty JSON object with event-specific data

**Producers:** Any upstream service (auth, simulation engine, billing, etc.) that needs to trigger a notification. Producers are responsible for including the correct `tenantId` and context fields.

---

### 4.2 Notification Orchestrator (ECS Fargate)

The central processing engine. Consumes from Ingest SQS and fans out to all downstream systems.

#### Processing Pipeline

```
Poll → Validate → Resolve Recipients → Apply Preferences → Render Templates
→ Persist to DynamoDB → Publish to Redis → Route to Channel Queues → Ack
```

| Step | Component | Description |
|------|-----------|-------------|
| 1 | SQS Poller | Long-poll Ingest SQS, concurrency-limited |
| 2 | Message Validator | Validate schema + check EventTypeRegistry |
| 3 | Recipient Resolver | Determine who gets notified (tenant-scoped) |
| 4 | Channel Preference Resolver | Determine HOW each user gets notified |
| 5 | Template Engine | Render content per recipient per channel |
| 6 | Notification Persister | Write records to DynamoDB |
| 7 | Redis Publisher | Push realtime events |
| 8 | Channel Router | Fan out to Email SQS, Slack SQS, etc. |
| 9 | Acknowledger | Delete message from Ingest SQS |

#### Recipient Resolution Strategies

| Strategy | Description | Example |
|----------|-------------|---------|
| `direct_user` | Single user by ID from context | Account created → notify that user |
| `role_based` | All users with a role in the tenant | Security alert → all admins |
| `tenant_wide` | All active users in the tenant | System maintenance → everyone |
| `group_membership` | All users in a named group | Project update → team members |

Resolution always operates within the scope of the `tenantId` from the event.

#### Template Resolution (Tenant → System Fallback)

1. Look up template at `{tenantId}#{eventType}#{channel}`
2. If not found, fall back to `SYSTEM#{eventType}#{channel}`
3. If neither exists, skip that channel and log error

#### Rendering Responsibility Split

The **Orchestrator** handles all content rendering (template interpolation):
- Resolves template → interpolates context variables via Handlebars
- Produces the rendered subject and body content
- Persists the rendered subject and body hash to DynamoDB (audit trail of what was sent)
- Passes the fully-rendered content to channel queues

Channel **workers** handle channel-specific post-processing only:
- **Email Worker**: Wraps rendered HTML in a base email layout (header, footer, unsubscribe link), inlines CSS for email client compatibility, adds email headers (List-Unsubscribe, etc.)
- **Slack Worker**: No post-processing needed — text is ready to send

This split ensures:
- Notification history shows exactly what was delivered (rendered at persist time)
- Workers stay simple and stateless (no DynamoDB template access needed)
- Swapping a delivery provider (SES → SendGrid) requires zero template logic changes

#### Configuration (Environment Variables)

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `INGEST_QUEUE_URL` | Yes | — | Notification Ingest SQS URL |
| `DYNAMODB_TABLE_PREFIX` | Yes | — | Prefix for all DynamoDB table names |
| `AWS_REGION` | Yes | — | AWS region |
| `REDIS_URL` | Yes | — | Redis connection string |
| `CHANNEL_QUEUE_MAP` | Yes | — | JSON: `{"email":"<url>","slack":"<url>"}` |
| `CONCURRENCY_LIMIT` | No | 10 | Max concurrent messages (1–100) |
| `POLL_WAIT_TIME` | No | 20 | SQS long poll wait seconds (1–20) |
| `MAX_RATE_PER_QUEUE` | No | 50 | Max publishes/sec per channel queue |
| `HEALTH_PORT` | No | 8080 | Health endpoint port |
| `LOG_LEVEL` | No | info | Logging level |

---

### 4.3 DynamoDB (Source of Truth)

All persistent notification data lives in DynamoDB. Single-table design is NOT used — each logical entity has its own table for clarity and independent scaling.

#### 4.3.1 EventTypeRegistry Table

Defines what event types the system supports.

| Attribute | Type | Key | Notes |
|-----------|------|-----|-------|
| `pk` | String | Partition Key | Event type ID (e.g., "account_created") |
| `displayName` | String | — | Human-readable name |
| `category` | String | — | Notification category for preference grouping |
| `requiredContextFields` | List\<String\> | — | Fields required in event context |
| `targetStrategy` | String | — | Default resolution strategy |
| `targetRoles` | List\<String\> | — | Roles that receive this (for role_based) |
| `supportedChannels` | List\<String\> | — | Channels this event can be delivered on |
| `isActive` | Boolean | — | `false` to deactivate without deleting |
| `createdAt` | String (ISO 8601) | — | |

**Seed Data:**

| Event Type | Category | Strategy | Target Roles | Channels |
|------------|----------|----------|--------------|----------|
| `account_created` | account | direct_user | — | email |
| `simulation_job_created` | simulation | direct_user | — | email, slack |

#### 4.3.2 NotificationTemplates Table

Versioned templates with tenant-level overrides.

| Attribute | Type | Key | Notes |
|-----------|------|-----|-------|
| `pk` | String | Partition Key | `{tenantId}#{eventType}#{channel}` ("SYSTEM" for defaults) |
| `sk` | Number | Sort Key | Version number |
| `id` | String | — | UUID |
| `subjectTemplate` | String | — | Max 998 chars (Handlebars) |
| `bodyTemplate` | String | — | Handlebars HTML/text template |
| `requiredVariables` | List\<String\> | — | Variables that must exist in context |
| `isActive` | Boolean | — | Only one active version per pk |
| `createdAt` | String (ISO 8601) | — | |

**Access Patterns:**
- Get active template: Query `pk`, filter `isActive = true`
- Tenant override → system fallback: Try tenant pk first, then SYSTEM pk

#### 4.3.3 ChannelPreferences Table

Per-user, per-tenant delivery channel preferences.

| Attribute | Type | Key | Notes |
|-----------|------|-----|-------|
| `pk` | String | Partition Key | `{tenantId}#{userId}` |
| `sk` | String | Sort Key | `{category}` |
| `preferredChannels` | List\<String\> | — | e.g., ["email", "slack"] |
| `createdAt` | String (ISO 8601) | — | |
| `updatedAt` | String (ISO 8601) | — | |

**Default behavior:** If no preference exists → deliver via email (always at least one channel).

#### 4.3.4 NotificationRecords Table

Audit trail and delivery status tracking.

| Attribute | Type | Key | Notes |
|-----------|------|-----|-------|
| `pk` | String | Partition Key | `{tenantId}#{recipientId}` |
| `sk` | String | Sort Key | `{createdAt}#{id}` |
| `id` | String | — | UUID |
| `tenantId` | String | — | Denormalized for GSI |
| `recipientId` | String | — | |
| `eventType` | String | — | |
| `channel` | String | — | "email", "slack", etc. |
| `renderedSubject` | String | — | Max 512 chars |
| `renderedBodyHash` | String | — | SHA-256 hex |
| `deliveryStatus` | String | — | pending / sent / failed / bounced / suppressed |
| `createdAt` | String (ISO 8601) | — | |
| `updatedAt` | String (ISO 8601) | — | |

**GSI: TenantStatusIndex**
- PK: `{tenantId}#{deliveryStatus}`
- SK: `createdAt`
- Use: Query failed/pending notifications per tenant

**Access Patterns:**
- User's notification history: Query `pk = "{tenantId}#{userId}"`, descending
- Tenant delivery monitoring: Query TenantStatusIndex
- Update status: Update by `pk + sk` (carried in delivery payloads)

#### 4.3.5 EmailSuppressionList Table

Global (not tenant-scoped) since email addresses are globally unique.

| Attribute | Type | Key | Notes |
|-----------|------|-----|-------|
| `pk` | String | Partition Key | Email address (lowercase) |
| `reason` | String | — | "hard_bounce" or "complaint" |
| `sourceNotificationRecordId` | String | — | UUID |
| `suppressedAt` | String (ISO 8601) | — | |

#### 4.3.6 TenantUsers Table (Reference — owned by auth service)

The notification system reads from this to resolve recipients.

| Attribute | Type | Key | Notes |
|-----------|------|-----|-------|
| `pk` | String | Partition Key | `{tenantId}` |
| `sk` | String | Sort Key | `USER#{userId}` |
| `userId` | String | — | |
| `email` | String | — | |
| `name` | String | — | |
| `roles` | List\<String\> | — | ["admin", "member"] |
| `isActive` | Boolean | — | |
| `slackUserId` | String | — | Slack user ID for Chatbot delivery |

**GSI: RoleIndex**
- PK: `{tenantId}#{role}`
- SK: `userId`
- Use: Get all users with a specific role in a tenant

**GSI: EmailIndex**
- PK: `email`
- Use: Reverse lookup user by email (for bounce handling)

---

### 4.4 ElastiCache for Redis (Realtime Notifications)

Redis is used **exclusively** for real-time notification push via Pub/Sub. It is NOT a persistence layer.

#### Purpose

When a notification is persisted to DynamoDB, the Orchestrator simultaneously publishes a lightweight event to Redis so that connected frontend clients receive instant updates without polling.

#### Pub/Sub Channel Pattern

```
notifications:{tenantId}:{userId}
```

#### Published Event Payload

```json
{
  "notificationId": "550e8400-e29b-41d4-a716-446655440000",
  "tenantId": "tenant-abc",
  "eventType": "account_created",
  "displayName": "Account Created",
  "subject": "Welcome! Your account has been created",
  "channel": "email",
  "createdAt": "2024-01-15T10:30:01Z"
}
```

#### Behavior

- Max payload size: 4 KB
- Each user in each tenant gets their own channel
- Published after successful DynamoDB persist
- If Redis publish fails after 2 retries: log error, continue (non-blocking)
- Frontend clients subscribe to their channel via WebSocket gateway (separate service, not part of this spec)

#### Configuration

- Connection: `REDIS_URL` env var on Orchestrator
- Cluster mode: Recommended for production (ElastiCache cluster)
- No persistence needed on Redis (notifications are in DynamoDB)

---

### 4.5 Email Delivery SQS

Channel-specific queue for email delivery.

**Queue Configuration:**
| Setting | Value |
|---------|-------|
| Type | Standard SQS |
| Visibility Timeout | 60 seconds |
| Message Retention | 4 days |
| Max Message Size | 256 KB |
| DLQ | Attached, maxReceiveCount = 5 |
| DLQ Retention | 14 days |

**Message Schema:**
```json
{
  "tenantId": "tenant-abc",
  "recipientEmail": "jane@example.com",
  "subject": "Welcome! Your account has been created",
  "htmlBody": "<html>...</html>",
  "notificationRecordId": "550e8400-e29b-41d4-a716-446655440000",
  "notificationRecordPk": "tenant-abc#user456",
  "notificationRecordSk": "2024-01-15T10:30:01Z#550e8400-e29b-41d4-a716-446655440000",
  "retryCount": 0
}
```

---

### 4.6 Email Delivery Worker (ECS Fargate → Amazon SES)

Consumes from Email Delivery SQS and sends emails via Amazon SES. The worker does NOT render templates — it receives pre-rendered content from the Orchestrator and applies email-specific post-processing before sending.

#### Processing Pipeline

```
Poll → Validate → Suppression Check → Post-Process → Send via SES → Update Status → Ack
```

| Step | Description | On Failure |
|------|-------------|------------|
| 1. Poll | Long-poll Email Delivery SQS | N/A |
| 2. Validate | Check required fields: recipientEmail, subject, htmlBody, notificationRecordId | Log + delete |
| 3. Suppression Check | Query EmailSuppressionList in DynamoDB | If suppressed → mark "suppressed", delete msg |
| 4. Post-Process | Wrap HTML in base email layout, inline CSS, add email headers | Log + mark "failed" |
| 5. Send | Call SES `SendEmail` API with From, To, Subject, final HTML | See error handling below |
| 6. Update Status | Update NotificationRecord `deliveryStatus` in DynamoDB | Retry 3x, then requeue |
| 7. Ack | Delete message from Email Delivery SQS | N/A |

#### Email Post-Processing (Step 4)

The rendered `htmlBody` from the Orchestrator contains the notification content only. The Email Worker adds the email chrome:

1. **Base Layout Wrapping** — Wraps content in a standard HTML email layout with:
   - Email-safe DOCTYPE and meta tags
   - Header with logo/branding (configurable via env var or S3 reference)
   - Footer with unsubscribe link and company info
   - Responsive table-based layout for email client compatibility

2. **CSS Inlining** — Converts any `<style>` blocks to inline `style` attributes (email clients strip `<style>` tags). Uses a library like `juice`.

3. **Email Headers** — Adds RFC-compliant headers:
   - `List-Unsubscribe` header (with one-click unsubscribe URL)
   - `X-Entity-Ref-ID` (notification record ID for tracking)
   - Custom headers as needed for deliverability

This post-processing is email-specific and does not belong in the Orchestrator because other channels (Slack, push) have entirely different formatting needs.

#### SES Error Handling

| SES Response | Action |
|--------------|--------|
| Success (MessageId returned) | Update status → "sent", delete SQS message |
| Throttling / ServiceUnavailable | Allow message to requeue via visibility timeout |
| MessageRejected / InvalidAddress | Update status → "failed", log SES error code, delete SQS message |

#### Bounce & Complaint Handling

```
Amazon SES → SNS Topic → Bounce/Complaint SQS → Email Worker (Bounce Handler)
```

1. Configure SES to send bounce/complaint notifications to an SNS topic
2. SNS forwards to a dedicated SQS queue consumed by the Email Worker
3. On **hard bounce**: add email to suppression list, update record status → "bounced"
4. On **complaint**: add email to suppression list (reason: "complaint"), log

#### Configuration (Environment Variables)

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `EMAIL_QUEUE_URL` | Yes | — | Email Delivery SQS URL |
| `BOUNCE_QUEUE_URL` | Yes | — | Bounce/Complaint SQS URL |
| `DYNAMODB_TABLE_PREFIX` | Yes | — | Prefix for DynamoDB table names |
| `AWS_REGION` | Yes | — | AWS region |
| `SES_SENDING_IDENTITY` | Yes | — | Verified SES From address |
| `EMAIL_BASE_LAYOUT_URL` | No | — | S3 URL or path to base HTML layout template |
| `UNSUBSCRIBE_BASE_URL` | No | — | Base URL for one-click unsubscribe links |
| `SES_RATE_LIMIT` | No | 14 | Max emails/sec |
| `CONCURRENCY_LIMIT` | No | 10 | Max concurrent messages |
| `POLL_WAIT_TIME` | No | 20 | SQS long poll wait (seconds) |
| `HEALTH_PORT` | No | 8080 | Health endpoint port |
| `LOG_LEVEL` | No | info | Logging level |

---

### 4.7 Slack/Other Platform SQS

Channel-specific queue for Slack (and future chat platform) delivery.

**Queue Configuration:**
| Setting | Value |
|---------|-------|
| Type | Standard SQS |
| Visibility Timeout | 60 seconds |
| Message Retention | 4 days |
| Max Message Size | 256 KB |
| DLQ | Attached, maxReceiveCount = 5 |
| DLQ Retention | 14 days |

**Message Schema:**
```json
{
  "tenantId": "tenant-abc",
  "recipientSlackUserId": "U0123456789",
  "recipientSlackChannel": "#notifications",
  "subject": "Simulation Job Created",
  "textBody": "Your simulation *My Sim* (Job ID: job-123) has been created.",
  "notificationRecordId": "550e8400-e29b-41d4-a716-446655440000",
  "notificationRecordPk": "tenant-abc#user456",
  "notificationRecordSk": "2024-01-15T10:30:01Z#550e8400-e29b-41d4-a716-446655440000",
  "retryCount": 0
}
```

---

### 4.8 Slack/Other Platform Worker (ECS Fargate → AWS Chatbot)

Consumes from Slack/Platform SQS and delivers notifications via AWS Chatbot.

#### Processing Pipeline

```
Poll → Validate → Send via AWS Chatbot → Update Status → Ack
```

| Step | Description | On Failure |
|------|-------------|------------|
| 1. Poll | Long-poll Slack/Platform SQS | N/A |
| 2. Validate | Check required fields: recipientSlackUserId or recipientSlackChannel, textBody, notificationRecordId | Log + delete |
| 3. Send | Send message via AWS Chatbot API (SNS → Chatbot integration) | See error handling |
| 4. Update Status | Update NotificationRecord `deliveryStatus` in DynamoDB | Retry 3x, then requeue |
| 5. Ack | Delete message from Slack SQS | N/A |

#### AWS Chatbot Integration

AWS Chatbot is configured to forward SNS messages to Slack workspaces/channels. The worker:
1. Publishes a formatted message to an SNS topic configured with AWS Chatbot
2. Chatbot delivers to the appropriate Slack workspace and channel
3. For DMs: target the user's Slack user ID
4. For channels: target a shared notification channel

#### Error Handling

| Response | Action |
|----------|--------|
| Success | Update status → "sent", delete SQS message |
| SNS publish throttled | Allow message to requeue via visibility timeout |
| Invalid channel/user | Update status → "failed", log, delete SQS message |

#### Configuration (Environment Variables)

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `SLACK_QUEUE_URL` | Yes | — | Slack/Platform SQS URL |
| `CHATBOT_SNS_TOPIC_ARN` | Yes | — | SNS topic ARN configured with AWS Chatbot |
| `DYNAMODB_TABLE_PREFIX` | Yes | — | Prefix for DynamoDB table names |
| `AWS_REGION` | Yes | — | AWS region |
| `CONCURRENCY_LIMIT` | No | 10 | Max concurrent messages |
| `POLL_WAIT_TIME` | No | 20 | SQS long poll wait (seconds) |
| `SLACK_RATE_LIMIT` | No | 5 | Max messages/sec (Slack API limit) |
| `HEALTH_PORT` | No | 8080 | Health endpoint port |
| `LOG_LEVEL` | No | info | Logging level |

---

## 5. Multi-Tenant & Role Model

### 5.1 Tenant Isolation

All data in DynamoDB is partitioned by `tenantId`:
- **Data isolation**: One tenant cannot access another's notifications
- **Query efficiency**: All queries are scoped to a tenant partition
- **Scalability**: Per-tenant rate limits possible in future

### 5.2 User & Role Model

```typescript
interface TenantUser {
  tenantId: string;
  userId: string;
  email: string;
  name: string;
  roles: string[];          // ["admin", "member"]
  isActive: boolean;
  slackUserId?: string;     // for Slack delivery
}
```

**Standard Roles:**
- `admin` — receives system-level notifications (billing, security, alerts)
- `member` — standard user, receives operational notifications
- `viewer` — read-only, receives only directly-targeted notifications

Roles are flexible strings — tenants can define custom roles.

### 5.3 Channel Preference Defaults

If a user has no explicit preferences set:
- Email is always the default and fallback channel
- At least one channel is always used per notification

---

## 6. Component Interfaces (TypeScript)

### 6.1 Shared Types

```typescript
type DeliveryStatus = 'pending' | 'sent' | 'failed' | 'bounced' | 'suppressed';
type Channel = 'email' | 'slack' | string;  // extensible
type ResolutionStrategy = 'direct_user' | 'role_based' | 'tenant_wide' | 'group_membership';

interface NotificationEvent {
  tenantId: string;
  eventType: string;
  source: string;
  timestamp: string;
  context: Record<string, unknown>;
}

interface ResolvedRecipient {
  userId: string;
  email: string;
  name: string;
  roles: string[];
  slackUserId?: string;
}

interface NotificationRecord {
  id: string;
  tenantId: string;
  recipientId: string;
  eventType: string;
  channel: Channel;
  renderedSubject: string;
  renderedBodyHash: string;
  deliveryStatus: DeliveryStatus;
  createdAt: string;
  updatedAt: string;
}
```

### 6.2 Orchestrator Interfaces

```typescript
// SQS Poller (shared by all workers)
interface SqsPoller {
  start(): Promise<void>;
  stop(): Promise<void>;
  onMessage(handler: (msg: SQSMessage) => Promise<void>): void;
}

// Message Validator
interface MessageValidator {
  validate(raw: unknown): ValidationResult;
}

// Recipient Resolver
interface RecipientResolverRegistry {
  register(eventType: string, strategy: ResolutionStrategy, config: ResolverConfig): void;
  resolve(tenantId: string, eventType: string, context: Record<string, unknown>): Promise<ResolvedRecipient[]>;
}

// Channel Preference Resolver
interface ChannelPreferenceResolver {
  resolve(tenantId: string, userId: string, category: string): Promise<Channel[]>;
}

// Template Engine
interface TemplateEngine {
  render(tenantId: string, eventType: string, channel: Channel, context: Record<string, unknown>): Promise<RenderedOutput>;
}

interface RenderedOutput {
  subject: string;
  body: string;       // HTML for email, markdown/text for Slack
}

// Notification Persister
interface NotificationPersister {
  persist(record: Omit<NotificationRecord, 'id' | 'createdAt' | 'updatedAt'>): Promise<NotificationRecord>;
  updateStatus(pk: string, sk: string, status: DeliveryStatus): Promise<void>;
}

// Redis Publisher
interface RedisPublisher {
  publish(tenantId: string, userId: string, event: RealtimeEvent): Promise<void>;
}

// Channel Router
interface ChannelRouter {
  route(channel: Channel, payload: ChannelPayload): Promise<void>;
}
```

### 6.3 Email Worker Interfaces

```typescript
interface EmailPostProcessor {
  process(htmlBody: string, metadata: EmailMetadata): Promise<string>;
}

interface EmailMetadata {
  tenantId: string;
  recipientEmail: string;
  notificationRecordId: string;
  unsubscribeUrl?: string;
}

interface EmailSender {
  send(payload: ProcessedEmailPayload): Promise<SesResult>;
}

interface ProcessedEmailPayload {
  recipientEmail: string;
  subject: string;
  finalHtmlBody: string;        // after post-processing (layout + CSS inlined)
  headers: Record<string, string>;  // List-Unsubscribe, X-Entity-Ref-ID, etc.
}

interface SuppressionChecker {
  isSuppressed(email: string): Promise<boolean>;
  suppress(email: string, reason: 'hard_bounce' | 'complaint', sourceRecordId: string): Promise<void>;
}

interface BounceHandler {
  handleBounce(notification: BounceNotification): Promise<void>;
  handleComplaint(notification: ComplaintNotification): Promise<void>;
}
```

### 6.4 Slack Worker Interfaces

```typescript
interface SlackSender {
  send(payload: SlackPayload): Promise<SlackResult>;
}

interface SlackPayload {
  tenantId: string;
  recipientSlackUserId?: string;
  recipientSlackChannel?: string;
  subject: string;
  textBody: string;
  notificationRecordId: string;
  notificationRecordPk: string;
  notificationRecordSk: string;
}

type SlackResult =
  | { type: 'success'; messageTs: string }
  | { type: 'transient_error'; code: string; message: string }
  | { type: 'permanent_error'; code: string; message: string };
```

### 6.5 Health Check (all services)

```typescript
interface HealthCheck {
  check(): Promise<{ status: 'healthy' | 'unhealthy'; details?: Record<string, string> }>;
}
```

- Endpoint: `GET /health` on configurable port (default 8080)
- Returns 200 `{"status":"healthy"}` or 503 `{"status":"unhealthy"}`
- Must respond within 5 seconds
- Startup: validate env vars → check dependencies (30s timeout) → start polling

---

## 7. Error Handling & Retries

### Retry Strategies

| Component | Failure Type | Retries | Backoff | Cap |
|-----------|-------------|---------|---------|-----|
| Notification Persister | DynamoDB write | 3 | Exponential from 100ms | 800ms |
| Redis Publisher | Redis publish | 2 | Exponential from 200ms | 800ms |
| Channel Router | SQS publish | 3 | Exponential from 1s | 8s |
| Email Status Updater | DynamoDB write | 3 | Exponential from 100ms | 800ms |
| Slack Status Updater | DynamoDB write | 3 | Exponential from 100ms | 800ms |

### Error Classification

| Error | Severity | Action |
|-------|----------|--------|
| Message validation failure | WARN | Log, delete message |
| Missing tenantId | WARN | Log, delete message |
| Unregistered/inactive event type | WARN | Log, discard message |
| Zero recipients resolved | WARN | Log, complete |
| Missing required context field | ERROR | Log, complete |
| Template not found (tenant + system) | ERROR | Skip channel, continue others |
| Template rendering timeout (5s) | ERROR | Skip channel, continue others |
| DynamoDB persistence failure (after retries) | ERROR | Allow message requeue |
| Redis publish failure (after retries) | ERROR | Log, continue (non-blocking) |
| SQS publish failure (after retries) | ERROR | Update status → "failed" |
| SES transient error | WARN | Allow message requeue |
| SES permanent error | ERROR | Update status → "failed", delete |
| Chatbot/SNS transient error | WARN | Allow message requeue |
| Chatbot/SNS permanent error | ERROR | Update status → "failed", delete |
| Payload exceeds 256 KB | ERROR | Update status → "failed" |
| Suppressed recipient | INFO | Update status → "suppressed", skip |
| Health check failure | ERROR | Return 503 |
| Missing env var on startup | FATAL | Log variable name, exit non-zero |
| Invalid rate limit config | FATAL | Log error, exit non-zero |
| Shutdown timeout (30s) | WARN | Log unfinished count, exit non-zero |

### Dead Letter Queues

All three SQS queues (Ingest, Email, Slack) have attached DLQs:
- Max receive count: 5
- DLQ retention: 14 days
- Services poll DLQ depth every 60 seconds, log error-level alerts
- Redrive supported for replay

---

## 8. Operational Behavior

### Concurrency & Rate Limiting

| Service | Concurrency | Rate Limit |
|---------|-------------|------------|
| Orchestrator | 1–100, default 10 | Configurable per channel queue (default 50/sec) |
| Email Worker | 1–100, default 10 | Configurable emails/sec (default 14, match SES limits) |
| Slack Worker | 1–100, default 10 | Configurable msgs/sec (default 5, match Slack API limits) |

When at capacity → pause polling. When below → resume.

### Graceful Shutdown (all services)

1. On `SIGTERM`: stop polling for new messages
2. Complete all in-flight processing
3. If not done within **30 seconds**: log warning with count, exit non-zero
4. Unfinished messages NOT deleted → SQS visibility timeout returns them
5. Clean exit → exit code 0

### Structured Logging (all services)

```json
{
  "timestamp": "2024-01-15T10:30:00.123Z",
  "level": "info",
  "stage": "template_rendered",
  "correlationId": "msg-abc123",
  "tenantId": "tenant-abc",
  "service": "notification-orchestrator",
  "durationMs": 45
}
```

All logs include `tenantId` for scoped filtering.

---

## 9. Extensibility

### Adding a New Event Type

1. Add entry to EventTypeRegistry table
2. Register recipient resolution strategy (existing or new)
3. Add template(s) for desired channels

### Adding a New Channel

1. Create a new SQS queue for the channel
2. Add to `CHANNEL_QUEUE_MAP` on the Orchestrator
3. Deploy a new channel worker (ECS Fargate) that consumes from that queue
4. Add templates for the new channel
5. Users add the channel to their preferences

### Adding a New Tenant

1. No infrastructure changes — DynamoDB partitions automatically
2. Optionally add tenant-specific templates
3. Falls back to SYSTEM templates if none defined

### Adding a New Role

1. Add role string to users (no schema change)
2. Configure event types to target the role in EventTypeRegistry

---

## 10. Project Structure

```
notifications-system/
├── notification-orchestrator/
│   ├── src/
│   │   ├── index.ts
│   │   ├── config.ts
│   │   ├── poller/sqs-poller.ts
│   │   ├── validator/message-validator.ts
│   │   ├── resolver/
│   │   │   ├── registry.ts
│   │   │   ├── direct-user.ts
│   │   │   ├── role-based.ts
│   │   │   ├── tenant-wide.ts
│   │   │   └── group-membership.ts
│   │   ├── preferences/channel-resolver.ts
│   │   ├── templates/template-engine.ts
│   │   ├── persistence/notification-persister.ts
│   │   ├── realtime/redis-publisher.ts
│   │   ├── routing/channel-router.ts
│   │   ├── query/notification-query.ts
│   │   ├── health/health-server.ts
│   │   ├── rate-limiter/sliding-window.ts
│   │   └── logger/logger.ts
│   ├── Dockerfile
│   ├── package.json
│   └── tsconfig.json
│
├── email-queue-processor/
│   ├── src/
│   │   ├── index.ts
│   │   ├── config.ts
│   │   ├── poller/sqs-poller.ts
│   │   ├── validator/payload-validator.ts
│   │   ├── suppression/suppression-checker.ts
│   │   ├── post-process/
│   │   │   ├── layout-wrapper.ts        # Wraps content in base email layout
│   │   │   ├── css-inliner.ts           # Inlines CSS for email clients
│   │   │   └── email-headers.ts         # Adds List-Unsubscribe, tracking headers
│   │   ├── sender/ses-sender.ts
│   │   ├── status/status-updater.ts
│   │   ├── bounce/bounce-handler.ts
│   │   ├── health/health-server.ts
│   │   ├── rate-limiter/sliding-window.ts
│   │   └── logger/logger.ts
│   ├── templates/
│   │   └── base-layout.html             # Default email layout (header/footer)
│   ├── Dockerfile
│   ├── package.json
│   └── tsconfig.json
│
├── slack-queue-processor/
│   ├── src/
│   │   ├── index.ts
│   │   ├── config.ts
│   │   ├── poller/sqs-poller.ts
│   │   ├── validator/payload-validator.ts
│   │   ├── sender/chatbot-sender.ts
│   │   ├── status/status-updater.ts
│   │   ├── health/health-server.ts
│   │   ├── rate-limiter/sliding-window.ts
│   │   └── logger/logger.ts
│   ├── Dockerfile
│   ├── package.json
│   └── tsconfig.json
│
└── shared/
    ├── src/
    │   ├── types.ts
    │   ├── dynamo-client.ts
    │   ├── sqs-poller-base.ts
    │   ├── health-server-base.ts
    │   ├── rate-limiter.ts
    │   └── logger.ts
    ├── package.json
    └── tsconfig.json
```

---

## 11. Demo Templates

### account_created (email)

**Subject:** `Welcome! Your account has been created`

```handlebars
<html>
<body>
  <h1>Welcome, {{userName}}!</h1>
  <p>Your account has been successfully created.</p>
  {{#if teamName}}
  <p>You've been added to the <strong>{{teamName}}</strong> team.</p>
  {{/if}}
  <p>Get started by logging in to your dashboard.</p>
</body>
</html>
```

### account_created (slack)

**Subject:** `Account Created`

```handlebars
:wave: *Welcome, {{userName}}!* Your account has been created.{{#if teamName}} You've been added to *{{teamName}}*.{{/if}}
```

### simulation_job_created (email)

**Subject:** `Simulation job created`

```handlebars
<html>
<body>
  <h1>Simulation Job Created</h1>
  <p>Hi {{userName}},</p>
  <p>Your simulation <strong>{{simulationName}}</strong> (Job ID: {{jobId}}) has been created.</p>
  {{#if estimatedDuration}}
  <p>Estimated duration: {{estimatedDuration}}</p>
  {{/if}}
</body>
</html>
```

### simulation_job_created (slack)

**Subject:** `Simulation Job Created`

```handlebars
:rocket: *Simulation Created:* {{simulationName}} (Job: `{{jobId}}`){{#if estimatedDuration}} — ETA: {{estimatedDuration}}{{/if}}
```

---

## 12. Deployment Summary

| Component | Compute | Scaling |
|-----------|---------|---------|
| Notification Orchestrator | ECS Fargate | Horizontal (task count) |
| Email Worker | ECS Fargate | Horizontal (task count) |
| Slack Worker | ECS Fargate | Horizontal (task count) |
| DynamoDB | Serverless | On-demand (pay-per-request) |
| Redis | ElastiCache | Cluster mode for HA |
| SQS (×3 + 3 DLQs) | Managed | Auto-scales |
| SES | Managed | Request production access for higher limits |
| Chatbot | Managed | N/A |

All ECS services are long-lived tasks that continuously poll their respective SQS queues. Scale by increasing task count to handle higher throughput.



---

## 13. Local Development Environment

The entire notification system runs locally using containerized AWS emulation via **Floci** — a free, open-source drop-in replacement for LocalStack. No AWS account or credentials needed for development and testing.

### 13.1 Architecture (Local)

```
┌─────────────────────────────────────────────────────────────────────┐
│                        docker-compose-local.yml                       │
├─────────────────────────────────────────────────────────────────────┤
│                                                                       │
│  ┌──────────┐  ┌──────────────────────┐  ┌──────────────────────┐   │
│  │  Floci   │  │ Notification         │  │ Email Queue          │   │
│  │          │  │ Orchestrator         │  │ Processor            │   │
│  │ SQS      │◄─┤ (Node.js container)  │  │ (Node.js container)  │   │
│  │ DynamoDB │  │                      │  │                      │   │
│  │ SES      │  └──────────────────────┘  └──────────────────────┘   │
│  │          │                                       │                │
│  │ :4566    │                                       ▼                │
│  └──────────┘                              ┌──────────────────┐      │
│                                            │    Mailpit        │      │
│  ┌──────────┐  ┌──────────────────────┐   │    (SMTP inbox)   │      │
│  │ Admin UI │  │ MyDevStack           │   │    :8025 (UI)     │      │
│  │ :8090    │  │ :3000 (AWS Console)  │   │    :1025 (SMTP)   │      │
│  └──────────┘  └──────────────────────┘   └──────────────────┘      │
│                                                                       │
└─────────────────────────────────────────────────────────────────────┘
```

### 13.2 Services & Ports

| Service | Port | Purpose |
|---------|------|---------|
| Floci | 4566 | AWS API emulator (SQS, DynamoDB, SES) |
| Admin UI | 8090 | Send notification events, view records, queue depths |
| MyDevStack | 3000 | AWS Console-like UI for browsing DynamoDB, SQS |
| Mailpit | 8025 | Email inbox — view all rendered emails |
| Mailpit SMTP | 1025 | SMTP server (email worker sends here locally) |
| Orchestrator Health | 8091 | Health check endpoint |
| Email Worker Health | 8082 | Health check endpoint |

### 13.3 Emulation Stack: Floci

| Concern | Detail |
|---------|--------|
| Image | `floci/floci:latest` |
| Port | 4566 (all AWS services on one port) |
| Storage | In-memory (resets on restart) |
| Auth | Any non-empty credentials accepted |
| Compatibility | AWS SDK v3, AWS CLI, Terraform — same wire protocol as AWS |

The services connect to Floci via the `AWS_ENDPOINT_URL=http://floci:4566` environment variable. On real AWS, this variable is removed and the SDK uses standard AWS endpoints.

### 13.4 Email Delivery (Local vs Production)

| | Local | Production |
|---|---|---|
| Sender | SMTP → Mailpit | SES API |
| Config | `SMTP_HOST=mailpit`, `SMTP_PORT=1025` | Remove SMTP vars, SDK uses SES |
| Inbox | http://localhost:8025 | Recipient's real inbox |
| Bounces | Not emulated | SES → SNS → bounce-complaints SQS |

When `SMTP_HOST` is set, the email worker sends via Nodemailer SMTP instead of the SES API. Remove `SMTP_HOST` and `SMTP_PORT` in production to use real SES.

### 13.5 Seed Data

On startup, a one-shot `seed` container provisions:

**SQS Queues:**
- `notification-ingest` + DLQ
- `email-delivery` + DLQ
- `bounce-complaints`

**DynamoDB Tables:**
- EventTypeRegistry (with `account_created`, `simulation_job_created`, `security_alert`)
- NotificationTemplates (Handlebars email templates for each event type)
- ChannelPreferences
- NotificationRecords
- EmailSuppressionList
- TenantUsers (with demo users: `user-001`, `user-002`, `user-003`, `test-user`)

**SES:**
- Verified identity: `notifications@example.com`

### 13.6 Running Locally

```bash
# Start all services
docker compose -f docker-compose-local.yml up -d

# View logs
docker compose -f docker-compose-local.yml logs -f notification-orchestrator email-queue-processor

# Stop
docker compose -f docker-compose-local.yml down

# Rebuild after code changes
docker compose -f docker-compose-local.yml up -d --build
```

### 13.7 Testing the Pipeline

1. Open **http://localhost:8090** (Admin UI)
2. Click a template (e.g., "Account Created")
3. Click **"Upsert User"** to ensure the recipient exists in DynamoDB
4. Click **"Send Message"**
5. Check **http://localhost:8025** (Mailpit) — the rendered email appears in seconds

Alternatively, send directly via AWS CLI:
```bash
export AWS_ENDPOINT_URL=http://localhost:4566
export AWS_DEFAULT_REGION=us-east-1
export AWS_ACCESS_KEY_ID=test
export AWS_SECRET_ACCESS_KEY=test

aws sqs send-message \
  --queue-url http://localhost:4566/000000000000/notification-ingest \
  --message-body '{
    "tenantId": "tenant-demo",
    "eventType": "account_created",
    "source": "cli-test",
    "timestamp": "2024-01-15T10:30:00Z",
    "context": {
      "userId": "test-user",
      "userName": "Test User",
      "email": "test@example.com",
      "teamName": "Platform"
    }
  }'
```

### 13.8 Project Structure (with Local Infra)

```
notifications-system/
├── infra-local/                      # Local development environment
│   ├── admin-ui/                     # Notification testing web UI
│   │   ├── Dockerfile
│   │   ├── index.html
│   │   └── nginx.conf
│   ├── floci/
│   │   └── init/start.d/            # Seed scripts (queues, tables, data)
│   │       ├── 01-create-sqs-queues.sh
│   │       ├── 02-create-dynamodb-tables.sh
│   │       └── 03-seed-data.sh
│   └── seed/
│       └── Dockerfile                # Python + awscli init container
│
├── notification-orchestrator/        # Ingest → resolve → render → route
├── email-queue-processor/            # Email delivery via SES/SMTP
├── shared/                           # Shared TypeScript library
├── docker-compose-local.yml          # Local dev compose file
└── notifications-system-spec.md      # This document
```

### 13.9 Infrastructure Parity

The same Terraform modules (maintained in a separate infrastructure repository) can target:
- **Floci** (local) — by setting the AWS provider endpoint to `http://localhost:4566`
- **Real AWS** — by using standard provider configuration with IAM credentials

This ensures infrastructure-as-code is validated locally before applying to production.
