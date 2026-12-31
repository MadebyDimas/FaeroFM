    let trimmingTrackId = null;
    let trimDuration = 0;
    function showTrimEditor(id) {
      const track = fullLibrary.find(item => String(item.request_id || item.id) === String(id));
      if (!track || !track.duration || track.duration < 1) { showSnackbar('Длительность трека неизвестна'); return; }
      trimmingTrackId = id;
      trimDuration = Number(track.duration);
      document.getElementById('trim-start').value = 0;
      document.getElementById('trim-start').max = trimDuration;
      document.getElementById('trim-end').max = trimDuration;
      document.getElementById('trim-end').value = trimDuration;
      document.getElementById('trim-track-name').textContent = (track.artist || '') + ' — ' + (track.title || 'Трек');
      document.getElementById('trim-error').textContent = '';
      const waveform = document.getElementById('trim-waveform');
      waveform.style.display = 'none';
      document.getElementById('trim-hint').textContent = 'Строим звуковую волну...';
      waveform.onload = () => {
        waveform.style.display = 'block';
        document.getElementById('trim-hint').textContent = 'Перетащите маркеры, чтобы выбрать фрагмент.';
      };
      waveform.onerror = () => {
        waveform.style.display = 'none';
        document.getElementById('trim-hint').textContent = 'Не удалось построить волну. Вы всё равно можете выбрать фрагмент.';
      };
      waveform.src = '/api/media/waveform/' + encodeURIComponent(id) + '?v=' + Date.now();
      const audio = document.getElementById('trim-preview');
      audio.src = '/api/media/preview/' + encodeURIComponent(id);
      audio.ontimeupdate = () => {
        const end = Number(document.getElementById('trim-end').value);
        if (audio.currentTime >= end) { audio.pause(); }
        updateTrimPlayhead();
      };
      audio.onpause = () => { document.getElementById('trim-play').textContent = 'Слушать фрагмент'; };
      audio.onplay = () => { document.getElementById('trim-play').textContent = 'Пауза'; };
      audio.onerror = () => { document.getElementById('trim-error').textContent = 'Не удалось загрузить аудио для прослушивания'; };
      updateTrimSelection();
      document.getElementById('trim-dialog').showModal();
    }
    function updateTrimPlayhead() {
      const audio = document.getElementById('trim-preview');
      const start = Number(document.getElementById('trim-start').value);
      const end = Number(document.getElementById('trim-end').value);
      const position = Math.max(0, Math.min(trimDuration, audio.currentTime || start));
      document.getElementById('trim-playhead').style.left = (position / trimDuration * 100) + '%';
      document.getElementById('trim-position').textContent = formatTime(position) + ' / ' + formatTime(end);
    }
    function updateTrimSelection(changed) {
      const startInput = document.getElementById('trim-start');
      const endInput = document.getElementById('trim-end');
      let start = Number(startInput.value), end = Number(endInput.value);
      if (start >= end) {
        if (changed === 'start') { start = Math.max(0, end - 1); startInput.value = start; }
        else { end = Math.min(trimDuration, start + 1); endInput.value = end; }
      }
      const selected = document.getElementById('trim-selected');
      selected.style.left = (start / trimDuration * 100) + '%';
      selected.style.right = (100 - end / trimDuration * 100) + '%';
      document.getElementById('trim-start-label').textContent = formatTime(start);
      document.getElementById('trim-end-label').textContent = formatTime(end);
      document.getElementById('trim-length-label').textContent = formatTime(end - start);
      document.getElementById('trim-start-text').value = formatTime(start);
      document.getElementById('trim-end-text').value = formatTime(end);
      document.getElementById('trim-start-text').setCustomValidity('');
      document.getElementById('trim-end-text').setCustomValidity('');
      const audio = document.getElementById('trim-preview');
      if (changed) { audio.pause(); audio.currentTime = start; }
      updateTrimPlayhead();
    }
    function setTrimTime(which) {
      const field = document.getElementById('trim-' + which + '-text');
      const match = /^(\d+):([0-5]\d)$/.exec(field.value.trim());
      const value = match ? Number(match[1]) * 60 + Number(match[2]) : NaN;
      const other = Number(document.getElementById(which === 'start' ? 'trim-end' : 'trim-start').value);
      if (!Number.isFinite(value) || value < 0 || value > trimDuration ||
          (which === 'start' ? value >= other : value <= other)) {
        field.setCustomValidity('Введите время в пределах трека: начало должно быть раньше конца.');
        field.reportValidity();
        return;
      }
      field.setCustomValidity('');
      document.getElementById('trim-' + which).value = value;
      updateTrimSelection(which);
    }
    async function toggleTrimPreview() {
      const audio = document.getElementById('trim-preview');
      if (!audio.paused) { audio.pause(); return; }
      const start = Number(document.getElementById('trim-start').value);
      const end = Number(document.getElementById('trim-end').value);
      if (audio.currentTime < start || audio.currentTime >= end) audio.currentTime = start;
      try { await audio.play(); }
      catch (e) { document.getElementById('trim-error').textContent = 'Не удалось воспроизвести фрагмент'; }
    }
    function closeTrimEditor() {
      const audio = document.getElementById('trim-preview');
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
      document.getElementById('trim-dialog').close();
    }
    async function saveTrim(event) {
      event.preventDefault();
      if (!confirm('Обрезать исходный трек? Остальная часть будет удалена без возможности восстановления.')) return;
      const button = document.getElementById('trim-save');
      const error = document.getElementById('trim-error');
      button.disabled = true;
      error.textContent = '';
      try {
        const response = await studioFetch('/api/media/trim/' + encodeURIComponent(trimmingTrackId), {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({start: document.getElementById('trim-start').value,
                                end: document.getElementById('trim-end').value})
        });
        const result = await response.json();
        if (!response.ok || !result.success) throw new Error(result.error || 'Не удалось обрезать трек');
        closeTrimEditor();
        showSnackbar(result.warning || 'Трек обрезан');
        fullLibrary = [];
        await loadLibrary();
      } catch (e) { error.textContent = e.message || 'Ошибка обработки'; }
      finally { button.disabled = false; }
    }
