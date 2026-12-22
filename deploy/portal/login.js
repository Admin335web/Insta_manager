(() => {
  const id = name => document.getElementById(name)
  const user = id('user'), pass = id('password'), eye = id('eye'), button = id('submit')
  const error = id('error'), warning = id('warning'), tips = id('tips')
  eye.onclick = () => {
    const show = pass.type === 'password'
    if (document.activeElement === eye && !matchMedia('(pointer: coarse)').matches) pass.focus()
    pass.type = show ? 'text' : 'password'
    eye.setAttribute('aria-pressed', String(show))
    eye.setAttribute('aria-label', show ? 'Скрыть пароль' : 'Показать пароль')
  }
  const caps = event => {
    if (event.getModifierState) warning.hidden = !event.getModifierState('CapsLock')
  }
  pass.onkeyup = pass.onkeydown = caps
  pass.onblur = () => { warning.hidden = true }
  user.oninput = pass.oninput = () => {
    error.hidden = true
    pass.removeAttribute('aria-invalid')
  }
  id('help').onclick = () => tips.showModal()
  id('close').onclick = id('return').onclick = () => tips.close()
  tips.onclose = () => pass.focus({preventScroll:true})
  id('sign-in').onsubmit = async event => {
    event.preventDefault()
    if (button.disabled) return
    error.hidden = true
    button.disabled = true
    button.textContent = 'Входим…'
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 15000)
    try {
      const response = await fetch('/session/login', {
        method:'POST', credentials:'same-origin', cache:'no-store', signal:controller.signal,
        headers:{'Content-Type':'application/json','X-Local':'studio'},
        body:JSON.stringify({username:user.value.trim(), password:pass.value, remember:id('remember').checked})
      })
      if (response.ok && (await response.json()).ok === true) {
        const check = await fetch('/session/status', {cache:'no-store',signal:controller.signal})
        if (check.ok) {
          pass.value = ''
          location.replace('/')
          return
        }
        error.textContent = 'Разрешите файлы cookie для этого сайта и повторите вход.'
      } else if (response.status === 429) {
        error.textContent = 'Слишком много попыток. Повторите вход через минуту.'
      } else if (response.status === 401) {
        error.textContent = 'Проверьте логин и пароль и попробуйте ещё раз.'
        pass.setAttribute('aria-invalid','true')
        pass.focus()
        pass.select()
      } else {
        error.textContent = 'Вход временно недоступен. Повторите попытку чуть позже.'
      }
    } catch {
      error.textContent = 'Нет связи со студией. Проверьте интернет и повторите попытку.'
    } finally {
      clearTimeout(timer)
    }
    button.textContent = 'Войти'
    button.disabled = false
    error.hidden = false
  }
  window.addEventListener('pageshow', e => { if (e.persisted) location.reload() })
})()
