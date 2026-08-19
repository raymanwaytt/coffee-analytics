"""
Coffee shop analysis for the Woodcore junior data analyst assessment.

What this file does, in one run:
  1. Connects to MySQL using the details in the .env file
  2. Runs the six analysis questions
  3. Writes each result to its own sheet in one Excel file

Column names are camelCase, as the brief asked.

How to run:
    python main.py
"""

import os
import sys
from urllib.parse import quote_plus

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text


# ---------------------------------------------------------------------------
# How I worked out item cost
#
# The recipes table does not use item_id. recipe_id is the SKU
# (e.g. HDR-CAP-MD). So I join items.sku = recipes.recipe_id.
#
# ing_price is the price of a whole pack, and ing_weight is the pack size.
# So one unit of an ingredient costs:  ing_price / ing_weight
# And the bit used in a recipe costs:  quantity * that
#
# Add those up and you get the cost to make one of that item.
# ---------------------------------------------------------------------------
ITEM_COST = """
    WITH itemCost AS (
        SELECT
            r.recipe_id AS sku,
            SUM(
                r.quantity * (ing.ing_price / CAST(ing.ing_weight AS DECIMAL(12, 4)))
            ) AS unitCost
        FROM recipes r
        JOIN ingredients ing ON r.ing_id = ing.ing_id
        GROUP BY r.recipe_id
    )
"""


# Each key becomes a sheet name in the Excel file.
QUERIES = {
    # Task 1
    # How many times each item was ordered, and how much money it made.
    # Best sellers first (highest revenue at the top).
    #
    # INNER JOIN to items is deliberate. Some order lines point to item IDs
    # that are not on the menu, so they have no price. Those cannot go into
    # revenue. See the README for the counts.
    "bestSellers": """
        SELECT
            i.item_id      AS itemId,
            i.sku          AS sku,
            i.item_name    AS itemName,
            i.item_cat     AS itemCategory,
            i.item_size    AS itemSize,
            i.item_price   AS itemPrice,
            SUM(o.quantity) AS quantitySold,
            ROUND(SUM(o.quantity * i.item_price), 2) AS totalRevenue
        FROM orders o
        JOIN items i ON o.item_id = i.item_id
        GROUP BY
            i.item_id, i.sku, i.item_name, i.item_cat, i.item_size, i.item_price
        ORDER BY totalRevenue DESC
    """,

    # Task 2
    # Cost to make each item, then profit = selling price minus that cost.
    # Most profitable items first.
    "itemProfitability": ITEM_COST + """
        SELECT
            i.item_id        AS itemId,
            i.sku            AS sku,
            i.item_name      AS itemName,
            i.item_cat       AS itemCategory,
            i.item_size      AS itemSize,
            i.item_price     AS unitPrice,
            ROUND(c.unitCost, 2) AS unitCost,
            ROUND(i.item_price - c.unitCost, 2) AS unitProfit,
            ROUND(
                (i.item_price - c.unitCost) / i.item_price * 100, 2
            ) AS profitMarginPct
        FROM items i
        JOIN itemCost c ON i.sku = c.sku
        ORDER BY unitProfit DESC
    """,

    # Task 3
    # Orders, sales and profit by hour of the day.
    # I used COUNT(DISTINCT order_id) because one order can have a few rows
    # (one per item). Counting rows would overcount the number of orders.
    "hourlyPerformance": ITEM_COST + """
        SELECT
            HOUR(o.created_at) AS hourOfDay,
            COUNT(DISTINCT o.order_id) AS numOrders,
            ROUND(SUM(o.quantity * i.item_price), 2) AS sales,
            ROUND(
                SUM(o.quantity * (i.item_price - c.unitCost)), 2
            ) AS profit
        FROM orders o
        JOIN items i    ON o.item_id = i.item_id
        JOIN itemCost c ON i.sku = c.sku
        GROUP BY HOUR(o.created_at)
        ORDER BY hourOfDay
    """,

    # Task 4
    # Hours worked and salary, by staff and by day.
    # The brief asked for daily salaries, so this is one row per person
    # per day, not a single total for the whole week.
    "staffHoursPay": """
        SELECT
            s.staff_id     AS staffId,
            s.first_name   AS firstName,
            s.last_name    AS lastName,
            s.position     AS position,
            rt.date        AS workDate,
            s.sal_per_hour AS salaryPerHour,
            ROUND(
                SUM(TIME_TO_SEC(sh.end_time) - TIME_TO_SEC(sh.start_time)) / 3600,
                2
            ) AS hoursWorked,
            ROUND(
                SUM(TIME_TO_SEC(sh.end_time) - TIME_TO_SEC(sh.start_time)) / 3600
                * s.sal_per_hour,
                2
            ) AS dailySalary
        FROM rota rt
        JOIN shift sh ON rt.shift_id = sh.shift_id
        JOIN staff s  ON rt.staff_id = s.staff_id
        GROUP BY
            s.staff_id, s.first_name, s.last_name, s.position,
            rt.date, s.sal_per_hour
        ORDER BY rt.date, s.staff_id
    """,

    # Task 5
    # Profit for dine-in vs takeout.
    #
    # in_or_out sits on each order LINE, not the order itself. Plenty of
    # orders have the first item tagged in/out and the extra items left blank.
    # So I work out the type once per order_id (the non-blank value), then
    # apply that to every line. No order in this data is both in and out.
    #
    # "Categories" here is dine-in / takeout, not menu category.
    "dineInVsTakeout": ITEM_COST + """
        , orderType AS (
            SELECT
                order_id,
                MAX(in_or_out) AS inOrOut
            FROM orders
            GROUP BY order_id
        )
        SELECT
            CASE ot.inOrOut
                WHEN 'in'  THEN 'dineIn'
                WHEN 'out' THEN 'takeout'
                ELSE 'unknown'
            END AS orderType,
            COUNT(DISTINCT o.order_id) AS numOrders,
            ROUND(SUM(o.quantity * i.item_price), 2) AS sales,
            ROUND(
                SUM(o.quantity * (i.item_price - c.unitCost)), 2
            ) AS profit
        FROM orders o
        JOIN orderType ot ON o.order_id = ot.order_id
        JOIN items i      ON o.item_id = i.item_id
        JOIN itemCost c   ON i.sku = c.sku
        GROUP BY orderType
        ORDER BY profit DESC
    """,

    # Task 6
    # Which shift is busiest?
    #
    # Shifts are morning 07:00-13:00 and afternoon 13:00-17:00.
    # I match an order to a shift using the day of the week and the time.
    #
    # Morning:  07:00 inclusive to 13:00 exclusive
    # Afternoon: 13:00 inclusive to 17:00 exclusive
    # Six orders sit exactly on 17:00 (closing). Those go to the afternoon
    # shift, and only those - nothing later.
    "busiestShift": """
        SELECT
            sh.shift_id    AS shiftId,
            sh.day_of_week AS dayOfWeek,
            sh.start_time  AS startTime,
            sh.end_time    AS endTime,
            COUNT(DISTINCT o.order_id) AS numOrders,
            SUM(o.quantity) AS itemsSold
        FROM shift sh
        JOIN orders o
            ON DAYNAME(o.created_at) = sh.day_of_week
           AND TIME(o.created_at) >= sh.start_time
           AND (
                TIME(o.created_at) < sh.end_time
                OR (
                    sh.end_time = '17:00:00.000'
                    AND TIME(o.created_at) = '17:00:00'
                )
           )
        GROUP BY sh.shift_id, sh.day_of_week, sh.start_time, sh.end_time
        ORDER BY numOrders DESC
    """,
}


def build_engine():
    """Connect using the .env file. Nothing sensitive is hardcoded."""
    load_dotenv()

    needed = ["DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD"]
    missing = [name for name in needed if not os.getenv(name)]
    if missing:
        sys.exit(
            "Missing database settings: "
            + ", ".join(missing)
            + "\nCopy .env.example to .env and fill in your details."
        )

    # quote_plus so a password with @ or # does not break the URL
    user = quote_plus(os.getenv("DB_USER"))
    password = quote_plus(os.getenv("DB_PASSWORD"))
    host = os.getenv("DB_HOST")
    port = os.getenv("DB_PORT")
    name = os.getenv("DB_NAME")

    url = f"mysql+mysqlconnector://{user}:{password}@{host}:{port}/{name}"
    return create_engine(url)


def main():
    engine = build_engine()
    output_path = os.getenv("OUTPUT_PATH", "output/coffee_analytics.xlsx")

    folder = os.path.dirname(output_path)
    if folder:
        os.makedirs(folder, exist_ok=True)

    print("Running the six queries...")

    with engine.connect() as conn:
        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            for sheet_name, query in QUERIES.items():
                df = pd.read_sql(text(query), conn)
                df.to_excel(writer, sheet_name=sheet_name, index=False)
                print(f"  {sheet_name}: {len(df)} rows")

    print(f"\nDone. File saved to: {output_path}")


if __name__ == "__main__":
    main()
