import json
import re
import datetime
import urllib.request
import html
import time

from urllib.parse import urljoin, urlencode
from html.parser import HTMLParser
from pathlib import Path


OUTPUT = Path('public/imperial-feed.json')
MAX_NEWS = 100
MAX_NEW_DETAILS = 30

SOURCES = [
    ('es', 'Español'),
    ('en', 'Global')
]


def clean(text):
    return re.sub(
        r'\s+', ' ', html.unescape(text or '')
    ).strip()


def fetch(url):
    request = urllib.request.Request(
        url,
        headers={
            'User-Agent': 'Mozilla/5.0 ImperialNews/2.0',
            'Accept-Language': 'es,en;q=0.8'
        }
    )

    with urllib.request.urlopen(
        request, timeout=20
    ) as response:
        return response.read().decode(
            'utf-8', 'replace'
        )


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
                a.get('data-src')
                or a.get('src', '')
            )

    def handle_data(self, data):
        if self.current is not None and data.strip():
            self.current['text'].append(data.strip())

    def handle_endtag(self, tag):
        if tag == 'a' and self.current is not None:
            self.links.append(self.current)
            self.current = None


class ArticleParser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.description = ''
        self.image = ''
        self.paragraphs = []
        self.in_paragraph = False
        self.current = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)

        if tag == 'meta':
            name = (
                a.get('property')
                or a.get('name')
                or ''
            ).lower()

            content = a.get('content', '')

            if name in (
                'og:description',
                'description'
            ):
                if len(content) > len(self.description):
                    self.description = content

            if name == 'og:image':
                self.image = content

        if tag == 'p':
            self.in_paragraph = True
            self.current = []

    def handle_data(self, data):
        if self.in_paragraph:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag == 'p' and self.in_paragraph:
            paragraph = clean(
                ' '.join(self.current)
            )

            if len(paragraph) >= 70:
                self.paragraphs.append(paragraph)

            self.in_paragraph = False


def translate(text):
    if not text:
        return text, True

    try:
        params = urlencode({
            'q': text,
            'langpair': 'en|es'
        })

        url = (
            'https://api.mymemory.translated.net/get?'
            + params
        )

        result = json.loads(fetch(url))

        if str(result.get('responseStatus')) != '200':
            return text, False

        translated = clean(
            result.get(
                'responseData', {}
            ).get('translatedText', '')
        )

        if translated:
            return translated, True

    except Exception as error:
        print('Traduccion no disponible:', error)

    return text, False


def category_for(title):

    title = title.lower()

    categories = [
        (
            'Pase Booyah',
            r'booyah pass|pase booyah'
        ),
        (
            'Agenda semanal',
            r'agenda semanal|weekly agenda'
        ),
        (
            'Recargas y promociones',
            r'recarga|top.up|diamante|diamond|promoci'
        ),
        (
            'Actualizaciones',
            r'actualizaci|update|patch|parche'
        ),
        (
            'Colaboraciones',
            r'colaboraci|collaboration|teams up|'
            r'crossover|alianza|partnership'
        ),
        (
            'Torneos y competencias',
            r'torneo|tournament|championship|'
            r'ffws|esports|competencia|finals'
        ),
        (
            'Eventos',
            r'evento|event|festival|celebraci|'
            r'campaign|campaña'
        ),
        (
            'Recompensas',
            r'recompensa|reward|regalo|gift'
        ),
        (
            'Temporadas',
            r'temporada|season|ranked|clasificatoria'
        )
    ]

    for category, pattern in categories:
        if re.search(pattern, title, re.I):
            return category

    return 'Noticias'


def parse(page, base, language, region):

    parser = Parser()
    parser.feed(page)

    items = []

    for article in parser.links:

        text = clean(' '.join(article['text']))

        date = re.search(
            r'(\d{2})/(\d{2})/(\d{4})',
            text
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

        article_id = re.search(
            r'/article/(\d+)', url
        )

        if not article_id:
            continue

        try:
            published = datetime.date(
                int(date[3]),
                int(date[2]),
                int(date[1])
            ).isoformat()

        except ValueError:
            continue

        items.append({
            'id': 'official-' + article_id[1],
            'title': title,
            'originalTitle': title,
            'date': published,
            'category': category_for(title),
            'body': '',
            'source': url,
            'image': (
                urljoin(base, article['image'])
                if article['image'] else ''
            ),
            'region': region,
            'language': language,
            'translated': False,
            'translationComplete': language == 'es',
            'detailsLoaded': False
        })

    return items


def shorten(text, limit=400):

    text = clean(text)

    while len(text.encode('utf-8')) > limit:
        text = text[:-1]

    if len(text) < limit and ' ' in text:
        return text

    return text.rsplit(' ', 1)[0] or text


def enrich(item):

    try:
        parser = ArticleParser()
        parser.feed(fetch(item['source']))

        description = ''

        for paragraph in parser.paragraphs:
            if not re.search(
                r'privacy policy|cookie policy|'
                r'politica de privacidad',
                paragraph,
                re.I
            ):
                description = paragraph
                break

        if not description:
            description = clean(
                parser.description
            )

        if description:
            item['body'] = shorten(description)
            item['detailsLoaded'] = True

        if parser.image:
            item['image'] = urljoin(
                item['source'],
                parser.image
            )

    except Exception as error:
        print('Articulo no disponible:', error)

    if item['language'] == 'en':

        title, title_ok = translate(
            shorten(item['originalTitle'])
        )

        item['title'] = title
        item['translated'] = title_ok

        body_ok = True

        if item['body']:
            item['body'], body_ok = translate(
                item['body']
            )

        item['translationComplete'] = (
            title_ok and body_ok
        )

        item['region'] = (
            'Global · traduccion automatica'
            if item['translationComplete']
            else 'Global · traduccion parcial o pendiente'
        )

    if not item['body']:
        item['body'] = (
            'Consulta el articulo oficial de Garena '
            'para conocer todos los detalles.'
        )

    item['category'] = category_for(
        item['title'] + ' ' + item['originalTitle']
    )

    return item


def previous_news():

    if not OUTPUT.exists():
        return {}

    try:
        data = json.loads(
            OUTPUT.read_text(encoding='utf-8')
        )

        return {
            item['id']: item
            for item in data.get('items', [])
            if isinstance(item, dict) and 'id' in item
        }

    except Exception as error:
        print('Error leyendo historial:', error)
        return {}


def main():

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    old = previous_news()
    discovered = {}

    for language, region in SOURCES:

        url = (
            f'https://ff.garena.com/{language}/news/'
        )

        try:
            results = parse(
                fetch(url),
                url,
                language,
                region
            )

            for item in results:
                discovered.setdefault(
                    item['id'], item
                )

            print(
                f'{region}: {len(results)} noticias'
            )

        except Exception as error:
            print(f'Error en {region}: {error}')

    if not discovered:
        raise SystemExit(
            'No se encontraron noticias nuevas. '
            'Se conserva el archivo anterior.'
        )

    merged = dict(old)
    processed = 0

    ordered = sorted(
        discovered.values(),
        key=lambda item: item['date'],
        reverse=True
    )

    for item in ordered:

        previous = old.get(item['id'])

        if previous:
            if (
                previous.get('detailsLoaded')
                and previous.get('translationComplete')
                and previous.get('source') == item['source']
                and previous.get('originalTitle') == item['originalTitle']
            ):
                continue

        if processed >= MAX_NEW_DETAILS:
            if not previous:
                item['body'] = (
                    'Consulta la publicacion oficial.'
                )
                merged[item['id']] = item

            continue

        print('Procesando:', item['title'])

        updated = enrich(item)

        if (
            previous
            and previous.get('detailsLoaded')
            and not updated.get('detailsLoaded')
        ):
            continue

        merged[item['id']] = updated

        processed += 1

        time.sleep(0.5)

    items = sorted(
        merged.values(),
        key=lambda item: item.get('date', ''),
        reverse=True
    )[:MAX_NEWS]

    feed = {
        'version': '2.0',
        'updated': datetime.datetime.now(
            datetime.timezone.utc
        ).isoformat(),
        'total': len(items),
        'items': items
    }

    temporary = OUTPUT.with_suffix('.tmp')

    temporary.write_text(
        json.dumps(
            feed,
            ensure_ascii=False,
            indent=2
        ),
        encoding='utf-8'
    )

    temporary.replace(OUTPUT)

    print('========================================')
    print('IMPERIAL NEWS 2.0')
    print('SINCRONIZACION COMPLETADA')
    print('Noticias detectadas:', len(discovered))
    print('Noticias procesadas:', processed)
    print('Noticias disponibles:', len(items))
    print('Archivo generado:', OUTPUT)
    print('========================================')


if __name__ == '__main__':
    main()
