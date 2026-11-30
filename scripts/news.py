import json
import re
import datetime
import urllib.request

from urllib.parse import urljoin
from html.parser import HTMLParser
from pathlib import Path


class Parser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.links = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)

        if tag == 'a' and re.search(
            r'/article/\d+', a.get('href', '')
        ):
            self.current = {
                'url': a['href'],
                'text': [],
                'image': ''
            }

        if tag == 'img' and self.current is not None:
            self.current['image'] = (
                a.get('data-src') or a.get('src', '')
            )

    def handle_data(self, data):
        if self.current is not None and data.strip():
            self.current['text'].append(data.strip())

    def handle_endtag(self, tag):
        if tag == 'a' and self.current is not None:
            self.links.append(self.current)
            self.current = None


def fetch(url):

    request = urllib.request.Request(
        url,
        headers={'User-Agent': 'ImperialNews/1.0'}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode('utf-8', 'replace')


def parse(html, base, region):

    parser = Parser()
    parser.feed(html)
    items = []

    for article in parser.links:

        text = ' '.join(article['text'])

        date = re.search(
            r'(\d{2})/(\d{2})/(\d{4})', text
        )

        if not date:
            continue

        title = text[date.end():].strip()

        title = re.sub(
            r'^(Collaboration|Announcement|Patch Note|'
            r'Colaboraciones|Anuncios|Notas del Parche)\s*',
            '',
            title,
            flags=re.I
        ).strip()

        if not title:
            continue

        url = urljoin(base, article['url'])

        image = (
            urljoin(base, article['image'])
            if article['image'] else ''
        )

        article_id = re.search(r'/article/(\d+)', url)

        if not article_id:
            continue

        if re.search(r'booyah pass|pase booyah', title, re.I):
            category = 'Pase Booyah'

        elif re.search(r'agenda semanal|weekly agenda', title, re.I):
            category = 'Agenda semanal'

        elif re.search(r'evento|event', title, re.I):
            category = 'Eventos'

        elif re.search(r'actualización|update|patch', title, re.I):
            category = 'Actualizaciones'

        elif re.search(r'colaboración|collaboration', title, re.I):
            category = 'Colaboraciones'

        elif re.search(r'recarga|top.up|diamantes', title, re.I):
            category = 'Recargas y promociones'

        else:
            category = 'Noticias'

        items.append({
            'id': 'official-' + article_id[1],
            'title': title,
            'date': f'{date[3]}-{date[2]}-{date[1]}',
            'category': category,
            'body': (
                'ELPATRÓN16G informa sobre una nueva '
                'publicación oficial de Garena. '
                'Consulta las condiciones y disponibilidad '
                'del contenido en tu región.'
            ),
            'source': url,
            'image': image,
            'region': region
        })

    return items


def main():

    items = []
    failures = []

    output = Path('public/imperial-feed.json')

    # Crear automáticamente la carpeta.
    output.parent.mkdir(parents=True, exist_ok=True)

    sources = [
        ('es', 'Español'),
        ('en', 'Global · inglés')
    ]

    for language, region in sources:

        url = f'https://ff.garena.com/{language}/news/'

        try:

            print(f'Consultando noticias: {region}')

            results = parse(fetch(url), url, region)

            items.extend(results)

            print(f'Noticias encontradas: {len(results)}')

        except Exception as error:

            failures.append(str(error))

            print(f'Error en {region}: {error}')

    if not items:

        raise SystemExit(
            'No se encontraron noticias. '
            'Se conserva el archivo anterior. '
            + str(failures)
        )

    unique = {}

    for item in items:
        unique.setdefault(item['id'], item)

    feed = {
        'updated': datetime.datetime.now(
            datetime.timezone.utc
        ).isoformat(),

        'items': sorted(
            unique.values(),
            key=lambda item: item['date'],
            reverse=True
        )
    }

    temporary = output.with_suffix('.tmp')

    temporary.write_text(
        json.dumps(
            feed,
            ensure_ascii=False,
            indent=2
        ),
        encoding='utf-8'
    )

    temporary.replace(output)

    print('========================================')
    print('IMPERIAL NEWS')
    print('Sincronización completada')
    print(f'Noticias procesadas: {len(unique)}')
    print(f'Archivo generado: {output}')
    print('========================================')


if __name__ == '__main__':
    main()
