-- Entitas non-residual tidak boleh negatif.
-- Baris residual ('Lainnya') hanya diberi toleransi noise pembulatan BPS hingga -0.001 Juta US$ (-1 Ribu US$).
select
    'partner' as src,
    period_date,
    partner_name_clean as entity_name,
    is_residual_other,
    value_usd_mn
from {{ ref('fct_partner_trade_monthly') }}
where (not is_residual_other and value_usd_mn < 0)
   or (is_residual_other and value_usd_mn < -0.001)
union all
select
    'logistics:' || entity_type as src,
    period_date,
    entity_name_clean as entity_name,
    is_residual_other,
    value_usd_mn
from {{ ref('fct_logistics_trade_monthly') }}
where (not is_residual_other and value_usd_mn < 0)
   or (is_residual_other and value_usd_mn < -0.001)