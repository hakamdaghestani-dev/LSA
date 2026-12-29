"""Laedt Karten- und Luftbildkacheln rund um die LSA-Standorte (Stadt Hannover) nach tiles/."""
import json, math, os, sqlite3, struct, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pyproj import Transformer

KARTE = 'https://sgx.geodatenzentrum.de/wmts_basemapde/tile/1.0.0/de_basemapde_web_raster_farbe/default/GLOBAL_WEBMERCATOR/{z}/{y}/{x}.png'
LUFT = ('https://opendata.lgln.niedersachsen.de/doorman/noauth/dop_wms?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetMap'
        '&LAYERS=ni_dop20&STYLES=&FORMAT=image/jpeg&SRS=EPSG:3857&WIDTH=256&HEIGHT=256&BBOX={bbox}')
HALB = 20037508.342789244
MAX_BYTES = 800 * 1024 * 1024


def standorte():
    db = sqlite3.connect('data.gpkg')
    for tabelle, spalte, srs in db.execute('select table_name,column_name,srs_id from gpkg_geometry_columns').fetchall():
        tr = Transformer.from_crs(srs, 4326, always_xy=True)
        for (g,) in db.execute(f'select "{spalte}" from "{tabelle}" where "{spalte}" is not null'):
            off = 8 + [0, 32, 48, 48, 64][(g[3] >> 1) & 7]
            e = '<' if g[off] == 1 else '>'
            p = off + 5
            if struct.unpack(e + 'I', g[off + 1:p])[0] % 1000 == 4:  # MultiPoint
                p += 9
            yield tr.transform(*struct.unpack(e + 'dd', g[p:p + 16]))


def kacheln(punkte, z, radius):
    n, menge = 2 ** z, set()
    for lon, lat in punkte:
        r = radius / (40075016 * math.cos(math.radians(lat)) / n)
        x = (lon + 180) / 360 * n
        y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
        for i in range(int(x - r), int(x + r) + 1):
            for j in range(int(y - r), int(y + r) + 1):
                menge.add((z, i, j))
    return menge


def laden(auftrag):
    art, (z, x, y) = auftrag
    ziel = f'tiles/{art}/{z}/{x}/{y}.{"png" if art == "karte" else "jpg"}'
    if os.path.exists(ziel):
        return ziel, os.path.getsize(ziel)
    if art == 'karte':
        url = KARTE.format(z=z, x=x, y=y)
    else:
        s = 2 * HALB / 2 ** z
        url = LUFT.format(bbox=f'{-HALB + x * s},{HALB - (y + 1) * s},{-HALB + (x + 1) * s},{HALB - y * s}')
    for versuch in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'LSA-Hannover-App'})
            with urllib.request.urlopen(req, timeout=60) as r:
                if not r.headers.get_content_type().startswith('image/'):
                    raise ValueError(r.read(200))
                daten = r.read()
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            with open(ziel, 'wb') as f:
                f.write(daten)
            return ziel, len(daten)
        except Exception as fehler:
            letzter = fehler
            time.sleep(2 * (versuch + 1))
    print('FEHLER', url, letzter)
    return None, 0


punkte = list(standorte())
auftraege = []
for z in range(10, 18):
    for k in sorted(kacheln(punkte, z, 700)):
        auftraege += [('karte', k), ('luftbild', k)]
auftraege += [('luftbild', k) for k in sorted(kacheln(punkte, 18, 100))]
print(len(punkte), 'Standorte,', len(auftraege), 'Kacheln')

liste, summe, fehlend = [], 0, 0
with ThreadPoolExecutor(4) as pool:
    for start in range(0, len(auftraege), 500):
        for ziel, groesse in pool.map(laden, auftraege[start:start + 500]):
            if ziel:
                liste.append(ziel[len('tiles/'):].rsplit('.', 1)[0])
                summe += groesse
            else:
                fehlend += 1
        print(f'{len(liste)} Kacheln, {summe / 1e6:.0f} MB', flush=True)
        if summe > MAX_BYTES:
            sys.exit('Abbruch: zu gross fuer GitHub Pages')
        if fehlend > 0.02 * len(auftraege) or (start == 0 and fehlend > 100):
            sys.exit('Abbruch: zu viele Fehler')

with open('tiles/index.json', 'w') as f:
    json.dump(sorted(liste), f, separators=(',', ':'))
