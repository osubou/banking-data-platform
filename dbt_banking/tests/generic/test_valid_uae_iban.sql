{% test valid_uae_iban(model, column_name) %}

select
    {{ column_name }} as invalid_iban
from {{ model }}
where {{ column_name }} is not null
  and not regexp_like({{ column_name }}, '^AE[0-9]{21}$')

{% endtest %}
