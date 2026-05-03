const API = 'http://localhost:8000'
let userId = null
let seedRatings = {}

function goStep(n) {
  const sections = [1, 2, 3]

  sections.forEach(i => {
    const section = document.getElementById(`step-${i}`)
    const dot = document.getElementById(`dot-${i}`)

    if (i === n) {
      section.removeAttribute('hidden')
    } else {
      section.setAttribute('hidden', '')
    }

    dot.removeAttribute('aria-current')
    dot.classList.remove('done')

    if (i < n)  dot.classList.add('done')
    if (i === n) dot.setAttribute('aria-current', 'step')
  })

  const heading = document.querySelector(`#step-${n} h2`)
  if (heading) {
    heading.setAttribute('tabindex', '-1')
    heading.focus()
  }

  window.scrollTo({ top: 0, behavior: 'smooth' })
}

document.addEventListener('DOMContentLoaded', () => {

  document.querySelectorAll('.pill').forEach(pill => {
    pill.addEventListener('click', () => togglePill(pill))

    pill.addEventListener('keydown', e => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault()
        togglePill(pill)
      }
    })
  })

  const searchInput = document.getElementById('search-input')
  if (searchInput) {
    searchInput.addEventListener('keydown', e => {
      if (e.key === 'Enter') runSearch()
    })
  }

  document.querySelectorAll('input[type="range"]').forEach(slider => {
    slider.addEventListener('input', () => {
      slider.setAttribute('aria-valuenow', slider.value)
    })
  })
})

function togglePill(pill) {
  const isOn = pill.classList.contains('on')
  pill.classList.toggle('on', !isOn)
  pill.setAttribute('aria-checked', String(!isOn))
}

function rate(btn, val) {
  const group = btn.closest('.rating-btns')

  group.querySelectorAll('.rating-btn').forEach(b => {
    b.setAttribute('aria-pressed', 'false')
  })

  btn.setAttribute('aria-pressed', 'true')

  const isbn = btn.closest('fieldset').dataset.isbn
  const signalMap = { love: 1.0, mid: 0.0, hate: -1.0 }
  seedRatings[isbn] = signalMap[val]
}

function showError(message) {
  const banner = document.getElementById('error-banner')
  banner.textContent = message
  banner.classList.remove('hidden')
  banner.setAttribute('tabindex', '-1')
  banner.focus()
}

function clearError() {
  const banner = document.getElementById('error-banner')
  banner.textContent = ''
  banner.classList.add('hidden')
}

function announce(message) {
  const status = document.getElementById('results-status')
  if (status) {
    status.textContent = ''
    requestAnimationFrame(() => {
      status.textContent = message
    })
  }
}

function collectProfile() {
  const genreWeights = {}
  document.querySelectorAll('#genre-pills .pill[aria-checked="true"]').forEach(p => {
    genreWeights[p.dataset.val] = 1.0
  })

  const axisPref = {
    plot_vs_character: Number(document.getElementById('axis-plot').value) / 100,
    pace:   Number(document.getElementById('axis-pace').value) / 100,
    tone:   Number(document.getElementById('axis-tone').value) / 100,
    length: Number(document.getElementById('axis-length').value) / 100
  }

  const lovedTropes = []
  document.querySelectorAll('#trope-pills .pill[aria-checked="true"]').forEach(p => {
    lovedTropes.push(p.dataset.val)
  })

  return {
    genre_weights:  genreWeights,
    axis_prefs:     axisPref,
    loved_tropes:   lovedTropes,
    seed_ratings:   seedRatings
  }
}

async function submitOnboarding() {
  clearError()
  const btn = document.getElementById('onboard-btn')
  const originalText = btn.innerHTML

  btn.disabled = true
  btn.setAttribute('aria-busy', 'true')
  btn.innerHTML = '<span aria-hidden="true">⏳ </span>Creating profile...'

  const profile = collectProfile()

  try {
    const res = await fetch(`${API}/onboard`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(profile)
    })

    if (!res.ok) {
      throw new Error(`Server error: ${res.status} ${res.statusText}`)
    }

    const data = await res.json()
    userId = data.user_id

    const badge = document.getElementById('user-badge')
    const display = document.getElementById('user-id-display')
    display.textContent = userId.substring(0, 8) + '...'
    badge.removeAttribute('hidden')

    announce('Profile created successfully. Moving to search.')

    goStep(3)

  } catch (err) {
    showError(
      'Could not create your profile. Please check that the API server is running and try again.'
    )
    btn.disabled = false
    btn.removeAttribute('aria-busy')
    btn.innerHTML = originalText
  }
}

function quickSearch(q) {
  const input = document.getElementById('search-input')
  input.value = q
  runSearch()
}

async function runSearch() {
  clearError()
  const query = document.getElementById('search-input').value.trim()

  if (!query) {
    showError('Please enter a search query before searching.')
    document.getElementById('search-input').focus()
    return
  }

  const btn = document.getElementById('search-btn')
  btn.disabled = true
  btn.setAttribute('aria-busy', 'true')
  btn.textContent = 'Searching...'

  announce('Searching for recommendations, please wait...')

  document.getElementById('results-area').innerHTML = `
    <div class="loading" role="status">
      <span class="spinner" aria-hidden="true"></span>
      Finding recommendations and generating explanations...
    </div>`

  try {
    const payload = { query, k: 5 }
    if (userId) payload.user_id = userId

    const res = await fetch(`${API}/recommend`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    })

    if (!res.ok) {
      throw new Error(`Server error: ${res.status}`)
    }

    const books = await res.json()
    renderResults(books, query)

  } catch (err) {
    document.getElementById('results-area').innerHTML = ''
    showError('Could not fetch recommendations. Please check that the API server is running and try again.')
    announce('Search failed. Please try again.')
  } finally {
    btn.disabled = false
    btn.removeAttribute('aria-busy')
    btn.textContent = 'Search'
  }
}

function renderResults(books, query) {
  const area = document.getElementById('results-area')

  if (!books.length) {
    area.innerHTML = `
      <div class="loading" role="status">
        No results found for "${escapeHtml(query)}". Try a different description.
      </div>`
    announce('No results found. Try a different search.')
    return
  }

  announce(`Found ${books.length} book recommendation${books.length !== 1 ? 's' : ''} for "${query}".`)

  const html = books.map((book, i) => {
    const sourceTags = book.sources.map(s =>
      `<span class="source-tag source-${s}">${s}</span>`
    ).join('')

    const matchPct = (book.combined_score * 100).toFixed(0)

    return `
      <article class="rec-card" aria-labelledby="rec-title-${i}">
        <div class="rec-header">
          <div>
            <div class="rec-title" id="rec-title-${i}">${escapeHtml(book.title)}</div>
            <div class="rec-author">${escapeHtml(book.author)}</div>
          </div>
          <!--
            1.3.3 Score conveyed as text percentage, not just visual indicator.
            sr-only text provides full context.
          -->
          <span class="rec-score" aria-label="${matchPct} percent match">
            ${matchPct}% match
          </span>
        </div>

        <!--
          1.3.1 Sources section labelled for screen readers
        -->
        <div class="rec-sources" aria-label="Recommendation sources: ${book.sources.join(', ')}">
          ${sourceTags}
        </div>

        <p class="rec-explanation">${escapeHtml(book.explanation)}</p>

        <div class="rec-actions">
          <!--
            4.1.2 aria-pressed toggles between saved/unsaved.
            1.1.1 emoji is aria-hidden; visible text label provided.
          -->
          <button
            class="rec-action"
            aria-pressed="false"
            aria-label="Save ${escapeHtml(book.title)}"
            onclick="logEvent('${escapeHtml(book.title)}', '${book.book_id || ''}', 'save', this)"
          >
            <span aria-hidden="true">🔖</span> Save
          </button>
          <button
            class="rec-action"
            aria-pressed="false"
            aria-label="Mark ${escapeHtml(book.title)} as not for me"
            onclick="logEvent('${escapeHtml(book.title)}', '${book.book_id || ''}', 'dismiss', this)"
          >
            <span aria-hidden="true">✕</span> Not for me
          </button>
        </div>
      </article>`
  }).join('')

  area.innerHTML = html

  const firstTitle = area.querySelector('.rec-title')
  if (firstTitle) {
    firstTitle.setAttribute('tabindex', '-1')
    firstTitle.focus()
  }
}

async function logEvent(title, bookId, type, btn) {
  if (!userId) return

  const wasPressed = btn.getAttribute('aria-pressed') === 'true'
  btn.setAttribute('aria-pressed', String(!wasPressed))

  if (wasPressed) return

  const signalMap = { save: 0.6, dismiss: -0.8 }

  try {
    await fetch(`${API}/event`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        user_id: userId,
        book_id: bookId || '00000000-0000-0000-0000-000000000000',
        event_type: type,
        signal_strength: signalMap[type]
      })
    })
    announce(
      type === 'save'
        ? `"${title}" saved to your list.`
        : `"${title}" marked as not for you.`
    )
  } catch (err) {
    console.warn('Failed to log event:', err)
  }
}

function escapeHtml(str) {
  if (typeof str !== 'string') return ''
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;')
}
