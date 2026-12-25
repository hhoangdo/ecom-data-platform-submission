with price_events as (
  select distinct
    product_id,
    cast(event_timestamp as timestamp) as effective_ts,
    cast({{ json_double('payload', '$.old_price') }} as decimal(18, 2)) as old_price,
    cast({{ json_double('payload', '$.new_price') }} as decimal(18, 2)) as new_price
  from {{ ref('stg_catalog_events') }}
  where event_type = 'price_changed'
  {% if var('batch_start_ts', none) and var('batch_end_ts', none) %}
    and event_timestamp >= cast('{{ var("batch_start_ts") }}' as timestamp)
    and event_timestamp < cast('{{ var("batch_end_ts") }}' as timestamp)
  {% endif %}
),
changes as (
  select
    product_id,
    effective_ts,
    min(old_price) as old_price,
    case
      when count(*) <> 1 or min(old_price) is null or min(new_price) is null
        then cast(error('Invalid or conflicting product price change') as decimal(18, 2))
      else min(new_price)
    end as new_price
  from price_events
  group by product_id, effective_ts
),
versions as (
  select *,
    lead(effective_ts) over (partition by product_id order by effective_ts) as next_ts,
    row_number() over (partition by product_id order by effective_ts) as version_number
  from changes
)
select product_id, new_price as price, effective_ts as valid_from_ts, next_ts as valid_to_ts,
       next_ts is null as is_current
from versions
union all
select changes.product_id, changes.old_price as price, cast(products.created_ts as timestamp) as valid_from_ts,
       changes.effective_ts as valid_to_ts, false as is_current
from versions changes
join {{ ref('stg_products') }} products on products.product_id = changes.product_id
where changes.version_number = 1 and products.created_ts < changes.effective_ts
