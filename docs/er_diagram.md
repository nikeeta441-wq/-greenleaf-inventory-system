# ER diagram

```mermaid
erDiagram
    USERS ||--o{ SALES : "rings up"
    SALES ||--|{ SALE_ITEMS : contains
    PRODUCTS ||--o{ SALE_ITEMS : "appears in"
    SUPPLIERS ||--o{ PRODUCTS : supplies

    USERS {
        int user_id PK
        text username UK
        text full_name
        text password_hash
        text role "admin | cashier"
    }
    SUPPLIERS {
        int supplier_id PK
        text name UK
        text phone
        text email
    }
    PRODUCTS {
        int product_id PK
        text name UK
        text category
        real unit_price "CHECK >= 0"
        int stock_qty "CHECK >= 0"
        int reorder_level
        text expiry_date "nullable"
        int supplier_id FK
        int is_active "0 = archived"
    }
    SALES {
        int sale_id PK
        text sale_date
        text sale_time
        int user_id FK
        real subtotal
        real discount_pct "0-100"
        real total_amount
    }
    SALE_ITEMS {
        int sale_item_id PK
        int sale_id FK
        int product_id FK
        int quantity "CHECK > 0"
        real price "price at time of sale"
    }
```

## Normalisation notes
- **1NF**: every column holds one value; a bill's items live in `sale_items`, not in a list inside `sales`.
- **2NF**: `sale_items` has a single-column key, and `price`/`quantity` depend on the whole row.
- **3NF**: supplier details live in `suppliers`, not repeated per product. `sale_items.price` is stored on purpose
  (price at the time of sale) so that changing a product's price never rewrites old bills.
- `subtotal` and `total_amount` in `sales` are derived values kept for fast reports and a permanent record of what the customer paid.
- `category` is a text column in `products` (as the brief asks). A separate `categories` table would be the next step.
