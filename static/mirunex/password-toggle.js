document.addEventListener('click', function (event) {
  const button = event.target.closest('[data-password-toggle]');
  if (!button) return;

  const input = document.getElementById(button.dataset.passwordToggle);
  if (!input) return;

  const reveal = input.type === 'password';
  input.type = reveal ? 'text' : 'password';
const label = button.querySelector('[data-password-label]');
  if (label) {
    const language = document.documentElement.lang || 'en';
    const words = {
      en: { show: 'Show', hide: 'Hide', showLabel: 'Show password', hideLabel: 'Hide password' },
      az: { show: 'Göstər', hide: 'Gizlət', showLabel: 'Şifrəni göstər', hideLabel: 'Şifrəni gizlət' },
      ru: { show: 'Показать', hide: 'Скрыть', showLabel: 'Показать пароль', hideLabel: 'Скрыть пароль' }
    }[language] || { show: 'Show', hide: 'Hide', showLabel: 'Show password', hideLabel: 'Hide password' };
    label.textContent = reveal ? words.hide : words.show;
    button.setAttribute('aria-label', reveal ? words.hideLabel : words.showLabel);
  } else {
    button.textContent = reveal ? 'Hide' : 'Show';
  }
  button.setAttribute('aria-pressed', String(reveal));
});
