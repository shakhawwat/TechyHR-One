"""r1 tenant local customer order uniqueness

Revision ID: f3a4b5c6d7e8
Revises: e2f3a4b5c6d7
Create Date: 2026-08-23 00:30:00.000000

"""

from typing import Sequence, Union

from alembic import op


revision: str = "f3a4b5c6d7e8"
down_revision: Union[str, Sequence[str], None] = "e2f3a4b5c6d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _assert_no_composite_duplicates() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM customers
                GROUP BY tenant_id, user_id
                HAVING COUNT(*) > 1
            ) THEN
                RAISE EXCEPTION 'Cannot add uq_customers_tenant_user: duplicate customer user rows exist inside a tenant';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM customers
                WHERE external_customer_id IS NOT NULL
                GROUP BY tenant_id, external_customer_id
                HAVING COUNT(*) > 1
            ) THEN
                RAISE EXCEPTION 'Cannot add uq_customers_tenant_external_customer_id: duplicate external customer IDs exist inside a tenant';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM orders
                GROUP BY tenant_id, order_number
                HAVING COUNT(*) > 1
            ) THEN
                RAISE EXCEPTION 'Cannot add uq_orders_tenant_order_number: duplicate order numbers exist inside a tenant';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM orders
                WHERE tracking_number IS NOT NULL
                GROUP BY tenant_id, tracking_number
                HAVING COUNT(*) > 1
            ) THEN
                RAISE EXCEPTION 'Cannot add uq_orders_tenant_tracking_number: duplicate tracking numbers exist inside a tenant';
            END IF;
        END $$;
        """
    )


def upgrade() -> None:
    _assert_no_composite_duplicates()

    op.drop_index(op.f("ix_customers_external_customer_id"), table_name="customers")
    op.drop_index(op.f("ix_customers_user_id"), table_name="customers")
    op.drop_index(op.f("ix_orders_order_number"), table_name="orders")
    op.drop_index(op.f("ix_orders_tracking_number"), table_name="orders")

    op.create_index(op.f("ix_customers_external_customer_id"), "customers", ["external_customer_id"], unique=False)
    op.create_index(op.f("ix_customers_user_id"), "customers", ["user_id"], unique=False)
    op.create_unique_constraint(
        "uq_customers_tenant_user",
        "customers",
        ["tenant_id", "user_id"],
    )
    op.create_unique_constraint(
        "uq_customers_tenant_external_customer_id",
        "customers",
        ["tenant_id", "external_customer_id"],
    )

    op.create_index(op.f("ix_orders_order_number"), "orders", ["order_number"], unique=False)
    op.create_index(op.f("ix_orders_tracking_number"), "orders", ["tracking_number"], unique=False)
    op.create_unique_constraint(
        "uq_orders_tenant_order_number",
        "orders",
        ["tenant_id", "order_number"],
    )
    op.create_unique_constraint(
        "uq_orders_tenant_tracking_number",
        "orders",
        ["tenant_id", "tracking_number"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_orders_tenant_tracking_number", "orders", type_="unique")
    op.drop_constraint("uq_orders_tenant_order_number", "orders", type_="unique")
    op.drop_index(op.f("ix_orders_tracking_number"), table_name="orders")
    op.drop_index(op.f("ix_orders_order_number"), table_name="orders")
    op.create_index(op.f("ix_orders_tracking_number"), "orders", ["tracking_number"], unique=True)
    op.create_index(op.f("ix_orders_order_number"), "orders", ["order_number"], unique=True)

    op.drop_constraint("uq_customers_tenant_external_customer_id", "customers", type_="unique")
    op.drop_constraint("uq_customers_tenant_user", "customers", type_="unique")
    op.drop_index(op.f("ix_customers_user_id"), table_name="customers")
    op.drop_index(op.f("ix_customers_external_customer_id"), table_name="customers")
    op.create_index(op.f("ix_customers_user_id"), "customers", ["user_id"], unique=True)
    op.create_index(op.f("ix_customers_external_customer_id"), "customers", ["external_customer_id"], unique=True)
