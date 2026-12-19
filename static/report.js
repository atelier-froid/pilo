const report = document.querySelector('#report')
if (report) {
  const eligible = new Set(Array.from(report.querySelectorAll('#parts [data-warranty]'), option => option.value))

  function installedUnderWarranty() {
    const reserved = report.querySelector('input[name^="qty_"]')
    if (reserved?.valueAsNumber > 0 && eligible.has(reserved.name.slice(4))) return true
    return Array.from(report.querySelectorAll('input[name^="extra_ref_"]')).some(input => {
      const qty = report.elements[input.name.replace('extra_ref_', 'extra_qty_')]
      return (!qty.value || qty.valueAsNumber > 0) && eligible.has(input.value.trim().toUpperCase())
    })
  }

  function showOutcome() {
    const outcome = report.elements.outcome.value
    const subreason = outcome === 'contre_visite' ? report.elements.subreason.value : null
    report.querySelectorAll('[data-for]').forEach(label => {
      const relevant = label.dataset.for.split(' ').includes(outcome) || label.dataset.for === subreason
      const visible = relevant && (label.id !== 'warranty' || installedUnderWarranty())
      label.style.display = visible ? '' : 'none'
      label.querySelectorAll('input, select, textarea').forEach(input => {input.disabled = !visible})
    })
    const correction = report.querySelector('#correction')
    if (correction) {
      const elapsed = report.elements.elapsed_min
      const changed = !elapsed.disabled && elapsed.value !== elapsed.dataset.measured
      correction.style.display = changed ? '' : 'none'
      report.elements.confirm_elapsed.disabled = !changed
      report.elements.confirm_elapsed.required = changed
    }
    report.querySelector('[value="sign_technician"]').textContent =
      outcome === 'client_absent' ? 'Signer la tentative de visite' : 'Signer et faire signer'
  }
  showOutcome()
  report.addEventListener('input', event => {
    if (event.target === report.elements.elapsed_min) {
      // A confirmation applies only to the exact duration shown when it was given.
      report.elements.confirm_elapsed.checked = event.target.value !== '' &&
        event.target.value === event.target.dataset.confirmed
    }
    if (event.target.matches('[name="elapsed_min"], [name="outcome"], [name="subreason"], [name^="qty_"], [name^="extra_"]')) showOutcome()
  })
}

const view = document.querySelector('#field-report')
const key = 'report-' + view.dataset.guard + '-' + view.dataset.job
const pending = document.querySelector('#pending')
const message = pending.querySelector('[role="status"]')
const discard = document.querySelector('#discard-draft')
let sending = false
let edited = false

function showDraft(values, text) {
  message.textContent = text
  const list = pending.querySelector('dl')
  list.replaceChildren()
  const labels = {
    outcome: 'Résultat', subreason: 'Motif', elapsed_min: 'Minutes', note: 'Travail',
    reason: 'Précisions', diagnosis: 'Diagnostic', missing_ref: 'Pièce à commander', missing_qty: 'Quantité',
    tech_signature: 'Technicien', photo: 'Photo', nameplate: 'Plaque', retained: 'Pièce conservée'
  }
  for (const [name, value] of Object.entries(values)) {
    if (!value) continue
    const label = labels[name] || (name.startsWith('qty_') && name.slice(4)) ||
      (name.startsWith('extra_ref_') && 'Référence') || (name.startsWith('extra_qty_') && 'Quantité')
    if (!label) continue
    const term = document.createElement('dt')
    const detail = document.createElement('dd')
    term.textContent = label
    detail.textContent = value
    list.append(term, detail)
  }
  pending.hidden = false
}

discard.addEventListener('click', () => {
  sessionStorage.removeItem(key)
  pending.hidden = true
})

async function replayDraft() {
  const saved = sessionStorage.getItem(key)
  if (!saved || sending) return
  const values = JSON.parse(saved)
  if (values.offline_id && values.offline_id === view.dataset.offlineId) {
    sessionStorage.removeItem(key)
    pending.hidden = true
    return
  }
  if (!report || values.version !== report.elements.version.value || edited) {
    showDraft(values, 'Le dossier a changé. Comparez votre copie locale avec le bon actuel avant de le modifier.')
    return
  }
  showDraft(values, 'Brouillon sur cet appareil. Nouvelle tentative à la reconnexion.')
  if (!navigator.onLine || !values.offline_id) return
  sending = true
  discard.disabled = true
  report.inert = true
  try {
    // Send the original workspace revision. Never rebase a draft onto a newer report.
    const response = await fetch(location.href, {
      method: 'POST', body: new URLSearchParams({...values, action: 'save_offline'})
    })
    if (response.status === 409) {
      location.reload()
      return
    }
    const page = new DOMParser().parseFromString(await response.text(), 'text/html')
    const receipt = page.querySelector('#field-report')?.dataset.offlineId
    if (response.ok && receipt === values.offline_id && sessionStorage.getItem(key) === saved) {
      sessionStorage.removeItem(key)
      location.reload()
      return
    }
    message.textContent = page.querySelector('[role="alert"]')?.textContent ||
      'Le bon n’a pas été enregistré. Votre copie reste disponible sur cet appareil.'
  } catch {
    message.textContent = 'Connexion interrompue. Le brouillon reste sur cet appareil.'
  } finally {
    sending = false
    discard.disabled = false
    report.inert = false
  }
}

if (report) {
  report.addEventListener('input', () => { edited = true })
  report.addEventListener('submit', event => {
    if (navigator.onLine) return
    event.preventDefault()
    const saved = sessionStorage.getItem(key)
    if (saved && JSON.parse(saved).version !== report.elements.version.value) {
      message.textContent = 'Un ancien brouillon est conservé. Comparez puis écartez cette copie avant d’enregistrer.'
      return
    }
    const values = Object.fromEntries(new FormData(report))
    values.offline_id = crypto.getRandomValues(new Uint32Array(4)).join('-')
    sessionStorage.setItem(key, JSON.stringify(values))
    edited = false
    showDraft(values, 'Brouillon sur cet appareil. Nouvelle tentative à la reconnexion.')
  })
}
window.addEventListener('online', replayDraft)
replayDraft()
