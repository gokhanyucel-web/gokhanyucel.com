#!/usr/bin/env python3
"""Substack yazılarını çeker: https://gokhanyucel.substack.com/feed -> data/yazilar.json
build.sh her derlemede çalıştırır. İnternet yoksa ya da akış bozuksa eski data/yazilar.json olduğu gibi kalır.
Akış son 20 yazıyı verir. Yazının metni temizlenip `b` alanına konur: sitede okunur, altta Substack bağlantısı."""
import os, re, json, html, urllib.request, xml.etree.ElementTree as ET
from html.parser import HTMLParser
from email.utils import parsedate_to_datetime

FEED = 'https://gokhanyucel.substack.com/feed'
import sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# yerelde data/yazilar.json; GitHub'daki haftalık iş (yayin/.github/workflows/yazilar.yml) yolu argümanla verir
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'data', 'yazilar.json')
AY = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık']
NS = {'content': 'http://purl.org/rss/1.0/modules/content/'}

def temiz(s):
    # Substack açıklamaları iki kat kaçışlı geliyor (&amp;#351;); iki kez çöz, etiketleri at
    s = html.unescape(html.unescape(s or ''))
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', s)).strip()

class Bloklar(HTMLParser):
    """Substack yazı HTML'inden sitede gösterilecek güvenli bloklar: [tür, html]. Türler: p, h, q, li, img, cap.
    Satır içinde yalnız em/strong/br ve http(s) bağlantıları kalır; abone ol kutuları ve düğmeler atlanır."""
    BLOK = {'p': 'p', 'h1': 'h', 'h2': 'h', 'h3': 'h', 'h4': 'h', 'li': 'li', 'figcaption': 'cap'}
    ATLA = ('subscription-widget', 'subscribe', 'button-wrapper', 'footnote', 'embedded-post', 'poll')
    def __init__(s):
        super().__init__(convert_charrefs=True); s.out = []; s.cur = None; s.tip = None; s.q = 0; s.atla = []; s.yigin = []
    def handle_starttag(s, tag, attrs):
        a = dict(attrs); cls = a.get('class') or ''
        if s.atla:
            if tag not in ('br', 'img', 'source', 'hr'): s.atla.append(tag)
            return
        if any(k in cls for k in s.ATLA):
            if tag not in ('br', 'img', 'source', 'hr'): s.atla.append(tag)
            return
        if tag == 'blockquote': s.q += 1; return
        if tag in s.BLOK:
            s.kapat(); s.cur = []; s.tip = 'q' if s.q and tag == 'p' else s.BLOK[tag]; return
        if tag == 'img':
            src = a.get('src') or ''
            if src.startswith('https://substackcdn.com/') or src.startswith('https://substack-post-media.'):
                s.kapat(); s.out.append(['img', html.escape(src, quote=True)])
            return
        if s.cur is None: return
        if tag in ('em', 'i'): s.cur.append('<em>'); s.yigin.append('</em>')
        elif tag in ('strong', 'b'): s.cur.append('<strong>'); s.yigin.append('</strong>')
        elif tag == 'br': s.cur.append('<br>')
        elif tag == 'a' and re.match(r'https?://', a.get('href') or ''):
            s.cur.append('<a href="%s" target="_blank" rel="noopener">' % html.escape(a['href'], quote=True)); s.yigin.append('</a>')
        elif tag != 'br': s.yigin.append('')
    def handle_endtag(s, tag):
        if s.atla:
            s.atla.pop(); return
        if tag == 'blockquote': s.q = max(0, s.q - 1); return
        if tag in s.BLOK: s.kapat(); return
        if s.cur is not None and tag in ('em', 'i', 'strong', 'b', 'a', 'span', 'code', 's', 'u', 'sup', 'sub') and s.yigin:
            s.cur.append(s.yigin.pop())
    def handle_data(s, d):
        if s.atla or s.cur is None: return
        s.cur.append(html.escape(d, quote=False))
    def kapat(s):
        if s.cur is not None:
            t = ''.join(s.cur + s.yigin[::-1]).strip(); s.yigin = []
            if re.sub(r'<[^>]+>|\s', '', t): s.out.append([s.tip, t])
        s.cur = None

def bloklar(h):
    b = Bloklar(); b.feed(h or ''); b.kapat(); return b.out

def main():
    try:
        req = urllib.request.Request(FEED, headers={'User-Agent': 'kirk-yama-build'})
        raw = urllib.request.urlopen(req, timeout=20).read()
        ch = ET.fromstring(raw).find('channel')
        out = []
        for it in ch.findall('item'):
            dt = parsedate_to_datetime(it.findtext('pubDate'))
            govde = it.findtext('content:encoded', namespaces=NS)
            metin = temiz(govde)
            slug = it.findtext('link').rstrip('/').split('/')[-1]
            out.append(dict(k='y-' + re.sub(r'[^a-z0-9-]', '', slug)[:40], t=temiz(it.findtext('title')),
                            d=temiz(it.findtext('description')), u=it.findtext('link'),
                            tarih=f'{dt.day} {AY[dt.month - 1]} {dt.year}', iso=dt.date().isoformat(),
                            dk=max(1, round(len(metin.split()) / 200)),  # okuma süresi, dakika
                            b=bloklar(govde)))  # sitede okumak için temizlenmiş metin
        if not out:
            raise ValueError('akışta yazı yok')
        json.dump(out, open(OUT, 'w'), ensure_ascii=False, indent=1)
        print('Substack:', len(out), 'yazı')
    except Exception as e:
        n = len(json.load(open(OUT))) if os.path.exists(OUT) else 0
        print('Substack çekilemedi (' + str(e)[:80] + '); eski liste kullanılıyor:', n, 'yazı')

if __name__ == '__main__':
    main()
