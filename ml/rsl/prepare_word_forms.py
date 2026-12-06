"""Precompute Russian dictionary forms; this is morphology, not RSL grammar."""
from pathlib import Path
import json,pymorphy3
ROOT=Path(__file__).resolve().parents[2];dest=ROOT/'frontend/public/research/rsl/words';entries=json.loads((dest/'catalog.json').read_text());morph=pymorphy3.MorphAnalyzer();forms={}
for e in entries:
 word=e['label'].lower()
 if ' ' in word or '?' in word:continue
 parsed=morph.parse(word)[0]
 for form in parsed.lexeme:
  forms.setdefault(form.word,set()).add(e['id'])
# Ambiguities stay explicit (the client will not silently choose a meaning),
# except two principled cases: the form IS a dictionary headword («мой» → МОЙ,
# not the imperative of «мыть»), or one reading is at least twice as probable
# as every other candidate by pymorphy's frequency scores («моя» → МОЙ).
label = {e['id']: e['label'].lower().rstrip('!?') for e in entries}
for form, ids in forms.items():
 if len(ids) < 2: continue
 exact = [i for i in ids if label[i] == form]
 if len(exact) == 1:
  forms[form] = {exact[0]}; continue
 score = {}
 for p in morph.parse(form):
  score[p.normal_form] = score.get(p.normal_form, 0) + p.score
 ranked = sorted(((score.get(label[i], 0), i) for i in ids), reverse=True)
 if ranked[0][0] > 0 and ranked[0][0] >= 2 * ranked[1][0]:
  forms[form] = {ranked[0][1]}
# Everyday words whose sign is a headword under another name (same sign in RSL):
# «мама» is signed МАТЬ, «папа» is ОТЕЦ. Only fills forms that have
# no sign of their own.
# Nouns and verbs of one root are one sign in RSL (ПОМОЩЬ = ПОМОЧЬ, РАБОТА = РАБОТАТЬ).
SYNONYMS={'мама':'мать','папа':'отец','помощь':'помочь','работа':'работать','игра':'играть','сон':'спать',
 'ответ':'ответить','мысль':'думать','радоваться':'радость','благодарить':'благодарность','учёба':'учить','учиться':'учить',
 'любимый':'любить','вопрос':'спросить',
 # Everyday synonyms and diminutives signed with the same sign as a headword.
 'приветствую':'привет','прощай':'прощание',
 'мамочка':'мать','папочка':'отец','сынок':'сын','дочка':'дочь','братик':'брат','сестрёнка':'сестра','сестричка':'сестра',
 'супруг':'муж','супруга':'жена','малыш':'ребёнок','дитя':'ребёнок','мальчишка':'мальчик','девчонка':'девочка',
 'мужик':'мужчина','дама':'женщина','кот':'кошка','котёнок':'кошка','кошечка':'кошка','пёс':'собака','щенок':'собака',
 'собачка':'собака','птичка':'птица','рыбка':'рыба','мышка':'мышь','лошадка':'лошадь','зайчик':'заяц','медвежонок':'медведь',
 'жилище':'дом','кофейня':'кафе','пища':'еда','кушать':'еда','покушать':'еда','поесть':'еда','напиток':'пить',
 'огромный':'большой','крошечный':'маленький','печальный':'грустный','злиться':'злость','сердиться':'рассердиться',
 'сейчас':'теперь','жара':'жаркий','холод':'холодный',
 'покупать':'купить','продавать':'продать','отвечать':'ответить','спрашивать':'спросить','помогать':'помочь',
 'встречать':'встретить','показывать':'показать','проверять':'проверить','открывать':'открыть','закрывать':'закрыть',
 'заканчивать':'закончить','понимать':'понять','находить':'найти','забывать':'забыть','брать':'взять','давать':'дать',
 'приходить':'прийти','приносить':'принести','получать':'получить','изучать':'изучить','вспоминать':'вспомнить',
 'падать':'упасть','останавливать':'остановить','отправлять':'посылать','отправить':'посылать','разговаривать':'говорить',
 'глядеть':'смотреть','продолжать':'продолжить','отвечу':'ответить'}
by_label={e['label'].lower().rstrip('!?'):e['id'] for e in entries}
for word,target in SYNONYMS.items():
 if target not in by_label:continue
 for form in {f.word for f in morph.parse(word)[0].lexeme}|{word}:
  if form not in forms:forms[form]={by_label[target]}
# Perfective partners share the sign of their verb («сделаю» → ДЕЛАТЬ,
# «напишу» → ПИСАТЬ). Only aspect-forming prefixes, only verbs pymorphy knows,
# and never over a form that already has a sign.
ASPECT_PREFIXES=['по','с','на','вы','про']
IRREGULAR={'пойти':'идти','поехать':'ехать','увидеть':'видеть','узнать':'знать','услышать':'слышать'}
added=0
def add_lexeme(verb,target_id):
 global added
 for p in morph.parse(verb):
  if p.normal_form==verb and p.tag.POS=='INFN':
   for f in p.lexeme:
    if f.word not in forms:forms[f.word]={target_id};added+=1
   return True
 return False
for e in entries:
 word=e['label'].lower()
 if ' ' in word or '?' in word or morph.parse(word)[0].tag.POS!='INFN':continue
 for pre in ASPECT_PREFIXES:
  cand=pre+word
  if pre=='с' and word[0] in 'аеёиоуыэюя':continue
  if cand in by_label or not morph.word_is_known(cand):continue
  add_lexeme(cand,e['id'])
for verb,base in IRREGULAR.items():
 if base in by_label and verb not in by_label:add_lexeme(verb,by_label[base])
print('perfective forms',added)
(dest/'forms.json').write_text(json.dumps({f:sorted(ids) for f,ids in forms.items()},ensure_ascii=False))
print(len(entries),'entries',len(forms),'forms')

notice='Russian inflection lookup: pymorphy3 (MIT), OpenCorpora morphological dictionaries (CC BY-SA 3.0). https://github.com/no-plagiarism/pymorphy3 https://opencorpora.org/\n'
credits=dest/'ATTRIBUTION.txt'
existing=credits.read_text() if credits.exists() else ''
if notice.strip() not in existing:credits.write_text(existing+'\n'+notice)
