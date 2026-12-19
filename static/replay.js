const {watch, version} = document.body.dataset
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
