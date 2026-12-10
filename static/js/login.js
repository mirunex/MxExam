(function () {
  'use strict';

  const form = document.querySelector('.mx-login-card__body form');
  const submit = form && form.querySelector('[data-login-submit]');
  const label = submit && submit.querySelector('[data-submit-label]');
  if (!form || !submit || !label) return;

  form.addEventListener('submit', function () {
    // Do not stop the native POST. Required-field validation runs before this event.
    if (!form.checkValidity()) return;
    const language = (document.documentElement.lang || 'en').toLowerCase().split('-')[0];
    const pendingText = { az: 'Daxil olunur…', en: 'Signing in…', ru: 'Выполняется вход…' };
    label.textContent = pendingText[language] || pendingText.en;
    submit.disabled = true;
    submit.classList.add('is-loading');
    submit.setAttribute('aria-busy', 'true');
  });
})();
