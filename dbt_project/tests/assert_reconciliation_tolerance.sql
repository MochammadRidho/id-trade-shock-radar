select *
from {{ ref('mart_reconciliation_monthly') }}
where abs(coalesce(diff_pct, 0)) > 0.5
   or (table_vs_2409_diff_usd_mn is not null and abs(table_vs_2409_diff_usd_mn) > 0.5)