const machine = document.querySelector('#machine')
if (machine) {
  const reason = document.querySelector('#reason')
  const symptom = document.querySelector('#symptom')
  const defaults = [...symptom.options].slice(1).map(o => o.value)
  function showField(id, visible) {
    const field = document.getElementById(id)
    if (!field) return
    field.hidden = !visible
    field.disabled = !visible
    document.querySelector('label[for="'+id+'"]').hidden = !visible
  }
  function update() {
    document.getElementById('other').style.display = machine.value === 'autre' ? 'grid' : 'none'
    showField('quote_id',reason.value === 'devis')
    showField('symptom',reason.value === 'depannage')
  }
  machine.addEventListener('change', () => {
    const choices = machine.selectedOptions[0].dataset.symptoms
    const values = choices ? JSON.parse(choices) : defaults
    symptom.replaceChildren(new Option('Choisir un symptôme', ''), ...values.map(text => new Option(text,text)))
    update()
  })
  reason.addEventListener('change',update)
  update()
}
