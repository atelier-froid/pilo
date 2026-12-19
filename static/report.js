const report = document.querySelector('#report')
if (report) {
  function showOutcome() {
    const outcome = report.elements.outcome.value
    const subreason = outcome === 'contre_visite' ? report.elements.subreason.value : null
    report.querySelectorAll('[data-for]').forEach(label => {
      const visible = label.dataset.for.split(' ').includes(outcome) || label.dataset.for === subreason
      label.style.display = visible ? '' : 'none'
      label.querySelectorAll('input, select, textarea').forEach(input => {input.disabled = !visible})
    })
    report.querySelector('[value="sign_technician"]').textContent =
      outcome === 'client_absent' ? 'Signer la tentative de visite' : 'Signer et faire signer'
  }
  showOutcome()
  report.querySelectorAll('[name="outcome"], [name="subreason"]').forEach(input => input.addEventListener('change', showOutcome))
  const key = 'report-' + report.elements.guard.value + '-' + report.elements.job.value
  const pending = document.querySelector('#pending')
  const restore = () => {
    const saved = sessionStorage.getItem(key)
    if (!saved) return
    const values = JSON.parse(saved)
    report.querySelectorAll('input[type="checkbox"]').forEach(input => {
      input.checked = values[input.name] === input.value
    })
    for (const [name,value] of Object.entries(values)) {
      const input = report.elements[name]
      if (input && input.type !== 'checkbox' && !['guard','version','action','job'].includes(name)) input.value=value
    }
    showOutcome()
    pending.hidden = false
    if (navigator.onLine && values.version === report.elements.version.value) {
      sessionStorage.removeItem(key)
      report.requestSubmit(report.querySelector('[value="save_offline"]'))
    }
  }
  report.addEventListener('submit', event => {
    if (navigator.onLine) {sessionStorage.removeItem(key);return}
    event.preventDefault()
    sessionStorage.setItem(key,JSON.stringify(Object.fromEntries(new FormData(report))))
    pending.hidden = false
  })
  window.addEventListener('online', restore)
  restore()
}
