select 'partner' as tbl, partner_name_clean as val
from {{ ref('dim_partner_country') }}
where strpos(partner_name_clean, chr(160)) > 0
union all
select 'commodity' as tbl, commodity_name_clean as val
from {{ ref('dim_commodity_sector') }}
where strpos(commodity_name_clean, chr(160)) > 0
