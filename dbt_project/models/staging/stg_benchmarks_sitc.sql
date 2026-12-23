with src as (
    select * from {{ source('bps_raw', 'bps_trade_benchmarks_sitc') }}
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
        {{ clean_bps_text('vervar_label_raw') }} as vervar_label_clean,
        nullif(regexp_extract({{ clean_bps_text('vervar_label_raw') }}, '^([0-9])\.', 1), '') as sitc_code,
        coalesce(turvar_id, '') as turvar_id,
        {{ clean_bps_text('turvar_label') }} as turvar_label,
        try_cast(year_label as integer) as year_num,
        turtahun_id,
        {{ clean_bps_text('turtahun_label') }} as turtahun_label,
        {{ parse_bps_month_num('turtahun_label') }} as month_num,
        {{ parse_bps_period_type('turtahun_label') }} as period_type,
        value_num,
        raw_key,
        last_update
    from src
)

select
    md5(concat_ws('|', cast(var_id as varchar), vervar_id, turvar_id, cast(year_num as varchar), turtahun_id)) as stg_key,
    *,
    case
        when month_num is not null and year_num is not null
            then make_date(year_num, month_num, 1)
        when period_type = 'annual' and year_num is not null
            then make_date(year_num, 1, 1)
        else null
    end as period_date,
    regexp_matches(lower(vervar_label_clean), '^(total|jumlah)\b') as is_subtotal_row
from parsed