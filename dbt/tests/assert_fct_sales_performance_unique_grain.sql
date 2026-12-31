-- The report has one row per date and currency. Returned rows are duplicates.
select order_date, currency, count(*) as row_count
from {{ ref('fct_sales_performance') }}
group by order_date, currency
having count(*) > 1
