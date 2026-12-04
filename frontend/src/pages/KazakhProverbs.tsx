import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, ArrowRight, BookOpen, Check, RotateCcw, X } from "lucide-react";
import { at } from "../i18n/automation";
import { useLanguage } from "../i18n";
import { shuffle } from "../sign/activities";
import { KslClip } from "./KazakhTeacher";
import "./sign-workspace.css";
import "./sign-vocabulary.css";
import "./fingerspell.css";
import "./course.css";

/** Kazakh proverbs and fairy tales in Kazakh Sign Language (SURDO.KZ,
 * YouTube embeds). Built by ml/ksl/build_proverbs.py. */
type Sign = { kk: string; youtube: string };
export type Proverb = { youtube: string; kk: string; ru: string; duration?: number; signs: Sign[] };
export type Tale = { youtube: string; kk: string; ru: string; duration?: number };
type Data = { channel: string; proverbs: Proverb[]; tales: Tale[] };

let loading: Promise<Data> | null = null;
export function useProverbs() {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    loading ??= fetch("/research/ksl/proverbs.json").then((r) => {
      if (!r.ok) throw new Error(String(r.status));
      return r.json();
    });
    loading.then(setData, () => setError(true));
  }, []);
  return { data, error };
}

const minutes = (s?: number) => (s ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}` : "");

/** The «Пословицы и сказки» tab of the course practice card. */
export function ProverbsTab() {
  const { data } = useProverbs();
  const { language } = useLanguage();
  if (!data) return null;
  return (
    <>
      <p className="ksl-practice-note">
        {at("Уровень B1. Казахские пословицы на ҚЖЯ от SURDO.KZ: смотрим, читаем перевод, разбираем отдельные жесты.", "Level B1. Kazakh proverbs in sign language from SURDO.KZ.", "B1 деңгейі. SURDO.KZ-тің ым тіліндегі мақал-мәтелдері: қараймыз, аудармасын оқимыз, ымдарды талдаймыз.")}
      </p>
      <div className="ksl-phrase-chips">
        {data.proverbs.slice(0, 8).map((p) => (
          <Link key={p.youtube} to={`/course/kz/proverbs?p=${p.youtube}`}>
            <strong>{p.kk}</strong>
            {language !== "kk" && <small>{p.ru}</small>}
          </Link>
        ))}
      </div>
      <Link className="button primary ksl-practice-go" to="/course/kz/proverbs">
        {at(`Все ${data.proverbs.length} пословиц`, `All ${data.proverbs.length} proverbs`, `Барлық ${data.proverbs.length} мақал`)} <ArrowRight size={16} />
      </Link>
    </>
  );
}

export function KazakhProverbsPage() {
  const { data, error } = useProverbs();
  const { language } = useLanguage();
  const showRu = language !== "kk";
  const params = new URLSearchParams(window.location.search);
  const [mode, setMode] = useState<"watch" | "quiz">("watch");
  if (error) return <p className="translate-status error">{at("Не удалось загрузить пословицы.", "Could not load proverbs.", "Мақалдар жүктелмеді.")}</p>;
  if (!data) return <p>…</p>;
  const modes = [
    { id: "watch" as const, label: at("Пословицы", "Proverbs", "Мақал-мәтелдер") },
    { id: "quiz" as const, label: at("Узнай пословицу", "Recognise", "Мақалды таны") },
  ];
  return (
    <div className="sign-workspace vocab fingerspell course">
      <Link className="text-link back-link" to="/course">
        <ArrowLeft size={16} /> {at("Все уроки ҚЖЯ", "All Kazakh SL lessons", "Барлық ҚЫТ сабақтары")}
      </Link>
      <div className="page-heading">
        <div>
          <span className="eyebrow">ҚЖЯ · B1</span>
          <h1>{at("Пословицы", "Proverbs", "Мақал-мәтелдер")}</h1>
          <p>
            <BookOpen size={15} />{" "}
            {at(
              `Казахские пословицы на жестовом языке (${data.proverbs.length}). Под пословицей — жесты из словаря, которые в ней встречаются.`,
              `${data.proverbs.length} proverbs in Kazakh Sign Language.`,
              `Ым тіліндегі ${data.proverbs.length} мақал. Мақалдың астында — сөздіктегі ымдар.`,
            )}
          </p>
        </div>
      </div>
      <ol className="course-steps">
        {modes.map((m, k) => (
          <li key={m.id}>
            <button aria-current={m.id === mode ? "step" : undefined} onClick={() => setMode(m.id)}>
              <span>{k + 1}</span>
              {m.label}
            </button>
          </li>
        ))}
      </ol>
      {mode === "watch" && <ProverbWatch items={data.proverbs} showRu={showRu} first={params.get("p")} onQuiz={() => setMode("quiz")} />}
      {mode === "quiz" && <ProverbQuiz items={data.proverbs} showRu={showRu} />}
      <p className="fs-credit">
        {at("Видео: ", "Video: ", "Бейне: ")}
        <a href={data.channel} target="_blank" rel="noreferrer">SURDO.KZ «Сурдосервер»</a> · {at("официальный плеер YouTube", "official YouTube player", "YouTube ресми ойнатқышы")}
      </p>
    </div>
  );
}

function ProverbWatch({ items, showRu, first, onQuiz }: { items: Proverb[]; showRu: boolean; first: string | null; onQuiz: () => void }) {
  const [sel, setSel] = useState(() => Math.max(0, items.findIndex((p) => p.youtube === first)));
  const [sign, setSign] = useState<Sign | null>(null);
  const [replay, setReplay] = useState(0);
  const p = items[sel];
  useEffect(() => setSign(null), [sel]);
  return (
    <div className="fs-round">
      <section className="panel fs-player">
        <KslClip id={sign ? sign.youtube : p.youtube} wide={false} replay={replay} />
        <strong className="course-word ksl-proverb-text">{sign ? sign.kk : p.kk}</strong>
        {showRu && !sign && <span className="course-word-ru">{p.ru}</span>}
        <div className="fs-actions">
          <button className="button secondary" onClick={() => setReplay((r) => r + 1)}>
            <RotateCcw size={16} /> {at("Ещё раз", "Again", "Қайта")}
          </button>
          {sign && (
            <button className="button secondary" onClick={() => setSign(null)}>
              <ArrowLeft size={16} /> {at("К пословице", "Back to the proverb", "Мақалға оралу")}
            </button>
          )}
        </div>
        {p.signs.length > 0 && (
          <div className="ksl-proverb-signs">
            <small>{at("Жесты из словаря:", "Signs from the dictionary:", "Сөздіктегі ымдар:")}</small>
            {p.signs.map((s) => (
              <button key={s.youtube} aria-pressed={sign?.youtube === s.youtube} onClick={() => setSign(s)}>
                {s.kk}
              </button>
            ))}
          </div>
        )}
      </section>
      <section className="panel fs-answer">
        <h2>{at("Выберите пословицу", "Pick a proverb", "Мақалды таңдаңыз")}</h2>
        <div className="vocab-chips course-chips ksl-proverb-list">
          {items.map((x, k) => (
            <button key={x.youtube} aria-pressed={k === sel} onClick={() => setSel(k)}>
              {x.kk}
            </button>
          ))}
        </div>
        <button className="button primary" onClick={onQuiz}>
          {at("Проверить себя", "Check yourself", "Өзіңді тексер")} <ArrowRight size={16} />
        </button>
      </section>
    </div>
  );
}

function ProverbQuiz({ items, showRu }: { items: Proverb[]; showRu: boolean }) {
  const qs = useMemo(() => shuffle(items).slice(0, 6), [items]);
  const [i, setI] = useState(0);
  const [picked, setPicked] = useState<string | null>(null);
  const [score, setScore] = useState(0);
  const t = qs[i];
  const options = useMemo(() => (t ? shuffle([t, ...shuffle(items.filter((x) => x !== t)).slice(0, 3)]) : []), [t, items]);
  if (!t)
    return (
      <section className="panel fs-done">
        <h2>{at("Проверка", "Check", "Тексеру")}: {score} / {qs.length}</h2>
        <Link className="button primary" to="/course">{at("К урокам ҚЖЯ", "To Kazakh SL lessons", "ҚЫТ сабақтарына")} <ArrowRight size={16} /></Link>
      </section>
    );
  return (
    <div className="fs-round">
      <section className="panel fs-player">
        {/* the subtitles at the bottom of the video spell the proverb: cover them */}
        <div className="ksl-quiz-video">
          <KslClip id={t.youtube} wide={false} />
          <span className="ksl-mask-subtitle" aria-hidden="true" />
        </div>
      </section>
      <section className="panel fs-answer">
        <span className="eyebrow">{i + 1} / {qs.length}</span>
        <h2>{at("Какая это пословица?", "Which proverb is it?", "Бұл қай мақал?")}</h2>
        <div className="vocab-choices">
          {options.map((o) => (
            <button key={o.youtube} className={!picked ? "" : o === t ? "right" : o.youtube === picked ? "wrong" : ""} onClick={() => { if (picked) return; setPicked(o.youtube); if (o === t) setScore((s) => s + 1); }}>
              {o.kk}
              {showRu && <small className="course-word-ru">{o.ru}</small>}
            </button>
          ))}
        </div>
        {picked && (
          <>
            <p className={`vocab-feedback ${picked === t.youtube ? "ok" : "no"}`}>{picked === t.youtube ? <Check size={18} /> : <X size={18} />} {t.kk}</p>
            <button className="button primary" onClick={() => { setPicked(null); setI((n) => n + 1); }}>{at("Дальше", "Next", "Келесі")} <ArrowRight size={16} /></button>
          </>
        )}
      </section>
    </div>
  );
}

function Tales({ items, showRu, first }: { items: Tale[]; showRu: boolean; first: string | null }) {
  const [sel, setSel] = useState(() => Math.max(0, items.findIndex((t) => t.youtube === first)));
  const t = items[sel];
  return (
    <div className="fs-round">
      <section className="panel fs-player">
        <KslClip id={t.youtube} wide={false} />
        <strong className="course-word">{t.kk}</strong>
        {showRu && <span className="course-word-ru">{t.ru}</span>}
      </section>
      <section className="panel fs-answer">
        <h2>{at("Казахские сказки на жестовом языке", "Kazakh fairy tales in sign language", "Ым тіліндегі қазақ ертегілері")}</h2>
        <p>{at("Сказку показывают жестами, внизу идут казахские субтитры. Смотрите целиком и ищите знакомые жесты.", "Signed with Kazakh subtitles. Watch and spot signs you know.", "Ертегі ыммен көрсетіледі, төменде қазақша жазу бар. Таныс ымдарды іздеңіз.")}</p>
        <div className="vocab-chips course-chips">
          {items.map((x, k) => (
            <button key={x.youtube} aria-pressed={k === sel} onClick={() => setSel(k)}>
              {showRu ? `${x.kk} · ${x.ru}` : x.kk} <small>{minutes(x.duration)}</small>
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}

/** «Видеотека» on the Kazakh course page: signed fairy tales now; a place for
 * more long videos (films, stories) in sign language later. */
export function KslVideoLibrary() {
  const { data } = useProverbs();
  const { language } = useLanguage();
  if (!data) return null;
  return (
    <section className="ksl-practice ksl-library">
      <div className="ksl-practice-head">
        <h2>{at("Видеотека", "Video library", "Бейнетека")}</h2>
      </div>
      <p className="ksl-practice-note">
        {at("Сказки на казахском жестовом языке с субтитрами (SURDO.KZ). Смотрите целиком и ищите знакомые жесты.", "Fairy tales in Kazakh Sign Language with subtitles (SURDO.KZ).", "Қазақ ым тіліндегі ертегілер, жазуымен (SURDO.KZ). Толық қарап, таныс ымдарды іздеңіз.")}
      </p>
      <div className="ksl-library-grid">
        {data.tales.map((t) => (
          <Link key={t.youtube} className="panel ksl-library-card card-motion" to={`/course/kz/tales?v=${t.youtube}`}>
            <span className="ksl-library-thumb">
              <img src={`https://i.ytimg.com/vi/${t.youtube}/hqdefault.jpg`} alt="" loading="lazy" />
              <small>{minutes(t.duration)}</small>
            </span>
            <strong>{t.kk}</strong>
            {language !== "kk" && <span>{t.ru}</span>}
          </Link>
        ))}
      </div>
    </section>
  );
}

export function KazakhTalesPage() {
  const { data, error } = useProverbs();
  const { language } = useLanguage();
  if (error) return <p className="translate-status error">{at("Не удалось загрузить видео.", "Could not load videos.", "Бейнелер жүктелмеді.")}</p>;
  if (!data) return <p>…</p>;
  return (
    <div className="sign-workspace vocab fingerspell course">
      <Link className="text-link back-link" to="/course">
        <ArrowLeft size={16} /> {at("Все уроки ҚЖЯ", "All Kazakh SL lessons", "Барлық ҚЫТ сабақтары")}
      </Link>
      <div className="page-heading">
        <div>
          <span className="eyebrow">ҚЖЯ · {at("ВИДЕОТЕКА", "VIDEO LIBRARY", "БЕЙНЕТЕКА")}</span>
          <h1>{at("Сказки", "Fairy tales", "Ертегілер")}</h1>
        </div>
      </div>
      <Tales items={data.tales} showRu={language !== "kk"} first={new URLSearchParams(window.location.search).get("v")} />
      <p className="fs-credit">
        {at("Видео: ", "Video: ", "Бейне: ")}
        <a href={data.channel} target="_blank" rel="noreferrer">SURDO.KZ «Сурдосервер»</a> · {at("официальный плеер YouTube", "official YouTube player", "YouTube ресми ойнатқышы")}
      </p>
    </div>
  );
}
