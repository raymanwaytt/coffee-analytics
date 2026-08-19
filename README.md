# Coffee Store Analytics

Junior Data Analyst assessment for Woodcore.

One command reads the coffee shop data from MySQL, answers the six questions, and writes the results to a single Excel file. Each question gets its own sheet. Column headers are camelCase.

## How to set it up

You need Python 3 and MySQL.

### 1. Load the database

Create a database and load the dump that came with the brief:

```bash
mysql -u your_user -p -e "CREATE DATABASE IF NOT EXISTS coffee_store;"
mysql -u your_user -p coffee_store < coffeestoredata.sql
```

The dump creates these tables: `orders`, `items`, `recipes`, `ingredients`, `inventory`, `staff`, `shift`, `rota`.

### 2. Add your database details

Copy the example file and put your own username and password in it:

```bash
cp .env.example .env
```

Then edit `.env`. The script reads these values when it runs, so nothing is hardcoded. `.env` is in `.gitignore` and will not go up to GitHub.

### 3. Install the Python packages

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## How to run it

```bash
python main.py
```

The script creates `output/coffee_analytics.xlsx`. The `output/` directory is created automatically if it does not exist.

## What is in the Excel file

| Sheet | What it answers |
| --- | --- |
| `bestSellers` | How many of each item were sold, and the revenue. Best sellers at the top. |
| `itemProfitability` | Cost to make each item, profit per item, and margin. Most profitable first. |
| `hourlyPerformance` | Number of orders, sales and profit for each hour the shop is open. |
| `staffHoursPay` | Hours worked and salary for each staff member, by day. |
| `dineInVsTakeout` | Profit for dine-in vs takeout, with order type determined once per order. |
| `busiestShift` | Orders handled in each shift. Busiest first. |

## A few things I noticed in the data

- Recipes join to items on `items.sku = recipes.recipe_id`, not on `item_id`.
- `ing_price` is the price of a full pack. Cost of what a recipe uses is `quantity * (ing_price / ing_weight)`.
- One `order_id` can appear on more than one row (a few items in the same order). For "number of orders" I used `COUNT(DISTINCT order_id)`.
- `in_or_out` is stored on order lines. When an order has multiple items, additional lines can have a blank value. I take the filled-in value once per `order_id` and use that for the whole order.
- Some order lines use item IDs that are not in the `items` table (`It025`–`It028`, and `It0010`, which looks like a typo for `It010`). Those lines have no menu price, so they cannot go into revenue or profit. I used an inner join to `items` on purpose, which drops them from the money figures. 55 lines are affected, and 41 orders are made up of only those broken lines.
- I still include those orders when determining the busiest shift because the assessment asks about orders handled by each shift, rather than revenue from valid menu items.
- Shifts are 07:00–13:00 and 13:00–17:00. 13:00 goes to the afternoon. Orders exactly at 17:00 (closing) stay in the afternoon shift.

## Packages used

pandas, SQLAlchemy, mysql-connector-python, openpyxl, python-dotenv
