# 04 — Order & Commerce Context

## Scope
Stores customer orders, items, payment/fulfillment state, shipment history, and exposes verified order context to support workflows.

**Actors:** administrator for create/update; authorized customer/staff users for read; public support intake may verify an order number + email through the legacy-tenant verification path.

## Frontend ↔ Backend map

| Layer | Implementation |
|---|---|
| Frontend | Support intake order verification; ticket/order context panels |
| APIs | `POST /orders`, `GET /orders/verify/public`, `GET /orders/by-number/{order_number}`, `GET /orders/customer/{customer_id}`, `GET /orders/{order_id}`, `PATCH /orders/{order_id}` |
| Router | `backend/app/api/v1/orders.py` |
| Services | `OrderService`, `CustomerService` |
| Authorization | tenant admin for writes; `TenantAuthContext` + `ensure_customer_read_access()` for protected reads |

```mermaid
flowchart LR
    FE[Support Intake / Order Context UI]
    API[/orders APIs]
    SVC[OrderService + CustomerService]
    USERS[(users)]
    C[(customers)]
    O[(orders)]
    OI[(order_items)]
    SE[(shipment_events)]

    FE --> API --> SVC
    SVC --> O
    O --> C --> USERS
    O --> OI
    O --> SE
```

## Database inventory

| Table | Purpose |
|---|---|
| `users` | Customer email/name used in public ownership verification |
| `customers` | Tenant-scoped customer linked to orders |
| `orders` | Authoritative order/payment/fulfillment totals and timestamps |
| `order_items` | Product/SKU/quantity/price lines |
| `shipment_events` | Carrier/tracking timeline |

## Column-level ER diagram

```mermaid
erDiagram
    USERS {
        uuid id PK
        string email
        string firebase_uid
        string hashed_password
        string full_name
        enum role
        boolean is_active
        datetime created_at
        datetime updated_at
    }
    CUSTOMERS {
        uuid id PK
        uuid user_id FK
        uuid tenant_id FK
        string external_customer_id
        string phone
        boolean risk_flag
        jsonb metadata_json
        datetime created_at
        datetime updated_at
    }
    ORDERS {
        uuid id PK
        uuid customer_id FK
        uuid tenant_id FK
        string order_number
        string tracking_number
        enum status
        enum payment_status
        enum fulfillment_status
        string currency
        numeric subtotal_amount
        numeric shipping_amount
        numeric tax_amount
        numeric total_amount
        datetime placed_at
        datetime shipped_at
        datetime delivered_at
        datetime cancelled_at
        datetime created_at
        datetime updated_at
    }
    ORDER_ITEMS {
        uuid id PK
        uuid order_id FK
        string product_id
        string product_name
        string sku
        int quantity
        numeric unit_price
        numeric total_price
        datetime created_at
        datetime updated_at
    }
    SHIPMENT_EVENTS {
        uuid id PK
        uuid order_id FK
        string tracking_number
        string carrier
        string event_code
        string event_status
        text event_description
        string event_location
        datetime occurred_at
        string source
        datetime retrieved_at
        datetime created_at
        datetime updated_at
    }

    USERS ||--o| CUSTOMERS : profile
    CUSTOMERS ||--o{ ORDERS : places
    ORDERS ||--o{ ORDER_ITEMS : contains
    ORDERS ||--o{ SHIPMENT_EVENTS : tracks
```

## Runtime sequence

```mermaid
sequenceDiagram
    participant UI as Next.js
    participant API as FastAPI /orders
    participant Service as OrderService
    participant DB as PostgreSQL

    UI->>API: order number / order id request
    API->>Service: tenant-scoped lookup
    Service->>DB: orders + customer/items/shipment state
    DB-->>Service: authoritative order context
    Service-->>API: OrderRead/context
    API-->>UI: render verified commerce context
```

## Current rule example
`CancellationEligibilityService` consumes verified order context plus retrieved knowledge policy and reasons over order status, payment status, fulfillment status, shipment evidence, and refund state. It produces an eligibility/manual-review result; it does not itself represent an external commerce execution connector.
