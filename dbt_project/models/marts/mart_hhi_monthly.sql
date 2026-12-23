with unified as (
    select
        period_date,
        'partner_country' as dimension_type,
        flow,
        commodity_scope,
        partner_name_clean as entity_name,
        is_residual_other,
        value_usd_mn
    from {{ ref('fct_partner_trade_monthly') }}
    union all
    select
        period_date,
        entity_type as dimension_type,
        flow,
        commodity_scope,
        case
            when entity_type = 'port' and is_residual_other
                then entity_name_clean || ' (' || region_island || ')'
            else entity_name_clean
        end as entity_name,
        is_residual_other,
        value_usd_mn
    from {{ ref('fct_logistics_trade_monthly') }}
),

shares_all as (
    select
        *,
        100.0 * greatest(value_usd_mn, 0.0) / nullif(sum(greatest(value_usd_mn, 0.0)) over (partition by period_date, dimension_type, flow, commodity_scope), 0) as share_pct_all,
        row_number() over (partition by period_date, dimension_type, flow, commodity_scope order by value_usd_mn desc) as rn_all
    from unified
),

shares_excl as (
    select
        period_date,
        dimension_type,
        flow,
        commodity_scope,
        100.0 * greatest(value_usd_mn, 0.0) / nullif(sum(greatest(value_usd_mn, 0.0)) over (partition by period_date, dimension_type, flow, commodity_scope), 0) as share_pct_excl
    from unified
    where not is_residual_other
),

agg_all as (
    select
        period_date,
        dimension_type,
        flow,
        commodity_scope,
        count(*) as n_entities_all,
        sum(value_usd_mn) as total_usd_mn,
        sum(case when is_residual_other then share_pct_all else 0 end) as residual_share_pct,
        sum(power(share_pct_all, 2)) as hhi_all,
        sum(case when rn_all = 1 then share_pct_all else 0 end) as top1_share_pct,
        sum(case when rn_all <= 3 then share_pct_all else 0 end) as top3_share_pct,
        max(case when rn_all = 1 then entity_name end) as top1_entity_name
    from shares_all
    group by 1, 2, 3, 4
),

agg_excl as (
    select
        period_date,
        dimension_type,
        flow,
        commodity_scope,
        count(*) as n_entities_excl_other,
        sum(power(share_pct_excl, 2)) as hhi_excl_other
    from shares_excl
    group by 1, 2, 3, 4
)

select
    md5(concat_ws('|', cast(a.period_date as varchar), a.dimension_type, a.flow, a.commodity_scope)) as hhi_key,
    a.period_date,
    a.dimension_type,
    a.flow,
    a.commodity_scope,
    a.n_entities_all,
    e.n_entities_excl_other,
    a.total_usd_mn,
    a.residual_share_pct,
    a.hhi_all,
    e.hhi_excl_other,
    case when e.hhi_excl_other > 0 then 10000.0 / e.hhi_excl_other else null end as effective_n_excl_other,
    a.top1_entity_name,
    a.top1_share_pct,
    a.top3_share_pct,
    case
        when e.hhi_excl_other < 1500 then 'Diversified'
        when e.hhi_excl_other <= 2500 then 'Moderate'
        else 'High Concentration'
    end as hhi_risk_tier
from agg_all a
left join agg_excl e
    on a.period_date = e.period_date
   and a.dimension_type = e.dimension_type
   and a.flow = e.flow
   and a.commodity_scope = e.commodity_scope