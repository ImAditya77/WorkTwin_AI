({origin, fields}) => {
  if (self !== top || location.origin !== origin) return
  const emit = (action, target) => console.debug('worktwin:' + JSON.stringify([action, target]))
  const field = el => {
    if (!el || !fields.includes(el.name)) return false
    return el.matches('input[type=date],input[type=number],input:not([type]),input[type=text],select') &&
      !el.autocomplete.includes('password') && !el.closest('[hidden]')
  }
  const loaded = () => {
    const title = document.querySelector('h1')?.textContent
    if (!['Invoices','New invoice','Review invoice','Invoice saved','Invoice details'].includes(title)) return
    emit('navigate', title)
    for (const el of document.querySelectorAll('.grid input,.grid select')) {
      if (field(el)) emit('control',el.name)
    }
  }
  window.addEventListener('DOMContentLoaded',loaded)
  window.addEventListener('pageshow', e => {if (e.persisted) loaded()})
  document.addEventListener('change', e => {
    if (e.isTrusted && field(e.target)) emit('change', e.target.name)
  },true)
  document.addEventListener('click', e => {
    if (!e.isTrusted) return
    const el=e.target.closest('button,a')
    if (!el) return
    if (el.matches('a.row')) emit('click','details')
    else if (el.matches('a.primary')) emit('click','new')
    else if (el.matches('a[href="/"]')) emit('click','home')
    else if (el.matches('form[action="/review"] button')) emit('click','review')
    else if (el.matches('button[name=decision]') && ['cancel','reject','edit','approve'].includes(el.value))
      emit('click',el.value)
  },true)
}
