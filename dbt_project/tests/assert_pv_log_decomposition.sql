select *
from {{ ref('fct_commodity_pv_monthly') }}
where ln_value_yoy is not null
  and ln_uv_yoy is not null
  and ln_weight_yoy is not null
  and abs(ln_value_yoy - (ln_uv_yoy + ln_weight_yoy)) > 0.0001
  