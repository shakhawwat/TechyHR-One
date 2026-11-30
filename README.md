
<div align="center">

# 🚀 TechyHR One

### AI-Native Enterprise HRMS, CRM, Omnichannel Customer Support & Intelligent Automation Platform

**A unified enterprise ecosystem powered by Agentic AI, Large Language Models, Real-Time Communication, and Business Automation.**

[![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://typescriptlang.org)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://postgresql.org)
[![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://docker.com)

![LangGraph](https://img.shields.io/badge/LangGraph-Agentic_AI-6C47FF?style=flat-square)
![LangChain](https://img.shields.io/badge/LangChain-LLM_Framework-1C3C3C?style=flat-square)
![Groq](https://img.shields.io/badge/Groq-LLM_Inference-F55036?style=flat-square)
![Keycloak](https://img.shields.io/badge/Keycloak-Identity-4D4D4D?style=flat-square)
![SaaS](https://img.shields.io/badge/Architecture-Multi--Tenant-blue?style=flat-square)

**AI Agents • HRMS • CRM • Voice AI • WhatsApp • Omnichannel Inbox • E-Commerce • Delivery • Workflow Automation**

</div>

---

## 📖 Overview

**TechyHR One** is an AI-native enterprise SaaS platform that unifies human resource management, customer relationship management, omnichannel communication, intelligent customer support, AI-powered voice conversations, and business process automation.

The platform provides a centralized environment for organizations to manage employees, customers, conversations, support operations, and connected business services through a modular, multi-tenant architecture.

Powered by **LangGraph, LangChain, Groq, FastAPI, React, and PostgreSQL**, TechyHR One combines autonomous AI workflows with secure enterprise infrastructure and configurable human oversight.

### Core Capabilities

- Enterprise Human Resource Management
- Customer Relationship Management
- Intelligent AI Agents
- Autonomous WhatsApp Customer Support
- AI Voice Calling and SIP Telephony
- Omnichannel Customer Support Inbox
- Facebook and Instagram Messaging
- Gmail Communication Integration
- Website Live Chat
- Shopify and WooCommerce Integration
- E-Commerce Order Management
- Pathao and Steadfast Courier Management
- AI-Powered Business Automation
- Human Handover and Agent Assignment
- Knowledge Management and Retrieval
- Multi-Tenant SaaS Administration
- Analytics, Reporting, and Monitoring
- Enterprise Authentication and Authorization

---

# 🏗 System Architecture

TechyHR One follows a modular service-oriented architecture with centralized identity management, tenant-aware APIs, AI orchestration, persistent storage, and external communication adapters.

```mermaid
flowchart TD
    A["TechyHR One Platform"]

    A --> B["Web and Mobile Applications"]
    A --> C["Enterprise API Layer"]
    A --> D["AI Orchestration Engine"]

    C --> E["HRMS"]
    C --> F["CRM"]
    C --> G["Customer Support"]
    C --> H["Order and Delivery Management"]

    D --> I["LangGraph + LangChain"]
    I --> J["Groq LLM"]
    I --> K["Knowledge Retrieval"]
    I --> L["Automation and Handover"]

    G --> M["Omnichannel Integrations"]
    M --> N["WhatsApp / Facebook / Instagram"]
    M --> O["Gmail / Website Chat"]

    H --> P["Shopify / WooCommerce"]
    H --> Q["Pathao / Steadfast"]

    D --> R["AI Voice Gateway"]
    R --> S["SIP / RTP"]
    R --> T["Whisper STT / Piper TTS"]

    C --> U[("PostgreSQL")]
    C --> V["Keycloak Identity"]
    C --> W["Background Workers"]

    W --> X["Docker Infrastructure"]
```

---

# 🧩 Platform Modules

## 1. Enterprise Human Resource Management (HRMS)

A centralized human resource management system for organizing workforce operations and supporting employee lifecycle processes.

### Features

- Employee profiles and records
- Department and organizational structure
- Employee onboarding and offboarding
- Attendance and workforce tracking
- Leave and absence management
- Payroll and compensation workflows
- Employee roles and permissions
- Human resource administration
- Company policies and knowledge
- HR document management
- Administrative approval workflows
- HR analytics and reports
- AI-assisted HR support
- Multi-organization management

### AI for Human Resources

The AI architecture enables HR-focused knowledge assistance, policy retrieval, intelligent request classification, and automated workflows with configurable escalation to authorized personnel.

---

## 2. Customer Relationship Management (CRM)

A customer management architecture designed to consolidate contact information, conversations, support activity, and business interactions.

### Features

- Centralized customer profiles
- Contact information management
- Customer interaction history
- Customer segmentation
- Conversation and ticket association
- Customer support assignments
- Customer activity monitoring
- Customer lifecycle management
- Business and sales workflow integration
- Customer analytics
- AI-assisted customer engagement

---

## 3. Agentic AI Engine

The AI infrastructure uses **LangGraph and LangChain** to orchestrate stateful conversational workflows powered by Groq-hosted language models.

### Technologies

- LangGraph StateGraph
- LangChain
- Groq API
- GPT-OSS 20B
- Python
- PostgreSQL-backed conversation state
- Knowledge retrieval
- Tool integration
- Configurable routing and handover policies

### AI Capabilities

- Conversational AI
- Intent detection
- Context-aware reasoning
- Multi-turn conversations
- Autonomous response generation
- Domain-specific knowledge grounding
- Rule-based decision making
- Tool-assisted information retrieval
- Conversation memory
- AI response validation
- Multilingual interaction
- Human-in-the-loop escalation
- AI usage and performance tracking

### Agent Workflow

```mermaid
flowchart TD
    A["Customer Request"] --> B["Load Conversation Context"]
    B --> C["Detect Intent"]
    C --> D["Evaluate Rules"]
    D --> E["Retrieve Knowledge"]
    E --> F["Generate AI Response"]
    F --> G["Validate Response"]
    G --> H{"Human Handover Required?"}
    H -->|Yes| I["Human Support Agent"]
    H -->|No| J["Automatic Response"]
    I --> K["Save Conversation State"]
    J --> K
```

### LLM Configuration

| Component | Technology |
|---|---|
| AI orchestration | LangGraph |
| LLM integration | LangChain |
| Model inference | Groq |
| Language model | GPT-OSS 20B |
| Conversation memory | PostgreSQL |
| Knowledge source | Tenant-approved knowledge |
| Human intervention | Rule-based handover |

---

## 4. WhatsApp AI Customer Support

AI-powered customer conversations integrated with the Meta WhatsApp Business Cloud API.

### Features

- WhatsApp Business API integration
- Incoming message webhooks
- Autonomous customer conversations
- AI-generated replies
- Context-aware message processing
- Customer conversation history
- Knowledge-grounded responses
- Message queues
- Delivery status tracking
- Human takeover
- Agent assignment
- Conversation summaries
- AI usage analytics
- Tenant-specific messaging configuration

### Messaging Workflow

```text
Customer WhatsApp Message
          |
          v
Meta WhatsApp Cloud API
          |
          v
FastAPI Webhook Receiver
          |
          v
Message Processing Queue
          |
          v
LangGraph AI Agent
          |
          v
Knowledge + Context + Rules
          |
          v
AI Response / Human Handover
          |
          v
Outbound Delivery Worker
          |
          v
Customer WhatsApp
```

---

## 5. AI Voice Call Center

An AI-powered telephone conversation system combining SIP signaling, real-time audio processing, speech recognition, language model reasoning, and speech synthesis.

### Features

- SIP-based calling
- RTP audio streaming
- Incoming call handling
- AI voice conversations
- English and Bangla speech support
- Voice activity detection
- Speech-to-text processing
- AI response generation
- Text-to-speech output
- Caller interruption handling
- Conversational memory
- Human call transfer
- IVR configuration
- Call monitoring
- Call history
- Voice agent settings
- Call analytics
- Call latency monitoring

### Voice Architecture

```mermaid
flowchart TD
    A["Customer Phone Call"] --> B["SIP Gateway"]
    B --> C["RTP Audio Stream"]
    C --> D["Voice Activity Detection"]
    D --> E["Faster-Whisper STT"]
    E --> F["LangGraph + Groq"]
    F --> G["Piper TTS"]
    G --> H["RTP Voice Playback"]
    H --> A

    F --> I{"Handover Rule"}
    I -->|Triggered| J["Human Agent"]
```

### Voice Technology

| Component | Technology |
|---|---|
| SIP signaling | SIP 2.0 |
| Audio transport | RTP |
| Voice gateway | Python asyncio |
| Speech recognition | Faster-Whisper |
| AI reasoning | LangGraph + Groq |
| Text-to-speech | Piper TTS |
| Audio codecs | G.711 PCMU / PCMA |
| Call data | PostgreSQL |
| Service deployment | Docker |

### Voice Admin Navigation

- Voice Dashboard
- Live Calls
- Call History
- AI Voice Agents
- IVR and Routing
- Human Handover
- Voice Analytics
- Voice Settings

---

## 6. Omnichannel Customer Support

A unified customer support environment powered by a modular SupportOps architecture.

### Communication Channels

| Channel | Integration |
|---|---|
| WhatsApp | Meta WhatsApp Business Cloud API |
| Facebook | Messenger Platform |
| Instagram | Instagram Messaging API |
| Gmail | Gmail API |
| Website | Live Chat |
| Shopify | Commerce API |
| WooCommerce | REST API |
| Custom Stores | API and Webhook Adapters |

### Unified Inbox

The omnichannel inbox consolidates customer conversations into a single support workspace.

Features:

- Multi-channel conversations
- Channel-specific filtering
- Customer profiles
- Conversation search
- Message history
- AI and human ownership
- Support ticket association
- Agent assignment
- Internal notes
- Attachments
- Conversation priority
- Response status
- Customer order context
- Delivery context
- Realtime conversation updates

### Support Operations

- Support dashboard
- Ticket management
- Agent workspace
- Supervisor workspace
- Customer management
- SLA monitoring
- Knowledge management
- Customer satisfaction
- Notifications
- Support reporting
- Team performance analytics

---

## 7. AI Customer Support Agents

AI agents provide automated customer assistance across supported communication channels.

### Capabilities

- Customer inquiry classification
- FAQ responses
- Business knowledge retrieval
- Product information assistance
- Order status lookup
- Delivery tracking assistance
- Automated ticket creation
- Conversation summaries
- Customer sentiment and complaint detection
- Human escalation
- Multilingual conversations
- Context-aware follow-ups

### Supported Languages

- English
- Bangla
- Mixed Bangla-English conversations

### Human Handover

The escalation framework supports:

- Customer-requested human support
- Sensitive customer issues
- Billing disputes
- Serious complaints
- High-priority support incidents
- Rule-based assignment
- Conversation summaries
- Human-controlled interactions
- AI pause and resume policies

---

## 8. E-Commerce Management

TechyHR One provides an integration architecture for connected online stores and customer support operations.

### Supported Platforms

- Shopify
- WooCommerce
- Custom e-commerce applications
- REST API-based storefronts

### E-Commerce Features

- Multi-store management
- Customer synchronization
- Product information
- Inventory-related data access
- Order synchronization
- Order status monitoring
- Payment status lookup
- Fulfillment management
- Customer order history
- Support ticket linking
- Store-specific automation
- Webhook event processing

### Order Support

AI agents and authorized support staff can use connected store information to answer customer questions about order details, delivery progress, and fulfillment.

---

## 9. Courier and Delivery Management

Delivery management integrations for courier operations and e-commerce fulfillment.

### Courier Integrations

- Pathao Courier
- Steadfast Courier
- Extensible courier adapter architecture

### Delivery Features

- Courier account connection
- Shipment management
- Delivery booking workflows
- Pickup management
- Consignment information
- Tracking number lookup
- Shipment status synchronization
- Delivery progress monitoring
- Failed delivery handling
- Return management
- Customer delivery notifications
- Delivery analytics

### Delivery Workflow

```mermaid
flowchart TD
    A["E-Commerce Order"] --> B["Order Processing"]
    B --> C["Courier Selection"]
    C --> D{"Courier Provider"}
    D --> E["Pathao"]
    D --> F["Steadfast"]
    E --> G["Shipment Tracking"]
    F --> G
    G --> H["Order Status Update"]
    H --> I["Customer Support Context"]
```

---

## 10. AI Workflow Automation

An event-driven automation architecture for customer service, HR operations, messaging, and connected business systems.

### Automation Triggers

- New customer messages
- New support tickets
- New customer orders
- Payment status changes
- Delivery status updates
- Customer complaints
- Agent assignment events
- Escalation requests
- Scheduled business events

### Automation Conditions

- Message channel
- Customer type
- Conversation intent
- Ticket priority
- Order status
- Delivery status
- Connected store
- Business hours
- Tenant policies

### Automation Actions

- AI customer reply
- Assign support agent
- Create support ticket
- Update ticket status
- Send notifications
- Fetch order information
- Retrieve courier tracking
- Escalate conversations
- Generate conversation summaries
- Execute authorized workflows

### Automation Management

- Trigger configuration
- Conditions and actions
- Rule prioritization
- Workflow history
- Failure handling
- Retries
- Execution monitoring
- Tenant-level configuration
- Administrative approvals

---

## 11. Enterprise Identity & Security

TechyHR One uses centralized identity and tenant-aware authorization controls.

### Security Architecture

- Keycloak
- OpenID Connect
- OAuth 2.0
- PKCE
- Multi-factor authentication
- Role-based access control
- PostgreSQL Row-Level Security
- Tenant-aware API access
- Authentication middleware
- Secure service communication
- Audit logging
- Secret management
- Session and token validation

### Multi-Tenant Architecture

The platform is designed to isolate customer organizations while supporting shared SaaS infrastructure.

Tenant context is propagated through authenticated requests and database operations.

---

## 12. Analytics & Reporting

Centralized monitoring interfaces for operational and AI performance data.

### Analytics Areas

- HR analytics
- Customer support analytics
- Ticket resolution
- Conversation activity
- AI response performance
- Token usage
- Voice call statistics
- Human handover trends
- Order activity
- Shipment performance
- Automation execution history
- Operational reporting

---

# 💻 Technology Stack

## Frontend

- React.js
- TypeScript
- Vite
- Next.js
- Tailwind CSS
- TanStack Query
- Recharts
- Responsive UI components

## Backend

- Python
- FastAPI
- SQLAlchemy
- Pydantic
- Alembic
- REST APIs
- Webhooks
- Background workers

## Artificial Intelligence

- LangGraph
- LangChain
- Groq API
- GPT-OSS 20B
- Conversational AI
- Knowledge Retrieval
- Agentic Workflows
- LLM Tool Calling
- Persistent Conversation Context

## Voice and Telephony

- SIP
- RTP
- Faster-Whisper
- Piper TTS
- Voice Activity Detection
- G.711 Audio Codecs
- Async Python Audio Processing

## Database and Infrastructure

- PostgreSQL
- pgvector
- Redis
- Docker
- Docker Compose
- Nginx
- Linux
- Git
- GitHub

## Authentication

- Keycloak
- OAuth 2.0
- OpenID Connect
- PKCE
- RBAC
- PostgreSQL RLS

---

# 📁 Repository Structure

```text
TechyHR-One/
│
├── apps/
│   ├── web/
│   ├── mobile/
│   └── customer-portal/
│
├── services/
│   ├── api/
│   ├── ai/
│   ├── voice/
│   ├── realtime/
│   └── workers/
│
├── packages/
│   ├── contracts/
│   └── design-system/
│
├── database/
│   ├── migrations/
│   └── seeds/
│
├── infrastructure/
│   ├── docker/
│   ├── kubernetes/
│   └── terraform/
│
├── docs/
│
└── README.md
```

---

# ⚙️ Installation & Configuration

## Prerequisites

- Ubuntu Linux or another supported Docker host
- Docker Engine
- Docker Compose
- Python 3.12
- Node.js 20+
- npm
- Git

## 1. Clone Repository

```bash
git clone https://github.com/shakhawwat/TechyHR-One.git

cd TechyHR-One
```

## 2. Environment Configuration

Configure the project using the provided environment examples and deployment documentation.

Typical application configuration includes:

```dotenv
# AI Model Provider
GROQ_API_KEY=replace_with_your_key

# WhatsApp Cloud API
WHATSAPP_ACCESS_TOKEN=replace_with_your_token
WHATSAPP_PHONE_NUMBER_ID=replace_with_phone_id

# SIP Gateway
SIP_HOST=0.0.0.0
SIP_PORT=5062
SIP_ADVERTISED_HOST=127.0.0.1

# Configure database and identity variables
# using the project-specific environment examples.
```

Keep all real secrets outside version control.

## 3. Start Docker Services

```bash
docker compose \
  -f infrastructure/docker/compose.dev.yml \
  config --quiet

docker compose \
  -f infrastructure/docker/compose.dev.yml \
  up -d --build
```

## 4. Check Running Containers

```bash
docker compose \
  -f infrastructure/docker/compose.dev.yml \
  ps -a
```

## 5. Service Addresses

| Service | Local Address |
|---|---|
| Main Admin | http://127.0.0.1:3000 |
| FastAPI Backend | http://127.0.0.1:8090 |
| Keycloak | http://127.0.0.1:8180 |
| PostgreSQL Access | 127.0.0.1:55432 |
| SIP Voice Gateway | 127.0.0.1:5062/UDP |

## 6. Health Checks

```bash
curl http://127.0.0.1:8090/api/v1/health

docker compose \
  -f infrastructure/docker/compose.dev.yml \
  ps -a
```

## 7. Application Logs

```bash
docker compose \
  -f infrastructure/docker/compose.dev.yml \
  logs -f --tail=100
```

Press `Ctrl+C` to stop watching logs.

---

# 🔌 Integration Ecosystem

| Category | Integration |
|---|---|
| AI Inference | Groq |
| Agentic AI | LangGraph |
| LLM Framework | LangChain |
| WhatsApp | Meta Cloud API |
| Facebook | Messenger Platform |
| Instagram | Instagram Messaging API |
| Email | Gmail API |
| Telephony | SIP / RTP |
| Speech Recognition | Faster-Whisper |
| Speech Synthesis | Piper |
| E-Commerce | Shopify |
| E-Commerce | WooCommerce |
| Courier | Pathao |
| Courier | Steadfast |
| Identity | Keycloak |
| Database | PostgreSQL |

---

# 🛡 Security Best Practices

TechyHR One is designed with enterprise security principles.

Recommended practices:

- Store sensitive configuration in environment variables or a secrets manager
- Never commit API keys or passwords
- Use tenant-level authorization
- Enforce PostgreSQL RLS
- Protect API endpoints with authentication
- Validate external webhooks
- Apply rate limits and idempotency
- Restrict internal network services
- Protect SIP and RTP traffic
- Enable production TLS
- Maintain secure backups
- Audit sensitive system actions

**Sensitive files that must remain outside Git include:**

```text
.env
.env.*
*.pem
*.key
*.p12
*.pfx
*.sqlite
*.dump
backups/
uploads/
```

---

# 🧪 Quality Engineering

The project architecture supports automated quality checks across backend APIs, conversational agents, voice services, frontend interfaces, and tenant isolation.

### Testing Technologies

- Pytest
- Vitest
- TypeScript type checking
- API integration tests
- Database isolation tests
- SIP protocol tests
- RTP media tests
- AI workflow tests
- Docker healthchecks

---

# 🤝 Contributing

Contributions, technical discussions, bug reports, and feature requests can be submitted through GitHub Issues and Pull Requests.

Please follow the existing project architecture, security conventions, and coding standards when contributing.

---

# 📄 License

Refer to the repository's `LICENSE` file for licensing terms, if one is provided.

In the absence of a license, no general permission to use, modify, or distribute the source code is granted.

---

<div align="center">

## TechyHR One

**AI-Native Enterprise Software**

*Human Resources • Customer Support • Agentic AI • Voice Intelligence • Business Automation*

**Built for Intelligent Enterprise Operations**

</div>
