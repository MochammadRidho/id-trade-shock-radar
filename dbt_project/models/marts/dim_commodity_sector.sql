select
    commodity_key,
    commodity_scope,
    min(commodity_name_clean) as commodity_name_clean
from {{ ref('int_commodity_pv_paired') }}
group by commodity_key, commodity_scope