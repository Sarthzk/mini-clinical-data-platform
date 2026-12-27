-- Number of patients matching every filter that is given. A filter set to NULL is off.
with first_dose as (
    -- earliest start of any row whose drug (or one ingredient of a combination) is $drug
    select patient_id, min(start_date) as first_date, arg_min(age_at_start, start_date) as age
    from medications
    where list_contains(string_split(drug, ' / '), $drug::varchar)
    group by patient_id
)
select count(*)
from patients p
left join first_dose d using (patient_id)
where ($diagnosis::varchar is null or exists (
          select 1 from conditions c
          where c.patient_id = p.patient_id
            and (c.code = $diagnosis::varchar or lower(c.description) = lower($diagnosis::varchar))))
  and ($drug::varchar is null or d.patient_id is not null)
  and ($min_age::int is null or d.age >= $min_age::int)     -- age on the first dose
  and ($max_age::int is null or d.age <= $max_age::int)
  and ($lab::varchar is null or exists (
          select 1 from observations o
          where o.patient_id = p.patient_id
            and o.code = $lab::varchar
            and ($above::double is null or o.value_num > $above::double)
            and ($below::double is null or o.value_num < $below::double)
            and (not $after_drug::boolean or o.date > d.first_date)))   -- a later day, not the same day
