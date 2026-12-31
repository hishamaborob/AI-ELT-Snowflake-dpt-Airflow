-- A product appears at most once per order. Returned rows are duplicates.
select order_id, product_id, count(*) as row_count
from {{ ref('stg_orders') }}
group by order_id, product_id
having count(*) > 1
