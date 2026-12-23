{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}


{% macro clean_bps_text(col) -%}
    trim(regexp_replace(replace(coalesce({{ col }}, ''), chr(160), ' '), '\s+', ' ', 'g'))
{%- endmacro %}


{% macro clean_bps_entity_name(col) -%}
    case
        when regexp_matches(coalesce({{ col }}, ''), '^\s+') then
            trim(
                regexp_replace(
                    regexp_replace({{ clean_bps_text(col) }}, '\s*:\s*$', ''),
                    '^[a-z]\.\s+|^[0-9]+\.\s+|^\-\s+',
                    ''
                )
            )
        else
            trim(regexp_replace({{ clean_bps_text(col) }}, '\s*:\s*$', ''))
    end
{%- endmacro %}


{% macro parse_bps_month_num(turtahun_label) -%}
    case lower({{ clean_bps_text(turtahun_label) }})
        when 'januari' then 1
        when 'jan' then 1
        when 'februari' then 2
        when 'feb' then 2
        when 'maret' then 3
        when 'mar' then 3
        when 'april' then 4
        when 'apr' then 4
        when 'mei' then 5
        when 'may' then 5
        when 'juni' then 6
        when 'jun' then 6
        when 'juli' then 7
        when 'jul' then 7
        when 'agustus' then 8
        when 'agu' then 8
        when 'agt' then 8
        when 'aug' then 8
        when 'september' then 9
        when 'sep' then 9
        when 'oktober' then 10
        when 'okt' then 10
        when 'oct' then 10
        when 'november' then 11
        when 'nopember' then 11
        when 'nov' then 11
        when 'nop' then 11
        when 'desember' then 12
        when 'des' then 12
        when 'dec' then 12
        else null
    end
{%- endmacro %}


{% macro parse_bps_period_type(turtahun_label) -%}
    case
        when {{ parse_bps_month_num(turtahun_label) }} is not null then 'monthly'
        when regexp_matches(lower({{ clean_bps_text(turtahun_label) }}), '^(tahunan|tahun)$') then 'annual'
        when regexp_matches(lower({{ clean_bps_text(turtahun_label) }}), '(jumlah|total|setahun|akumulasi)') then 'total_row'
        else 'other'
    end
{%- endmacro %}