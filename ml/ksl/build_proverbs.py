"""Kazakh proverbs and fairy tales in Kazakh Sign Language from SURDO.KZ
(playlists «Қазақ мақал-мәтелдер ым тілінде» and «Қазақ ертегілер ым тілінде»
on youtube.com/user/surdoKazakhstan). Videos stay on YouTube (embedded).
Each proverb gets a Russian translation and links to the words of our SURDO.KZ
dictionary it contains, so a learner can open the single signs.
Output: frontend/public/research/ksl/proverbs.json
  ml/rsl/.venv/bin/python ml/ksl/build_proverbs.py
"""
from __future__ import annotations
import json, re, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
YTDLP = str(ROOT / 'ml/rsl/.venv/bin/yt-dlp')
CATALOG = ROOT / 'frontend/public/research/ksl/surdo-catalog.json'
OUT = ROOT / 'frontend/public/research/ksl/proverbs.json'
CHANNEL = 'https://www.youtube.com/user/surdoKazakhstan'
PROVERBS = 'PLMNYxpfNIsWzRfOkYRrrAKGuctZegKtHx'
TALES = 'PLMNYxpfNIsWwDcOZmAUchHWOKp-DLypfC'

# Russian meaning of every proverb (keyed by the video title, spaces collapsed).
RU = {
    'Адамды екі нәрсе қартайтпайды, бірі жақсы мінез, екіншісі жақсы сөз': 'Две вещи не дают человеку стареть: добрый нрав и доброе слово.',
    'Арақ шараптан ақыл да, пайда да абыройда, қайырымды мінез құлықта, адамгершілік те күтпе!': 'Не жди от водки и вина ни ума, ни пользы, ни чести, ни доброго нрава, ни человечности!',
    'Ананың сүті — бал, Баланың тілі — бал': 'Молоко матери — мёд, речь ребёнка — мёд.',
    'Ананың ойы ұяда, Баланың ойы қияда': 'Мысли матери — о гнезде, мысли ребёнка — о дальних вершинах.',
    'Ананың ізін қыз басар, Атаның ізін ұл басар': 'По стопам матери идёт дочь, по стопам отца — сын.',
    'Анадан өнеге көрмеген қыз жаман, Атадан тағылым алмаған ұл жаман': 'Плоха дочь без примера матери, плох сын без науки отца.',
    'Анаға баланың алалығы жоқ': 'Для матери все дети равны.',
    'Ана сүті бой өсіреді, Ата тілі ой өсіреді': 'Молоко матери растит тело, родной язык растит ум.',
    'Ана алдында құрмет, Ата алдында қызмет': 'Матери — почтение, отцу — служение.',
    'Ана алақанының аясы, Ақ шынардың саясы': 'Ладонь матери — как тень белого платана.',
    'Ақылды ақшасыз ақ дәулетті': 'Умный и без денег богат.',
    'Ақылды адам ажарлы Адамды адам ететін бұл ақылы': 'Умный человек красив: человека человеком делает ум.',
    'Ақыл, ой, білім әр адамның сәулеті': 'Ум, мысль и знания — украшение каждого человека.',
    'Ақыл -- алланың сыйлығы': 'Ум — дар Всевышнего.',
    'Ата қоныс - алтын мекен': 'Земля предков — золотое место.',
    'Байлық нағыз дұшпан': 'Богатство — настоящий враг.',
    'Бақ пен дәулет көшпелі': 'Счастье и богатство непостоянны.',
    'Балалы үй - базар, Баласыз үй - мазар': 'Дом с детьми — базар, дом без детей — могила.',
    'Батыр туса - ел ырысы, Жаңбыр жауса - жер ырысы': 'Родится батыр — счастье народу, пойдёт дождь — счастье земле.',
    'Бейнет қыл да, зейнет қыл': 'Сначала потрудись, потом и отдохнёшь.',
    'Билік, байлық, даналық бір өзіңе байланысты': 'Власть, богатство и мудрость зависят только от тебя.',
    'Білікті адамның сөзі таза гүл': 'Слово знающего человека — чистый цветок.',
    'Әлсіз адам сүріншек, Ақылсыз адам еріншек': 'Слабый спотыкается, глупый ленится.',
    'Әркімнің өз жері - жұмақ': 'Каждому своя земля — рай.',
    'Жайсақ жан қартаймайды': 'Добрая душа не стареет.',
    'Жүрек кімді қаласа сол сұлу': 'Кого выберет сердце, тот и красив.',
    'Қонақ келмеген үй - мола': 'Дом, куда не приходят гости, — могила.',
    'Мүлде ішпейтін адам -- нағыз қадірлі адам': 'Совсем непьющий человек — по-настоящему уважаемый человек.',
    'Сүйген адамға жаның жол табады': 'К любимому человеку душа найдёт дорогу.',
    'Сұлу әйелдің үш түрі болады: беті сұлу, жаны сұлу. Бұлардың ең сұлуы бұл - жаны сұлу әйел': 'Женщина бывает красива лицом и красива душой. Прекраснее всех — женщина с красивой душой.',
    'Туған үйдің түтіні жылы, Туған ананың күтімі жылы': 'Дым родного дома тёплый, забота родной матери тёплая.',
    'Үй баласымен базарлы, қонағымен ажарлы': 'Дом весел детьми и красив гостями.',
}
TALES_RU = {'Екі дос': 'Два друга', 'Жерұйық': 'Жеруйык — земля счастья', 'Ай мен Күн': 'Луна и Солнце', 'Қонақасы': 'Угощение для гостя'}


def flat(pl):
    r = subprocess.run([YTDLP, '--flat-playlist', '-j', f'https://www.youtube.com/playlist?list={pl}'],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return [json.loads(l) for l in r.stdout.splitlines() if l.strip()]


def clean(t):
    return re.sub(r'\s+', ' ', t.replace('\xa0', ' ')).strip()


def norm(t):
    return re.sub(r'[^\w]', '', t.lower())


# Case, possessive and plural endings a dictionary word may carry in a proverb
# (ана → ананың, үй → үйдің). Anything else is a different word (қыз ≠ қызмет).
ENDINGS = {'', 'ның', 'нің', 'дың', 'дің', 'тың', 'тің', 'ың', 'ің', 'ы', 'і', 'сы', 'сі', 'ға', 'ге', 'қа', 'ке', 'на',
           'не', 'а', 'е', 'да', 'де', 'та', 'те', 'дан', 'ден', 'нан', 'нен', 'тан', 'тен', 'ды', 'ді', 'ны', 'ні', 'ты',
           'ті', 'лар', 'лер', 'дар', 'дер', 'тар', 'тер', 'мен', 'бен', 'пен', 'ымен', 'імен', 'сымен', 'сімен', 'лы', 'лі',
           'сыз', 'сіз', 'ңыз', 'ңіз'}
NOT_THE_WORD = {'жылы'}  # «тёплый», not «год» + ending


def signs(text, entries):
    """Dictionary words found in the proverb: the token is a single-word label
    plus a Kazakh ending."""
    words = [(norm(e['label']), e) for e in entries if ' ' not in e['label'].strip() and len(norm(e['label'])) >= 2]
    out, seen = [], set()
    for tok in re.findall(r'\w+', text.lower()):
        if tok in NOT_THE_WORD:
            continue
        best = None
        for w, e in words:
            if tok.startswith(w) and tok[len(w):] in ENDINGS and (not best or len(w) > len(best[0])):
                best = (w, e)
        if best and best[1]['youtube'] not in seen:
            seen.add(best[1]['youtube'])
            out.append({'kk': best[1]['label'], 'youtube': best[1]['youtube']})
    return out


def main():
    entries = json.load(open(CATALOG, encoding='utf-8'))['entries']
    proverbs = []
    for d in flat(PROVERBS):
        kk = clean(d['title'])
        if kk not in RU:
            raise SystemExit(f'no translation for: {kk}')
        proverbs.append({'youtube': d['id'], 'kk': kk.replace(' -- ', ' — ').replace(' - ', ' — '), 'ru': RU[kk],
                         'duration': d.get('duration'), 'signs': signs(kk, entries)})
    tales = []
    for d in flat(TALES):
        kk = clean(d['title']).removeprefix('Сказка ').strip()
        tales.append({'youtube': d['id'], 'kk': kk, 'ru': TALES_RU[kk], 'duration': d.get('duration')})
    json.dump({'source': 'SURDO.KZ «Сурдосервер»', 'channel': CHANNEL,
               'note': 'Videos are shown through the YouTube embed; they are not re-hosted.',
               'proverbs': proverbs, 'tales': tales}, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(len(proverbs), 'proverbs;', len(tales), 'tales;', sum(len(p['signs']) for p in proverbs), 'sign links')
    for p in proverbs[:40]:
        print(p['kk'], '→', [s['kk'] for s in p['signs']])


if __name__ == '__main__':
    main()
