import json,re,datetime,urllib.request
from urllib.parse import urljoin
from html.parser import HTMLParser
from pathlib import Path
class Parser(HTMLParser):
 def __init__(self): super().__init__(); self.links=[]; self.current=None
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='a' and re.search(r'/article/\d+',a.get('href','')): self.current={'url':a['href'],'text':[],'image':''}
  if tag=='img' and self.current is not None: self.current['image']=a.get('data-src') or a.get('src','')
 def handle_data(self,data):
  if self.current is not None and data.strip(): self.current['text'].append(data.strip())
 def handle_endtag(self,tag):
  if tag=='a' and self.current is not None: self.links.append(self.current); self.current=None

def fetch(url):
 with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'ImperialNews/1.0'}),timeout=30) as r: return r.read().decode('utf-8','replace')
def parse(html,base,region):
 p=Parser();p.feed(html);out=[]
 for a in p.links:
  text=' '.join(a['text']); m=re.search(r'(\d{2})/(\d{2})/(\d{4})',text)
  if not m: continue
  title=text[m.end():].strip(); title=re.sub(r'^(Collaboration|Announcement|Patch Note|Colaboraciones|Anuncios|Notas del Parche)\s*','',title,flags=re.I).strip()
  if not title: continue
  url=urljoin(base,a['url']); image=urljoin(base,a['image']) if a['image'] else ''
  cat='Pase Booyah' if re.search(r'booyah pass|pase booyah',title,re.I) else 'Agenda semanal' if re.search(r'agenda semanal|weekly agenda',title,re.I) else 'Noticias'
  out.append(dict(id='official-'+re.search(r'/article/(\d+)',url)[1],title=title,date=f'{m[3]}-{m[2]}-{m[1]}',category=cat,body='La dirección de Imperial Universe comparte este anuncio de Garena. Consulta las condiciones y disponibilidad en tu región antes de participar.',source=url,image=image,region=region))
 return out
if __name__=='__main__':
 items=[]; failures=[]
 for lang,region in [('es','Español'),('en','Global · inglés')]:
  url=f'https://ff.garena.com/{lang}/news/'
  try: items.extend(parse(fetch(url),url,region))
  except Exception as e: failures.append(str(e))
 if not items: raise SystemExit('Sin noticias extraídas; se conserva el archivo anterior. '+str(failures))
 unique={}
 for item in items: unique.setdefault(item['id'],item)
 Path('public/imperial-feed.json').write_text(json.dumps({'updated':datetime.datetime.now(datetime.timezone.utc).isoformat(),'items':sorted(unique.values(),key=lambda x:x['date'],reverse=True)},ensure_ascii=False),encoding='utf-8')
