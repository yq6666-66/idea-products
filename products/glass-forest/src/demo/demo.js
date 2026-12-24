const captions = {
  none: '没有标记时，整片倒影都可能让玻璃不易被识别。',
  hawk: '单张鹰形贴纸只覆盖很小一块，周围仍有大片空隙。关键不是鹰的形状，而是外侧标记的连续分布。',
  uniform: '均匀分布的外侧标记，让玻璃表面更容易被看见。实际布置仍需现场测量、检查边缘和后续复查；此图不代表整窗合格。'
};

export function initDemo(onDemoCard) {
  const range = document.querySelector('#reveal-range');
  const stage = document.querySelector('#reveal-stage');
  const setReveal = value => {
    range.value = String(value);
    stage.style.setProperty('--split', `${range.value}%`);
    range.setAttribute('aria-valuetext', `倒影视图 ${range.value}%，玻璃视图 ${100 - Number(range.value)}%`);
  };
  range.addEventListener('input', () => setReveal(range.value));
  document.querySelector('#show-reflection').addEventListener('click', () => setReveal(100));
  document.querySelector('#show-glass').addEventListener('click', () => setReveal(0));
  const move = event => {
    const bounds = stage.getBoundingClientRect();
    setReveal(Math.round(Math.max(0, Math.min(1, (event.clientX - bounds.left) / bounds.width)) * 100));
  };
  stage.addEventListener('pointerdown', event => {
    if (event.button !== 0 || !event.isPrimary) return;
    stage.setPointerCapture(event.pointerId);
    move(event);
  });
  stage.addEventListener('pointermove', event => {
    if (stage.hasPointerCapture(event.pointerId)) move(event);
  });
  stage.addEventListener('pointerup', event => {
    if (stage.hasPointerCapture(event.pointerId)) stage.releasePointerCapture(event.pointerId);
  });
  setReveal(50);
  const comparison = document.querySelector('#treatment-stage');
  document.querySelectorAll('[data-treatment]').forEach(button => {
    button.addEventListener('click', () => {
      const mode = button.dataset.treatment;
      document.querySelectorAll('[data-treatment]').forEach(item => item.setAttribute('aria-pressed', String(item === button)));
      comparison.dataset.mode = mode;
      comparison.querySelector('.hawk-sticker').hidden = mode !== 'hawk';
      comparison.querySelector('.uniform-markers').hidden = mode !== 'uniform';
      comparison.querySelector('.demo-gap').hidden = mode === 'uniform';
      comparison.setAttribute('aria-label', captions[mode]);
      document.querySelector('#treatment-caption').textContent = captions[mode];
    });
  });
  ['#demo-card', '#preview-demo-empty'].forEach(selector => document.querySelector(selector).addEventListener('click', onDemoCard));
}
