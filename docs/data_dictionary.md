\# Superstore Intelligence — Data Dictionary



\## 1. Dataset Overview



| Property | Description |

|---|---|

| Dataset | Superstore Sales |

| Database engine | SQLite |

| Database file | database/superstore.db |

| Business table | order\_items |

| Records | 9,994 |

| Columns | 21 |

| Primary key | row\_id |

| Data granularity | Individual order line item |

| Order date range | 2014-01-03 to 2017-12-30 |

| Date format | YYYY-MM-DD |

| Source encoding used | cp1252 |

| Processed encoding | UTF-8 |



The database contains historical retail transactions, customer

information, product information, geographical dimensions,

shipping details, sales, discounts, quantities and profits.



Each record represents one order line item rather than an

entire customer order.



\## 2. Database Schema



| Column | SQLite Type | Description |

|---|---|---|

| row\_id | INTEGER | Unique identifier for each order line |

| order\_id | TEXT | Identifier shared by lines in the same order |

| order\_date | TEXT | Date on which the order was placed |

| ship\_date | TEXT | Date on which the order was shipped |

| ship\_mode | TEXT | Shipping service selected for the order |

| customer\_id | TEXT | Unique customer identifier |

| customer\_name | TEXT | Customer name |

| segment | TEXT | Customer market segment |

| country | TEXT | Customer order country |

| city | TEXT | Customer order city |

| state | TEXT | Customer order state |

| postal\_code | TEXT | Postal code preserved as source text |

| region | TEXT | Business geographical region |

| product\_id | TEXT | Product identifier |

| category | TEXT | Main product category |

| sub\_category | TEXT | Detailed product classification |

| product\_name | TEXT | Product description or name |

| sales | REAL | Recorded revenue for the order line |

| quantity | INTEGER | Number of units in the order line |

| discount | REAL | Discount expressed as a decimal fraction |

| profit | REAL | Recorded profit or loss for the order line |



\## 3. Business Dimensions



\### Regions



\- Central

\- East

\- South

\- West



\### Customer Segments



\- Consumer

\- Corporate

\- Home Office



\### Product Categories



\- Furniture

\- Office Supplies

\- Technology



\### Shipping Modes



\- First Class

\- Second Class

\- Standard Class

\- Same Day



\## 4. Business KPI Definitions



| KPI | SQL Definition |

|---|---|

| Total Revenue | SUM(sales) |

| Total Profit | SUM(profit) |

| Total Orders | COUNT(DISTINCT order\_id) |

| Total Customers | COUNT(DISTINCT customer\_id) |

| Total Products | COUNT(DISTINCT product\_id) |

| Total Units Sold | SUM(quantity) |

| Total Order Lines | COUNT(\*) |

| Profit Margin (%) | 100.0 \* SUM(profit) / NULLIF(SUM(sales), 0) |

| Average Order Value | SUM(sales) / NULLIF(COUNT(DISTINCT order\_id), 0) |

| Average Discount (%) | AVG(discount) \* 100.0 |

| Loss-Making Lines | SUM(CASE WHEN profit < 0 THEN 1 ELSE 0 END) |

| Total Negative Profit | SUM(CASE WHEN profit < 0 THEN profit ELSE 0 END) |

| Shipping Duration | JULIANDAY(ship\_date) - JULIANDAY(order\_date) |



Average discount is the arithmetic mean of line-item discounts,

not a revenue-weighted discount.



Average shipping duration per order must be calculated after

deduplicating order-level shipping information.



\## 5. Verified Business Baseline



| Metric | Verified Value |

|---|---:|

| Total Order Lines | 9,994 |

| Total Orders | 5,009 |

| Total Customers | 793 |

| Total Products | 1,862 |

| Total Revenue | 2,297,200.8603 |

| Total Profit | 286,397.0217 |

| Profit Margin (%) | 12.4672 |

| Total Quantity | 37,873 |

| Average Order Value | 458.6147 |

| Loss-Making Lines | 1,871 |

| Total Negative Profit | -156,131.2857 |



\## 6. Data Quality Rules



\- Every row\_id must be unique and positive.

\- All database columns are mandatory.

\- Sales values must be positive.

\- Quantity values must be positive integers.

\- Discounts must be between zero and one.

\- Negative profit values represent valid business losses.

\- Shipping dates must not precede order dates.

\- Postal codes must be stored as text.

\- Financial values must not be rounded before aggregation.

\- Customer counts must use distinct customer\_id values.

\- Product counts must use distinct product\_id values.

\- Order counts must use distinct order\_id values.



\## 7. SQLite Query Conventions



\- Use SQLite-compatible SQL syntax.

\- Use order\_items as the business table.

\- Use STRFTIME('%Y', order\_date) for yearly analysis.

\- Use STRFTIME('%Y-%m', order\_date) for monthly analysis.

\- Use JULIANDAY for date differences.

\- Use NULLIF to protect against division by zero.

\- Use meaningful aliases for calculated business metrics.

\- Apply deterministic ordering when ranking results.

\- Do not use MySQL-specific or PostgreSQL-specific functions.



\## 8. Security and Privacy



The application is intended for read-only business analytics.



AI-generated SQL must pass an independent security validation

layer before execution.



Customer names are present in the dataset and should not be

unnecessarily exposed in reports or application logs.



The generated database and raw dataset are excluded from

version control.



\## 9. Dataset Limitations



\- The dataset represents historical retail transactions.

\- It does not provide live business information.

\- Product cost is not available as a separate source column.

\- Inventory levels are not available.

\- Return and cancellation information is not available.

\- The source currency has not been independently verified.

\- Original postal code formatting may be incomplete.

\- Dataset redistribution permissions require verification.



The application must not invent unavailable business attributes

or claim to provide real-time analytics.

