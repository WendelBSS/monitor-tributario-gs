import json, re, html, hashlib, sys
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse
import requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'dados/noticias.json'

SOURCES = {
    'Receita Federal': 'https://www.gov.br/receitafederal/pt-br/acesso-a-informacao/acoes-e-programas/reforma-tributaria-do-consumo/ultimas-noticias',
    'Portal NF-e': 'https://www.nfe.fazenda.gov.br/portal/listaConteudo.aspx?tipoConteudo=04BIflQt1aY=',
    'CONFAZ': 'https://www.confaz.fazenda.gov.br/legislacao/convenios',
    'SEFAZ-RJ': 'https://www.fazenda.rj.gov.br/',
    'SEFAZ-ES': 'https://sefaz.es.gov.br/Noticias'
}

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7',
}

def classificar_tag(titulo):
    t = titulo.lower()
    if any(k in t for k in ['ibs', 'cbs', 'reforma', 'lc 214', 'split payment', 'imposto seletivo', 'dere']):
        return 'Reforma Tributária'
    if any(k in t for k in ['ncm', 'tipi', 'gecex', 'camex']):
        return 'NCM/TIPI'
    if any(k in t for k in ['icms', 'convênio', 'convenio', 'ajuste sinief', 'sinief', 'icms-st', 'substituição tributária', 'difal']):
        return 'ICMS/CONFAZ'
    if any(k in t for k in ['nota técnica', 'nota tecnica', 'nf-e', 'nfe', 'ct-e', 'cte', 'sped', 'efd', 'nfs-e']):
        return 'NF-e / Doc. Fiscal'
    return 'Geral'

def collect(name, url):
    response = requests.get(url, timeout=40, headers=HEADERS, verify=False)
    response.raise_for_status()
    soup = BeautifulSoup(response.content, 'html.parser')
    output = []

    if name == 'Receita Federal':
        for a in soup.select('a[href]'):
            title = ' '.join(a.get_text(' ', strip=True).split())
            link = urljoin(url, a['href'])
            if '/receitafederal/' not in urlparse(link).path or '/noticias/' not in urlparse(link).path or len(title) < 25:
                continue
            if not any(k in title.lower() for k in ['tribut', 'reforma', 'ibs', 'cbs', 'simples', 'cofins', 'crédito', 'fiscal']):
                continue
            output.append((title, link))

    elif name == 'Portal NF-e':
        text = soup.get_text(' ', strip=True)
        for match in re.finditer(r'Nota Técnica\s+\d{4}\.\d{3}\s+v[^-]{1,30}-\s*Publicada em\s*\d{2}/\d{2}/\d{4}', text, re.I):
            output.append((' '.join(match.group().split()), url))

    elif name == 'CONFAZ':
        for a in soup.select('a[href]'):
            title = ' '.join(a.get_text(' ', strip=True).split())
            link = urljoin(url, a['href'])
            href_low = link.lower()
            t_low = title.lower()
            if any(k in t_low for k in ['convênio', 'convenio', 'ajuste sinief', 'ato cotepe', 'protocolo']) or \
               ('/legislacao/convenios/' in href_low or '/legislacao/ajustes/' in href_low):
                if len(title) >= 8:
                    output.append((title, link))

    elif name == 'SEFAZ-RJ':
        for a in soup.select('a[href]'):
            title = ' '.join(a.get_text(' ', strip=True).split())
            link = urljoin(url, a['href'])
            if len(title) < 20:
                continue
            t_low = title.lower()
            if any(k in t_low for k in ['icms', 'nf-e', 'nfe', 'reforma', 'ibs', 'cbs', 'tribut', 'resolução', 'resolucao', 'decreto', 'portaria', 'sped', 'fiscal', 'fazenda', 'sefaz', 'nota']):
                output.append((title, link))

    elif name == 'SEFAZ-ES':
        for a in soup.select('a[href]'):
            title = ' '.join(a.get_text(' ', strip=True).split())
            link = urljoin(url, a['href'])
            if 'sefaz.es.gov.br' not in urlparse(link).netloc or len(title) < 25:
                continue
            if not any(k in title.lower() for k in ['icms', 'nf-e', 'nfe', 'reforma', 'ibs', 'cbs', 'tribut', 'decreto', 'portaria', 'sped', 'fiscal', 'st ']):
                continue
            output.append((title, link))

    if not output:
        raise ValueError(f'Nenhuma notícia extraída (HTTP {response.status_code}, {len(response.content)} bytes)')

    stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
    seen = set()
    items = []
    for title, link in output:
        item_id = hashlib.sha256((title + link).encode()).hexdigest()[:20]
        if item_id in seen:
            continue
        seen.add(item_id)
        items.append({
            'id': item_id,
            'titulo': title,
            'url': link,
            'fonte': name,
            'tag': classificar_tag(title),
            'detectado_em': stamp
        })
    return items

def main():
    old = json.loads(DATA.read_text(encoding='utf-8')) if DATA.exists() else {'noticias': []}
    records = {x['id']: x for x in old.get('noticias', [])}
    errors = []
    ok = []

    for name, url in SOURCES.items():
        try:
            for item in collect(name, url):
                records.setdefault(item['id'], item)
            ok.append(name)
        except Exception as e:
            errors.append(f'{name}: {e}')

    if not ok:
        sys.exit('Falha de coleta: ' + '; '.join(errors))

    items = sorted(records.values(), key=lambda x: x['detectado_em'], reverse=True)[:300]
    stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
    DATA.parent.mkdir(exist_ok=True)
    DATA.write_text(
        json.dumps({
            'ultima_consulta_utc': stamp,
            'fontes_ok': ok,
            'falhas': errors,
            'noticias': items
        }, ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8'
    )

    cards = ''.join(
        '<article>'
        '<small>' + html.escape(x['fonte']) + ' | ' + html.escape(x['detectado_em'][:10]) +
        (' | <strong>' + html.escape(x.get('tag', 'Geral')) + '</strong>') +
        '</small>'
        '<h2><a target="_blank" rel="noopener noreferrer" href="' + html.escape(x['url'], quote=True) + '">' +
        html.escape(x['titulo']) + '</a></h2>'
        '</article>'
        for x in items[:100]
    )

    page = (
        '<!doctype html><html lang="pt-BR"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Novidades tributárias</title>'
        '<style>'
        'body{font:16px system-ui;background:#f1f5f9;color:#172033;margin:0}'
        'header{background:#101c35;color:white;padding:24px}'
        'main{max-width:1000px;margin:24px auto;padding:0 16px}'
        'article,.info{background:white;padding:18px;margin:12px 0;border:1px solid #dbe3ed;border-radius:12px}'
        'a{color:#1454a3}header a{color:#bfdbfe}small{color:#52637b}'
        'small strong{color:#0f766e}'
        '</style>'
        '<header><h1>Novidades tributárias | GS</h1><a href="./index.html">Voltar ao dashboard</a></header>'
        '<main><div class="info">Triagem automática. Confirme vigência e aplicação no ato oficial.'
        '<p>Última consulta UTC: ' + html.escape(stamp) + '</p>'
        '<p>Fontes OK: ' + html.escape(', '.join(ok)) + '</p>'
        '<p>Falhas: ' + html.escape('; '.join(errors) or 'nenhuma') + '</p></div>' +
        cards + '</main></html>'
    )
    (ROOT / 'novidades.html').write_text(page, encoding='utf-8')
    print('Fontes OK:', ok, 'Itens:', len(items), 'Falhas:', errors)

if __name__ == '__main__':
    main()
