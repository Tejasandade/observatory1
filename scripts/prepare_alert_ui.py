from pathlib import Path
root=Path(__file__).resolve().parents[1]
path=root/'gold_observatory/static/index.html'
text=path.read_text(encoding='utf-8')
if '/static/chart-clock.js' not in text:
    text=text.replace('<script src="/static/chart-appearance.js" defer></script>','<script src="/static/chart-clock.js" defer></script><script src="/static/chart-appearance.js" defer></script>')
if '/static/chart-notifications.js' not in text:
    text=text.replace('<script src="/static/chart-workbench.js" defer></script>','<script src="/static/chart-notifications.js" defer></script><script src="/static/chart-workbench.js" defer></script>')
path.write_text(text,encoding='utf-8')
