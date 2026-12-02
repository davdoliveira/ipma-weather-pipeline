-- Lista de locais do IPMA: usa apenas a recolha mais recente.
with latest as (
    select payload
    from {{ source('raw', 'ipma_payloads') }}
    where source = 'locations'
    qualify row_number() over (order by fetched_at desc) = 1
),

items as (
    -- aceita a lista com envelope {"data": [...]} ou sem ele
    select unnest(cast(coalesce(json_extract(payload, '$.data'), payload) as json[])) as item
    from latest
)

select
    cast(json_extract_string(item, '$.globalIdLocal') as integer)      as location_id,
    json_extract_string(item, '$.local')                               as location_name,
    try_cast(json_extract_string(item, '$.idDistrito') as integer)     as district_id,
    try_cast(json_extract_string(item, '$.idConcelho') as integer)     as municipality_id,
    json_extract_string(item, '$.idAreaAviso')                         as warning_area_id,
    try_cast(json_extract_string(item, '$.latitude') as double)        as latitude,
    try_cast(json_extract_string(item, '$.longitude') as double)       as longitude
from items
