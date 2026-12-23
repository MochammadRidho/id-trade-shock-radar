with src as (
    select * from {{ source('bps_raw', 'bps_trade_partner_trade') }}
),

parsed as (
    select
        cast(var_id as integer) as var_id,
        var_slug,
        {{ clean_bps_text('var_label') }} as var_label,
        flow,
        commodity_scope,
        role,
        {{ clean_bps_text('unit') }} as unit,
        vervar_id,
        vervar_label_raw,
        {{ clean_bps_text('vervar_label_raw') }} as vervar_label_clean,
        {{ clean_bps_entity_name('vervar_label_raw') }} as partner_name_clean,
        regexp_matches(coalesce(vervar_label_raw, ''), '^\s+') as is_indented_child,
        coalesce(turvar_id, '') as turvar_id,
        {{ clean_bps_text('turvar_label') }} as turvar_label,
        try_cast(year_label as integer) as year_num,
        turtahun_id,
        {{ clean_bps_text('turtahun_label') }} as turtahun_label,
        {{ parse_bps_month_num('turtahun_label') }} as month_num,
        {{ parse_bps_period_type('turtahun_label') }} as period_type,
        value_num as value_usd_k,
        value_num / 1000.0 as value_usd_mn,
        raw_key,
        last_update
    from src
),

flagged as (
    select
        *,
        case
            when month_num is not null and year_num is not null
                then make_date(year_num, month_num, 1)
            else null
        end as period_date,
        regexp_matches(upper(partner_name_clean), '^(JUMLAH|TOTAL)( |$)') as is_grand_total_row,
        (
            regexp_matches(vervar_label_clean, ':$')
            or upper(partner_name_clean) in ('ASEAN', 'UNI EROPA')
            or regexp_matches(upper(partner_name_clean), '^(JUMLAH|TOTAL)( |$)')
        ) as is_subtotal_row,
        regexp_matches(lower(partner_name_clean), 'lainnya|lain-lain|others?') as is_residual_other
    from parsed
),

with_parent as (
    select
        *,
        last_value(
            case
                when is_subtotal_row and not is_grand_total_row
                then upper(partner_name_clean)
            end ignore nulls
        ) over (
            partition by var_id, year_num, turvar_id, turtahun_id
            order by try_cast(vervar_id as integer)
            rows between unbounded preceding and current row
        ) as parent_header_group
    from flagged
)

select
    md5(concat_ws('|', cast(var_id as varchar), vervar_id, turvar_id, cast(year_num as varchar), turtahun_id)) as stg_key,
    var_id,
    var_slug,
    var_label,
    flow,
    commodity_scope,
    role,
    unit,
    vervar_id,
    vervar_label_raw,
    partner_name_clean,
    is_indented_child,
    is_grand_total_row,
    is_subtotal_row,
    is_residual_other,
    case
        when is_grand_total_row then 'grand_total'
        when is_subtotal_row then 'regional_subtotal'
        when is_residual_other then 'residual_other'
        when upper(partner_name_clean) = 'AFRIKA' then 'continent_aggregate'
        else 'country'
    end as partner_granularity,
    case
        when is_grand_total_row then 'TOTAL'
        when is_subtotal_row then upper(partner_name_clean)
        when is_indented_child then coalesce(parent_header_group, 'UNKNOWN_GROUP')
        when upper(partner_name_clean) in ('JEPANG', 'TIONGKOK', 'ASIA LAINNYA') then 'Asia (Non-ASEAN)'
        when upper(partner_name_clean) = 'AFRIKA' then 'Afrika'
        when upper(partner_name_clean) in ('AMERIKA SERIKAT', 'KANADA', 'AMERIKA LAINNYA') then 'Amerika'
        when upper(partner_name_clean) in ('AUSTRALIA', 'OSEANIA LAINNYA') then 'Oseania'
        when upper(partner_name_clean) in ('INGGRIS', 'RUSIA', 'EROPA LAINNYA') then 'Eropa (Non-EU)'
        else 'Other / Unmapped'
    end as region_group_raw,
    turvar_id,
    turvar_label,
    year_num,
    month_num,
    period_type,
    period_date,
    value_usd_k,
    value_usd_mn,
    raw_key,
    last_update
from with_parent