select
    partner_key,
    min(partner_name_clean) as partner_name_clean,
    min(region_group) as region_group,
    min(partner_granularity) as partner_granularity,
    bool_or(is_residual_other) as is_residual_other
from {{ ref('int_partner_monthly_clean') }}
group by partner_key