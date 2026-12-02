with latest as (
    select payload
    from {{ source('raw', 'ipma_payloads') }}
    where source = 'weather_types'
    qualify row_number() over (order by fetched_at desc) = 1
),

items as (
    select unnest(cast(json_extract(payload, '$.data') as json[])) as item
    from latest
)

select
    cast(json_extract_string(item, '$.idWeatherType') as integer) as weather_type_id,
    -- o IPMA usa "descIdWeatherTypePT"; aceita-se também a variante sem "Id"
    coalesce(json_extract_string(item, '$.descIdWeatherTypePT'),
             json_extract_string(item, '$.descWeatherTypePT'))    as description_pt,
    coalesce(json_extract_string(item, '$.descIdWeatherTypeEN'),
             json_extract_string(item, '$.descWeatherTypeEN'))    as description_en
from items
