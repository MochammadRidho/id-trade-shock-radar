select *
from {{ ref('mart_hhi_monthly') }}
where hhi_all < 0
   or hhi_all > 10000.01
   or (hhi_excl_other is not null and (hhi_excl_other < 0 or hhi_excl_other > 10000.01))