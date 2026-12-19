const machine = document.querySelector('#machine')
if (machine) {
  const reason = document.querySelector('#reason')
  const symptom = document.querySelector('#symptom')
  const prompt = symptom.options[0]
  const defaults = [...symptom.options].slice(1).map(o => [o.value, o.text])
  function showField(id, visible) {
    const field = document.getElementById(id)
    if (!field) return
    field.closest('label').style.display = visible ? '' : 'none'
    field.disabled = !visible
    field.required = visible
  }
  function update() {
    for (const option of machine.options) {
      option.disabled = reason.value === 'preventive' && !!option.value && !option.dataset.covered
    }
    if (machine.selectedOptions[0].disabled) machine.value = ''
    const other = machine.value === 'autre'
    document.getElementById('other').style.display = other ? '' : 'none'
    showField('machine_type', other)
    showField('machine_brand', other)
    showField('quote_id', reason.value === 'devis')
    showField('symptom', reason.value === 'depannage' && !!machine.value)
  }
  machine.addEventListener('change', () => {
    const choices = machine.selectedOptions[0].dataset.symptoms
    const values = choices ? JSON.parse(choices) : defaults
    symptom.replaceChildren(prompt, ...values.map(([value, label]) => new Option(label, value)))
    update()
  })
  reason.addEventListener('change', update)
  update()
}

const day = document.querySelector('#day')
if (day) {
  day.closest('label').hidden = false
  function selectDay() {
    for (const group of document.querySelectorAll('fieldset[data-day]')) {
      group.hidden = group.disabled = group.dataset.day !== day.value
      group.querySelector('legend').textContent = day.dataset.legend
      if (group.disabled) {
        for (const slot of group.querySelectorAll('input')) slot.checked = false
      }
    }
  }
  day.addEventListener('change', selectDay)
  selectDay()
}
