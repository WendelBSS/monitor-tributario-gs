import json, re, html, hashlib, sys
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse
import requests
import urllib3
   urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'dados/noticias.json'
SOURCES={
 'Receita Federal':'https://www.gov.br/receitafederal/pt-br/acesso-a-informacao/acoes-e-programas/reforma-tributaria-do-consumo/ultimas-noticias',
 'Portal NF-e':'https://www.nfe.fazenda.gov.br/portal/listaConteudo.aspx?tipoConteudo=04BIflQt1aY='
}response=requests.get(url,timeout=35,headers={'User-Agent':'Mozilla/5.0'},verify=False);response.raise_for_status()
def collect(name,url):
 response=requests.get(url,timeout=35,headers={'User-Agent':'Mozilla/5.0'});response.raise_for_status()
 soup=BeautifulSoup(response.content,'html.parser'); output=[]
 if name=='Receita Federal':
  for a in soup.select('a[href]'):
   title=' '.join(a.get_text(' ',strip=True).split());link=urljoin(url,a['href'])
   if '/receitafederal/' not in urlparse(link).path or '/noticias/' not in urlparse(link).path or len(title)<25:continue
   if not any(k in title.lower() for k in ['tribut','reforma','ibs','cbs','simples','cofins','crédito','fiscal']):continue
   output.append((title,link))
 else:
  text=soup.get_text(' ',strip=True)
  for match in re.finditer(r'Nota Técnica\s+\d{4}\.\d{3}\s+v[^-]{1,30}-\s*Publicada em\s*\d{2}/\d{2}/\d{4}',text,re.I):
   output.append((' '.join(match.group().split()),url))
 if not output:raise ValueError('Nenhuma notícia extraída; conferir estrutura do site')
 return [{'id':hashlib.sha256((title+link).encode()).hexdigest()[:20],'titulo':title,'url':link,'fonte':name,'detectado_em':datetime.now(timezone.utc).isoformat(timespec='seconds')} for title,link in output]
def main():
 old=json.loads(DATA.read_text(encoding='utf-8')) if DATA.exists() else {'noticias':[]}
 records={x['id']:x for x in old.get('noticias',[])};errors=[];ok=[]
 for name,url in SOURCES.items():
  try:
   for item in collect(name,url):records.setdefault(item['id'],item)
   ok.append(name)
  except Exception as e:errors.append(f'{name}: {e}')
 if not ok:sys.exit('Falha de coleta: '+'; '.join(errors))
 items=sorted(records.values(),key=lambda x:x['detectado_em'],reverse=True)[:300]
 stamp=datetime.now(timezone.utc).isoformat(timespec='seconds')
 DATA.parent.mkdir(exist_ok=True);DATA.write_text(json.dumps({'ultima_consulta_utc':stamp,'fontes_ok':ok,'falhas':errors,'noticias':items},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 cards=''.join('<article><small>'+html.escape(x['fonte'])+' | '+html.escape(x['detectado_em'][:10])+'</small><h2><a target="_blank" rel="noopener noreferrer" href="'+html.escape(x['url'],quote=True)+'">'+html.escape(x['titulo'])+'</a></h2></article>' for x in items[:100])
 page='<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Novidades tributárias</title><style>body{font:16px system-ui;background:#f1f5f9;color:#172033;margin:0}header{background:#101c35;color:white;padding:24px}main{max-width:1000px;margin:24px auto;padding:0 16px}article,.info{background:white;padding:18px;margin:12px 0;border:1px solid #dbe3ed;border-radius:12px}a{color:#1454a3}header a{color:#bfdbfe}small{color:#52637b}</style><header><h1>Novidades tributárias | GS</h1><a href="./index.html">Voltar ao dashboard</a></header><main><div class="info">Triagem automática. Confirme vigência e aplicação no ato oficial.<p>Última consulta UTC: '+html.escape(stamp)+'</p><p>Falhas: '+html.escape('; '.join(errors) or 'nenhuma')+'</p></div>'+cards+'</main></html>'
 (ROOT/'novidades.html').write_text(page,encoding='utf-8')
 print('Fontes OK:',ok,'Itens:',len(items),'Falhas:',errors)
if __name__=='__main__':main()
