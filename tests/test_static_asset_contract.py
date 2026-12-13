from html.parser import HTMLParser
from pathlib import Path


def test_external_scripts_are_closed_separately_and_readiness_loads_on_both_pages():
    class Scripts(HTMLParser):
        def __init__(self):super().__init__();self.active=None;self.sources=[]
        def handle_starttag(self,tag,attrs):
            if tag=='script':
                assert self.active is None
                self.active=dict(attrs).get('src');self.sources.append(self.active)
        def handle_endtag(self,tag):
            if tag=='script':self.active=None
        def handle_data(self,data):
            if self.active:assert not data.strip(), 'External script swallowed a following HTML tag'
    for name in ('index.html','login.html'):
        parser=Scripts();parser.feed((Path('gold_observatory/static')/name).read_text(encoding='utf-8'))
        assert parser.active is None
        assert any(s and s.startswith('/static/runtime-status.js?') for s in parser.sources)
