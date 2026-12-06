(() => {
  'use strict';

  const feedUrl = document.getElementById('teacherAlertSoundToggle')?.dataset.feedUrl;
  const toggle = document.getElementById('teacherAlertSoundToggle');
  const toastHost = document.getElementById('teacherAlertToastHost');
  if (!feedUrl || !toggle || !toastHost) return;

  const preferenceKey = 'mxexam-block-alert-sound';
  const cursorKey = 'mxexam-teacher-alert-cursor';
  let enabled = localStorage.getItem(preferenceKey) === 'on';
  let pendingAlert = false;
  let audio = null;
  let polling = false;
  let cursor = sessionStorage.getItem(cursorKey) || new Date(Date.now() - 30000).toISOString();

  function getAudio() {
    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    if (!AudioContextClass) throw new Error('Audio is not supported');
    if (!audio) audio = new AudioContextClass();
    return audio;
  }

  function playToneSequence() {
    const context = getAudio();
    if (context.state !== 'running') {
      pendingAlert = true;
      context.resume().then(() => {
        if (context.state === 'running' && pendingAlert) playToneSequence();
      }).catch(() => {});
      return;
    }
    pendingAlert = false;
    const start = context.currentTime;
    [0, .2, .4, .6, 1.05, 1.25, 1.45, 1.65].forEach((delay, index) => {
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      oscillator.type = 'triangle';
      oscillator.frequency.value = index % 2 ? 740 : 990;
      gain.gain.setValueAtTime(.0001, start + delay);
      gain.gain.exponentialRampToValueAtTime(.62, start + delay + .025);
      gain.gain.exponentialRampToValueAtTime(.0001, start + delay + .17);
      oscillator.connect(gain);
      gain.connect(context.destination);
      oscillator.start(start + delay);
      oscillator.stop(start + delay + .17);
    });
  }

  function updateToggle() {
    toggle.textContent = enabled ? '🔊 Alert sound is on' : '🔔 Enable alert sound';
    toggle.classList.toggle('btn-danger', enabled);
    toggle.classList.toggle('btn-outline-light', !enabled);
    toggle.setAttribute('aria-pressed', String(enabled));
  }

  function showBlockedAlert(event) {
    const toast = document.createElement('div');
    toast.className = 'teacher-alert-toast';
    const title = document.createElement('strong');
    title.textContent = 'Student blocked';
    const description = document.createElement('span');
    description.textContent = `${event.student || 'Student'} · ${event.exam || 'Exam'} — ${event.detail || 'Warning limit reached.'}`;
    toast.append(title, description);
    toastHost.appendChild(toast);
    window.setTimeout(() => toast.remove(), 12000);
  }

  async function pollAlerts() {
    if (polling) return;
    polling = true;
    try {
      const url = new URL(feedUrl, window.location.origin);
      url.searchParams.set('since', cursor);
      const response = await fetch(url, {
        headers: { Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest' },
        cache: 'no-store',
      });
      if (!response.ok) return;
      const data = await response.json();
      for (const event of data.events || []) {
        if (event.kind !== 'blocked') continue;
        showBlockedAlert(event);
        if (enabled) {
          pendingAlert = true;
          playToneSequence();
        }
      }
      if (data.now) {
        cursor = data.now;
        sessionStorage.setItem(cursorKey, cursor);
      }
    } catch (_) {
      // A temporary connection issue is retried by the next polling cycle.
    } finally {
      polling = false;
    }
  }

  toggle.addEventListener('click', async () => {
    if (enabled) {
      enabled = false;
      localStorage.setItem(preferenceKey, 'off');
      updateToggle();
      return;
    }
    try {
      const context = getAudio();
      await context.resume();
      if (context.state !== 'running') throw new Error('Audio could not be activated');
      enabled = true;
      localStorage.setItem(preferenceKey, 'on');
      updateToggle();
      playToneSequence(); // brief confirmation that sound is active
    } catch (_) {
      toggle.textContent = '🔇 Browser sound unavailable';
      window.setTimeout(updateToggle, 2500);
    }
  });

  function resumeAudioFromGesture() {
    if (!enabled || !audio || audio.state === 'running') return;
    audio.resume().then(() => {
      if (audio.state === 'running' && pendingAlert) playToneSequence();
    }).catch(() => {});
  }
  window.addEventListener('pointerdown', resumeAudioFromGesture, { passive: true });
  window.addEventListener('keydown', resumeAudioFromGesture);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) {
      resumeAudioFromGesture();
      pollAlerts();
    }
  });

  updateToggle();
  pollAlerts();
  window.setInterval(pollAlerts, 5000);
})();
