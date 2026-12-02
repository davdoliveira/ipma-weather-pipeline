{# A API do IPMA usa -99.0 (e às vezes texto) para "sem valor". Converte para número ou NULL. #}
{% macro missing_to_null(expr) -%}
    nullif(try_cast({{ expr }} as double), -99.0)
{%- endmacro %}
