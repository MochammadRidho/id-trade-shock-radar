select 'partner' as src, partner_name_clean as leaked_label
from {{ ref('dim_partner_country') }}
where regexp_matches(upper(partner_name_clean), '^(JUMLAH|TOTAL)( |$)')
   or upper(partner_name_clean) in ('ASEAN', 'UNI EROPA')
union all
select 'logistics:' || entity_type as src, entity_name_clean as leaked_label
from {{ ref('fct_logistics_trade_monthly') }}
where regexp_matches(upper(entity_name_clean), '^(JUMLAH|TOTAL)( |$)')
   or (entity_type = 'province' and upper(entity_name_clean) = 'INDONESIA')