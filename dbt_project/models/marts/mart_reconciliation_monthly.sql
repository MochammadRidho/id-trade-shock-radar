with leaf_sum as (
    select
        period_date,
        flow,
        commodity_scope,
        sum(value_usd_mn) as leaf_sum_usd_mn,
        count(*) as n_leaf_entities
    from {{ ref('int_partner_monthly_clean') }}
    group by 1, 2, 3
),

table_total as (
    select
        period_date,
        flow,
        commodity_scope,
        max(value_usd_mn) as reported_table_total_usd_mn
    from {{ ref('stg_partner_trade') }}
    where period_type = 'monthly'
      and period_date is not null
      and is_grand_total_row
    group by 1, 2, 3
),

benchmark_2409 as (
    select
        period_date,
        'export' as flow,
        case
            when regexp_matches(upper(vervar_label_clean), '^I\.\s*NONMIGAS') then 'nonmigas'
            when regexp_matches(upper(vervar_label_clean), '^II\.\s*MIGAS') then 'migas'
        end as commodity_scope,
        max(value_num) as benchmark_2409_usd_mn
    from {{ ref('stg_benchmarks_sitc') }}
    where var_id = 2409
      and period_type = 'monthly'
      and period_date is not null
      and (
          regexp_matches(upper(vervar_label_clean), '^I\.\s*NONMIGAS')
          or regexp_matches(upper(vervar_label_clean), '^II\.\s*MIGAS')
      )
    group by 1, 2, 3
)

select
    md5(concat_ws('|', cast(l.period_date as varchar), l.flow, l.commodity_scope)) as recon_key,
    l.period_date,
    l.flow,
    l.commodity_scope,
    l.n_leaf_entities,
    l.leaf_sum_usd_mn,
    t.reported_table_total_usd_mn,
    l.leaf_sum_usd_mn - t.reported_table_total_usd_mn as diff_usd_mn,
    100.0 * (l.leaf_sum_usd_mn - t.reported_table_total_usd_mn) / nullif(t.reported_table_total_usd_mn, 0) as diff_pct,
    b.benchmark_2409_usd_mn,
    t.reported_table_total_usd_mn - b.benchmark_2409_usd_mn as table_vs_2409_diff_usd_mn
from leaf_sum l
left join table_total t
    on l.period_date = t.period_date
   and l.flow = t.flow
   and l.commodity_scope = t.commodity_scope
left join benchmark_2409 b
    on l.period_date = b.period_date
   and l.flow = b.flow
   and l.commodity_scope = b.commodity_scope