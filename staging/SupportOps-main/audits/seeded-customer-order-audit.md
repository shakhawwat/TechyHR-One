# Seeded Customer & Order Audit: SupportOps AI

## Verified Seeded Customer Orders

Seeded orders are generated deterministically in `backend/app/simulation/seed.py`.

| Order Number | Customer Email | Customer Name | Product SKU | Order Status | Payment Status | Fulfillment Status | Total Amount | Verified Intake Result |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `ORD-1001` | `customer-1@example.com` | Customer 1 (John Doe) | `SKU-***` | `DELIVERED` / `PENDING` | `PAID` | `UNFULFILLED` / `FULFILLED` | $20 - $150 | PASS (`/orders/verify/public` 200 OK) |
| `ORD-1002` | `customer-2@example.com` | Customer 2 | `SKU-***` | `DELIVERED` / `PENDING` | `PAID` | `PROCESSING` | $20 - $150 | PASS (`/orders/verify/public` 200 OK) |
| `ORD-1003` | `customer-3@example.com` | Customer 3 | `SKU-***` | `DELIVERED` / `PENDING` | `PAID` | `UNFULFILLED` | $20 - $150 | PASS (`/orders/verify/public` 200 OK) |
| `ORD-1004` to `ORD-1030` | `customer-4@example.com` to `customer-30@example.com` | Customer 4 .. 30 | `SKU-***` | `DELIVERED` / `PENDING` | `PAID` / `PENDING` | Various | Various | PASS (`/orders/verify/public` 200 OK) |

> [!IMPORTANT]
> The seeded customer email for order `ORD-1001` is `customer-1@example.com`.
> Attempting verification of `ORD-1001` with `customer@example.com` returns HTTP 400 Bad Request because `customer@example.com` does not exist or match `ORD-1001`.
