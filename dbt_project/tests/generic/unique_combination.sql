{# Falha se existir mais do que uma linha para a mesma combinação de colunas (o "grain" da tabela). #}
{% test unique_combination(model, columns) %}
select {{ columns | join(', ') }}, count(*) as n
from {{ model }}
group by {{ columns | join(', ') }}
having count(*) > 1
{% endtest %}
