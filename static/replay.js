const {watch, version} = document.body.dataset
const menu = document.querySelector('button.menu')
if (menu) {
  menu.hidden = false
  menu.addEventListener('click', () => {
    menu.setAttribute('aria-expanded', String(menu.getAttribute('aria-expanded') !== 'true'))
  })
}
const filterToggle = document.querySelector('.plan-search button[aria-controls]')
if (filterToggle) {
  const fields = document.getElementById(filterToggle.getAttribute('aria-controls'))
  filterToggle.hidden = false
  fields.hidden = true
  filterToggle.addEventListener('click', () => {
    fields.hidden = !fields.hidden
    filterToggle.setAttribute('aria-expanded', String(!fields.hidden))
  })
}
const panels = document.querySelectorAll('header details')
function closePanels(keep) {
  for (const panel of panels) {
    if (panel !== keep) panel.open = false
  }
}
function adaptNavigation() {
  const more = document.querySelector('header .more')
  if (more) more.open = matchMedia('(max-width: 600px)').matches
}
adaptNavigation()
matchMedia('(max-width: 600px)').addEventListener('change', adaptNavigation)
document.addEventListener('click', event => {
  const panel = event.target.closest('header details')
  closePanels(panel)
  if (event.target.closest('header .menu')) adaptNavigation()
  if (!event.target.closest('#sections, header .menu')) menu?.setAttribute('aria-expanded', 'false')
})
document.addEventListener('focusin', event => {
  const panel = event.target.closest('header details')
  const inMenu = event.target.closest('#sections, header .menu')
  if (inMenu && menu?.getAttribute('aria-expanded') === 'true') return
  closePanels(panel)
  if (!inMenu) menu?.setAttribute('aria-expanded', 'false')
})
document.addEventListener('keydown', event => {
  if (event.key !== 'Escape') return
  const panel = document.querySelector('header details[open] > summary')
  closePanels()
  if (menu?.getAttribute('aria-expanded') === 'true') {
    menu.setAttribute('aria-expanded', 'false')
    menu.focus()
  } else panel?.focus()
})
document.querySelector('header .reset')?.addEventListener('submit', event => {
  if (!confirm('Effacer les changements de votre session et invalider ses liens ?')) event.preventDefault()
})
let editing = false
document.addEventListener("input", () => { editing = true })
async function refresh() {
  if (!watch || (editing && watch === 'workspace')) return
  try {
    const response = await fetch('/version/' + watch, {cache:'no-store'})
    if (response.ok && await response.text() !== version) location.reload()
  } catch {
    document.querySelector('.marker')?.remove()
  }
}
setInterval(refresh, 2000)
window.addEventListener('pageshow', refresh)
window.addEventListener('online', refresh)
