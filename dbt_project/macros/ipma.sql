{# A API do IPMA usa -99.0 (e às vezes texto) para "sem valor". Converte para número ou NULL. #}
{% macro missing_to_null(expr) -%}
    nullif(try_cast({{ expr }} as double), -99.0)
{%- endmacro %}

{# Distância em km entre dois pontos (graus). Fórmula de Haversine. #}
{% macro haversine_km(lat1, lon1, lat2, lon2) -%}
    2 * 6371 * asin(sqrt(
        pow(sin(radians({{ lat2 }} - {{ lat1 }}) / 2), 2)
        + cos(radians({{ lat1 }})) * cos(radians({{ lat2 }})) * pow(sin(radians({{ lon2 }} - {{ lon1 }}) / 2), 2)
    ))
{%- endmacro %}
