with src as (
    select * from {{ source('bps_raw', 'bps_trade_logistics_geo') }}
),

parsed as (
    select
        cast(var_id as integer) as var_id,
        var_slug,
        case
            when role = 'port_hhi' then 'port'
            when role = 'province_hhi' then 'province'
            else 'other'
        end as entity_type,
        flow,
        commodity_scope,
        {{ clean_bps_text('unit') }} as unit,
        vervar_id,
        vervar_label_raw,
        {{ clean_bps_text('vervar_label_raw') }} as vervar_label_clean,
        {{ clean_bps_entity_name('vervar_label_raw') }} as entity_name_clean,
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
        case
            when entity_type = 'province' then (
                upper(entity_name_clean) = 'INDONESIA'
                or regexp_matches(upper(entity_name_clean), '^(JUMLAH|TOTAL)( |$)')
            )
            else regexp_matches(upper(entity_name_clean), '^(JUMLAH|TOTAL)( |$)')
        end as is_grand_total_row,
        case
            when entity_type = 'province' then (
                upper(entity_name_clean) = 'INDONESIA'
                or regexp_matches(upper(entity_name_clean), '^(JUMLAH|TOTAL)( |$)')
            )
            else (
                regexp_matches(vervar_label_clean, ':$')
                or regexp_matches(upper(entity_name_clean), '^(JUMLAH|TOTAL)( |$)')
            )
        end as is_subtotal_row,
        regexp_matches(lower(entity_name_clean), 'lainnya|lain-lain|others?') as is_residual_other
    from parsed
),

with_island as (
    select
        *,
        last_value(
            case
                when entity_type = 'port' and is_subtotal_row and not is_grand_total_row
                then regexp_replace(upper(entity_name_clean), ',\s*&', ' &')
            end ignore nulls
        ) over (
            partition by var_id, year_num, turvar_id, turtahun_id
            order by try_cast(vervar_id as integer)
            rows between unbounded preceding and current row
        ) as port_island_raw
    from flagged
)

select
    md5(concat_ws('|', cast(var_id as varchar), vervar_id, turvar_id, cast(year_num as varchar), turtahun_id)) as stg_key,
    var_id,
    var_slug,
    entity_type,
    flow,
    commodity_scope,
    unit,
    vervar_id,
    vervar_label_raw,
    entity_name_clean,
    is_indented_child,
    is_grand_total_row,
    is_subtotal_row,
    is_residual_other,
    case
        when entity_type = 'province' then
            case
                when is_grand_total_row then 'INDONESIA'
                when length(trim(vervar_id)) = 4 then
                    case substring(trim(vervar_id), 1, 1)
                        when '1' then 'SUMATERA'
                        when '2' then 'SUMATERA'
                        when '3' then 'JAWA'
                        when '5' then 'BALI & NUSA TENGGARA'
                        when '6' then 'KALIMANTAN'
                        when '7' then 'SULAWESI'
                        when '8' then 'MALUKU'
                        when '9' then 'PAPUA'
                        else 'UNCLASSIFIED'
                    end
                else 'UNCLASSIFIED'
            end
        when is_grand_total_row then 'INDONESIA'
        else coalesce(port_island_raw, 'UNCLASSIFIED')
    end as region_island,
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
from with_island