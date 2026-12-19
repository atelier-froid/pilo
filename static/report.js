const report = document.querySelector('#report')
if (report) {
  function showOutcome() {
    report.querySelectorAll('[data-for]').forEach(label => {
      label.style.display = label.dataset.for === report.elements.outcome.value ? 'flex' : 'none'
    })
  }
  showOutcome()
  report.elements.outcome.addEventListener('change', showOutcome)
  const key = 'report-' + report.elements.guard.value + '-' + report.elements.job.value
  const pending = document.querySelector('#pending')
  const restore = () => {
    const saved = sessionStorage.getItem(key)
    if (!saved) return
    const values = JSON.parse(saved)
    for (const [name,value] of Object.entries(values)) {
      if (report.elements[name] && !['guard','version','action','job'].includes(name)) report.elements[name].value=value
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
