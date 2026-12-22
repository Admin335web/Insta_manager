(() => {
  const channel = 'BroadcastChannel' in window ? new BroadcastChannel('studio-access') : null
  const leave = () => {
    document.body.replaceChildren()
    location.replace('/')
  }
  if (channel) channel.onmessage = e => { if (e.data === 'logout') leave() }
  const request = window.fetch.bind(window)
  window.fetch = async (...args) => {
    const r = await request(...args)
    if (r.status === 401 && new URL(r.url, location.href).origin === location.origin) leave()
    return r
  }
  const header = document.getElementById('head')
  const button = document.createElement('button')
  button.type = 'button'
  button.title = 'Выйти из студии'
  button.id = 'studio-logout'
  button.setAttribute('aria-label', 'Выйти из студии')
  button.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5m6-13 5 5-5 5m5-5H9"/></svg>'
  function attach() {
    const menu = header.querySelector('.nav-actions')
    if (menu && !menu.contains(button)) menu.append(button)
  }
  new MutationObserver(attach).observe(header,{childList:true})
  attach()
  button.onclick = async () => {
    button.disabled = true
    try {
      const r = await request('/session/logout', {
        method:'POST', headers:{'Content-Type':'application/json','X-Local':'studio'}, body:'{}'
      })
      if (!r.ok) throw new Error()
      if (channel) channel.postMessage('logout')
      leave()
    } catch {
      button.disabled = false
      toast('Не удалось выйти. Проверьте соединение и повторите попытку.')
    }
  }
  window.addEventListener('pageshow', e => { if (e.persisted) leave() })
})()
